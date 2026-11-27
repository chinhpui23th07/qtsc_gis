import { Injectable, computed, inject, signal } from '@angular/core';

import type Graphic from '@arcgis/core/Graphic.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type PointSymbol3D from '@arcgis/core/symbols/PointSymbol3D.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import type { FeatureFilterProperties } from '@arcgis/core/layers/support/FeatureFilter.js';

import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import {
  alphaLevel,
  applyAffine,
  cameraDistanceM,
  fadeOut,
  frameIndexAt,
  loopedTimes,
  shouldHideBuilding,
  type FireData,
} from '@features/fire-sim/utils/fire-frames.util';

const DATA_URL = '/fire-sim/qtsc1-f03.json';
const WGS84 = 4326; // SceneView only draws WGS84 / Web Mercator graphics
const LAYER_ID = 'fire-sim-plume';
/**
 * Absolute elevation (m) of QTSC1's model z = 0 in layer Buildings_Blender (CityEngine put it on its own
 * terrain, ~13 m above the scene ground) = layer 3D extent zmin of B035 (18.0) minus the model min z (-2.88), 2026-11-27.
 * shortcut: fixed value, re-measure if the team moves the QTSC1 model.
 */
export const QTSC1_BASE_Z = 20.88;
const SMOKE_LEVELS = 8;
const FLAME_LEVELS = 3;
/**
 * Each blob is drawn as three crossed soft-cloud cards (white texture fading to transparent, tinted
 * by the symbol color) instead of a lit sphere, which read as bubbles. Made by fds_fire/make_smoke_puff.py.
 */
const PUFF_URL = '/fire-sim/smoke-puff.glb';
/** Puffs fade out towards their edge, so they must overlap well to read as one cloud. */
const BLOB_OVERLAP = 2.2;
/** Densest smoke puffs drawn per update; more overlapping transparent puffs make weak GPUs lag. */
const MAX_SMOKE_PUFFS = 3000;
/** Camera distance (m) to the fire below which the fire building is hidden, and above which it returns. */
const INSIDE_NEAR_M = 60;
const INSIDE_FAR_M = 90;
/**
 * After the simulated 150 s the fire keeps burning: the last LOOP_SPAN_S seconds (fire already at
 * its 5 MW plateau) repeat, crossfading over LOOP_FADE_S so the loop point does not jump.
 * shortcut: repeats recorded smoke instead of simulating further; run FDS longer for a true plateau.
 */
const LOOP_SPAN_S = 40;
const LOOP_FADE_S = 10;
/** After extinguish(): flames die out, then the remaining smoke clears (visual fade, not FDS). */
const FLAME_OUT_S = 10;
const SMOKE_OUT_S = 40;
const MIN_SMOKE_ALPHA = 4;
/** `?smoke=off` hides the FDS smoke/flames (to watch the fire scenario on a weak GPU); default stays on. */
const SMOKE_OFF = typeof location !== 'undefined' && new URLSearchParams(location.search).get('smoke') === 'off';
const MIN_FLAME_ALPHA = 3;

type Status = 'closed' | 'loading' | 'ready' | 'error';
type FilterableLayerView = { filter: FeatureFilterProperties | null | undefined };
export type FirePhase = 'growing' | 'burning' | 'extinguishing' | 'out';

/**
 * Plays back an FDS fire/smoke simulation (see qtsc-gis/fds_fire) on the Web Scene as translucent
 * 3D blobs. Everything is local to this feature: the layer is created on open and removed on close.
 */
@Injectable({ providedIn: 'root' })
export class FireSimService {
  private readonly map = inject(ArcgisMapService);

  readonly status = signal<Status>('closed');
  readonly errorMessage = signal('');
  readonly playing = signal(false);
  /** 1 = real time; the 150 s simulation plays in 30 s at 5x. */
  readonly speed = signal(5);
  /** Seconds since ignition; keeps growing past `duration` while the fire burns on. */
  readonly time = signal(0);
  /** Length of the simulated data (150 s). */
  readonly duration = signal(0);
  /** End of a loaded pre-built scenario (fire-scenario feature); lets seek() and the slider go past `duration`. */
  readonly scenarioEnd = signal<number | null>(null);
  readonly step = signal(1);
  readonly smokeCount = signal(0);
  /** Scenario time when extinguishing started (fire truck arrived), or null. */
  readonly extinguishedAt = signal<number | null>(null);
  readonly phase = computed<FirePhase>(() => {
    const out = this.extinguishedAt();
    if (out !== null) return this.time() - out >= SMOKE_OUT_S ? 'out' : 'extinguishing';
    return this.time() < this.duration() ? 'growing' : 'burning';
  });

