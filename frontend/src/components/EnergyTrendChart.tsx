import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { DashboardEnergyPeriod, EnergyTrendPoint } from "../data/energy";

interface EnergyTrendChartProps {
  data: EnergyTrendPoint[];
  period?: DashboardEnergyPeriod;
}

function formatYAxisKwh(v: number): string {
  if (v === 0) return "0";
  if (v < 1) return `${v.toFixed(2)} kWh`;
  return `${Number(v.toFixed(1))} kWh`;
}

/** Grafik "Tren konsumsi energi" dashboard dengan dukungan per hari (1 bulan), per minggu (6 bulan), dan per bulan. */
export default function EnergyTrendChart({ data }: EnergyTrendChartProps) {
  if (data.length === 0) {
    return (
      <div className="w-full h-[214px] flex flex-col items-center justify-center text-muted text-xs border border-dashed border-[#e2e8f0] rounded-lg mt-4">
        <span>Belum ada data energi untuk periode ini.</span>
      </div>
    );
  }

  return (
    <div className="w-full h-[214px] block mt-4">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 12, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="#e8edf4" />
          <XAxis
            dataKey="label"
            axisLine={false}
            tickLine={false}
            minTickGap={18}
            tick={{ fill: "#6d7d91", fontSize: 10 }}
          />
          <YAxis
            domain={[0, (max: number) => (max > 0 ? Number((max * 1.15).toFixed(2)) : 1)]}
            axisLine={false}
            tickLine={false}
            width={56}
            tick={{ fill: "#6d7d91", fontSize: 10 }}
            tickFormatter={formatYAxisKwh}
          />
          <Tooltip
            formatter={(v) => [`${Number(v ?? 0).toFixed(2)} kWh`, "Energi"]}
            labelFormatter={(label, payload) => {
              const item = payload?.[0]?.payload as EnergyTrendPoint | undefined;
              return item?.tooltipLabel ?? String(label ?? "");
            }}
          />
          <Line
            type="monotone"
            dataKey="kwh"
            stroke="#3979e0"
            strokeWidth={2.5}
            connectNulls
            isAnimationActive={false}
            dot={data.length <= 14 ? { r: 3.5, fill: "#3979e0", stroke: "#fff", strokeWidth: 1.5 } : false}
            activeDot={{ r: 5 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
