import type SceneView from '@arcgis/core/views/SceneView.js';

/**
 * `?perf=1`: every few seconds prints to the browser console what the 3D view costs: frames per second,
 * the longest frame, ArcGIS memory used vs its limit, the quality ArcGIS is drawing at (below 1 = it is
 * dropping detail / unloading features to stay within memory), memory per layer and graphics counts.
 * Measurement only: it changes nothing on screen.
 */
const REPORT_MS = 3000;
const MB = 1024 * 1024;

interface LayerInfo {
  layer?: { title?: string | null } | null;
  memory: number;
  displayedNumberOfFeatures: number;
  maximumNumberOfFeatures: number;
  totalNumberOfFeatures: number;
}

interface PerformanceInfo {
  usedMemory: number;
  totalMemory: number;
  quality: number;
  terrainMemory: number;
  edgesMemory: number;
  layerPerformanceInfos: LayerInfo[];
}

export function summarize(info: PerformanceInfo) {
  const used = Math.round(info.usedMemory / MB);
  const total = Math.round(info.totalMemory / MB);
  return {
    memory: `${used} / ${total} MB (${total ? Math.round((used / total) * 100) : 0}%)`,
    quality: info.quality >= 1 ? '1 (full)' : `${info.quality.toFixed(2)} (ArcGIS is dropping detail to fit memory)`,
    terrainMB: Math.round(info.terrainMemory / MB),
    layers: [...info.layerPerformanceInfos]
      .sort((a, b) => b.memory - a.memory)
      .map((l) => ({
        layer: l.layer?.title ?? '(untitled)',
        memoryMB: Math.round(l.memory / MB),
        features: l.totalNumberOfFeatures ? `${l.displayedNumberOfFeatures} / ${l.totalNumberOfFeatures}` : '',
      })),
  };
}

/** Frames per second over the window and the longest gap between two frames. */
export function frameStats(timestamps: number[], windowMs: number): { fps: number; worstFrameMs: number } {
  let worst = 0;
  for (let i = 1; i < timestamps.length; i++) worst = Math.max(worst, timestamps[i] - timestamps[i - 1]);
  return { fps: Math.round((timestamps.length / (windowMs / 1000)) * 10) / 10, worstFrameMs: Math.round(worst) };
}

export function startPerfProbe(view: SceneView): () => void {
  let frames: number[] = [];
  let raf = requestAnimationFrame(function frame(now) {
    frames.push(now);
    raf = requestAnimationFrame(frame);
  });
  const timer = setInterval(() => {
    const { fps, worstFrameMs } = frameStats(frames, REPORT_MS);
    frames = [];
    const report = summarize(view.performanceInfo as unknown as PerformanceInfo);
    const graphics = view.map?.allLayers
      .toArray()
      .filter((layer) => layer.type === 'graphics' && layer.visible)
      .map((layer) => ({ layer: layer.title ?? layer.id, graphics: (layer as unknown as { graphics: { length: number } }).graphics.length }));
    console.info(`[perf] ${fps} fps, longest frame ${worstFrameMs} ms | memory ${report.memory} | quality ${report.quality}` +
      ` | terrain ${report.terrainMB} MB | profile ${view.qualityProfile}`);
    console.table(report.layers.slice(0, 10));
    if (graphics?.length) console.table(graphics);
  }, REPORT_MS);
  return () => {
    cancelAnimationFrame(raf);
    clearInterval(timer);
  };
}