  private data: FireData | null = null;
  private layer?: GraphicsLayer;
  private GraphicClass?: typeof Graphic;
  private PointClass?: typeof import('@arcgis/core/geometry/Point.js').default;
  private SymbolClass?: typeof PointSymbol3D;
  private readonly symbols = new Map<string, PointSymbol3D>();
  /** Scene building layer views; the fire building is filtered out of them when the camera is close. */
  private buildingViews: FilterableLayerView[] = [];
  private buildingHidden = false;
  private fireFilter: FeatureFilterProperties | null = null;
  private cameraHandle?: { remove(): void };
  private shownKey = '';
  private rafId = 0;
  private lastTick = 0;
  private generation = 0;

  async open(): Promise<void> {
    if (this.status() === 'loading' || this.status() === 'ready') return;
    const view = this.map.getView();
    const scene = this.map.getScene();
    if (!view || !scene) {
      this.fail('The map is not ready yet.');
      return;
    }
    const generation = ++this.generation;
    this.status.set('loading');
    this.errorMessage.set('');
    try {
      const [response, layerModule, graphicModule, pointModule, symbolModule] = await Promise.all([
        fetch(DATA_URL),
        import('@arcgis/core/layers/GraphicsLayer.js'),
        import('@arcgis/core/Graphic.js'),
        import('@arcgis/core/geometry/Point.js'),
        import('@arcgis/core/symbols/PointSymbol3D.js'),
      ]);
      if (!response.ok) throw new Error(`Simulation data not found (${response.status}).`);
      const data = (await response.json()) as FireData;
      if (!data.frames.length) throw new Error('Simulation data has no frames.');
      if (generation !== this.generation) return;

      this.data = data;
      this.GraphicClass = graphicModule.default;
      this.PointClass = pointModule.default;
      this.SymbolClass = symbolModule.default;
      void this.watchCameraForInsideView(view, data);
      this.layer = new layerModule.default({
        id: LAYER_ID,
        title: 'Fire simulation (FDS)',
        listMode: 'hide',
        // Blob heights are in the QTSC1 model frame (z = 0 at the model's ground floor).
        elevationInfo: { mode: 'absolute-height', offset: QTSC1_BASE_Z },
      });
      scene.add(this.layer);

      this.step.set(data.meta.dt_s);
      this.duration.set(data.frames[data.frames.length - 1].t);
      this.time.set(0);
      this.extinguishedAt.set(null);
      this.shownKey = '';
      this.render();
      this.status.set('ready');
      // The camera stays where the user put it; "Fly to fire" moves it on request.
      this.play();
    } catch (error) {
      if (generation === this.generation) {
        this.fail(error instanceof Error ? error.message : 'Unable to load the fire simulation.');
      }
    }
  }

  close(): void {
    this.generation++;
    this.pause();
    const scene = this.map.getScene();
    if (scene && this.layer) scene.remove(this.layer);
    this.layer?.destroy();
    this.layer = undefined;
    this.cameraHandle?.remove();
    this.cameraHandle = undefined;
    this.setBuildingHidden(false);
    this.buildingViews = [];
    this.data = null;
    this.shownKey = '';
    this.smokeCount.set(0);
    this.time.set(0);
    this.extinguishedAt.set(null);
    this.scenarioEnd.set(null);
    this.status.set('closed');
  }

  play(): void {
    if (this.status() !== 'ready' || this.playing()) return;
    if (this.phase() === 'out') this.seek(0);
    this.playing.set(true);
    this.lastTick = performance.now();
    this.rafId = requestAnimationFrame(this.tick);
  }

  pause(): void {
    cancelAnimationFrame(this.rafId);
    this.playing.set(false);
  }

  /** Jumps within the simulated data and restarts the fire (cancels any extinguishing). */
  seek(seconds: number): void {
    if (!Number.isFinite(seconds)) return;
    this.extinguishedAt.set(null);
    this.time.set(Math.max(0, Math.min(this.scenarioEnd() ?? this.duration(), seconds)));
    this.render();
  }

