import type Graphic from '@arcgis/core/Graphic.js';
import type WebScene from '@arcgis/core/WebScene.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type PolygonSymbol3D from '@arcgis/core/symbols/PolygonSymbol3D.js';

import { QTSC1_BASE_Z } from '@features/fire-sim/services/fire-sim.service';
import type { FireScenario, FloorState } from './fire-scenario.model';
import { isBurning } from './fire-scenario.util';

export const FLOOR_COLORS: Partial<Record<FloorState, [hex: string, alpha: number]>> = {
  smoke: ['#8a8f98', 0.35],
  ignited: ['#ffb347', 0.45],
  developed: ['#ff7a1a', 0.55],
  fully_involved: ['#e8261c', 0.65],
  extinguishing: ['#7d93a8', 0.45],
};
const PULSE_LEVELS = 6;
const PULSE_AMPLITUDE = 0.12;
const PULSE_PERIOD_MS = 1500;
const PULSE_STEP_MS = 100;

function rgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** One translucent box per QTSC1 floor, coloured by its fire state; burning floors pulse gently. */
export class FloorOverlay {
  private readonly symbols = new Map<string, PolygonSymbol3D>();
  private states: Record<string, FloorState> = {};
  private rafId = 0;
  private lastPulse = 0;

  private constructor(
    private readonly scene: WebScene,
    private readonly layer: GraphicsLayer,
    private readonly graphics: Map<string, { graphic: Graphic; height: number }>,
    private readonly SymbolClass: typeof PolygonSymbol3D,
  ) {}

  static async create(scene: WebScene, scenario: FireScenario): Promise<FloorOverlay> {
    const [{ default: GraphicsLayerClass }, { default: GraphicClass }, { default: Polygon }, { default: SymbolClass }] =
      await Promise.all([
        import('@arcgis/core/layers/GraphicsLayer.js'),
        import('@arcgis/core/Graphic.js'),
        import('@arcgis/core/geometry/Polygon.js'),
        import('@arcgis/core/symbols/PolygonSymbol3D.js'),
      ]);
    const layer = new GraphicsLayerClass({
      id: 'fire-scenario-floors',
      title: 'Fire scenario floors',
      listMode: 'hide',
      elevationInfo: { mode: 'absolute-height', offset: QTSC1_BASE_Z },
    });
    const graphics = new Map<string, { graphic: Graphic; height: number }>();
    for (const floor of scenario.floors) {
      const [z0, z1] = floor.z;
      const graphic = new GraphicClass({
        geometry: new Polygon({
          rings: [scenario.meta.ring.map(([lon, lat]) => [lon, lat, z0])],
          hasZ: true,
          spatialReference: { wkid: 4326 },
        }),
        visible: false,
      });
      graphics.set(floor.id, { graphic, height: Math.round((z1 - z0) * 100) / 100 });
      layer.add(graphic);
    }
    scene.add(layer);
    return new FloorOverlay(scene, layer, graphics, SymbolClass);
  }

  update(states: Record<string, FloorState>): void {
    this.states = states;
    this.paint(performance.now());
    const pulsing = Object.values(states).some(isBurning);
    if (pulsing && !this.rafId) this.rafId = requestAnimationFrame(this.pulse);
  }

  destroy(): void {
    cancelAnimationFrame(this.rafId);
    this.rafId = 0;
    this.scene.remove(this.layer);
    this.layer.destroy();
  }

  private readonly pulse = (now: number): void => {
    if (!Object.values(this.states).some(isBurning)) {
      this.rafId = 0;
      return;
    }
    if (now - this.lastPulse >= PULSE_STEP_MS) this.paint(now);
    this.rafId = requestAnimationFrame(this.pulse);
  };

  private paint(now: number): void {
    this.lastPulse = now;
    const wave = Math.sin((2 * Math.PI * now) / PULSE_PERIOD_MS);
    const level = Math.round(((wave + 1) / 2) * (PULSE_LEVELS - 1));
    for (const [id, item] of this.graphics) {
      const state = this.states[id] ?? 'normal';
      const color = FLOOR_COLORS[state];
      item.graphic.visible = !!color;
      if (!color) continue;
      const symbol = this.symbol(state, item.height, isBurning(state) ? level : -1);
      if (item.graphic.symbol !== symbol) item.graphic.symbol = symbol;
    }
  }

  /** Shared symbols per (state, floor height, pulse level); level -1 = no pulse. */
  private symbol(state: FloorState, height: number, level: number): PolygonSymbol3D {
    const key = `${state}:${height}:${level}`;
    let symbol = this.symbols.get(key);
    if (!symbol) {
      const [hex, alpha] = FLOOR_COLORS[state]!;
      const offset = level < 0 ? 0 : (level / (PULSE_LEVELS - 1) - 0.5) * 2 * PULSE_AMPLITUDE;
      symbol = new this.SymbolClass({
        symbolLayers: [{ type: 'extrude', size: height, material: { color: [...rgb(hex), alpha + offset] } }],
      });
      this.symbols.set(key, symbol);
    }
    return symbol;
  }
}
