import { Injectable, NgZone, inject, signal } from '@angular/core';
import type Graphic from '@arcgis/core/Graphic.js';
import type WebScene from '@arcgis/core/WebScene.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import { TRAFFIC_ELEVATION_CONFIG } from '../config/traffic-elevation.config';
import { QTSC_VEHICLE_MODELS, qtscModelFor, qtscModelUrl } from '../config/qtsc-vehicle-models';
import type { TrafficInfrastructure } from './traffic-infrastructure';
import type { SnapshotSource, TrafficSnapshot, Vehicle } from './traffic-snapshot';
const VEHICLE_UPDATE_INTERVAL_MS = 100;
const HEADING_REFRESH_THRESHOLD_DEGREES = 5;
const SUMO_VEHICLE_LENGTHS: Readonly<Record<string, number>> = {
  compact: 4.1,
  sedan: 4.55,
  suv: 4.75,
};
/**
 * Fire truck of the fire scenario: always the full-detail model (one instance); its glTF faces +Z, the QTSC
 * set -Z. Lit = the same truck plus a small glowing light bar layer (same bounding box), so flashing never
 * loads a second truck.
 */
const FIRE_TRUCK_LAYERS: Readonly<Record<string, readonly string[]>> = {
  fire_truck: ['models/vehicles/fire-truck.glb'],
  fire_truck_lit: ['models/vehicles/fire-truck.glb', 'models/vehicles/fire-truck-lightbar.glb'],
};
const FIRE_TRUCK_LENGTH = 7.94;

@Injectable({ providedIn: 'root' })
export class LiveTrafficService {
  private readonly vehicleCountValue = signal(0);
  readonly vehicleCount = this.vehicleCountValue.asReadonly();
  private readonly crossingsValue = signal(false);
  readonly hasCrossings = this.crossingsValue.asReadonly();
  private readonly detailedVehiclesValue = signal(false);
  readonly detailedVehicles = this.detailedVehiclesValue.asReadonly();
  private readonly attachedValue = signal(false);
  readonly attached = this.attachedValue.asReadonly();
  private sourceFactory: (() => SnapshotSource) | null = null;
  private attachedTo?: { scene: WebScene; view: SceneView };

  private readonly zone = inject(NgZone);
  private layer?: GraphicsLayer;
  private infrastructure?: TrafficInfrastructure;
  private vehiclesVisible = false;
  private stop?: () => void;
  private generation = 0;