  /**
   * Fire truck arrived: flames die out over FLAME_OUT_S, smoke clears over SMOKE_OUT_S.
   * Call this from the future fire-rescue scenario (e.g. when the SUMO fire truck reaches QTSC1).
   */
  extinguish(at?: number): void {
    if (this.status() !== 'ready' || this.extinguishedAt() !== null) return;
    this.extinguishedAt.set(at ?? this.time());
    // A scenario sets the moment from its timeline; it must not restart playback after a user seek.
    if (at === undefined) this.play();
  }

  setSpeed(speed: number): void {
    if (Number.isFinite(speed) && speed > 0) this.speed.set(speed);
  }

  /** Looks at the fire from the south-west (upwind) so the plume drifts across the screen. */
  async flyToFire(): Promise<void> {
    const view = this.map.getView();
    const data = this.data;
    if (!view || !data || !this.PointClass) return;
    const [x0, y0, z0, x1, y1] = data.meta.burner_local_m;
    const [x, y] = applyAffine(data.meta.local_to_lonlat_affine, (x0 + x1) / 2, (y0 + y1) / 2);
    const target = new this.PointClass({ x, y, z: QTSC1_BASE_Z + z0, spatialReference: { wkid: WGS84 } });
    // Wind blows towards from+180; view along that direction.
    const heading = (data.meta.wind.from_true_deg + 180) % 360;
    await view.goTo({ target, heading, tilt: 65, scale: 1200 }, { duration: 2000 }).catch(() => undefined);
  }

  destroy(): void {
    this.close();
  }

  /**
   * SceneView zoom stops at a building's facade, so the fire inside can't be reached. When the
   * camera comes close to the fire, hide just the scene building containing it (spatial filter at
   * the fire point) and show it again when the camera moves away.
   */
  private async watchCameraForInsideView(view: SceneView, data: FireData): Promise<void> {
    const generation = this.generation;
    const [x0, y0, z0, x1, y1] = data.meta.burner_local_m;
    const [lon, lat] = applyAffine(data.meta.local_to_lonlat_affine, (x0 + x1) / 2, (y0 + y1) / 2);
    const fire = { lon, lat, z: QTSC1_BASE_Z + z0 };
    this.fireFilter = {
      geometry: new this.PointClass!({ x: lon, y: lat, spatialReference: { wkid: WGS84 } }),
      spatialRelationship: 'disjoint',
    };
    const layers = (this.map.getScene()?.allLayers.toArray() ?? []).filter(
      (layer) =>
        (layer.type === 'scene' || layer.type === 'feature') &&
        !/road|street|tree|parking|đường|cây|bãi/i.test(layer.title ?? ''),
    );
    const [views, { watch }] = await Promise.all([
      Promise.all(layers.map((layer) => view.whenLayerView(layer).catch(() => null))),
      import('@arcgis/core/core/reactiveUtils.js'),
    ]);
    if (generation !== this.generation) return; // closed while loading
    this.buildingViews = views.filter((v) => !!v && 'filter' in v) as unknown as FilterableLayerView[];
    this.cameraHandle = watch(
      () => view.camera,
      (camera) => {
        const position = camera?.position;
        if (position?.longitude == null || position.latitude == null) return;
        const distance = cameraDistanceM({ lon: position.longitude, lat: position.latitude, z: position.z ?? 0 }, fire);
        this.setBuildingHidden(shouldHideBuilding(distance, this.buildingHidden, INSIDE_NEAR_M, INSIDE_FAR_M));
      },
      { initial: true },
    );
  }

  private setBuildingHidden(hidden: boolean): void {
    if (hidden === this.buildingHidden) return;
    this.buildingHidden = hidden;
    this.buildingViews.forEach((layerView) => (layerView.filter = hidden ? this.fireFilter : null));
  }

  private readonly tick = (now: number): void => {
    const dt = Math.min((now - this.lastTick) / 1000, 0.25);
    this.lastTick = now;
    // No end time: the fire burns on until extinguish(), then playback stops once the smoke is gone.
    this.time.set(this.time() + dt * this.speed());
    this.render();
    if (this.phase() === 'out') {
      this.pause();
      return;
    }
    this.rafId = requestAnimationFrame(this.tick);
  };

