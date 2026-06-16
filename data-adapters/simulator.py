#!/usr/bin/env python3
"""
Rajasthan Campus VPP Telemetry Simulator.

Publishes realistic JSON telemetry for a 50 kW solar array, 10 kW wind turbine,
fluctuating campus load, and battery SOC to MQTT topic `vpp/telemetry` every 5 seconds.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import random
import signal
import sys
from datetime import datetime, timezone
from typing import Any

import paho.mqtt.client as mqtt

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("vpp.simulator")

MQTT_BROKER_HOST = os.getenv("MQTT_BROKER_HOST", "broker.hivemq.com")
MQTT_BROKER_PORT = int(os.getenv("MQTT_BROKER_PORT", "1883"))
MQTT_TELEMETRY_TOPIC = os.getenv("MQTT_TELEMETRY_TOPIC", "vpp/telemetry")
PUBLISH_INTERVAL_SECONDS = float(os.getenv("PUBLISH_INTERVAL_SECONDS", "5"))

CAMPUS_ID = "rajasthan-campus-01"
SOLAR_CAPACITY_KW = 50.0
WIND_RATED_KW = 10.0
BATTERY_CAPACITY_KWH = 100.0


class RajasthanCampusSimulator:
    """Generates correlated renewable, load, and battery telemetry for a desert campus."""

    def __init__(self) -> None:
        self._battery_soc_percent = 62.0
        self._tick = 0
        self._shutdown = asyncio.Event()
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"vpp-simulator-{CAMPUS_ID}",
        )

    def _connect_mqtt(self) -> None:
        """Connect to the MQTT broker with retry-friendly error surfacing."""
        logger.info("Connecting to MQTT broker at %s:%s", MQTT_BROKER_HOST, MQTT_BROKER_PORT)
        self._client.connect(MQTT_BROKER_HOST, MQTT_BROKER_PORT, keepalive=60)
        self._client.loop_start()

    def _solar_output_kw(self, timestamp: datetime) -> float:
        """
        Model solar output using a bell curve centered on local solar noon (UTC+5:30 ≈ IST).
        Rajasthan receives strong irradiance; add cloud noise.
        """
        ist_hour = (timestamp.hour + timestamp.minute / 60.0 + 5.5) % 24
        if ist_hour < 6.0 or ist_hour > 19.0:
            return round(random.uniform(0.0, 0.3), 2)

        noon_distance = abs(ist_hour - 12.5) / 6.5
        clear_sky_factor = max(0.0, math.cos(noon_distance * math.pi / 2))
        cloud_factor = random.uniform(0.72, 1.0)
        output = SOLAR_CAPACITY_KW * clear_sky_factor * cloud_factor
        return round(min(SOLAR_CAPACITY_KW, max(0.0, output)), 2)

    def _wind_output_kw(self) -> float:
        """Weibull-like wind variation typical of arid regions."""
        base = random.uniform(2.0, 8.5)
        gust = random.choice([0.0, 0.0, random.uniform(0.5, 1.8)])
        output = min(WIND_RATED_KW, base * 0.9 + gust)
        return round(max(0.0, output), 2)

    def _campus_load_kw(self, timestamp: datetime) -> float:
        """Campus load profile: higher during daytime classes and evening operations."""
        ist_hour = (timestamp.hour + timestamp.minute / 60.0 + 5.5) % 24
        if 8 <= ist_hour <= 18:
            baseline = random.uniform(28.0, 42.0)
        elif 19 <= ist_hour <= 23:
            baseline = random.uniform(18.0, 30.0)
        else:
            baseline = random.uniform(8.0, 16.0)

        spike = random.choice([0.0, 0.0, random.uniform(2.0, 6.0)])
        return round(baseline + spike, 2)

    def _update_battery_soc(self, solar_kw: float, wind_kw: float, load_kw: float) -> float:
        """Simple integrator mimicking passive charge/discharge without optimizer control."""
        net_kw = solar_kw + wind_kw - load_kw
        interval_hours = PUBLISH_INTERVAL_SECONDS / 3600.0
        delta_soc = (net_kw * interval_hours / BATTERY_CAPACITY_KWH) * 100.0
        self._battery_soc_percent = max(15.0, min(95.0, self._battery_soc_percent + delta_soc))
        return round(self._battery_soc_percent, 2)

    def generate_payload(self) -> dict[str, Any]:
        """Build one telemetry snapshot."""
        now = datetime.now(timezone.utc)
        solar_kw = self._solar_output_kw(now)
        wind_kw = self._wind_output_kw()
        load_kw = self._campus_load_kw(now)
        battery_soc = self._update_battery_soc(solar_kw, wind_kw, load_kw)
        self._tick += 1

        return {
            "campus_id": CAMPUS_ID,
            "region": "Rajasthan, India",
            "timestamp": now.isoformat(),
            "sequence": self._tick,
            "solar_output_kw": solar_kw,
            "solar_capacity_kw": SOLAR_CAPACITY_KW,
            "wind_output_kw": wind_kw,
            "wind_capacity_kw": WIND_RATED_KW,
            "campus_load_kw": load_kw,
            "battery_soc_percent": battery_soc,
            "battery_capacity_kwh": BATTERY_CAPACITY_KWH,
            "grid_frequency_hz": round(random.uniform(49.85, 50.15), 3),
            "ambient_temp_c": round(random.uniform(22.0, 44.0), 1),
        }

    def publish(self, payload: dict[str, Any]) -> None:
        """Publish telemetry JSON to MQTT."""
        message = json.dumps(payload)
        result = self._client.publish(MQTT_TELEMETRY_TOPIC, message, qos=1)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"MQTT publish failed with code {result.rc}")
        logger.info(
            "Published seq=%s solar=%.2fkW wind=%.2fkW load=%.2fkW soc=%.1f%%",
            payload["sequence"],
            payload["solar_output_kw"],
            payload["wind_output_kw"],
            payload["campus_load_kw"],
            payload["battery_soc_percent"],
        )

    async def run(self) -> None:
        """Async publish loop — MQTT I/O runs via paho background thread."""
        self._connect_mqtt()

        while not self._shutdown.is_set():
            try:
                payload = self.generate_payload()
                await asyncio.to_thread(self.publish, payload)
            except Exception:
                logger.exception("Failed to publish telemetry; retrying next interval")

            try:
                await asyncio.wait_for(self._shutdown.wait(), timeout=PUBLISH_INTERVAL_SECONDS)
            except asyncio.TimeoutError:
                continue

    def request_shutdown(self) -> None:
        self._shutdown.set()


async def main() -> None:
    simulator = RajasthanCampusSimulator()
    loop = asyncio.get_running_loop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, simulator.request_shutdown)
        except NotImplementedError:
            # Windows does not support add_signal_handler for SIGTERM in all contexts
            signal.signal(sig, lambda *_: simulator.request_shutdown())

    try:
        await simulator.run()
    finally:
        simulator._client.loop_stop()
        simulator._client.disconnect()
        logger.info("Simulator shut down cleanly")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(0)
