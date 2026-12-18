import { Injectable, NgZone, computed, inject, signal } from '@angular/core';
import { TRAFFIC_ELEVATION_CONFIG } from '@features/traffic/config/traffic-elevation.config';

import type Graphic from '@arcgis/core/Graphic.js';
import type Point from '@arcgis/core/geometry/Point.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import type { ClickEvent } from '@arcgis/core/views/input/types.js';

import type {
  CameraTourCoordinate as RouteCoordinate,
  CameraTourRoutePaths as RoutePaths,
} from '@features/camera-tour/models/camera-tour-route.model';
import {
  createCameraTourRoute,
  parseCameraTourRoute,
} from '@features/camera-tour/utils/camera-tour-route.util';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { CameraTourRouteService } from '@features/camera-tour/services/camera-tour-route.service';

/** Traffic roads are edited independently of the cinematic camera route. */
@Injectable({ providedIn: 'root' })
export class TrafficRouteService {
  private readonly mapService = inject(ArcgisMapService);
  private readonly zone = inject(NgZone);
  private readonly cameraRoute = inject(CameraTourRouteService);
  private readonly storageKey = 'qtsc:traffic-route:v2';
  private readonly sourceUrl = 'traffic/qtsc-vehicle-route.geojson';

  readonly isEditing = signal(false);
  readonly waypointCount = signal(0);
  readonly message = signal('Select Road Route Edit to draw a vehicle path.');
  readonly errorMessage = signal('');
  readonly showRoute = signal(false);

  // Geographic lengths in meters, recomputed whenever a route is imported or edited.
  // MultiLineString is treated as separate routes: never connect their endpoints.
  readonly pathDistancesMeters = signal<number[]>([]);
  readonly distanceMeters = computed(() =>
    this.pathDistancesMeters().reduce((sum, meters) => sum + meters, 0),
  );
  readonly routeCount = computed(() => this.pathDistancesMeters().length);

  private paths: RoutePaths = [];
  private loaded = false;
  private graphicsLayer?: GraphicsLayer;
  private clickHandle?: { remove(): void };
  private clickQueue: Promise<void> = Promise.resolve();
  private renderVersion = 0;

  getPaths(): RoutePaths {
    return this.paths.map((path) => path.map((point) => [...point] as RouteCoordinate));
  }

  async initialize(): Promise<void> {
    await this.ensureLayer();
    await this.loadRoute();
    this.renderRoute();
  }

  async loadRoute(): Promise<void> {
    if (this.loaded) return;
    this.loaded = true;

    // Browser edits survive refresh; Export GeoJSON allows committing routes to Git.
    try {
      const saved = localStorage.getItem(this.storageKey);
      if (saved) {
        this.paths = parseCameraTourRoute(JSON.parse(saved) as unknown);
        this.updateCount();
        if (this.paths.some((path) => path.length >= 2)) return;
      }
    } catch {
      // Ignore an invalid browser cache and read the bundled route instead.
    }

    try {
      const response = await fetch(this.sourceUrl);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const json = (await response.json()) as unknown;
      // An empty FeatureCollection is allowed before the first route is drawn.
      this.paths = parseCameraTourRoute(json);
      this.updateCount();
      this.message.set(
        this.waypointCount() >= 2
          ? 'Loaded vehicle road route.'
          : 'No vehicle route yet. Click Road Route Edit, then select road points.',
      );
    } catch (error) {
      this.paths = [];
      this.updateCount();
      this.message.set('No bundled vehicle route available. Draw it on the map.');
      console.warn('[Traffic] Using an empty route:', error);
    }
  }

  async startEditing(): Promise<void> {
    if (this.isEditing()) return;
    const view = this.mapService.getView();
    if (!view || view.destroyed) {
      this.errorMessage.set('The ArcGIS SceneView is not ready.');
      return;
    }

    try {
      await this.ensureLayer();
      await this.loadRoute();
      this.isEditing.set(true);
      this.errorMessage.set('');
      this.message.set(
        'Click consecutive positions along the visible road. Undo, Clear, Import and Export work like Camera Tour.',
      );
      this.renderRoute();
      this.clickHandle = view.on('click', (event) => {
        this.clickQueue = this.clickQueue
          .catch(() => undefined)
          .then(() => this.addPoint(view, event));
      });
    } catch (error) {
      this.errorMessage.set(
        error instanceof Error ? error.message : 'Could not start traffic route editor.',
      );
    }
  }

