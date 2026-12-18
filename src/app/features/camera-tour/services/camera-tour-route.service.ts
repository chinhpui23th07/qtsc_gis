import { Injectable, NgZone, inject, signal } from '@angular/core';

import type Graphic from '@arcgis/core/Graphic.js';
import type Point from '@arcgis/core/geometry/Point.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import type { ClickEvent } from '@arcgis/core/views/input/types.js';

import { CAMERA_TOUR_CONFIG } from '@features/camera-tour/config/camera-tour.config';

import type {
  CameraTourCoordinate,
  CameraTourRoutePaths,
} from '@features/camera-tour/models/camera-tour-route.model';

import {
  createCameraTourRoute,
  parseCameraTourRoute,
} from '@features/camera-tour/utils/camera-tour-route.util';

import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';

@Injectable({ providedIn: 'root' })
export class CameraTourRouteService {
  private readonly mapService = inject(ArcgisMapService);
  private readonly ngZone = inject(NgZone);

  readonly isEditing = signal(false);

  readonly message = signal(
    'No configured route yet. Draw one on the 3D roads or import a GeoJSON route.',
  );

  readonly errorMessage = signal('');
  readonly waypointCount = signal(0);

  private paths: CameraTourRoutePaths = [];
  private routeLoaded = false;

  private graphicsLayer?: GraphicsLayer;
  private clickHandle?: { remove(): void };

  private importGeneration = 0;
  private waypointQueue: Promise<void> = Promise.resolve();

  // ============================================
  // LOAD CAMERA ROUTE
  // ============================================

  async loadRoute(): Promise<CameraTourRoutePaths> {
    if (this.routeLoaded) {
      return this.clonePaths(this.paths);
    }

    const generation = this.importGeneration;
    const routeUrl = CAMERA_TOUR_CONFIG.routeGeoJsonUrl;
    const response = await fetch(routeUrl);

    if (!response.ok) {
      throw new Error(
        `Unable to load ${routeUrl} (HTTP ${response.status}). Use Route Editor to import a route or add the GeoJSON file.`,
      );
    }

    let content: unknown;

    try {
      content = (await response.json()) as unknown;
    } catch (error) {
      throw new Error('The configured camera route is not valid JSON.', { cause: error });
    }

    if (this.routeLoaded || generation !== this.importGeneration) {
      return this.clonePaths(this.paths);
    }
    this.paths = parseCameraTourRoute(content);
    this.routeLoaded = true;

    this.updateWaypointCount();

    if (this.paths.length === 0) {
      this.message.set('No route configured. Use Route Editor to draw or import a road route.');
    }

    return this.clonePaths(this.paths);
  }

  // ============================================
  // START ROUTE EDITOR
  // ============================================

  async startEditing(): Promise<void> {
    if (this.isEditing()) return;

    const view = this.mapService.getView();
    const scene = this.mapService.getScene();

    if (!view || view.destroyed || !scene) {
      this.errorMessage.set('The QTSC SceneView is not ready.');
      return;
    }

    try {
      await this.loadRoute();

      const [{ default: GraphicsLayerClass }] = await Promise.all([
        import('@arcgis/core/layers/GraphicsLayer.js'),
      ]);

      if (!this.graphicsLayer) {
        this.graphicsLayer = new GraphicsLayerClass({
          id: 'camera-tour-route-editor',
          title: 'Temporary Camera Tour Route Editor',
          listMode: 'hide',
        });

        scene.layers.add(this.graphicsLayer);
      }

      this.drawRoute();

      this.clickHandle = view.on('click', (event) => {
        this.waypointQueue = this.waypointQueue
          .catch((error: unknown) => {
            console.warn('[Camera Tour Route] Waypoint queue recovered:', error);
          })
          .then(() => this.addWaypointFromRoadHit(view, event));
      });

      this.ngZone.run(() => {
        this.isEditing.set(true);
        this.errorMessage.set('');

        this.message.set(
          'Click anywhere on a visible road to add waypoints. The editor uses the map position under the cursor; verify the route before exporting.',
        );
      });
    } catch (error) {
      console.error('[Camera Tour Route] Unable to start route editor:', error);

      this.errorMessage.set(
        error instanceof Error ? error.message : 'Unable to start the road route editor.',
      );
    }
  }

  // ============================================
  // STOP ROUTE EDITOR
  // ============================================