  async attach(scene: WebScene, view: SceneView): Promise<void> {
    this.detach();
    const generation = this.generation;
    const [
      { default: GraphicClass }, { default: GraphicsLayerClass }, { default: Point },
      { default: PointSymbol3D }, { default: ObjectSymbol3DLayer },
      { TrafficInfrastructure },
    ] = await Promise.all([
      import('@arcgis/core/Graphic.js'),
      import('@arcgis/core/layers/GraphicsLayer.js'),
      import('@arcgis/core/geometry/Point.js'),
      import('@arcgis/core/symbols/PointSymbol3D.js'),
      import('@arcgis/core/symbols/ObjectSymbol3DLayer.js'),
      import('./traffic-infrastructure'),
    ]);
    if (generation !== this.generation) return;
    this.attachedTo = { scene, view };

    const layer = new GraphicsLayerClass({
      id: 'qtsc-live-traffic',
      title: 'Simulated traffic',
      visible: this.vehiclesVisible,
      listMode: 'hide',
      elevationInfo: {
        mode: TRAFFIC_ELEVATION_CONFIG.mode,
        offset: TRAFFIC_ELEVATION_CONFIG.vehicleOffsetMeters,
      },
    });
    const infrastructure = new TrafficInfrastructure();
    infrastructure.layer.visible = this.vehiclesVisible;
    const stop = this.zone.runOutsideAngular(() => {
      const stream = this.sourceFactory?.() ?? new EventSource(new URL('api/traffic/live', document.baseURI));
      const lightweightUrl = new URL('models/vehicles/traffic-compact.glb', document.baseURI).href;
      // One symbol per (model, 5° heading step), shared by every vehicle that matches. A new symbol per
      // vehicle and per turn made ArcGIS keep a model copy for each (5.6 GiB in Firefox with detailed cars).
      // Headings already only refreshed every 5°, so rounding to 5° steps looks the same.
      const symbols = new Map<string, NonNullable<Graphic['symbol']>>();
      return this.renderStream(view, layer, infrastructure, stream, (id, kind, heading) => {
        const truck = FIRE_TRUCK_LAYERS[kind];
        const model = !truck && this.detailedVehicles() ? qtscModelFor(kind, id) : null;
        const step = Math.round(heading / HEADING_REFRESH_THRESHOLD_DEGREES) % (360 / HEADING_REFRESH_THRESHOLD_DEGREES);
        const key = `${truck ? kind : model ?? `lite-${kind}`}:${step}`;
        let symbol = symbols.get(key);
        if (!symbol && truck) {
          symbol = new PointSymbol3D({
            symbolLayers: truck.map((href) => new ObjectSymbol3DLayer({
              resource: { href: new URL(href, document.baseURI).href },
              depth: FIRE_TRUCK_LENGTH,
              anchor: 'bottom',
              heading: step * HEADING_REFRESH_THRESHOLD_DEGREES + 180,
            })),
          });
          symbols.set(key, symbol);
        }
        if (!symbol) {
          symbol = new PointSymbol3D({
            symbolLayers: [new ObjectSymbol3DLayer({
              resource: { href: model ? qtscModelUrl(model) : lightweightUrl },
              depth: model ? QTSC_VEHICLE_MODELS[model].length : SUMO_VEHICLE_LENGTHS[kind] ?? 4.55,
              anchor: 'bottom',
              heading: step * HEADING_REFRESH_THRESHOLD_DEGREES,
            })],
          });
          symbols.set(key, symbol);
        }
        return symbol;
      }, (lon, lat, symbol) => new GraphicClass({
        geometry: new Point({ longitude: lon, latitude: lat, spatialReference: { wkid: 4326 } }),
        symbol,
      }), (graphic, lon, lat) => {
        graphic.geometry = new Point({ longitude: lon, latitude: lat, spatialReference: { wkid: 4326 } });
      });
    });
    scene.addMany([layer, infrastructure.layer]);
    this.layer = layer;
    this.infrastructure = infrastructure;
    this.attachedValue.set(true);
    this.stop = () => {
      stop();
      scene.removeMany([layer, infrastructure.layer]);
      layer.destroy();
      infrastructure.layer.destroy();
    };
  }

  detach(): void {
    this.generation++;
    this.stop?.();
    this.stop = undefined;
    this.layer = undefined;
    this.infrastructure = undefined;
    this.attachedTo = undefined;
    this.attachedValue.set(false);
    this.vehicleCountValue.set(0);
    this.crossingsValue.set(false);
  }

  /** Draws snapshots from `factory` (a recorded replay) instead of the live stream; null goes back to live. */
  replay(factory: (() => SnapshotSource) | null): void {
    this.sourceFactory = factory;
    const target = this.attachedTo;
    if (target) void this.attach(target.scene, target.view);
  }

  setVisibility(vehicles: boolean): void {
    this.vehiclesVisible = vehicles;
    if (this.layer) this.layer.visible = vehicles;
    if (this.infrastructure) this.infrastructure.layer.visible = vehicles;
    if (!vehicles) this.vehicleCountValue.set(0);
  }

  toggleVehicleDetail(): void {
    this.detailedVehiclesValue.update((enabled) => !enabled);
  }

  async locateVehicle(view: SceneView): Promise<void> {
    const target = this.layer?.graphics.getItemAt(0)?.geometry;
    if (!target || !this.layer?.visible) return;
    try {
      await view.goTo({ target, scale: 1000, tilt: 50 });
    } catch (error) {
      if ((error as { name?: string })?.name !== 'AbortError') {
        console.warn('[QTSC traffic] Could not move the camera to a vehicle:', error);
      }
    }
  }

  async locateCrossing(view: SceneView): Promise<void> {
    if (!this.infrastructure?.layer.visible) return;
    const target = this.infrastructure.nextCrossing();
    if (!target) return;
    try {
      await view.goTo({ target, scale: 550, tilt: 64 });
    } catch (error) {
      if ((error as { name?: string })?.name !== 'AbortError') {
        console.warn('[QTSC traffic] Could not move the camera to a crossing:', error);
      }
    }
  }