  stopEditing(): void {
    this.clickHandle?.remove();
    this.clickHandle = undefined;
    this.isEditing.set(false);
    this.renderRoute();
  }

  undo(): void {
    const path = this.paths.at(-1);
    if (!path?.length) return;
    path.pop();
    this.paths = this.paths.filter((points) => points.length > 0);
    this.changed('Removed the last waypoint.');
  }

  clear(): void {
    this.paths = [];
    this.changed('Vehicle route cleared. Click along a road to add new waypoints.');
  }

  async importFile(file: File): Promise<void> {
    try {
      const content = JSON.parse(await file.text()) as unknown;
      const parsed = parseCameraTourRoute(content);
      if (parsed.length === 0) throw new Error('Imported route has no line segments.');
      this.paths = parsed;
      this.changed(`Imported ${file.name} (${this.paths.length} path(s)).`);
    } catch (error) {
      this.errorMessage.set(error instanceof Error ? error.message : 'Invalid vehicle GeoJSON.');
    }
  }

  /** Copy existing Camera Tour GeoJSON as a starting route, without editing the camera file. */
  async importCameraTour(): Promise<void> {
    try {
      const paths = await this.cameraRoute.loadRoute();
      if (paths.length === 0)
        throw new Error('Camera Tour has no saved/drawn waypoints yet. Draw a road route instead.');
      this.paths = paths;
      this.changed('Copied the active Camera Tour route into Traffic Route.');
    } catch (error) {
      this.errorMessage.set(
        error instanceof Error ? error.message : 'Could not import camera route.',
      );
    }
  }

