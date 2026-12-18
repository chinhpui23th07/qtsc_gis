import { scheduleSimulationFrame, cancelSimulationFrame } from '@core/simulation/frame-scheduler';
import { Injectable, NgZone, inject, signal } from '@angular/core';

import type Graphic from '@arcgis/core/Graphic.js';
import type PointSymbol3D from '@arcgis/core/symbols/PointSymbol3D.js';
import type Point from '@arcgis/core/geometry/Point.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type { CameraTourCoordinate as RouteCoordinate } from '@features/camera-tour/models/camera-tour-route.model';

import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { parseCameraTourRoute } from '@features/camera-tour/utils/camera-tour-route.util';
import {
  PEDESTRIAN_MODELS,
  PEDESTRIAN_ROUTE_SOURCES,
  PEDESTRIAN_SIMULATION_CONFIG,
  type PedestrianModelConfig,
} from '@features/pedestrians/config/pedestrian-simulation.config';
import {
  distanceBetweenCoordinates,
  normalizeHeadingDegrees,
  sampleRouteCoordinates,
  headingAtRouteDistance,
} from '@core/geo/route-geometry.util';
import type { PedestrianWalkOverlay, WalkPosition } from './pedestrian-walk-overlay';

type PedestrianRoute = {
  id: string;
  sourceUrl: string;
  points: RouteCoordinate[];
  distances: number[];
  length: number;
  closed: boolean;
  terrainElevations: number[];
};

type PedestrianActor = {
  id: string;
  route: PedestrianRoute;
  graphic: Graphic;
  model: PedestrianModelConfig;
  speedMetersPerSecond: number;
  offsetMeters: number;
  heading: number;
};

@Injectable({ providedIn: 'root' })
export class PedestrianSimulationService {
  private readonly map = inject(ArcgisMapService);
  private readonly zone = inject(NgZone);

  readonly activePedestrianCount = signal(0);
  readonly isRunning = signal(false);
  /** Visibility is independent from simulation state: hidden pedestrians keep moving. */
  readonly isVisible = signal(true);
  readonly message = signal('Preparing pedestrian simulation.');

  private layer?: GraphicsLayer;
  private routes: PedestrianRoute[] = [];
  private actors: PedestrianActor[] = [];
  private initialized = false;
  private disposed = false;
  private lastFrameTime: number | null = null;
  private elapsedSimulationSeconds = 0;
  private lastFrameDeltaSeconds = 0;
  private rafId: number | null = null;
  private pointCtor?: typeof Point;
  private walkOverlay?: PedestrianWalkOverlay;

  setVisible(visible: boolean): void {
    this.isVisible.set(visible);
    if (this.layer) this.layer.visible = visible;
    this.walkOverlay?.setVisible(visible);
    this.message.set(
      visible
        ? 'Pedestrian simulation is visible and moving.'
        : 'Pedestrian simulation is hidden; movement continues in the background.',
    );
  }

  toggleVisibility(): void {
    this.setVisible(!this.isVisible());
  }