  stopEditing(): void {
    this.clickHandle?.remove();
    this.clickHandle = undefined;

    this.isEditing.set(false);
    this.message.set('Route edit mode off.');
  }

  // ============================================
  // UNDO LAST WAYPOINT
  // ============================================

  undoLastPoint(): void {
    const lastPath = this.paths[this.paths.length - 1];

    if (!lastPath?.length) return;

    lastPath.pop();

    this.paths = this.paths.filter((path) => path.length > 0);

    this.routeLoaded = true;

    this.updateWaypointCount();
    this.drawRoute();

    this.errorMessage.set('');
    this.message.set('Removed the last waypoint.');
  }

  // ============================================
  // CLEAR CAMERA ROUTE
  // ============================================

  clearRoute(): void {
    this.importGeneration++;
    this.paths = [];
    this.routeLoaded = true;

    this.updateWaypointCount();
    this.drawRoute();

    this.errorMessage.set('');

    this.message.set('Route cleared. Click on the visible map to add a new waypoint.');
  }

  // ============================================
  // IMPORT GEOJSON
  // ============================================

  async importRouteFile(file: File | null): Promise<void> {
    if (!file) return;

    const generation = ++this.importGeneration;

    try {
      const content = await file.text();

      if (generation !== this.importGeneration) {
        return;
      }

      const imported = parseCameraTourRoute(JSON.parse(content) as unknown);
      if (!imported.length) throw new Error('Imported route is empty.');
      this.paths = imported;

      this.routeLoaded = true;

      this.updateWaypointCount();
      this.drawRoute();

      this.errorMessage.set('');

      this.message.set(`Imported ${this.waypointCount()} route waypoint(s) from ${file.name}.`);
    } catch (error) {
      console.error('[Camera Tour Route] GeoJSON import failed:', error);

      this.errorMessage.set(
        error instanceof Error ? error.message : 'Unable to import the GeoJSON route.',
      );
    }
  }

  // ============================================
  // EXPORT GEOJSON
  // ============================================

  exportRoute(): void {
    try {
      const collection = createCameraTourRoute(this.paths);

      const blob = new Blob([JSON.stringify(collection, null, 2)], {
        type: 'application/geo+json',
      });

      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');

      anchor.href = url;
      anchor.download = 'qtsc-road-route.geojson';
      anchor.click();

      setTimeout(() => {
        URL.revokeObjectURL(url);
      }, 1000);

      this.paths = parseCameraTourRoute(collection);
      this.routeLoaded = true;

      this.errorMessage.set('');

      this.message.set(
        'GeoJSON exported. Copy it to public/camera-tour/qtsc-road-route.geojson to persist the route with the project.',
      );
    } catch (error) {
      this.errorMessage.set(
        error instanceof Error ? error.message : 'Unable to export the camera route.',
      );
    }
  }

  // ============================================
  // DESTROY ROUTE EDITOR
  // ============================================

  destroy(): void {
    this.stopEditing();

    this.graphicsLayer?.removeAll();
    this.graphicsLayer?.destroy();

    this.graphicsLayer = undefined;
  }

  // ============================================
  // HANDLE MAP CLICK
  // ============================================

