"""
VPP Coordination Layer — FastAPI Backend.

Subscribes to MQTT telemetry, stores the latest snapshot in memory, and exposes
live metrics enriched with optimization-engine dispatch recommendations.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
SOLVER_PATH = ROOT_DIR / "optimization-engine" / "solver.py"


def _load_solver_module():
    spec = importlib.util.spec_from_file_location("vpp_solver", SOLVER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load optimization solver from {SOLVER_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_solver = _load_solver_module()
calculate_optimal_dispatch = _solver.calculate_optimal_dispatch

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("vpp.backend")

MQTT_BROKER_HOST = os.getenv("MQTT_BROKER_HOST", "broker.hivemq.com")
MQTT_BROKER_PORT = int(os.getenv("MQTT_BROKER_PORT", "1883"))
MQTT_TELEMETRY_TOPIC = os.getenv("MQTT_TELEMETRY_TOPIC", "vpp/telemetry")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]


class TelemetrySnapshot(BaseModel):
    campus_id: str | None = None
    region: str | None = None
    timestamp: str | None = None
    sequence: int | None = None
    solar_output_kw: float = Field(ge=0)
    solar_capacity_kw: float | None = None
    wind_output_kw: float = Field(ge=0)
    wind_capacity_kw: float | None = None
    campus_load_kw: float = Field(ge=0)
    battery_soc_percent: float = Field(ge=0, le=100)
    battery_capacity_kwh: float | None = None
    grid_frequency_hz: float | None = None
    ambient_temp_c: float | None = None


class OptimizationResult(BaseModel):
    action: str
    recommendation: str
    rationale: str
    grid_draw_kw: float
    grid_import_kw: float
    grid_export_kw: float
    battery_charge_kw: float
    battery_discharge_kw: float
    projected_battery_soc_percent: float
    tariff_band: str
    tariff_rate_inr_per_kwh: float
    estimated_interval_cost_inr: float
    solver_status: str
    renewable_generation_kw: float
    net_load_after_renewables_kw: float


class LiveMetricsResponse(BaseModel):
    telemetry: TelemetrySnapshot
    optimization: OptimizationResult
    api_timestamp: str


class TelemetryStore:
    """Thread-safe in-memory holder for the most recent telemetry message."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latest: dict[str, Any] | None = None
        self._received_at: datetime | None = None

    def update(self, payload: dict[str, Any]) -> None:
        with self._lock:
            self._latest = payload
            self._received_at = datetime.now(timezone.utc)

    def get(self) -> tuple[dict[str, Any] | None, datetime | None]:
        with self._lock:
            return self._latest, self._received_at


telemetry_store = TelemetryStore()


class MqttTelemetryListener:
    """Background MQTT client that ingests telemetry payloads."""

    def __init__(self, store: TelemetryStore) -> None:
        self._store = store
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="vpp-backend-api",
        )
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.on_disconnect = self._on_disconnect
        self._connected = threading.Event()

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None = None,
    ) -> None:
        if reason_code.is_failure:
            logger.error("MQTT connect failed: %s", reason_code)
            return

        logger.info("Connected to MQTT broker at %s:%s", MQTT_BROKER_HOST, MQTT_BROKER_PORT)
        client.subscribe(MQTT_TELEMETRY_TOPIC, qos=1)
        logger.info("Subscribed to topic: %s", MQTT_TELEMETRY_TOPIC)
        self._connected.set()

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None = None,
    ) -> None:
        self._connected.clear()
        logger.warning("Disconnected from MQTT broker: %s", reason_code)

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        message: mqtt.MQTTMessage,
    ) -> None:
        try:
            payload = json.loads(message.payload.decode("utf-8"))
            self._store.update(payload)
            logger.debug("Stored telemetry sequence=%s", payload.get("sequence"))
        except json.JSONDecodeError:
            logger.exception("Invalid JSON on topic %s", message.topic)
        except Exception:
            logger.exception("Unexpected error processing MQTT message")

    def start(self) -> None:
        logger.info("Starting MQTT listener")
        self._client.connect(MQTT_BROKER_HOST, MQTT_BROKER_PORT, keepalive=60)
        self._client.loop_start()

    def stop(self) -> None:
        logger.info("Stopping MQTT listener")
        self._client.loop_stop()
        self._client.disconnect()


mqtt_listener = MqttTelemetryListener(telemetry_store)


@asynccontextmanager
async def lifespan(app: FastAPI):
    mqtt_listener.start()
    yield
    mqtt_listener.stop()


app = FastAPI(
    title="VPP Coordination Layer API",
    description="Smart India Hackathon 2026 — Problem Statement 25105",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> dict[str, str]:
    latest, received_at = telemetry_store.get()
    return {
        "status": "ok",
        "mqtt_topic": MQTT_TELEMETRY_TOPIC,
        "telemetry_available": str(latest is not None),
        "last_received_at": received_at.isoformat() if received_at else None,
    }


@app.get("/api/live-metrics", response_model=LiveMetricsResponse)
def get_live_metrics() -> LiveMetricsResponse:
    """
    Return the latest campus telemetry merged with optimization-engine dispatch advice.
    """
    latest, received_at = telemetry_store.get()

    if latest is None:
        raise HTTPException(
            status_code=503,
            detail="No telemetry received yet. Ensure the MQTT simulator is running.",
        )

    try:
        telemetry = TelemetrySnapshot(**latest)
    except Exception as exc:
        logger.exception("Telemetry validation failed")
        raise HTTPException(status_code=500, detail=f"Invalid telemetry payload: {exc}") from exc

    try:
        optimization_raw = calculate_optimal_dispatch(
            solar=telemetry.solar_output_kw,
            wind=telemetry.wind_output_kw,
            load=telemetry.campus_load_kw,
            battery_soc=telemetry.battery_soc_percent,
        )
        optimization = OptimizationResult(**optimization_raw)
    except Exception as exc:
        logger.exception("Optimization engine failure")
        raise HTTPException(status_code=500, detail=f"Optimization failed: {exc}") from exc

    return LiveMetricsResponse(
        telemetry=telemetry,
        optimization=optimization,
        api_timestamp=datetime.now(timezone.utc).isoformat(),
    )
