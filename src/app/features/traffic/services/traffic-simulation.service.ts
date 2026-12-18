import { scheduleSimulationFrame, cancelSimulationFrame } from '@core/simulation/frame-scheduler';
import { Injectable, NgZone, inject, signal } from '@angular/core';
import type Graphic from '@arcgis/core/Graphic.js';
import type PointSymbol3D from '@arcgis/core/symbols/PointSymbol3D.js';
import type Point from '@arcgis/core/geometry/Point.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type { CameraTourCoordinate as RouteCoordinate } from '@features/camera-tour/models/camera-tour-route.model';

import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import {
  distanceBetweenCoordinates,
  headingAtRouteDistance,
  normalizeHeadingDegrees,
  sampleRouteCoordinates,
} from '@core/geo/route-geometry.util';
import { TRAFFIC_ELEVATION_CONFIG } from '@features/traffic/config/traffic-elevation.config';
import {
  TRAFFIC_VEHICLE_CONFIG,
  TRAFFIC_VEHICLE_MODELS,
  type TrafficVehicleModelConfig,
} from '@features/traffic/config/traffic-vehicle.config';
import { TrafficRouteService } from '@features/traffic/services/traffic-route.service';
import type { TrafficVehicleOverlay, TrafficVehiclePosition } from './traffic-vehicle-overlay';

type TrafficStatus = 'stopped' | 'starting' | 'running' | 'paused';
type TrafficRoute = {
  id: string;
  points: RouteCoordinate[];
  distances: number[];
  length: number;
  terrainElevations: number[];
};
type VehicleActor = {
  id: string;
  route: TrafficRoute;
  routeIndex: number;
  model: TrafficVehicleModelConfig;
  graphic: Graphic;
  progressMeters: number;
  heading: number;
  lastGraphicPosition?: RouteCoordinate;
};
type Candidate = {
  actor: VehicleActor;
  progressMeters: number;
  longitude: number;
  latitude: number;
  heading: number;
};

/**
 * Browser-side traffic visualization. Vehicles use the supplied GLB assets,
 * follow the seven independent GeoJSON paths, and maintain convoy spacing.
 * The crossing brake is deliberately lightweight; this is not a full traffic
 * network, signal-control, or vehicle-physics simulator.
 */
@Injectable({ providedIn: 'root' })
export class TrafficSimulationService {
  private readonly map = inject(ArcgisMapService);
  private readonly routeEditor = inject(TrafficRouteService);
  private readonly zone = inject(NgZone);

  readonly status = signal<TrafficStatus>('stopped');
  readonly speedKmH = signal<number>(TRAFFIC_VEHICLE_CONFIG.defaultSpeedKmH);
  readonly vehicleCount = signal<number>(TRAFFIC_VEHICLE_CONFIG.defaultVehicleCount);
  readonly activeVehicleCount = signal(0);
  readonly errorMessage = signal('');
  readonly message = signal('Loading vehicle routes and GLB models.');

  private layer?: GraphicsLayer;
  private vehicles: VehicleActor[] = [];
  private routes: TrafficRoute[] = [];
  private vehicleOverlay?: TrafficVehicleOverlay;
  private pointCtor?: typeof Point;
  private rafId: number | null = null;
  private lastFrameTime: number | null = null;
  private disposed = false;
  private generation = 0;
  private buildGeneration = 0;
  private nextVehicleId = 0;

  setSpeed(speed: number): void {
    if (Number.isFinite(speed)) {
      this.speedKmH.set(
        Math.max(
          TRAFFIC_VEHICLE_CONFIG.minSpeedKmH,
          Math.min(TRAFFIC_VEHICLE_CONFIG.maxSpeedKmH, Math.round(speed)),
        ),
      );
    }
  }

  setCount(count: number): void {
    if (!Number.isFinite(count)) return;
    this.vehicleCount.set(
      Math.max(
        TRAFFIC_VEHICLE_CONFIG.minVehicleCount,
        Math.min(TRAFFIC_VEHICLE_CONFIG.maxVehicleCount, Math.round(count)),
      ),
    );
    if (this.status() === 'running' || this.status() === 'paused') {
      void this.buildVehicles().catch((error: unknown) => {
        this.errorMessage.set(error instanceof Error ? error.message : String(error));
      });
    }
  }

