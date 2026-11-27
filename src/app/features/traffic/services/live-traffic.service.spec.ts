import { TestBed } from '@angular/core/testing';
import type WebScene from '@arcgis/core/WebScene.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { LiveTrafficService } from './live-traffic.service';
import type { TrafficSnapshot } from './traffic-snapshot';

class TrafficStream {
  static current?: TrafficStream;
  onmessage?: (event: MessageEvent<string>) => void;
  close = vi.fn();

  constructor() {
    TrafficStream.current = this;
  }

  send(snapshot: TrafficSnapshot): void {
    this.onmessage?.(new MessageEvent('message', { data: JSON.stringify(snapshot) }));
  }
}

const frame: TrafficSnapshot = {
  time: 0,
  vehicles: [['car', 'sedan', 106.63, 10.85, 90]],
  crosswalks: [[':local_c0', [[106.63, 10.85], [106.63007, 10.85]], 2.4]],
};

describe('LiveTrafficService visibility', () => {
  afterEach(() => {
    TestBed.inject(LiveTrafficService).detach();
    vi.unstubAllGlobals();
    vi.clearAllMocks();
    TrafficStream.current = undefined;
  });

  it('shows vehicles and signals together and closes the stream on detach', async () => {
    vi.stubGlobal('EventSource', TrafficStream);
    vi.stubGlobal('requestAnimationFrame', vi.fn(() => 1));
    vi.stubGlobal('cancelAnimationFrame', vi.fn());
    const addMany = vi.fn<(layers: GraphicsLayer[]) => void>();
    const scene = { addMany, removeMany: vi.fn() } as unknown as WebScene;
    const view = { scale: 450, goTo: vi.fn(), ready: false } as unknown as SceneView;
    const traffic = TestBed.inject(LiveTrafficService);

    traffic.setVisibility(true);
    await traffic.attach(scene, view);
    const [vehicles, signals] = addMany.mock.calls[0][0];
    const stream = TrafficStream.current!;
    stream.send(frame);
    expect(vehicles.visible).toBe(true);
    expect(signals.visible).toBe(true);
    expect(traffic.hasCrossings()).toBe(true);

    traffic.setVisibility(false);
    expect(vehicles.visible).toBe(false);
    expect(signals.visible).toBe(false);
    expect(traffic.vehicleCount()).toBe(0);
    expect(stream.close).not.toHaveBeenCalled();
    traffic.detach();
    expect(stream.close).toHaveBeenCalledOnce();
  });

  it('shows vehicles when they are switched on while the layer is still being created', async () => {
    vi.stubGlobal('EventSource', TrafficStream);
    vi.stubGlobal('requestAnimationFrame', vi.fn(() => 1));
    vi.stubGlobal('cancelAnimationFrame', vi.fn());
    const addMany = vi.fn<(layers: GraphicsLayer[]) => void>();
    const scene = { addMany, removeMany: vi.fn() } as unknown as WebScene;
    const traffic = TestBed.inject(LiveTrafficService);
    traffic.setVisibility(false);
    const attaching = traffic.attach(scene, { scale: 450, goTo: vi.fn(), ready: false } as unknown as SceneView);
    traffic.setVisibility(true); // the map turns vehicles on before attach() has finished loading
    await attaching;
    const [vehicles, signals] = addMany.mock.calls[0][0];
    expect(signals.visible).toBe(true);
    expect(vehicles.visible).toBe(true);
  }, 30_000);

  it('lets vehicles of the same model and heading share one symbol, so memory stays bounded', async () => {
    vi.stubGlobal('EventSource', TrafficStream);
    let drawFrame: FrameRequestCallback = () => undefined;
    vi.stubGlobal('requestAnimationFrame', vi.fn((cb: FrameRequestCallback) => { drawFrame = cb; return 1; }));
    vi.stubGlobal('cancelAnimationFrame', vi.fn());
    const now = vi.spyOn(performance, 'now').mockReturnValue(1000);
    const addMany = vi.fn<(layers: GraphicsLayer[]) => void>();
    const traffic = TestBed.inject(LiveTrafficService);
    traffic.setVisibility(true);
    await traffic.attach({ addMany, removeMany: vi.fn() } as unknown as WebScene,
      { scale: 450, goTo: vi.fn(), ready: false } as unknown as SceneView);
    const vehicles = addMany.mock.calls[0][0][0];

    TrafficStream.current!.send({
      time: 0,
      vehicles: [['a', 'sedan', 106.63, 10.85, 90], ['b', 'sedan', 106.631, 10.85, 91], ['c', 'suv', 106.632, 10.85, 90]],
    });
    drawFrame(2000);
    const [a, b, c] = vehicles.graphics.toArray();
    expect(a.symbol).toBe(b.symbol); // 90° and 91° round to the same 5° step
    expect(c.symbol).not.toBe(a.symbol); // different model
    now.mockRestore();
  }, 30_000);

  it('replays a recorded source instead of the live stream, and goes back to live', async () => {
    const constructed = vi.fn();
    vi.stubGlobal('EventSource', class extends TrafficStream { constructor() { super(); constructed(); } });
    vi.stubGlobal('requestAnimationFrame', vi.fn(() => 1));
    vi.stubGlobal('cancelAnimationFrame', vi.fn());
    const recorded = { onmessage: null, close: vi.fn() };
    const traffic = TestBed.inject(LiveTrafficService);
    traffic.replay(() => recorded);
    await traffic.attach({ addMany: vi.fn(), removeMany: vi.fn() } as unknown as WebScene,
      { scale: 450, goTo: vi.fn(), ready: false } as unknown as SceneView);
    expect(constructed).not.toHaveBeenCalled();
    expect(traffic.attached()).toBe(true);

    traffic.replay(null);
    await vi.waitFor(() => expect(constructed).toHaveBeenCalledOnce());
    expect(recorded.close).toHaveBeenCalled();
    traffic.detach();
    expect(traffic.attached()).toBe(false);
  }, 30_000);

  it('refreshes a vehicle symbol when its kind changes (fire truck lights)', async () => {
    vi.stubGlobal('EventSource', TrafficStream);
    let drawFrame: FrameRequestCallback = () => undefined;
    vi.stubGlobal('requestAnimationFrame', vi.fn((cb: FrameRequestCallback) => { drawFrame = cb; return 1; }));
    vi.stubGlobal('cancelAnimationFrame', vi.fn());
    const now = vi.spyOn(performance, 'now').mockReturnValue(1000);
    const addMany = vi.fn<(layers: GraphicsLayer[]) => void>();
    const traffic = TestBed.inject(LiveTrafficService);
    traffic.setVisibility(true);
    await traffic.attach({ addMany, removeMany: vi.fn() } as unknown as WebScene,
      { scale: 450, goTo: vi.fn(), ready: false } as unknown as SceneView);
    const vehicles = addMany.mock.calls[0][0][0];
    TrafficStream.current!.send({ time: 0, vehicles: [['fire_truck', 'fire_truck', 106.63, 10.85, 90]] });
    drawFrame(2000);
    const off = vehicles.graphics.getItemAt(0)!.symbol;
    TrafficStream.current!.send({ time: 0.1, vehicles: [['fire_truck', 'fire_truck_lit', 106.63, 10.85, 90]] });
    now.mockReturnValue(3000);
    drawFrame(3000);
    const on = vehicles.graphics.getItemAt(0)!.symbol;
    expect(on).not.toBe(off);
    const hrefs = (symbol: unknown) => (symbol as { symbolLayers: { toArray(): { resource: { href: string }; depth: number }[] } })
      .symbolLayers.toArray().map((layer) => layer.resource.href.replace(/^.*models\/vehicles\//, ''));
    // One truck model; the lit symbol only adds the small glowing light bar on top of it.
    expect(hrefs(off)).toEqual(['fire-truck.glb']);
    expect(hrefs(on)).toEqual(['fire-truck.glb', 'fire-truck-lightbar.glb']);
    now.mockRestore();
  }, 30_000);
});