  private renderStream(
    view: SceneView,
    layer: GraphicsLayer,
    infrastructure: TrafficInfrastructure,
    stream: SnapshotSource,
    symbolFor: (id: string, kind: Vehicle[1], heading: number) => NonNullable<Graphic['symbol']>,
    create: (lon: number, lat: number, symbol: NonNullable<Graphic['symbol']>) => Graphic,
    move: (graphic: Graphic, lon: number, lat: number) => void,
  ): () => void {
    const graphics = new Map<string, { graphic: Graphic; heading: number; lon: number; lat: number; kind: string }>();
    let previous = new Map<string, Vehicle>();
    let latest: TrafficSnapshot | undefined;
    let receivedAt = 0;
    let interval = 200;
    let request = 0;
    let lastDraw = 0;
    let finished = false;
    let detailed = this.detailedVehicles();

    stream.onmessage = (event: MessageEvent<string>) => {
      const next = JSON.parse(event.data) as TrafficSnapshot;
      const gap = next.time - (latest?.time ?? next.time);
      const continuous = latest && gap > 0 && gap <= 1;
      if (latest && continuous) {
        previous = new Map(latest.vehicles.map((vehicle) => [vehicle[0], vehicle]));
        interval = gap * 1000;
      } else {
        // A new worker starts from a different seed and can reuse vehicle IDs.
        layer.removeAll();
        graphics.clear();
        previous.clear();
        infrastructure.clear();
        interval = 200;
      }
      receivedAt = performance.now();
      latest = next;
      infrastructure.update(next);
      this.crossingsValue.set(!!next.crosswalks?.length);
      finished = false;
    };

    const tick = (now: number) => {
      request = requestAnimationFrame(tick);
      if (!latest || document.hidden || now - lastDraw < VEHICLE_UPDATE_INTERVAL_MS) {
        return;
      }
      if (now - receivedAt > 3500) {
        layer.removeAll();
        graphics.clear();
        this.vehicleCountValue.set(0);
        latest = undefined;
        previous.clear();
        infrastructure.clear();
        this.crossingsValue.set(false);
        return;
      }
      if (!layer.visible) {
        if (graphics.size > 0) {
          layer.removeAll();
          graphics.clear();
          this.vehicleCountValue.set(0);
          finished = false;
        }
        return;
      }
      if (detailed !== this.detailedVehicles()) {
        detailed = this.detailedVehicles();
        layer.removeAll();
        graphics.clear();
        finished = false;
      }
      if (finished) return;
      lastDraw = now;
      const fraction = Math.min(1, (now - receivedAt) / interval);
      finished = fraction === 1;
      const present = new Set(latest.vehicles.map(([id]) => id));
      for (const [id, item] of graphics) {
        if (present.has(id)) continue;
        layer.remove(item.graphic);
        graphics.delete(id);
      }
      for (const vehicle of latest.vehicles) {
        const [id, kind, lon, lat, heading] = vehicle;
        const start = previous.get(id) ?? vehicle;
        const turn = (heading - start[4] + 540) % 360 - 180;
        const h = (start[4] + turn * fraction + 360) % 360;
        const x = start[2] + (lon - start[2]) * fraction;
        const y = start[3] + (lat - start[3]) * fraction;
        const current = graphics.get(id);
        if (!current) {
          const graphic = create(x, y, symbolFor(id, kind, h));
          layer.add(graphic);
          graphics.set(id, { graphic, heading: h, lon: x, lat: y, kind });
        } else {
          if (Math.abs(x - current.lon) + Math.abs(y - current.lat) > 1e-7) {
            move(current.graphic, x, y);
            current.lon = x;
            current.lat = y;
          }
          if (kind !== current.kind || Math.abs((h - current.heading + 540) % 360 - 180) >= HEADING_REFRESH_THRESHOLD_DEGREES) {
            current.graphic.symbol = symbolFor(id, kind, h);
            current.heading = h;
            current.kind = kind;
          }
        }
      }
      this.vehicleCountValue.set(graphics.size);
    };
    request = requestAnimationFrame(tick);
    return () => {
      stream.close();
      cancelAnimationFrame(request);
    };
  }
}