  export(): void {
    try {
      const geojson = createCameraTourRoute(this.paths, {
        source: 'qtsc-traffic-route',
        units: 'WGS84',
      });
      const blob = new Blob([JSON.stringify(geojson, null, 2)], { type: 'application/geo+json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'qtsc-vehicle-route.geojson';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      this.message.set(
        'GeoJSON downloaded. To ship this route to all users, replace public/traffic/qtsc-vehicle-route.geojson.',
      );
      this.errorMessage.set('');
    } catch (error) {
      this.errorMessage.set(
        error instanceof Error ? error.message : 'Could not export vehicle route.',
      );
    }
  }

  setShowRoute(value: boolean): void {
    this.showRoute.set(value);
    this.renderRoute();
  }

  private changed(message: string): void {
    this.loaded = true;
    this.updateCount();
    this.errorMessage.set('');
    this.message.set(message);
    if (this.paths.some((path) => path.length >= 2)) {
      try {
        localStorage.setItem(this.storageKey, JSON.stringify(createCameraTourRoute(this.paths)));
      } catch {
        /* Private mode or quota reached: export still works. */
      }
    } else {
      try {
        localStorage.removeItem(this.storageKey);
      } catch {
        /* not available */
      }
    }
    this.renderRoute();
  }

  private updateCount(): void {
    this.waypointCount.set(this.paths.reduce((total, path) => total + path.length, 0));
    this.pathDistancesMeters.set(
      this.paths
        .filter((path) => path.length >= 2)
        .map((path) => this.measurePathMeters(path))
        .filter((meters) => meters > 0.01),
    );
  }

  /** Sum geodesic segment lengths using WGS84 lon/lat (not map pixels). */
  private measurePathMeters(path: RouteCoordinate[]): number {
    const earthRadiusMeters = 6371008.8;
    const toRadians = Math.PI / 180;
    let lengthMeters = 0;

    for (let index = 1; index < path.length; index++) {
      const [lon1, lat1] = path[index - 1];
      const [lon2, lat2] = path[index];
      const latitude1 = lat1 * toRadians;
      const latitude2 = lat2 * toRadians;
      const dLat = (lat2 - lat1) * toRadians;
      const dLon = (lon2 - lon1) * toRadians;
      const a =
        Math.sin(dLat / 2) ** 2 +
        Math.cos(latitude1) * Math.cos(latitude2) * Math.sin(dLon / 2) ** 2;
      lengthMeters += 2 * earthRadiusMeters * Math.asin(Math.min(1, Math.sqrt(a)));
    }

    return lengthMeters;
  }

  private async ensureLayer(): Promise<void> {
    if (this.graphicsLayer) return;
    const scene = this.mapService.getScene();
    if (!scene) throw new Error('WebScene is not ready.');
    const { default: GraphicsLayerClass } = await import('@arcgis/core/layers/GraphicsLayer.js');
    if (this.graphicsLayer) return;
    this.graphicsLayer = new GraphicsLayerClass({
      id: 'traffic-route-editor',
      title: 'Traffic Route',
      listMode: 'hide',
      elevationInfo: {
        mode: TRAFFIC_ELEVATION_CONFIG.mode,
        offset: TRAFFIC_ELEVATION_CONFIG.routeOffsetMeters,
      },
    });
    scene.add(this.graphicsLayer);
  }

  private async addPoint(view: SceneView, event: ClickEvent): Promise<void> {
    if (!this.isEditing()) return;
    try {
      // Same interaction as Camera Tour: pick positions on visible roads.
      // Map point is not guaranteed to be snapped to a road centerline.
      let mapPoint: Point | null | undefined = event.mapPoint;
      if (!mapPoint) mapPoint = view.toMap({ x: event.x, y: event.y });
      if (!mapPoint) throw new Error('No map position found at this click.');
      if (!Number.isFinite(mapPoint.longitude) || !Number.isFinite(mapPoint.latitude)) {
        const [{ default: SpatialReference }, projection] = await Promise.all([
          import('@arcgis/core/geometry/SpatialReference.js'),
          import('@arcgis/core/geometry/operators/projectOperator.js'),
        ]);
        if (!projection.isLoaded()) await projection.load();
        const point = projection.execute(mapPoint, new SpatialReference({ wkid: 4326 }));
        if (!point || point.type !== 'point')
          throw new Error('Cannot convert the clicked point to WGS84.');
        mapPoint = point;
      }
      const lon = mapPoint.longitude;
      const lat = mapPoint.latitude;
      // ArcGIS types longitude/latitude as number | null | undefined.
      // Number.isFinite() alone does not narrow those union types for TypeScript.
      if (
        typeof lon !== 'number' ||
        typeof lat !== 'number' ||
        !Number.isFinite(lon) ||
        !Number.isFinite(lat) ||
        !this.isEditing() ||
        view.destroyed
      )
        return;
      this.zone.run(() => {
        if (this.paths.length === 0) this.paths = [[]];
        // Vehicles follow the terrain; route altitude is deliberately omitted.
        this.paths[0].push([lon, lat]);
        this.changed(`Waypoint ${this.waypointCount()} selected. Continue along the road.`);
      });
    } catch (error) {
      this.zone.run(() =>
        this.errorMessage.set(error instanceof Error ? error.message : 'Cannot add waypoint.'),
      );
    }
  }

  private renderRoute(): void {
    const version = ++this.renderVersion;
    void this.drawGraphics(version);
  }

  private async drawGraphics(version: number): Promise<void> {
    const layer = this.graphicsLayer;
    if (!layer) return;
    if (!this.isEditing() && !this.showRoute()) {
      layer.removeAll();
      return;
    }
    const [{ default: GraphicClass }, { default: PointClass }, { default: PolylineClass }] =
      await Promise.all([
        import('@arcgis/core/Graphic.js'),
        import('@arcgis/core/geometry/Point.js'),
        import('@arcgis/core/geometry/Polyline.js'),
      ]);
    const graphics: Graphic[] = [];
    for (const path of this.paths) {
      if (path.length >= 2) {
        graphics.push(
          new GraphicClass({
            geometry: new PolylineClass({
              paths: [path.map(([longitude, latitude]) => [longitude, latitude, 0])],
              hasZ: true,
              spatialReference: { wkid: 4326 },
            }),
            symbol: { type: 'simple-line', color: [255, 198, 65, 0.95], width: 4 },
          }),
        );
      }
      for (const [index, coordinate] of path.entries()) {
        graphics.push(
          new GraphicClass({
            geometry: new PointClass({
              longitude: coordinate[0],
              latitude: coordinate[1],
              z: 0,
              spatialReference: { wkid: 4326 },
            }),
            symbol: {
              type: 'simple-marker',
              style: 'circle',
              size: index === 0 ? 11 : 8,
              color: index === 0 ? '#31e981' : '#ffcc4f',
              outline: { color: '#092536', width: 1.4 },
            },
            attributes: { waypoint: index + 1 },
          }),
        );
      }
    }
    if (version !== this.renderVersion || layer !== this.graphicsLayer) return;
    layer.removeAll();
    layer.addMany(graphics);
  }

  destroy(): void {
    this.stopEditing();
    ++this.renderVersion;
    const scene = this.mapService.getScene();
    if (scene && this.graphicsLayer) scene.remove(this.graphicsLayer);
    this.graphicsLayer?.destroy();
    this.graphicsLayer = undefined;
  }
}
