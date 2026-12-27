import { Bar, BarChart, CartesianGrid, Cell, LabelList, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { label } from "../lib/format";
import type { ControlStatus } from "../lib/types";
import { RISK_FILL, STATUS_FILL } from "./risk";

const INK = "#566880", GRID = "#e6ebf1";
const tick = { fill: INK, fontSize: 13 };
const tip = { contentStyle: { border: "1px solid #dbe2eb", borderRadius: 6, fontSize: 14, padding: "8px 12px" }, cursor: { fill: "#f3f5f9" } };

export function RiskDistribution({ totals, onPick }: { totals: Record<string, number | null>; onPick: (level: string) => void }) {
  const data = [["high", "High"], ["medium", "Medium"], ["low", "Low"], ["not_rated", "Not rated"]].map(([key, name]) => ({ key, name, vendors: totals[key] ?? 0 }));
  return (
    <ResponsiveContainer width="100%" height={210}>
      <BarChart data={data} layout="vertical" margin={{ left: 0, right: 32, top: 4, bottom: 0 }} barSize={22} accessibilityLayer>
        <XAxis type="number" hide allowDecimals={false} />
        <YAxis type="category" dataKey="name" width={78} tickLine={false} axisLine={false} tick={{ ...tick, fill: "#14243b" }} />
        <Tooltip {...tip} />
        <Bar dataKey="vendors" name="Vendors" radius={[0, 4, 4, 0]} className="cursor-pointer" isAnimationActive={false}
          onClick={(_, i) => onPick(data[i].key)}>
          {data.map((d) => <Cell key={d.key} fill={RISK_FILL[d.key as "low"] ?? "#8494aa"} />)}
          <LabelList dataKey="vendors" position="right" fill="#14243b" fontWeight={600} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function CompletionTrend({ data }: { data: { month: string; assigned: number; completed: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={210}>
      <BarChart data={data.map((d) => ({ ...d, short: d.month.split(" ")[0] }))} margin={{ left: -24, right: 0, top: 4, bottom: 0 }} barGap={2} barCategoryGap="28%" accessibilityLayer>
        <CartesianGrid vertical={false} stroke={GRID} />
        <XAxis dataKey="short" tickLine={false} axisLine={{ stroke: "#c5cfdb" }} tick={tick} />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={tick} />
        <Tooltip {...tip} labelFormatter={(_, p) => p?.[0]?.payload?.month ?? ""} />
        <Legend iconType="square" iconSize={10} formatter={(v) => <span style={{ color: INK, fontSize: 14 }}>{v}</span>} />
        <Bar dataKey="assigned" name="Assigned" fill="#1d5fd1" radius={[4, 4, 0, 0]} maxBarSize={22} isAnimationActive={false} />
        <Bar dataKey="completed" name="Completed" fill="#00a884" radius={[4, 4, 0, 0]} maxBarSize={22} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

const ORDER: ControlStatus[] = ["implemented", "partially_implemented", "not_implemented", "insufficient_evidence", "not_applicable"];

export function ControlStatusChart({ data }: { data: ({ name: string } & Record<ControlStatus, number>)[] }) {
  return (
    <ResponsiveContainer width="100%" height={Math.max(220, data.length * 34 + 60)}>
      <BarChart data={data} layout="vertical" margin={{ left: 0, right: 12, top: 0, bottom: 0 }} barSize={18} accessibilityLayer>
        <CartesianGrid horizontal={false} stroke={GRID} />
        <XAxis type="number" allowDecimals={false} tickLine={false} axisLine={false} tick={tick} domain={[0, "dataMax"]} />
        <YAxis type="category" dataKey="name" width={178} tickLine={false} axisLine={false} tick={{ ...tick, fill: "#14243b" }} />
        <Tooltip {...tip} />
        <Legend iconType="square" iconSize={10} itemSorter={null} formatter={(v) => <span style={{ color: INK, fontSize: 14 }}>{v}</span>} />
        {ORDER.map((s) => <Bar key={s} dataKey={s} name={label(s)} stackId="s" fill={STATUS_FILL[s]} stroke="#fff" strokeWidth={2} isAnimationActive={false} />)}
      </BarChart>
    </ResponsiveContainer>
  );
}
