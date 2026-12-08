import * as echarts from "echarts";
import type { EChartsOption } from "echarts";
import { useEffect, useRef } from "react";

export const CHART_COLORS = ["#76B900", "#764BA2", "#E9A23B", "#20251C"];

/** Graphique ECharts (redimensionne avec son conteneur, libere au demontage). */
export function EChart({ option, height = 220 }: { option: EChartsOption; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current, undefined, { renderer: "svg" });
    chart.setOption({ color: CHART_COLORS, textStyle: { color: "#20251C", fontFamily: "Segoe UI, Inter, sans-serif" }, ...option });
    const ro = new ResizeObserver(() => chart.resize());
    ro.observe(ref.current);
    return () => {
      ro.disconnect();
      chart.dispose();
    };
  }, [option]);
  return <div ref={ref} style={{ height, width: "100%" }} />;
}
