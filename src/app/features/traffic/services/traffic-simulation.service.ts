import { Injectable, NgZone, inject, signal } from '@angular/core';
import { TRAFFIC_ELEVATION_CONFIG } from '@features/traffic/config/traffic-elevation.config';

import type Graphic from '@arcgis/core/Graphic.js';
import type PointSymbol3D from '@arcgis/core/symbols/PointSymbol3D.js';
import type Point from '@arcgis/core/geometry/Point.js';
import type ObjectSymbol3DLayer from '@arcgis/core/symbols/ObjectSymbol3DLayer.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type { CameraTourCoordinate as RouteCoordinate } from '@features/camera-tour/models/camera-tour-route.model';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { ArcgisLayerService } from '@core/arcgis/services/arcgis-layer.service';
import { TrafficRouteService } from '@features/traffic/services/traffic-route.service';
import {
  QTSC_VEHICLE_MODELS, QTSC_VEHICLE_ORDER, qtscModelUrl,
} from '@features/traffic/config/qtsc-vehicle-models';

/**
 * QTSC vehicle GLBs face -Z (nose forward at ArcGIS heading 0), so no offset is needed.
 * (The older family-suv.glb faced +Z and needed 180.)
 */
const CAR_HEADING_OFFSET_DEGREES = 0;

/** Only re-create a 3D symbol when the desired heading visibly changes. */
const HEADING_REFRESH_THRESHOLD_DEGREES = 5;
const VEHICLE_UPDATE_INTERVAL_MS = 100;

/** Tangent sample half-width in meters; smaller keeps the nose on the road. */
const HEADING_SAMPLE_METERS = 0.35;

type TrafficStatus = 'stopped' | 'starting' | 'running' | 'paused';
type Route = {
  points: RouteCoordinate[];
  distances: number[];
  length: number;
  closed: boolean;
};
type Vehicle = {
  graphic: Graphic;
  symbolLayer: ObjectSymbol3DLayer;
  route: Route;
  offset: number;
  heading: number;
};

/** Lightweight, browser-side traffic demo (not a physics / traffic-rule engine). */
@Injectable({ providedIn: 'root' })
export class TrafficSimulationService {
  private readonly map = inject(ArcgisMapService);
  private readonly layerService = inject(ArcgisLayerService);
  private readonly routeEditor = inject(TrafficRouteService);
  private readonly zone = inject(NgZone);

  readonly status = signal<TrafficStatus>('stopped');
  readonly speedKmH = signal(15);
  readonly maxVehicles = 30;
  readonly vehicleCount = signal(10);
  readonly errorMessage = signal('');
  readonly message = signal('Create a road route and press Start Simulation.');

  private layer?: GraphicsLayer;
  private vehicles: Vehicle[] = [];
  private routes: Route[] = [];
  private rafId: number | null = null;
  private lastTime: number | null = null;
  private travelledMeters = 0;
  private disposed = false;
  private generation = 0;

  setSpeed(speed: number): void {
    if (Number.isFinite(speed)) this.speedKmH.set(Math.max(1, Math.min(50, Math.round(speed))));
  }

  setCount(count: number): void {
    if (!Number.isFinite(count)) return;
    this.vehicleCount.set(Math.max(1, Math.min(this.maxVehicles, Math.round(count))));
    if (this.status() === 'running' || this.status() === 'paused') {
      void this.buildVehicles();
    }
  }

  async start(): Promise<void> {
    if (this.disposed || this.status() === 'starting' || this.status() === 'running') return;
    if (this.status() === 'paused') {
      this.resume();
      return;
    }
    const generation = ++this.generation;
    this.status.set('starting');
    this.errorMessage.set('');
    try {
      const view = this.map.getView();
      const scene = this.map.getScene();
      if (!view || !scene || view.destroyed) throw new Error('QTSC SceneView is not ready.');
      await this.routeEditor.loadRoute();
      this.routes = this.routeEditor
        .getPaths()
        .map((path) => this.makeRoute(path))
        .filter((route): route is Route => route !== null);
      if (this.routes.length === 0) {
        throw new Error(
          'Draw at least two distinct waypoints along a road, or import a GeoJSON LineString.',
        );
      }
      const { default: GraphicsLayerClass } = await import('@arcgis/core/layers/GraphicsLayer.js');
      if (generation !== this.generation || this.disposed) return;
      if (!this.layer) {
        this.layer = new GraphicsLayerClass({
          id: 'traffic-vehicles',
          title: 'Traffic Vehicles',
          listMode: 'show',
          elevationInfo: {
            mode: TRAFFIC_ELEVATION_CONFIG.mode,
            offset: TRAFFIC_ELEVATION_CONFIG.vehicleOffsetMeters,
          },
        });
        scene.add(this.layer);
        this.layerService.registerLayer(this.layer);
      }
      this.travelledMeters = 0;
      await this.buildVehicles();
      if (generation !== this.generation || this.disposed) return;
      this.lastTime = null;
      this.status.set('running');
      this.message.set(
        `${this.vehicles.length} 3D car(s) moving on ${this.routes.length} route(s).`,
      );
      this.zone.runOutsideAngular(() => this.frameLoop());
    } catch (error) {
      if (generation !== this.generation || this.disposed) return;
      this.status.set('stopped');
      this.errorMessage.set(
        error instanceof Error ? error.message : 'Unable to start vehicle simulation.',
      );
    }
  }

