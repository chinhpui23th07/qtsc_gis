import { type RenderQuality } from './render-quality';
/** Measures browser frame callback cadence, not ArcGIS GPU throughput. */
export class FrameMonitor {
  private frame: number | null = null;
  private startTime: number | null = null;
  private count = 0;
  private running = false;
  start(onSample: (fps: number) => void): void {
    if (this.running || typeof window === 'undefined') return;
    this.running = true;
    const tick = (now: number): void => {
      this.frame = null;
      if (!this.running) return;
      if (document.hidden) {
        this.startTime = null;
        this.count = 0;
      } else if (this.startTime === null) {
        this.startTime = now;
        this.count = 0;
      } else {
        this.count++;
        const elapsed = now - this.startTime;
        if (elapsed >= 1000) {
          const fps = (this.count * 1000) / elapsed;
          this.startTime = now;
          this.count = 0;
          if (elapsed < 2500) onSample(Math.round(fps));
        }
      }
      if (this.running) this.frame = window.requestAnimationFrame(tick);
    };
    this.frame = window.requestAnimationFrame(tick);
  }
  stop(): void {
    this.running = false;
    if (this.frame !== null) window.cancelAnimationFrame(this.frame);
    this.frame = null;
    this.startTime = null;
    this.count = 0;
  }
}
/** Hysteresis prevents rapid switching. Auto starts at Balanced, never raises to High. */
export class AdaptiveQuality {
  private slow = 0;
  private fast = 0;
  reset(): void {
    this.slow = 0;
    this.fast = 0;
  }
  sample(fps: number, current: RenderQuality): RenderQuality {
    this.slow = fps < 28 ? this.slow + 1 : 0;
    this.fast = fps >= 48 ? this.fast + 1 : 0;
    if (this.slow >= 3 && current !== 'low') {
      this.reset();
      return 'low';
    }
    if (this.fast >= 10 && current === 'low') {
      this.reset();
      return 'balanced';
    }
    return current;
  }
}