  /** Called by MapView after the route editor has loaded the bundled GeoJSON. */
  async initializeAndStart(): Promise<void> {
    await this.start();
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
        .map((path, index) => this.makeRoute(path, index))
        .filter((route): route is TrafficRoute => route !== null);
      if (this.routes.length === 0) {
        throw new Error(
          'No vehicle GeoJSON routes found in public/traffic/qtsc-vehicle-route.geojson.',
        );
      }

      // Native relative-to-ground symbols do not require terrain sampling.
      if (generation !== this.generation || this.disposed) return;

      const { default: GraphicsLayerClass } = await import('@arcgis/core/layers/GraphicsLayer.js');
      if (generation !== this.generation || this.disposed) return;
      if (!this.layer) {
        this.layer = new GraphicsLayerClass({
          id: TRAFFIC_VEHICLE_CONFIG.layerId,
          title: TRAFFIC_VEHICLE_CONFIG.layerTitle,
          listMode: 'hide',
          visible: true,
          elevationInfo: {
            mode: TRAFFIC_ELEVATION_CONFIG.mode,
            offset: TRAFFIC_ELEVATION_CONFIG.vehicleOffsetMeters,
          },
        });
        scene.add(this.layer);
      }

      await this.buildVehicles();
      if (generation !== this.generation || this.disposed) return;
      this.lastFrameTime = null;
      this.status.set('running');
      this.message.set(
        `${this.vehicles.length} GLB vehicles are moving on ${this.routes.length} independent road routes.`,
      );
      this.zone.runOutsideAngular(() => this.frameLoop());
    } catch (error) {
      if (generation !== this.generation || this.disposed) return;
      this.status.set('stopped');
      this.errorMessage.set(
        error instanceof Error ? error.message : 'Unable to start vehicle simulation.',
      );
      this.message.set('Vehicle simulation could not start.');
    }
  }

  pause(): void {
    if (this.status() !== 'running') return;
    this.cancelFrame();
    this.status.set('paused');
    this.message.set('Vehicle simulation paused.');
  }

  resume(): void {
    if (this.status() !== 'paused') return;
    this.lastFrameTime = null;
    this.status.set('running');
    this.message.set('Vehicle simulation resumed.');
    this.zone.runOutsideAngular(() => this.frameLoop());
  }

  stop(): void {
    ++this.generation;
    ++this.buildGeneration;
    this.cancelFrame();
    this.status.set('stopped');
    this.vehicles = [];
    this.routes = [];
    this.activeVehicleCount.set(0);
    this.layer?.removeAll();
    this.vehicleOverlay?.destroy();
    this.vehicleOverlay = undefined;
    this.pointCtor = undefined;
    this.message.set('Vehicle simulation stopped.');
  }

  private async buildVehicles(): Promise<void> {
    const layer = this.layer;
    if (!layer || this.routes.length === 0 || this.status() === 'stopped') return;
    const buildId = ++this.buildGeneration;
    const [{ default: GraphicClass }, { default: PointClass }] = await Promise.all([
      import('@arcgis/core/Graphic.js'),
      import('@arcgis/core/geometry/Point.js'),
    ]);
    if (buildId !== this.buildGeneration || this.layer !== layer || this.disposed) return;

    this.pointCtor = PointClass;
    const target = this.vehicleCount();
    const actors = [...this.vehicles];
    const added: VehicleActor[] = [];
    const removed = actors.splice(target);
    const allocations = this.allocateVehicles(target);
    while (actors.length < target) {
      const counts = this.routes.map(
        (_, index) => actors.filter((a) => a.routeIndex === index).length,
      );
      const routeIndex = this.routes.reduce(
        (best, _, index) =>
          allocations[index] - counts[index] > allocations[best] - counts[best] ? index : best,
        0,
      );
      const route = this.routes[routeIndex];
      const occupied = actors
        .filter((a) => a.routeIndex === routeIndex)
        .map((a) => a.progressMeters)
        .sort((a, b) => a - b);
      // Spawn in the largest gap, including the wrap-around gap.
      let progressMeters = route.length / 2;
      let largestGap = -1;
      for (let i = 0; i < occupied.length; i++) {
        const start = occupied[i];
        const end = i + 1 < occupied.length ? occupied[i + 1] : occupied[0] + route.length;
        if (end - start > largestGap) {
          largestGap = end - start;
          progressMeters = (start + largestGap / 2) % route.length;
        }
      }
      const index = this.nextVehicleId++;
      const model = TRAFFIC_VEHICLE_MODELS[index % TRAFFIC_VEHICLE_MODELS.length];
      const position = this.sampleRoute(route, progressMeters);
      const heading = normalizeHeadingDegrees(
        this.directionAt(route, progressMeters) + model.headingOffsetDegrees,
      );
      const id = `VEHICLE-${String(index + 1).padStart(3, '0')}`;
      const graphic = new GraphicClass({
        geometry: new PointClass({
          longitude: position[0],
          latitude: position[1],
          z: 0,
          spatialReference: { wkid: 4326 },
        }),
        symbol: this.createVehicleSymbol(model, heading),
        attributes: { vehicleId: id, type: model.kind, modelId: model.id, routeId: route.id },
      });
      const actor: VehicleActor = {
        id,
        route,
        routeIndex,
        model,
        graphic,
        progressMeters,
        heading,
      };
      actors.push(actor);
      added.push(actor);
    }
    if (removed.length) layer.removeMany(removed.map((actor) => actor.graphic));
    if (added.length) layer.addMany(added.map((actor) => actor.graphic));
    this.vehicles = actors;
    this.activeVehicleCount.set(actors.length);

    // Use native ArcGIS GLB symbols exclusively to avoid RenderNode conflicts.
    this.vehicleOverlay?.destroy();
    this.vehicleOverlay = undefined;
    layer.visible = true;
    for (const actor of added) actor.graphic.visible = true;
    this.message.set(`${actors.length} vehicles initialized with native ArcGIS GLB symbols.`);
  }

  /** Allocate at least one vehicle to each route when the count allows it,
   * then add vehicles to the route with the greatest remaining road length per car.
   */
  private allocateVehicles(count: number): number[] {
    const allocations = this.routes.map(() => 0);
    const routeOrder = this.routes
      .map((route, index) => ({ index, length: route.length }))
      .sort((a, b) => b.length - a.length);
    const firstPass = Math.min(count, routeOrder.length);
    for (let i = 0; i < firstPass; i++) allocations[routeOrder[i].index] = 1;
    for (let remaining = count - firstPass; remaining > 0; remaining--) {
      let selected = routeOrder[0].index;
      let bestSpacing = -1;
      for (const item of routeOrder) {
        const spacing = item.length / (allocations[item.index] + 1);
        if (spacing > bestSpacing) {
          bestSpacing = spacing;
          selected = item.index;
        }
      }
      allocations[selected]++;
    }
    return allocations;
  }

  private frameLoop(): void {
    if (this.status() !== 'running' || this.disposed || typeof window === 'undefined') return;
    const animate = (now: number): void => {
      this.rafId = null;
      if (this.status() !== 'running' || this.disposed) return;
      if (document.hidden) {
        this.lastFrameTime = null;
        this.rafId = scheduleSimulationFrame(animate);
        return;
      }
      if (this.lastFrameTime !== null && now - this.lastFrameTime < 1000 / 20 - 0.5) {
        this.rafId = scheduleSimulationFrame(animate);
        return;
      }
      const elapsed =
        this.lastFrameTime === null
          ? 0
          : Math.max(
              0,
              Math.min(
                TRAFFIC_VEHICLE_CONFIG.frameDeltaLimitSeconds,
                (now - this.lastFrameTime) / 1000,
              ),
            );
      this.lastFrameTime = now;
      const distance = elapsed * (this.speedKmH() / 3.6);
      if (distance > 0) this.advanceVehiclesWithCrossingBrake(distance);
      this.updateVehiclePositions();
      if (this.status() === 'running' && !this.disposed) {
        this.rafId = scheduleSimulationFrame(animate);
      }
    };
    if (this.rafId === null) this.rafId = scheduleSimulationFrame(animate);
  }

  /**
   * Cars on one route travel in the same direction at the same speed, keeping
   * their initial convoy spacing. At crossings, a small geographic separation
   * check makes the lower-priority actor wait instead of entering an occupied
   * crossing point at the same time.
   */
  private advanceVehiclesWithCrossingBrake(distanceMeters: number): void {
    // Stable actor order gives a deterministic right-of-way. A vehicle that
    // has already reserved a crossing position has priority over later actors.
    const reserved: Candidate[] = [];
    for (const actor of this.vehicles) {
      const candidate = this.candidateAt(
        actor,
        (actor.progressMeters + distanceMeters) % actor.route.length,
      );
      let blocked = false;

      for (const reservedPose of reserved) {
        if (reservedPose.actor.routeIndex === actor.routeIndex) continue;
        const angle = this.headingDifference(candidate.heading, reservedPose.heading);
        if (
          angle < TRAFFIC_VEHICLE_CONFIG.crossingAngleThresholdDegrees ||
          angle > 180 - TRAFFIC_VEHICLE_CONFIG.crossingAngleThresholdDegrees
        )
          continue;
        if (
          this.geographicDistanceMeters(candidate, reservedPose) <
          TRAFFIC_VEHICLE_CONFIG.crossingSafetyDistanceMeters
        ) {
          blocked = true;
          break;
        }
      }

      if (!blocked) actor.progressMeters = candidate.progressMeters;
      reserved.push(blocked ? this.candidateAt(actor, actor.progressMeters) : candidate);
    }
  }

  private candidateAt(actor: VehicleActor, progressMeters: number): Candidate {
    const position = this.sampleRoute(actor.route, progressMeters);
    return {
      actor,
      progressMeters,
      longitude: position[0],
      latitude: position[1],
      heading: this.directionAt(actor.route, progressMeters),
    };
  }

  private headingDifference(a: number, b: number): number {
    return Math.abs(((a - b + 540) % 360) - 180);
  }

  private geographicDistanceMeters(
    a: { longitude: number; latitude: number },
    b: { longitude: number; latitude: number },
  ): number {
    return distanceBetweenCoordinates([a.longitude, a.latitude], [b.longitude, b.latitude]);
  }

  private updateVehiclePositions(): void {
    const PointClass = this.pointCtor;
    if (!PointClass) return;
    const positions: TrafficVehiclePosition[] = [];
    for (const actor of this.vehicles) {
      const position = this.sampleRoute(actor.route, actor.progressMeters);
      const routeHeading = normalizeHeadingDegrees(
        this.directionAt(actor.route, actor.progressMeters),
      );
      const symbolHeading = normalizeHeadingDegrees(
        routeHeading + actor.model.headingOffsetDegrees,
      );
      this.refreshFallbackHeading(actor, symbolHeading);
      // Native symbols are the active renderer. Avoid ArcGIS geometry invalidation
      // when a vehicle is waiting at a crossing or the simulation has not advanced.
      const previous = actor.lastGraphicPosition;
      if (!previous || previous[0] !== position[0] || previous[1] !== position[1]) {
        actor.graphic.geometry = new PointClass({
          longitude: position[0],
          latitude: position[1],
          z: 0,
          spatialReference: { wkid: 4326 },
        });
        actor.lastGraphicPosition = position;
      }
      if (this.vehicleOverlay)
        positions.push(this.toOverlayPosition(actor, position, routeHeading));
    }

    if (this.vehicleOverlay) {
      for (const actor of this.vehicles) {
        actor.graphic.visible = !this.vehicleOverlay.hasRenderedFrame(actor.id);
      }
      if (!this.vehicleOverlay.isHealthy()) {
        console.warn('[Traffic] RenderNode failed repeatedly; restoring native GLB symbols.');
        this.vehicleOverlay.destroy();
        this.vehicleOverlay = undefined;
        for (const actor of this.vehicles) actor.graphic.visible = true;
      } else {
        this.vehicleOverlay.render(positions);
      }
    }
  }

  private toOverlayPosition(
    actor: VehicleActor,
    position = this.sampleRoute(actor.route, actor.progressMeters),
    heading = actor.heading,
  ): TrafficVehiclePosition {
    return {
      id: actor.id,
      longitude: position[0],
      latitude: position[1],
      elevationMeters:
        this.sampleTerrain(actor.route, actor.progressMeters) +
        TRAFFIC_VEHICLE_CONFIG.elevationOffsetMeters,
      headingDegrees: heading,
      model: actor.model,
    };
  }

  private createVehicleSymbol(model: TrafficVehicleModelConfig, heading: number): PointSymbol3D {
    return {
      type: 'point-3d',
      symbolLayers: [
        {
          type: 'object',
          resource: { href: new URL(model.modelPath, document.baseURI).href },
          width: model.widthMeters,
          height: model.heightMeters,
          depth: model.lengthMeters,
          anchor: 'bottom',
          heading,
        },
      ],
    } as unknown as PointSymbol3D;
  }

  private refreshFallbackHeading(actor: VehicleActor, heading: number): void {
    if (Math.abs(((heading - actor.heading + 540) % 360) - 180) < 5) return;
    if (!actor.graphic.symbol) return;
    actor.graphic.symbol = this.createVehicleSymbol(actor.model, heading);
    actor.heading = heading;
  }

  private makeRoute(points: RouteCoordinate[], index: number): TrafficRoute | null {
    if (points.length < 2) return null;
    const clean: RouteCoordinate[] = [points[0]];
    const distances = [0];
    for (const point of points.slice(1)) {
      const step = distanceBetweenCoordinates(clean.at(-1)!, point);
      if (step < 0.04) continue;
      clean.push(point);
      distances.push(distances.at(-1)! + step);
    }
    if (clean.length < 2) return null;
    return {
      id: `QTSC-ROAD-${String(index + 1).padStart(2, '0')}`,
      points: clean,
      distances,
      length: distances.at(-1)!,
      terrainElevations: clean.map((point) => (point.length === 3 ? point[2] : 0)),
    };
  }

  private sampleRoute(route: TrafficRoute, meters: number): RouteCoordinate {
    return sampleRouteCoordinates(route.points, route.distances, route.length, meters);
  }

  private directionAt(route: TrafficRoute, meters: number): number {
    return headingAtRouteDistance(
      route.points,
      route.distances,
      route.length,
      meters,
      1,
      TRAFFIC_VEHICLE_CONFIG.headingSampleMeters,
    );
  }

  private async sampleTerrainElevations(routes: TrafficRoute[]): Promise<void> {
    const ground = this.map.getView()?.map?.ground;
    if (!ground) return;
    const { default: PointClass } = await import('@arcgis/core/geometry/Point.js');
    await Promise.all(
      routes.map(async (route) => {
        await Promise.all(
          route.points.map(async (coordinate, index) => {
            try {
              const result = await ground.queryElevation(
                new PointClass({
                  longitude: coordinate[0],
                  latitude: coordinate[1],
                  spatialReference: { wkid: 4326 },
                }),
              );
              const elevation = result.geometry?.z;
              if (typeof elevation === 'number' && Number.isFinite(elevation)) {
                route.terrainElevations[index] = elevation;
              }
            } catch (error) {
              console.warn('[Traffic] Terrain query failed; using GeoJSON elevation.', error);
            }
          }),
        );
      }),
    );
  }

  private sampleTerrain(route: TrafficRoute, meters: number): number {
    const distance = Math.max(0, Math.min(route.length, meters));
    let index = 0;
    while (index + 1 < route.distances.length - 1 && route.distances[index + 1] < distance) index++;
    const segmentLength = route.distances[index + 1] - route.distances[index];
    const fraction = segmentLength > 0 ? (distance - route.distances[index]) / segmentLength : 0;
    return (
      route.terrainElevations[index] * (1 - fraction) +
      route.terrainElevations[index + 1] * fraction +
      0.04
    );
  }

  private cancelFrame(): void {
    if (this.rafId !== null && typeof cancelAnimationFrame !== 'undefined') {
      cancelSimulationFrame(this.rafId);
    }
    this.rafId = null;
    this.lastFrameTime = null;
  }

  destroy(): void {
    this.stop();
    this.disposed = true;
    const scene = this.map.getScene();
    if (scene && this.layer) scene.remove(this.layer);
    this.layer?.destroy();
    this.layer = undefined;
  }
}
