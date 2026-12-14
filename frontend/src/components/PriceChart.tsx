import {
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { Bar } from "../api/client";

export interface TradeMarker {
  time: string;
  side: "buy" | "sell";
  price: string;
}

interface PriceChartProps {
  bars: Bar[];
  markers?: TradeMarker[];
  height?: number;
  /** Minute bars: show the time of day, in the viewer's own time zone. */
  intraday?: boolean;
}

const toSeconds = (iso: string) => Math.floor(Date.parse(iso) / 1000) as UTCTimestamp;

// The chart library labels times as UTC; shifting by the local offset makes it label local time.
const toLocalSeconds = (iso: string) => {
  const ms = Date.parse(iso);
  return Math.floor((ms - new Date(ms).getTimezoneOffset() * 60_000) / 1000) as UTCTimestamp;
};

/** Bars shown when the chart first gets data; older history stays a scroll away. */
const INITIAL_BARS = 90;

function cssVar(name: string, fallback: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

/** Candlestick chart. Prices arrive as strings and are converted to numbers only for drawing. */
export function PriceChart({ bars, markers = [], height = 360, intraday = false }: PriceChartProps) {
  const time = intraday ? toLocalSeconds : toSeconds;
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const series = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const markerApi = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  // Frame the data once; later bars must not undo the user's own zoom and scroll.
  const framed = useRef(false);

  useEffect(() => {
    if (!container.current) return;
    chart.current = createChart(container.current, {
      height,
      autoSize: true,
      layout: { background: { color: "transparent" }, textColor: cssVar("--muted", "#56606d") },
      grid: { vertLines: { visible: false }, horzLines: { color: cssVar("--rule", "#d3d9e0") } },
      timeScale: { timeVisible: intraday, secondsVisible: false },
    });
    series.current = chart.current.addSeries(CandlestickSeries, {
      upColor: cssVar("--gain", "#128a55"),
      downColor: cssVar("--loss", "#d23c3c"),
      wickUpColor: cssVar("--gain", "#128a55"),
      wickDownColor: cssVar("--loss", "#d23c3c"),
      borderVisible: false,
    });
    markerApi.current = createSeriesMarkers(series.current, []);
    return () => {
      chart.current?.remove();
      chart.current = null;
      series.current = null;
      markerApi.current = null;
      framed.current = false;
    };
  }, [height, intraday]);

  useEffect(() => {
    series.current?.setData(
      bars.map((b) => ({
        time: time(b.bar_start),
        open: Number(b.open),
        high: Number(b.high),
        low: Number(b.low),
        close: Number(b.close),
      })),
    );
    markerApi.current?.setMarkers(
      markers.map((m) => ({
        time: time(m.time),
        position: m.side === "buy" ? "belowBar" : "aboveBar",
        shape: m.side === "buy" ? "arrowUp" : "arrowDown",
        color: m.side === "buy" ? cssVar("--gain", "#128a55") : cssVar("--loss", "#d23c3c"),
        text: m.price,
      })),
    );
    if (!framed.current && bars.length > 0 && chart.current) {
      framed.current = true;
      if (bars.length > INITIAL_BARS) {
        chart.current.timeScale().setVisibleLogicalRange({ from: bars.length - INITIAL_BARS, to: bars.length + 2 });
      } else {
        chart.current.timeScale().fitContent();
      }
    }
  }, [bars, markers, time]);

  return <div ref={container} className="w-full" style={{ height }} />;
}