  async initializeAndStart(): Promise<void> {
    if (this.initialized || this.disposed || typeof window === 'undefined') return;
    this.initialized = true;

    const view = this.map.getView();
    const scene = this.map.getScene();
    if (!view || !scene || view.destroyed) {
      this.initialized = false;
      this.message.set('SceneView is not ready for pedestrian simulation.');
      return;
    }

    try {
      const routes = await this.loadRoutes();
      if (routes.length === 0) {
        this.initialized = false;
        this.message.set('No pedestrian routes were loaded.');
        return;
      }
      await this.sampleTerrainElevations(routes);
      if (this.disposed) return;
      this.routes = routes;

      const [{ default: GraphicsLayerClass }, { default: GraphicClass }, { default: PointClass }] =
        await Promise.all([
          import('@arcgis/core/layers/GraphicsLayer.js'),
          import('@arcgis/core/Graphic.js'),
          import('@arcgis/core/geometry/Point.js'),
        ]);

      if (this.disposed) return;
      this.pointCtor = PointClass;

      if (!this.layer) {
        this.layer = new GraphicsLayerClass({
          id: PEDESTRIAN_SIMULATION_CONFIG.layerId,
          title: PEDESTRIAN_SIMULATION_CONFIG.layerTitle,
          listMode: 'hide',
          visible: this.isVisible(),
          elevationInfo: {
            mode: 'relative-to-ground',
            offset: PEDESTRIAN_SIMULATION_CONFIG.elevationOffsetMeters,
          },
        });
        scene.add(this.layer);
      }

      this.actors = this.routes.map((route, index) => {
        const model = PEDESTRIAN_MODELS[index % PEDESTRIAN_MODELS.length];
        const offsetMeters = route.length * this.seededFraction(index + 1);
        const heading = normalizeHeadingDegrees(
          this.directionAt(route, offsetMeters, 1) + model.headingOffsetDegrees,
        );
        const position = this.sampleRoute(route, offsetMeters);
        const graphic = new GraphicClass({
          geometry: new PointClass({
            longitude: position[0],
            latitude: position[1],
            z: PEDESTRIAN_SIMULATION_CONFIG.positionZMeters,
            spatialReference: { wkid: 4326 },
          }),
          symbol: this.createPedestrianSymbol(model, heading),
          attributes: {
            actorId: `PEDESTRIAN-${String(index + 1).padStart(2, '0')}`,
            type: 'Pedestrian',
            routeId: route.id,
            sourceUrl: route.sourceUrl,
            modelId: model.id,
            walkAnimationName: model.walkAnimationName,
          },
        });

        return {
          id: `PEDESTRIAN-${String(index + 1).padStart(2, '0')}`,
          route,
          graphic,
          model,
          speedMetersPerSecond: this.makePedestrianSpeedMetersPerSecond(index),
          offsetMeters,
          heading,
        } as PedestrianActor;
      });

      this.layer.removeAll();
      this.layer.addMany(this.actors.map((actor) => actor.graphic));
      this.activePedestrianCount.set(this.actors.length);
      this.message.set(`${this.actors.length} pedestrian(s) are moving across campus routes.`);
      this.isRunning.set(true);
      this.lastFrameTime = null;
      this.elapsedSimulationSeconds = 0;
      // Initialize first so the first animated frame has the correct geographic location.
      void this.initializeWalkAnimations(view, PointClass);
      this.zone.runOutsideAngular(() => this.frameLoop());
    } catch (error) {
      this.initialized = false;
      this.message.set(
        error instanceof Error ? error.message : 'Unable to start pedestrian simulation.',
      );
    }
  }

  destroy(): void {
    this.disposed = true;
    this.stopLoop();
    this.walkOverlay?.destroy();
    this.walkOverlay = undefined;
    this.actors = [];
    this.routes = [];
    this.activePedestrianCount.set(0);
    this.isRunning.set(false);
    const scene = this.map.getScene();
    if (scene && this.layer) scene.remove(this.layer);
    this.layer?.destroy();
    this.layer = undefined;
  }

  /** GLB skeletal animation inside the ArcGIS RenderNode pipeline.
   * Keep native ArcGIS 3D graphics visible if rendering fails.
   */
  private async initializeWalkAnimations(
    view: NonNullable<ReturnType<ArcgisMapService['getView']>>,
    PointClass: typeof Point,
  ): Promise<void> {
    let overlay: PedestrianWalkOverlay | undefined;
    try {
      const { PedestrianWalkOverlay } = await import('./pedestrian-walk-overlay');
      if (this.disposed) return;
      overlay = await PedestrianWalkOverlay.create(view, PointClass);
      if (this.disposed) {
        overlay.destroy();
        return;
      }
      this.walkOverlay = overlay;
      overlay.setVisible(this.isVisible());
      for (const actor of this.actors) {
        if (this.disposed || this.walkOverlay !== overlay) return;
        const progress =
          actor.offsetMeters + actor.speedMetersPerSecond * this.elapsedSimulationSeconds;
        const routePeriod = actor.route.closed ? actor.route.length : actor.route.length * 2;
        const current = progress % routePeriod;
        const backwards = !actor.route.closed && current > actor.route.length;
        const along = backwards ? 2 * actor.route.length - current : current;
        const geo = this.sampleRoute(actor.route, along);
        const position: WalkPosition = {
          id: actor.id,
          longitude: geo[0],
          latitude: geo[1],
          elevationMeters: this.sampleTerrain(actor.route, along) + 14,
          headingDegrees: actor.heading,
          model: actor.model,
          speedMetersPerSecond: actor.speedMetersPerSecond,
        };
        // Keep the ArcGIS symbol as backup until its GLB has actually rendered.
        // This also prevents a momentary disappearance while metadata is toggled.
        await overlay.add(position);
      }
      if (!this.disposed && this.walkOverlay === overlay)
        this.message.set('Pedestrians are walking with GLB animation on the routes.');
    } catch (error) {
      console.warn(
        '[Pedestrians] Animated renderer unavailable. Keeping static ArcGIS symbols.',
        error,
      );
      overlay?.destroy();
      for (const actor of this.actors) actor.graphic.visible = true;
      if (this.walkOverlay === overlay) this.walkOverlay = undefined;
    }
  }

