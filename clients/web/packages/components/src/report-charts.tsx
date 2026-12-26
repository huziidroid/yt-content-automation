import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export type Point = {
  label: string;
  value: number;
  description?: string;
  position?: number;
};

export default function ReportChart({
  points,
  metric = "Views",
  title,
  accent,
  retention,
  select,
}: {
  points: Point[];
  metric?: string;
  title: string;
  accent: string;
  retention?: boolean;
  select?: (index: number) => void;
}) {
  const unit = retention ? "%" : "";
  return (
    <div
      className="report-chart"
      style={{ cursor: select ? "pointer" : undefined }}
    >
      <ResponsiveContainer width="100%" height={174} minWidth={0}>
        <ComposedChart
          data={points}
          title={title}
          margin={{ left: 0, top: 10, right: 16, bottom: 0 }}
          onClick={
            retention && select
              ? (state) => {
                  const index = Number(state.activeTooltipIndex ?? -1);
                  if (points[index]) select(index);
                }
              : undefined
          }
        >
          <CartesianGrid vertical={false} stroke="#36364b" />
          <XAxis
            dataKey={retention ? "position" : "label"}
            type={retention ? "number" : "category"}
            domain={retention ? [0, 1] : undefined}
            ticks={retention ? [0, 0.25, 0.5, 0.75, 1] : undefined}
            tickFormatter={
              retention ? (x: number) => Math.round(x * 100) + "%" : undefined
            }
            tick={{ fill: "#bbb8d0" }}
            tickLine={false}
            axisLine={false}
            tickMargin={9}
            minTickGap={16}
          />
          <YAxis
            axisLine={false}
            tick={{ fill: "#bbb8d0" }}
            tickLine={false}
            width={50}
            allowDecimals={false}
            tickFormatter={(n: number) =>
              n.toLocaleString(undefined, { notation: "compact" }) + unit
            }
          />
          <Tooltip
            cursor={retention ? { stroke: accent } : { fill: "#ffffff0a" }}
            content={({ active, payload }) => {
              const point: Point | undefined = payload?.[0]?.payload;
              if (!active || !point) return null;
              return (
                <div className="chart-tip">
                  {point.description || point.label}
                  <strong>
                    {point.value.toLocaleString()}
                    {unit} {retention ? "retention" : metric.toLowerCase()}
                  </strong>
                </div>
              );
            }}
          />
          {retention ? (
            <Area
              dataKey="value"
              stroke={accent}
              fill={accent}
              fillOpacity={0.14}
              strokeWidth={2.5}
              dot={points.length === 1}
              isAnimationActive={false}
            />
          ) : (
            <Bar
              onClick={(_, index) => select?.(index)}
              dataKey="value"
              radius={[5, 5, 0, 0]}
              maxBarSize={44}
              fill={accent}
              isAnimationActive={false}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
