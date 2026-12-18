/** One-shot frame callbacks sharing one browser RAF. Callbacks queued during a
 * tick execute on the next frame; cancellation also works within a tick. */
export class FrameScheduler {
  private pending = new Map<number, FrameRequestCallback>();
  private active = new Map<number, FrameRequestCallback>();
  private frame: number | null = null;
  private nextId = 0;
  constructor(
    private readonly request: typeof requestAnimationFrame,
    private readonly cancel: typeof cancelAnimationFrame,
  ) {}
  schedule(callback: FrameRequestCallback): number {
    const id = ++this.nextId;
    this.pending.set(id, callback);
    if (this.frame === null) this.frame = this.request(this.tick);
    return id;
  }
  remove(id: number): void {
    this.pending.delete(id);
    this.active.delete(id);
    if (!this.pending.size && this.frame !== null) {
      this.cancel(this.frame);
      this.frame = null;
    }
  }
  private readonly tick = (now: number): void => {
    this.frame = null;
    this.active = this.pending;
    this.pending = new Map();
    for (const [id, callback] of this.active) {
      this.active.delete(id);
      try {
        callback(now);
      } catch (error) {
        console.error('[Simulation frame]', error);
      }
    }
    this.active.clear();
  };
}
const scheduler = new FrameScheduler(
  (cb) => window.requestAnimationFrame(cb),
  (id) => window.cancelAnimationFrame(id),
);
export const scheduleSimulationFrame = (cb: FrameRequestCallback): number => scheduler.schedule(cb);
export const cancelSimulationFrame = (id: number): void => scheduler.remove(id);