  /** Query terrain elevation, not a building roof or a 3D hitTest surface. */
  private async sampleTerrainElevations(routes: PedestrianRoute[]): Promise<void> {
    const view = this.map.getView();
    const ground = view?.map?.ground;
    if (!ground) return;
    const { default: PointClass } = await import('@arcgis/core/geometry/Point.js');
    await Promise.all(
      routes.map(async (route) => {
        for (let i = 0; i < route.points.length; i++) {
          const p = route.points[i];
          try {
            const queried = await ground.queryElevation(
              new PointClass({
                longitude: p[0],
                latitude: p[1],
                spatialReference: { wkid: 4326 },
              }),
            );
            const z = queried.geometry?.z;
            if (typeof z === 'number' && Number.isFinite(z)) route.terrainElevations[i] = z;
          } catch (error) {
            console.warn(
              '[Pedestrians] Terrain sample unavailable; using GeoJSON elevation.',
              error,
            );
          }
        }
      }),
    );
  }

  private sampleTerrain(route: PedestrianRoute, meters: number): number {
    const d = Math.max(0, Math.min(route.length, meters));
    let i = 0;
    while (i + 1 < route.distances.length - 1 && route.distances[i + 1] < d) i++;
    const length = route.distances[i + 1] - route.distances[i];
    const t = length > 0 ? (d - route.distances[i]) / length : 0;
    return route.terrainElevations[i] * (1 - t) + route.terrainElevations[i + 1] * t + 0.04;
  }

  private async loadRoutes(): Promise<PedestrianRoute[]> {
    const routes: PedestrianRoute[] = [];
    for (const sourceUrl of PEDESTRIAN_ROUTE_SOURCES) {
      try {
        const response = await fetch(sourceUrl);
        if (!response.ok) {
          console.warn(`[Pedestrians] Could not fetch ${sourceUrl}: HTTP ${response.status}`);
          continue;
        }
        const json = (await response.json()) as unknown;
        const paths = parseCameraTourRoute(json);
        for (const [pathIndex, path] of paths.entries()) {
          const route = this.makeRoute(path, `${sourceUrl}#${pathIndex + 1}`, sourceUrl);
          if (route) routes.push(route);
        }
      } catch (error) {
        console.warn(`[Pedestrians] Skipping invalid route ${sourceUrl}.`, error);
      }
    }
    return routes;
  }

  private frameLoop(): void {
    if (!this.isRunning() || this.disposed || typeof window === 'undefined' || this.rafId !== null)
      return;

    const animate = (now: number): void => {
      this.rafId = null;
      if (!this.isRunning() || this.disposed) return;
      if (document.hidden) {
        this.lastFrameTime = null;
        this.rafId = scheduleSimulationFrame(animate);
        return;
      }
      if (this.lastFrameTime !== null && now - this.lastFrameTime < 1000 / 30 - 0.5) {
        this.rafId = scheduleSimulationFrame(animate);
        return;
      }
      const elapsed =
        this.lastFrameTime === null
          ? 0
          : Math.max(0, Math.min(0.1, (now - this.lastFrameTime) / 1000));
      this.lastFrameTime = now;
      this.elapsedSimulationSeconds += elapsed;
      this.lastFrameDeltaSeconds = elapsed;
      try {
        this.updateActorPositions();
      } catch (error) {
        console.error('[Pedestrians] Animation error:', error);
        this.isRunning.set(false);
        this.message.set('Pedestrian animation stopped due to a rendering error.');
        return;
      }
      if (this.isRunning() && !this.disposed) this.rafId = scheduleSimulationFrame(animate);
    };
    this.rafId = scheduleSimulationFrame(animate);
  }