  pause(): void {
    if (this.status() !== 'running') return;
    this.cancelFrame();
    this.status.set('paused');
    this.message.set('Simulation paused.');
  }

  resume(): void {
    if (this.status() !== 'paused') return;
    this.lastTime = null;
    this.status.set('running');
    this.message.set('Simulation resumed.');
    this.zone.runOutsideAngular(() => this.frameLoop());
  }

  stop(): void {
    ++this.generation;
    this.cancelFrame();
    this.status.set('stopped');
    this.vehicles = [];
    this.routes = [];
    this.travelledMeters = 0;
    this.layer?.removeAll();
    this.message.set('Simulation stopped.');
  }

  private async buildVehicles(): Promise<void> {
    const layer = this.layer;
    if (!layer || this.routes.length === 0) return;
    const [
      { default: GraphicClass },
      { default: PointClass },
      { default: PointSymbol3D },
      { default: ObjectSymbol3DLayerClass },
    ] = await Promise.all([
      import('@arcgis/core/Graphic.js'),
      import('@arcgis/core/geometry/Point.js'),
      import('@arcgis/core/symbols/PointSymbol3D.js'),
      import('@arcgis/core/symbols/ObjectSymbol3DLayer.js'),
    ]);
    if (this.layer !== layer || this.disposed || this.status() === 'stopped') return;
    const vehicles: Vehicle[] = [];
    const count = this.vehicleCount();
    for (let i = 0; i < count; i++) {
      const route = this.routes[i % this.routes.length];
      const vehiclesOnThisRoute = Math.ceil(
        (count - (i % this.routes.length)) / this.routes.length,
      );
      const positionOnRoute = Math.floor(i / this.routes.length);
      const offset = (positionOnRoute / Math.max(1, vehiclesOnThisRoute)) * route.length;
      const sample = this.sampleRoute(route, offset);
      const heading = this.normalizeHeading(
        this.directionAt(route, offset, 1) + CAR_HEADING_OFFSET_DEGREES,
      );
      const model = QTSC_VEHICLE_ORDER[i % QTSC_VEHICLE_ORDER.length];
      const symbolLayer = new ObjectSymbol3DLayerClass({
        resource: { href: qtscModelUrl(model) },
        depth: QTSC_VEHICLE_MODELS[model].length, // real length; width/height follow the model

        anchor: 'bottom',
        heading,
      });
      const graphic = new GraphicClass({
        geometry: new PointClass({
          longitude: sample[0],
          latitude: sample[1],
          z: 0,
          spatialReference: { wkid: 4326 },
        }),
        symbol: new PointSymbol3D({ symbolLayers: [symbolLayer] }),
        attributes: { vehicleId: `CAR-${String(i + 1).padStart(3, '0')}`, type: 'Traffic Demo' },
      });
      vehicles.push({ graphic, symbolLayer, route, offset, heading });
    }
    this.vehicles = vehicles;
    layer.removeAll();
    layer.addMany(vehicles.map(({ graphic }) => graphic));
    this.updateVehicles(PointClass);
  }

  private frameLoop(): void {
    if (this.status() !== 'running' || this.disposed) return;
    const animate = (now: number): void => {
      if (this.status() !== 'running' || this.disposed) return;
      this.rafId = requestAnimationFrame(animate);
      if (this.lastTime !== null && now - this.lastTime < VEHICLE_UPDATE_INTERVAL_MS) return;
      const elapsed = this.lastTime === null ? 0 : Math.min(0.2, (now - this.lastTime) / 1000);
      this.lastTime = now;
      this.travelledMeters += elapsed * (this.speedKmH() / 3.6);
      // Reuse Point class loaded by ArcGIS; no extra module imports per frame.
      this.updateVehiclesPositions();
    };
    this.rafId = requestAnimationFrame(animate);
  }

  private pointCtor?: typeof Point;

  private updateVehicles(PointClass: typeof Point): void {
    this.pointCtor = PointClass;
    this.updateVehiclesPositions();
  }

