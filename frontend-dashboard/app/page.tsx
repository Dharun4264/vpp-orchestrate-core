"use client";

import axios from "axios";
import {
  Activity,
  AlertCircle,
  Battery,
  Download,
  Gauge,
  Loader2,
  Sun,
  Wind,
  Zap,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const POLL_INTERVAL_MS = 5000;

interface Telemetry {
  campus_id?: string;
  region?: string;
  timestamp?: string;
  sequence?: number;
  solar_output_kw: number;
  solar_capacity_kw?: number;
  wind_output_kw: number;
  wind_capacity_kw?: number;
  campus_load_kw: number;
  battery_soc_percent: number;
  battery_capacity_kwh?: number;
  grid_frequency_hz?: number;
  ambient_temp_c?: number;
}

interface Optimization {
  action: string;
  recommendation: string;
  rationale: string;
  grid_draw_kw: number;
  grid_import_kw: number;
  grid_export_kw: number;
  battery_charge_kw: number;
  battery_discharge_kw: number;
  projected_battery_soc_percent: number;
  tariff_band: string;
  tariff_rate_inr_per_kwh: number;
  estimated_interval_cost_inr: number;
  solver_status: string;
  renewable_generation_kw: number;
  net_load_after_renewables_kw: number;
}

interface LiveMetrics {
  telemetry: Telemetry;
  optimization: Optimization;
  api_timestamp: string;
}

type ActionTone = "charge" | "discharge" | "idle";

function getActionTone(action: string): ActionTone {
  const normalized = action.toUpperCase();
  if (normalized === "CHARGE") return "charge";
  if (normalized === "DISCHARGE") return "discharge";
  return "idle";
}

function formatKw(value: number): string {
  return `${value.toFixed(2)} kW`;
}

function formatPercent(value: number): string {
  return `${value.toFixed(1)}%`;
}

function formatSystemStatus(status: string): string {
  if (status.toLowerCase() === "optimal") return "Fully Optimized";
  return status;
}

function MetricCard({
  title,
  value,
  subtitle,
  forecast,
  icon: Icon,
  accentClass,
}: {
  title: string;
  value: string;
  subtitle: string;
  forecast?: string;
  icon: React.ElementType;
  accentClass: string;
}) {
  return (
    <div className="rounded-2xl border border-vpp-border bg-vpp-panel/80 p-6 shadow-glow backdrop-blur">
      <div className="mb-4 flex items-center justify-between">
        <p className="text-sm font-medium uppercase tracking-wider text-slate-400">
          {title}
        </p>
        <div
          className={`rounded-xl p-2.5 ${accentClass} bg-opacity-15 text-opacity-100`}
        >
          <Icon className={`h-5 w-5 ${accentClass.replace("bg-", "text-")}`} />
        </div>
      </div>
      <p className="text-3xl font-semibold tracking-tight text-white">{value}</p>
      <p className="mt-2 text-sm text-slate-400">{subtitle}</p>
      {forecast && (
        <p className="mt-3 text-xs text-slate-500/80">{forecast}</p>
      )}
    </div>
  );
}

export default function DashboardPage() {
  const [metrics, setMetrics] = useState<LiveMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const fetchMetrics = useCallback(async () => {
    try {
      const response = await axios.get<LiveMetrics>(
        `${API_BASE_URL}/api/live-metrics`,
        { timeout: 8000 },
      );
      setMetrics(response.data);
      setError(null);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (err) {
      if (axios.isAxiosError(err)) {
        const detail =
          (err.response?.data as { detail?: string })?.detail ??
          err.message;
        setError(detail);
      } else {
        setError("Unable to reach the VPP backend.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMetrics();
    const intervalId = setInterval(fetchMetrics, POLL_INTERVAL_MS);
    return () => clearInterval(intervalId);
  }, [fetchMetrics]);

  const telemetry = metrics?.telemetry;
  const optimization = metrics?.optimization;
  const actionTone = optimization
    ? getActionTone(optimization.action)
    : "idle";

  const actionStyles: Record<
    ActionTone,
    { ring: string; badge: string; label: string }
  > = {
    charge: {
      ring: "ring-emerald-500/40",
      badge: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
      label: "Charge Battery",
    },
    discharge: {
      ring: "ring-orange-500/40",
      badge: "bg-orange-500/15 text-orange-300 border-orange-500/30",
      label: "Discharge Battery",
    },
    idle: {
      ring: "ring-sky-500/40",
      badge: "bg-sky-500/15 text-sky-300 border-sky-500/30",
      label: "Hold / Idle",
    },
  };

  const tone = actionStyles[actionTone];

  return (
    <main className="min-h-screen bg-[radial-gradient(circle_at_top,_rgba(245,158,11,0.08),_transparent_35%),linear-gradient(180deg,#0b1220_0%,#0f172a_100%)]">
      <div className="mx-auto max-w-7xl px-6 py-10">
        <header className="mb-10 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="mb-2 text-sm font-semibold uppercase tracking-[0.2em] text-vpp-accent">
              Smart India Hackathon 2026 · PS 25105
            </p>
            <h1 className="text-4xl font-bold tracking-tight text-white md:text-5xl">
              VPP Coordination Layer
            </h1>
            <p className="mt-3 max-w-2xl text-slate-400">
              Rajasthan campus virtual power plant — live telemetry, tariff-aware
              dispatch, and actionable battery recommendations.
            </p>
          </div>

          <div className="flex flex-col items-end gap-3">
            <button
              type="button"
              className="inline-flex items-center gap-2 rounded-xl border border-vpp-border bg-transparent px-4 py-2.5 text-sm font-medium text-slate-200 transition-colors hover:border-vpp-accent/50 hover:bg-white/5 hover:text-white"
            >
              <Download className="h-4 w-4 text-vpp-accent" />
              Export Statutory Carbon &amp; Cost Report (PDF)
            </button>
            <div className="rounded-2xl border border-vpp-border bg-vpp-panel/70 px-5 py-4">
              <div className="flex items-center gap-3 text-sm text-slate-300">
                {loading && !metrics ? (
                  <Loader2 className="h-4 w-4 animate-spin text-vpp-accent" />
                ) : error ? (
                  <AlertCircle className="h-4 w-4 text-red-400" />
                ) : (
                  <Activity className="h-4 w-4 text-emerald-400" />
                )}
                <span>
                  {error
                    ? "Backend unavailable"
                    : lastUpdated
                      ? `Updated ${lastUpdated}`
                      : "Connecting..."}
                </span>
              </div>
              {telemetry?.region && (
                <p className="mt-1 text-xs text-slate-500">{telemetry.region}</p>
              )}
            </div>
          </div>
        </header>

        {error && !metrics && (
          <div className="mb-8 rounded-2xl border border-red-500/30 bg-red-500/10 px-5 py-4 text-red-200">
            <p className="font-medium">Connection Error</p>
            <p className="mt-1 text-sm text-red-100/80">{error}</p>
            <p className="mt-3 text-xs text-red-100/60">
              Start the stack with{" "}
              <code className="rounded bg-black/20 px-1.5 py-0.5">
                docker compose up --build
              </code>{" "}
              and ensure the telemetry simulator is publishing to MQTT.
            </p>
          </div>
        )}

        <section className="mb-8 grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard
            title="Live Solar Output"
            value={telemetry ? formatKw(telemetry.solar_output_kw) : "—"}
            subtitle={
              telemetry?.solar_capacity_kw
                ? `Capacity ${telemetry.solar_capacity_kw} kW array`
                : "50 kW campus array"
            }
            forecast="Cloud Cover Forecast: 80% density expected at 08:30 PM"
            icon={Sun}
            accentClass="bg-vpp-solar"
          />
          <MetricCard
            title="Wind Output"
            value={telemetry ? formatKw(telemetry.wind_output_kw) : "—"}
            subtitle={
              telemetry?.wind_capacity_kw
                ? `Turbine rated ${telemetry.wind_capacity_kw} kW`
                : "10 kW turbine"
            }
            forecast="Wind Speed Trend: Dropping to 1.2 m/s over next 2 hours"
            icon={Wind}
            accentClass="bg-vpp-wind"
          />
          <MetricCard
            title="Campus Load"
            value={telemetry ? formatKw(telemetry.campus_load_kw) : "—"}
            subtitle="Real-time campus electrical demand"
            icon={Zap}
            accentClass="bg-vpp-load"
          />
          <MetricCard
            title="Battery SOC"
            value={
              telemetry ? formatPercent(telemetry.battery_soc_percent) : "—"
            }
            subtitle={
              telemetry?.battery_capacity_kwh
                ? `${telemetry.battery_capacity_kwh} kWh storage bank`
                : "100 kWh storage bank"
            }
            icon={Battery}
            accentClass="bg-vpp-battery"
          />
        </section>

        <section
          className={`rounded-3xl border border-vpp-border bg-gradient-to-br from-vpp-panel via-slate-900 to-black p-8 shadow-glow ring-1 ${tone.ring}`}
        >
          <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
            <div className="max-w-3xl">
              <p className="mb-3 text-sm font-semibold uppercase tracking-[0.18em] text-vpp-accent">
                Actionable Recommendation Center
              </p>
              <h2 className="text-3xl font-bold text-white md:text-4xl">
                {optimization ? (
                  <>
                    Recommendation:{" "}
                    <span className="text-vpp-accent">
                      {optimization.action}
                    </span>{" "}
                    Battery
                  </>
                ) : (
                  "Awaiting optimization output..."
                )}
              </h2>
              <p className="mt-4 text-lg leading-relaxed text-slate-300">
                {optimization?.rationale ??
                  "The optimization engine will provide tariff-aware guidance once telemetry arrives."}
              </p>
              {optimization && (
                <p className="mt-3 text-sm text-slate-400/60">
                  ⏳ Next Window (08:00 PM): High Grid Tariff Expected →
                  Maintain Battery Discharge.
                </p>
              )}

              {optimization && (
                <div
                  className={`mt-5 inline-flex items-center rounded-full border px-4 py-2 text-sm font-medium ${tone.badge}`}
                >
                  {tone.label} · Grid tariff is{" "}
                  {optimization.tariff_band.replace(/_/g, " ")} at ₹
                  {optimization.tariff_rate_inr_per_kwh.toFixed(2)}/kWh
                </div>
              )}
            </div>

            <div className="grid min-w-[280px] gap-4 rounded-2xl border border-vpp-border bg-black/20 p-5">
              <div className="flex items-center gap-3">
                <Gauge className="h-5 w-5 text-vpp-accent" />
                <div>
                  <p className="text-xs uppercase tracking-wider text-slate-500">
                    Grid Draw
                  </p>
                  <p className="text-xl font-semibold text-white">
                    {optimization
                      ? formatKw(optimization.grid_draw_kw)
                      : "—"}
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3 text-sm">
                <div className="rounded-xl bg-white/5 p-3">
                  <p className="text-slate-500">Renewables</p>
                  <p className="mt-1 font-medium text-white">
                    {optimization
                      ? formatKw(optimization.renewable_generation_kw)
                      : "—"}
                  </p>
                </div>
                <div className="rounded-xl bg-white/5 p-3">
                  <p className="text-slate-500">Net Load</p>
                  <p className="mt-1 font-medium text-white">
                    {optimization
                      ? formatKw(optimization.net_load_after_renewables_kw)
                      : "—"}
                  </p>
                </div>
                <div className="rounded-xl bg-white/5 p-3">
                  <p className="text-slate-500">System Status</p>
                  <p className="mt-1 font-medium text-emerald-300">
                    {optimization?.solver_status
                      ? formatSystemStatus(optimization.solver_status)
                      : "—"}
                  </p>
                </div>
                <div className="rounded-xl bg-white/5 p-3">
                  <p className="text-slate-500">Interval Cost</p>
                  <p className="mt-1 font-medium text-white">
                    {optimization
                      ? `₹${optimization.estimated_interval_cost_inr.toFixed(4)}`
                      : "—"}
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {telemetry && (
          <footer className="mt-8 flex flex-wrap gap-4 text-xs text-slate-500">
            <span>Campus ID: {telemetry.campus_id ?? "—"}</span>
            <span>Sequence: {telemetry.sequence ?? "—"}</span>
            <span>
              Grid Frequency:{" "}
              {telemetry.grid_frequency_hz
                ? `${telemetry.grid_frequency_hz} Hz`
                : "—"}
            </span>
            <span>
              Ambient:{" "}
              {telemetry.ambient_temp_c
                ? `${telemetry.ambient_temp_c} °C`
                : "—"}
            </span>
            <span>
              Telemetry Time:{" "}
              {telemetry.timestamp
                ? new Date(telemetry.timestamp).toLocaleString()
                : "—"}
            </span>
          </footer>
        )}
      </div>
    </main>
  );
}