  private updateActorPositions(): void {
    const PointClass = this.pointCtor;
    if (!PointClass) return;

    const walkerPositions: WalkPosition[] = [];
    const overlay = this.walkOverlay;
    const overlayHealthy = overlay?.isHealthy() ?? false;
    for (const actor of this.actors) {
      const totalMeters =
        actor.offsetMeters + actor.speedMetersPerSecond * this.elapsedSimulationSeconds;
      const route = actor.route;
      const period = route.closed ? route.length : route.length * 2;
      const wrapped = ((totalMeters % period) + period) % period;
      const backwards = !route.closed && wrapped > route.length;
      const along = backwards ? 2 * route.length - wrapped : wrapped;
      const position = this.sampleRoute(route, along);
      const heading = normalizeHeadingDegrees(
        this.directionAt(route, along, backwards ? -1 : 1) + actor.model.headingOffsetDegrees,
      );
      this.applyActorHeading(actor, heading);
      if (!overlayHealthy || !overlay?.hasRenderedFrame(actor.id))
        actor.graphic.geometry = new PointClass({
          longitude: position[0],
          latitude: position[1],
          z: PEDESTRIAN_SIMULATION_CONFIG.positionZMeters,
          spatialReference: { wkid: 4326 },
        });
      if (overlayHealthy)
        walkerPositions.push({
          id: actor.id,
          longitude: position[0],
          latitude: position[1],
          elevationMeters: this.sampleTerrain(route, along) + 14,
          headingDegrees: heading,
          model: actor.model,
          speedMetersPerSecond: actor.speedMetersPerSecond,
        });
    }
    // Individual ArcGIS symbols are fallbacks for unloaded or not-yet-rendered
    // GLBs. The overlay tracks frames separately in normal and metadata modes.
    if (this.walkOverlay) {
      for (const actor of this.actors) {
        const shouldShowBackup = !this.walkOverlay.hasRenderedFrame(actor.id);
        if (actor.graphic.visible !== shouldShowBackup) {
          actor.graphic.visible = shouldShowBackup;
        }
      }
    }
    if (this.walkOverlay && !overlayHealthy) {
      console.warn('[Pedestrians] RenderNode failed repeatedly; restoring ArcGIS 3D symbols.');
      this.walkOverlay.destroy();
      this.walkOverlay = undefined;
      for (const actor of this.actors) actor.graphic.visible = true;
    } else {
      this.walkOverlay?.render(walkerPositions, this.lastFrameDeltaSeconds);
    }
  }

  private createPedestrianSymbol(model: PedestrianModelConfig, heading: number): PointSymbol3D {
    // Native fallback must not reference the compressed GLB used by the overlay.
    return {
      type: 'point-3d',
      symbolLayers: [
        {
          type: 'object',
          resource: { primitive: 'cylinder' },
          material: { color: [100, 140, 180, 1] },
          width: model.widthMeters,
          height: model.heightMeters,
          depth: model.widthMeters,
          anchor: 'bottom',
          heading,
        },
      ],
    } as unknown as PointSymbol3D;
  }

  private applyActorHeading(actor: PedestrianActor, nextHeading: number): void {
    // The overlay receives the actual heading every frame. The symmetric
    // fallback does not need a new ArcGIS symbol when the actor turns.
    actor.heading = nextHeading;
  }

  private makePedestrianSpeedMetersPerSecond(index: number): number {
    const min = PEDESTRIAN_SIMULATION_CONFIG.minSpeedKmH;
    const max = PEDESTRIAN_SIMULATION_CONFIG.maxSpeedKmH;
    const fraction = this.seededFraction(index + 11);
    return (min + (max - min) * fraction) / 3.6;
  }

  private seededFraction(seed: number): number {
    const x = Math.sin(seed * 12.9898) * 43758.5453123;
    return x - Math.floor(x);
  }

  private makeRoute(
    points: RouteCoordinate[],
    id: string,
    sourceUrl: string,
  ): PedestrianRoute | null {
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
    const length = distances.at(-1)!;
    return {
      id,
      sourceUrl,
      points: clean,
      distances,
      length,
      closed: distanceBetweenCoordinates(clean[0], clean.at(-1)!) < 2,
      terrainElevations: clean.map((p) => (p.length === 3 ? p[2] : 0)),
    };
  }

  private sampleRoute(route: PedestrianRoute, meters: number): RouteCoordinate {
    return sampleRouteCoordinates(route.points, route.distances, route.length, meters);
  }

  private directionAt(route: PedestrianRoute, distance: number, direction: 1 | -1): number {
    return headingAtRouteDistance(
      route.points,
      route.distances,
      route.length,
      distance,
      direction,
      PEDESTRIAN_SIMULATION_CONFIG.headingSampleMeters,
    );
  }

  private stopLoop(): void {
    if (this.rafId !== null && typeof cancelAnimationFrame !== 'undefined') {
      cancelSimulationFrame(this.rafId);
    }
    this.rafId = null;
    this.lastFrameTime = null;
  }
}