  private async addWaypointFromRoadHit(view: SceneView, event: ClickEvent): Promise<void> {
    if (!this.isEditing()) return;

    try {
      // SceneView click events may provide
      // a map position directly.
      //
      // Do not require a graphic hit because
      // some 3D road layers do not support hitTest.

      // FIX TS2322:
      // ArcGIS mapPoint and toMap can return
      // Point, null, or undefined.
      let mapPoint: Point | null | undefined = event.mapPoint;

      if (!mapPoint) {
        mapPoint = view.toMap({
          x: event.x,
          y: event.y,
        });
      }

      if (!mapPoint) {
        throw new Error(
          'No map position was found under the cursor. Click on the visible map surface.',
        );
      }

      // ========================================
      // VALIDATE GEOGRAPHIC COORDINATES
      // ========================================

      const longitude = mapPoint.longitude;
      const latitude = mapPoint.latitude;

      let geographic: Point = mapPoint;

      if (
        longitude == null ||
        !Number.isFinite(longitude) ||
        latitude == null ||
        !Number.isFinite(latitude)
      ) {
        const [{ default: SpatialReference }, projectOperator] = await Promise.all([
          import('@arcgis/core/geometry/SpatialReference.js'),
          import('@arcgis/core/geometry/operators/projectOperator.js'),
        ]);

        if (!projectOperator.isLoaded()) {
          await projectOperator.load();
        }

        const projected = projectOperator.execute(
          mapPoint,
          new SpatialReference({
            wkid: 4326,
          }),
        );

        if (!projected || projected.type !== 'point') {
          throw new Error('Could not convert the clicked map location to WGS84 coordinates.');
        }

        geographic = projected;
      }

      const lng = geographic.longitude;
      const lat = geographic.latitude;

      if (lng == null || !Number.isFinite(lng) || lat == null || !Number.isFinite(lat)) {
        throw new Error('The clicked map position has invalid geographic coordinates.');
      }

      if (!this.isEditing() || view.destroyed) {
        return;
      }

      // ========================================
      // CREATE WAYPOINT
      // ========================================

      const coordinate: CameraTourCoordinate =
        geographic.z != null && Number.isFinite(geographic.z)
          ? [lng, lat, geographic.z]
          : [lng, lat];

      this.ngZone.run(() => {
        if (this.paths.length === 0) {
          this.paths = [[]];
        }

        this.paths[this.paths.length - 1].push(coordinate);

        this.routeLoaded = true;

        this.updateWaypointCount();
        this.drawRoute();

        this.errorMessage.set('');

        this.message.set(
          `Added waypoint ${this.waypointCount()}. Select the next point on the road (verify the exported route).`,
        );
      });
    } catch (error) {
      console.error('[Camera Tour Route] Unable to add waypoint:', error);

      this.ngZone.run(() => {
        this.errorMessage.set(
          error instanceof Error ? error.message : 'Unable to add a waypoint at this location.',
        );
      });
    }
  }

  // ============================================
  // DRAW ROUTE GRAPHICS
  // ============================================

  private drawRoute(): void {
    if (!this.graphicsLayer) return;

    void this.drawRouteGraphics();
  }

  private async drawRouteGraphics(): Promise<void> {
    const layer = this.graphicsLayer;

    if (!layer) return;

    const [{ default: GraphicClass }, { default: PointClass }, { default: Polyline }] =
      await Promise.all([
        import('@arcgis/core/Graphic.js'),
        import('@arcgis/core/geometry/Point.js'),
        import('@arcgis/core/geometry/Polyline.js'),
      ]);

    const graphics: Graphic[] = [];

    for (const path of this.paths) {
      // Draw waypoint markers.
      for (let index = 0; index < path.length; index++) {
        const coordinate = path[index];

        graphics.push(
          new GraphicClass({
            geometry: new PointClass({
              longitude: coordinate[0],
              latitude: coordinate[1],
              z: coordinate[2] ?? 0,
              spatialReference: {
                wkid: 4326,
              },
            }),

            symbol: {
              type: 'simple-marker',
              style: 'circle',
              color: index === 0 ? '#31e981' : '#53d9ff',
              size: 9,
              outline: {
                color: '#062033',
                width: 1.5,
              },
            },

            attributes: {
              waypoint: index + 1,
            },
          }),
        );
      }

      // Draw connecting line.
      if (path.length >= 2) {
        graphics.push(
          new GraphicClass({
            geometry: new Polyline({
              paths: [
                path.map(([longitude, latitude, elevation]) => [
                  longitude,
                  latitude,
                  elevation ?? 0,
                ]),
              ],

              hasZ: true,

              spatialReference: {
                wkid: 4326,
              },
            }),

            symbol: {
              type: 'simple-line',
              color: '#35d5ff',
              width: 4,
            },
          }),
        );
      }
    }

    if (layer !== this.graphicsLayer) {
      return;
    }

    layer.removeAll();
    layer.addMany(graphics);
  }

  // ============================================
  // UPDATE WAYPOINT COUNT
  // ============================================

  private updateWaypointCount(): void {
    this.waypointCount.set(this.paths.reduce((total, path) => total + path.length, 0));
  }

  // ============================================
  // CLONE ROUTE PATHS
  // ============================================

  private clonePaths(paths: CameraTourRoutePaths): CameraTourRoutePaths {
    return paths.map((path) => path.map((coordinate) => [...coordinate] as CameraTourCoordinate));
  }
}