  private updateVehiclesPositions(): void {
    const PointClass = this.pointCtor;
    if (!PointClass) return;
    for (const vehicle of this.vehicles) {
      const route = vehicle.route;
      const period = route.closed ? route.length : route.length * 2;
      const traveled = (((this.travelledMeters + vehicle.offset) % period) + period) % period;
      const backwards = !route.closed && traveled > route.length;
      const along = backwards ? 2 * route.length - traveled : traveled;
      const position = this.sampleRoute(route, along);
      // Align the car's NOSE with the actual travel direction on every frame.
      // Do not interpolate the heading independently of the position: doing so
      // causes visible sideways drifting during turns and on the return leg.
      const desiredHeading = this.directionAt(route, along, backwards ? -1 : 1);
      const nextHeading = this.normalizeHeading(desiredHeading + CAR_HEADING_OFFSET_DEGREES);
      this.applyVehicleHeading(vehicle, nextHeading);
      vehicle.graphic.geometry = new PointClass({
        longitude: position[0],
        latitude: position[1],
        z: 0,
        spatialReference: { wkid: 4326 },
      });
    }
  }

  /**
   * ArcGIS does not reliably redraw a 3D Graphic when only a nested
   * ObjectSymbol3DLayer.heading is mutated. Reassign a CLONED PointSymbol3D.
   * The clone is created only when turning sufficiently, not every frame.
   * See: ArcGIS SDK Graphic.symbol runtime updates.
   */
  private applyVehicleHeading(vehicle: Vehicle, nextHeading: number): void {
    const difference = Math.abs(((nextHeading - vehicle.heading + 540) % 360) - 180);
    if (difference < HEADING_REFRESH_THRESHOLD_DEGREES) return;

    const current = vehicle.graphic.symbol as PointSymbol3D | null | undefined;
    if (!current) return;

    const nextSymbol = current.clone();
    const nextLayer = nextSymbol.symbolLayers.at(0) as ObjectSymbol3DLayer | undefined;
    if (!nextLayer) return;

    nextLayer.heading = nextHeading;
    // This assignment is what triggers the GraphicsLayer renderer update.
    vehicle.graphic.symbol = nextSymbol;
    vehicle.symbolLayer = nextLayer;
    vehicle.heading = nextHeading;
  }

  private makeRoute(points: RouteCoordinate[]): Route | null {
    if (points.length < 2) return null;
    const clean: RouteCoordinate[] = [points[0]];
    const distances = [0];
    for (const point of points.slice(1)) {
      const step = this.meters(clean.at(-1)!, point);
      if (step < 0.04) continue;
      clean.push(point);
      distances.push(distances.at(-1)! + step);
    }
    if (clean.length < 2) return null;
    const length = distances.at(-1)!;
    return { points: clean, distances, length, closed: this.meters(clean[0], clean.at(-1)!) < 2 };
  }

  private sampleRoute(route: Route, meters: number): RouteCoordinate {
    const d = Math.max(0, Math.min(route.length, meters));
    let lo = 0;
    let hi = route.distances.length - 1;
    while (lo < hi - 1) {
      const mid = (lo + hi) >>> 1;
      if (route.distances[mid] <= d) lo = mid;
      else hi = mid;
    }
    const a = route.points[lo];
    const b = route.points[lo + 1];
    if (!b) return [...a] as RouteCoordinate;
    const distance = route.distances[lo + 1] - route.distances[lo];
    const t = distance <= 0 ? 0 : (d - route.distances[lo]) / distance;
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  }

  private directionAt(route: Route, distance: number, direction: 1 | -1): number {
    const delta = Math.min(HEADING_SAMPLE_METERS, route.length / 6);
    const before = this.sampleRoute(route, Math.max(0, distance - delta * direction));
    const after = this.sampleRoute(route, Math.min(route.length, distance + delta * direction));
    const east = (after[0] - before[0]) * Math.cos(((after[1] + before[1]) * Math.PI) / 360);
    const north = after[1] - before[1];
    return ((Math.atan2(east, north) * 180) / Math.PI + 360) % 360;
  }

  private normalizeHeading(degrees: number): number {
    return ((degrees % 360) + 360) % 360;
  }

  private meters(a: RouteCoordinate, b: RouteCoordinate): number {
    const radians = Math.PI / 180;
    const dLat = (b[1] - a[1]) * radians;
    const dLon = (b[0] - a[0]) * radians;
    const latitude = (a[1] + b[1]) * 0.5 * radians;
    return Math.hypot(dLat, Math.cos(latitude) * dLon) * 6371008.8;
  }

  private cancelFrame(): void {
    if (this.rafId !== null) cancelAnimationFrame(this.rafId);
    this.rafId = null;
    this.lastTime = null;
  }

  destroy(): void {
    this.stop();
    this.disposed = true;
    const scene = this.map.getScene();
    if (scene && this.layer) scene.remove(this.layer);
    this.layer?.destroy();
    this.layerService.unregisterLayer('traffic-vehicles');
    this.layer = undefined;
  }
}
