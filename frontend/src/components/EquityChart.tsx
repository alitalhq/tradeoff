import { AreaSeries, createChart, type IChartApi, type ISeriesApi, type UTCTimestamp } from "lightweight-charts";
import { useEffect, useRef } from "react";

function cssVar(name: string, fallback: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

/** Equity over session time. Points arrive as decimal strings and become numbers only to be drawn. */
export function EquityChart({ points, height = 220 }: { points: { at: string; equity: string }[]; height?: number }) {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const series = useRef<ISeriesApi<"Area"> | null>(null);

  useEffect(() => {
    if (!container.current) return;
    const accent = cssVar("--accent", "#3b4bc8");
    chart.current = createChart(container.current, {
      height,
      autoSize: true,
      layout: { background: { color: "transparent" }, textColor: cssVar("--muted", "#56606d") },
      grid: { vertLines: { visible: false }, horzLines: { color: cssVar("--rule", "#d3d9e0") } },
      timeScale: { timeVisible: true },
    });
    series.current = chart.current.addSeries(AreaSeries, {
      lineColor: accent,
      topColor: `${accent}55`,
      bottomColor: `${accent}05`,
      lineWidth: 2,
    });
    return () => {
      chart.current?.remove();
      chart.current = null;
      series.current = null;
    };
  }, [height]);

  useEffect(() => {
    // Equal timestamps would make the library throw; keep the last value per second.
    const bySecond = new Map<number, number>();
    for (const p of points) bySecond.set(Math.floor(Date.parse(p.at) / 1000), Number(p.equity));
    series.current?.setData([...bySecond].sort((a, b) => a[0] - b[0]).map(([time, value]) => ({ time: time as UTCTimestamp, value })));
    chart.current?.timeScale().fitContent();
  }, [points]);

  return <div ref={container} className="w-full" style={{ height }} role="img" aria-label="Equity over time" />;
}