  /** Draws the current scenario time; skips the (expensive) redraw when nothing visible changed. */
  private render(): void {
    const data = this.data;
    const layer = this.layer;
    if (!data || !layer || !this.GraphicClass || !this.PointClass || SMOKE_OFF) return;
    const t = this.time();
    const end = this.duration();
    const flameFade = fadeOut(t, this.extinguishedAt(), FLAME_OUT_S);
    const smokeFade = fadeOut(t, this.extinguishedAt(), SMOKE_OUT_S);
    const parts = loopedTimes(t, end - LOOP_SPAN_S, end, LOOP_FADE_S).map(({ time, weight }) => ({
      frame: data.frames[frameIndexAt(time, this.step(), data.frames.length)],
      weight,
    }));
    // Weights and fades in 10% steps: smooth enough, and avoids redrawing on every animation frame.
    const q = (v: number) => Math.round(v * 10);
    const key = parts.map((p) => `${p.frame.t}@${q(p.weight)}`).join('|') + `|${q(flameFade)}|${q(smokeFade)}`;
    if (key === this.shownKey) return;
    this.shownKey = key;

    // Collect visible blobs (index into frame data + scaled opacity), then keep only the densest
    // smoke: thousands of overlapping transparent puffs are what makes the GPU lag.
    type Pick = { blobs: number[]; i: number; alpha: number };
    const collect = (key: 's' | 'f', fade: number, minAlpha: number): Pick[] => {
      const picks: Pick[] = [];
      for (const { frame, weight } of parts) {
        const blobs = frame[key];
        const scale = weight * fade;
        if (scale <= 0) continue;
        for (let i = 0; i < blobs.length; i += 5) {
          const alpha = blobs[i + 4] * scale;
          if (alpha >= minAlpha) picks.push({ blobs, i, alpha });
        }
      }
      return picks;
    };
    const smoke = collect('s', smokeFade, MIN_SMOKE_ALPHA);
    if (smoke.length > MAX_SMOKE_PUFFS) {
      smoke.sort((a, b) => b.alpha - a.alpha);
      smoke.length = MAX_SMOKE_PUFFS;
    }
    const flames = collect('f', flameFade, MIN_FLAME_ALPHA);

    const affine = data.meta.local_to_lonlat_affine;
    const toGraphic = ({ blobs, i, alpha }: Pick, kind: 'smoke' | 'flame'): Graphic | null => {
      const symbol = this.symbol(kind, blobs[i + 3], alphaLevel(alpha, kind === 'smoke' ? SMOKE_LEVELS : FLAME_LEVELS));
      if (!symbol) return null;
      const [x, y] = applyAffine(affine, blobs[i] / 10, blobs[i + 1] / 10);
      return new this.GraphicClass!({
        geometry: new this.PointClass!({ x, y, z: blobs[i + 2] / 10, spatialReference: { wkid: WGS84 } }),
        symbol,
      });
    };
    const graphics = [
      ...smoke.map((p) => toGraphic(p, 'smoke')),
      ...flames.map((p) => toGraphic(p, 'flame')),
    ].filter((g): g is Graphic => g !== null);
    this.smokeCount.set(smoke.length);

    layer.removeAll();
    layer.addMany(graphics);
  }

  /** Shared symbols, one per (kind, blob size, opacity level), created on first use. */
  private symbol(kind: 'smoke' | 'flame', sizeDm: number, level: number): PointSymbol3D | undefined {
    const SymbolClass = this.SymbolClass;
    if (!SymbolClass) return undefined;
    const key = `${kind}:${sizeDm}:${level}`;
    let symbol = this.symbols.get(key);
    if (!symbol) {
      const size = (sizeDm / 10) * BLOB_OVERLAP;
      const material =
        kind === 'smoke'
          ? // Soot is black; like Smokeview, only its opacity changes (level midpoint of the blob opacity).
            { color: [25, 25, 25, (level + 0.5) / SMOKE_LEVELS] }
          : // Flames glow (emissive) from deep orange at the edges to yellow at the core.
            {
              color: [[255, 80, 0], [255, 140, 20], [255, 210, 80]][level].concat(0.5 + 0.2 * level),
              emissive: { strength: 1, source: 'color' as const },
            };
      symbol = new SymbolClass({
        symbolLayers: [
          { type: 'object', resource: { href: PUFF_URL }, width: size, height: size, depth: size, material },
        ],
      });
      this.symbols.set(key, symbol);
    }
    return symbol;
  }

  private fail(message: string): void {
    this.pause();
    this.errorMessage.set(message);
    this.status.set('error');
  }
}
