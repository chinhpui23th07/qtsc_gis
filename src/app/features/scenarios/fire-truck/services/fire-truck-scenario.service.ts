import { Injectable, NgZone, inject, signal } from '@angular/core';
import type Graphic from '@arcgis/core/Graphic.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type Point from '@arcgis/core/geometry/Point.js';
import type PointSymbol3D from '@arcgis/core/symbols/PointSymbol3D.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { TRAFFIC_ELEVATION_CONFIG } from '@features/traffic/config/traffic-elevation.config';
import { FIRE_TRUCK_SCENARIO_CONFIG as CONFIG } from '@features/scenarios/fire-truck/config/fire-truck-scenario.config';
import { FireTruckCameraSettingsService } from '@features/scenarios/flood/services/fire-truck-camera-settings.service';
import { normalizeHeadingDegrees } from '@core/geo/route-geometry.util';
import {
  parseFireTruckRoute,
  sampleFireTruckRoute,
  headingForFireTruck,
  type RoadRoute,
  type Coordinate,
} from '@features/scenarios/fire-truck/utils/fire-truck-route.util';

type TruckStatus = 'idle' | 'focusing' | 'driving' | 'completed' | 'error';
interface PreparedAssets {
  glbUrl: string;
  route: RoadRoute;
}

/**
 * One fire truck on a fixed GeoJSON route: FIRST point -> LAST point, once.
 * Reuses Traffic Simulation's distance interpolation, heading and elevation
 * approach without touching its editable routes or Layer Manager.
 * The ArcGIS GraphicsLayer is transient and removed by stop().
 */
@Injectable({ providedIn: 'root' })
export class FireTruckScenarioService {
  private readonly map = inject(ArcgisMapService);
  private readonly zone = inject(NgZone);
  private readonly truckCameraSettings = inject(FireTruckCameraSettingsService);

  readonly status = signal<TruckStatus>('idle');
  readonly progressPercent = signal(0);
  readonly travelledMeters = signal(0);
  readonly routeLengthMeters = signal(0);
  readonly speedKmH = signal<number>(CONFIG.initialSpeedKmH);
  readonly message = signal('Fire truck is standing by.');
  readonly errorMessage = signal('');

  readonly editedRoute = signal<RoadRoute | null>(null);

  private assets: PreparedAssets | null = null;
  private layer: GraphicsLayer | null = null;
  private graphic: Graphic | null = null;
  private view: SceneView | null = null;
  private pointClass: typeof Point | null = null;
  private rafId: number | null = null;
  private previousFrameTime: number | null = null;
  private currentHeading = 0;
  private hasCameraControl = false;
  private cameraFocusSequence = 0;
  /** Schedule the overview camera three seconds AFTER adding the truck to the scene. */
  private overviewCameraTimer: ReturnType<typeof setTimeout> | null = null;
  private generation = 0;
  private onArrived: (() => void) | null = null;

  setSpeed(value: number): void {
    if (!Number.isFinite(value)) return;
    const n = Math.round(value);
    this.speedKmH.set(Math.max(CONFIG.minSpeedKmH, Math.min(CONFIG.maxSpeedKmH, n)));
  }

  /** Check the fixed route and binary GLB BEFORE the rain begins. */
  async prepareAssets(signal: AbortSignal): Promise<void> {
    const [routeResponse, modelResponse] = await Promise.all([
      fetch(new URL(CONFIG.routePath, document.baseURI).href, { signal, cache: 'no-store' }),
      fetch(new URL(CONFIG.modelPath, document.baseURI).href, { signal, cache: 'no-store' }),
    ]);
    if (!routeResponse.ok) {
      throw new Error(`Fire truck route HTTP ${routeResponse.status}: ${CONFIG.routePath}`);
    }
    if (!modelResponse.ok) {
      throw new Error(`Fire truck GLB HTTP ${modelResponse.status}: ${CONFIG.modelPath}`);
    }
    const [routeJson, modelBytes] = await Promise.all([
      routeResponse.json() as Promise<unknown>,
      modelResponse.arrayBuffer(),
    ]);
    if (signal.aborted) throw new Error('Scenario asset validation was cancelled.');
    this.assertValidGlb(modelBytes);
    const route = this.editedRoute() ?? parseFireTruckRoute(routeJson);
    this.assets = {
      glbUrl: new URL(CONFIG.modelPath, document.baseURI).href,
      route,
    };
    this.routeLengthMeters.set(route.lengthMeters);
    this.message.set(
      `Ready: ${route.points.length} waypoints, ${Math.round(route.lengthMeters)} m.`,
    );
  }

  /**
   * Drive the fixed route. Default: the truck appears and starts driving,
   * THEN after 3 seconds the camera pans to a high, oblique CAMPUS OVERVIEW.
   * Passing keepCurrentCamera: true disables the automatic transition.
   */
  async start(
    onArrived: () => void,
    options: { keepCurrentCamera?: boolean; stationary?: boolean } = {},
  ): Promise<void> {
    if (this.status() !== 'idle') return;
    const view = this.map.getView();
    const scene = this.map.getScene();
    const assets = this.assets;
    if (!view || view.destroyed || !scene || !assets) {
      this.fail('SceneView / fire-truck assets not ready.');
      return;
    }

    const token = ++this.generation;
    this.view = view;
    this.onArrived = onArrived;
    this.errorMessage.set('');
    this.status.set('focusing');
    this.message.set(
      options.keepCurrentCamera
        ? 'Preparing fire truck while keeping the QTSC 1 fire in view...'
        : 'Preparing fire truck and the delayed overview camera...',
    );
    try {
      // Keep Graphic and 3D-symbol creation in ONE ArcGIS runtime.
      // A plain symbol config is autocast by Graphic (no duplicate SDK classes).
      const [{ default: GraphicsLayerClass }, { default: GraphicClass }, { default: PointClass }] =
        await Promise.all([
          import('@arcgis/core/layers/GraphicsLayer.js'),
          import('@arcgis/core/Graphic.js'),
          import('@arcgis/core/geometry/Point.js'),
        ]);
      if (!this.isCurrent(token)) return;
      this.pointClass = PointClass;
      const road = assets.route;
      const start = road.points[0];
      const heading = headingForFireTruck(road, 0);
      this.currentHeading = normalizeHeadingDegrees(heading + CONFIG.headingOffsetDegrees);

      // IMPORTANT: Hidden, short-lived RENDER layer; never registered in Layer Manager.
      const layer = new GraphicsLayerClass({
        id: 'scenario-fire-truck-temporary',
        title: 'Scenario fire truck (temporary)',
        listMode: 'hide',
        elevationInfo: {
          mode: TRAFFIC_ELEVATION_CONFIG.mode,
          offset: CONFIG.vehicleHeightOffsetMeters,
        },
      });
      this.layer = layer;
      scene.add(layer);
      const point = this.createPoint(start);
      const graphic = new GraphicClass({
        geometry: point,
        symbol: this.createTruckSymbol(assets.glbUrl, this.currentHeading),
        attributes: { id: 'SCENARIO-FIRE-TRUCK', type: 'scenario-fire-truck' },
      });
      this.graphic = graphic;
      layer.add(graphic);
      await view.whenLayerView(layer);
      if (!this.isCurrent(token)) return;

      if (options.stationary) {
        this.message.set('Dispatch preview: truck is stationary at route start.');
        return;
      }

      // Start moving the truck immediately. Awaiting goTo would freeze the truck
      // and shift the three-second overview-camera deadline.
      this.previousFrameTime = null;
      this.status.set('driving');
      this.message.set(
        options.keepCurrentCamera
          ? 'Fire truck is driving. Camera stays on the burning QTSC 1 facade.'
          : 'Fire truck is driving. Campus overview camera will move in 3 seconds.',
      );
      this.zone.runOutsideAngular(() => this.animate(token));

      if (!options.keepCurrentCamera) {
        this.scheduleOverviewCamera(token);
      }
    } catch (error) {
      if (!this.isCurrent(token)) return;
      // ArcGIS sometimes rejects with an object that isn't instanceof Error.
      // Keep its diagnostic name/details instead of generic "could not start".
      console.error('[QTSC Fire Truck] GLB/SceneView startup failed:', error);
      this.releaseRenderResources();
      this.fail(this.describeError(error));
    }
  }

  /** Current interpolated WGS84 location of the moving fire-truck model. */
  currentCoordinates(): { longitude: number; latitude: number } | null {
    const route = this.assets?.route;
    if (!route || !this.graphic || this.status() === 'idle' || this.status() === 'error')
      return null;
    // Read travelledMeters() so Angular OnPush updates the coordinate chip while driving.
    const [longitude, latitude] = sampleFireTruckRoute(route, this.travelledMeters());
    return { longitude, latitude };
  }

  /**
   * Manual Focus button: re-center on the vehicle's CURRENT position.
   * Cancel the pending automatic overview so manual navigation wins.
   */
  async focusOnTruck(): Promise<void> {
    const route = this.assets?.route;
    if (!route || !this.view || this.view.destroyed || !this.graphic) return;
    this.clearOverviewCameraTimer();
    const current = sampleFireTruckRoute(route, this.travelledMeters());
    await this.focusCameraOnTruckIfPossible(this.generation, current);
  }

  /**
   * Schedule exactly ONE cinematic camera move 3 seconds after the truck is on
   * the SceneView. This timer does not pause the truck animation or its GLB.
   */
  private scheduleOverviewCamera(token: number): void {
    this.clearOverviewCameraTimer();
    this.overviewCameraTimer = setTimeout(() => {
      this.overviewCameraTimer = null;
      if (!this.isCurrent(token) || !this.graphic) return;
      void this.focusOverviewCameraIfPossible(token);
    }, CONFIG.overviewCameraDelayMs);
  }

  /** Smooth acceleration/deceleration; no sudden stop at the end of a goTo. */
  private readonly cameraEase = (t: number): number => {
    const x = Math.max(0, Math.min(1, t));
    return x * x * (3 - 2 * x);
  };

  /** Camera-wide preset based on the supplied QTSC screenshot, NOT a vehicle follow camera. */
  private async focusOverviewCameraIfPossible(token: number): Promise<void> {
    const view = this.view;
    if (!view || view.destroyed || !this.isCurrent(token)) return;
    const sequence = ++this.cameraFocusSequence;
    try {
      // Use the absolute camera exported by the editor rather than target/scale.
      // Target/scale cannot reproduce the exact observer position and FOV.
      const [{ default: CameraClass }, { default: PointClass }] = await Promise.all([
        import('@arcgis/core/Camera.js'),
        import('@arcgis/core/geometry/Point.js'),
      ]);
      if (!this.isCurrent(token) || view.destroyed || sequence !== this.cameraFocusSequence) return;

      const preset = this.truckCameraSettings.camera();
      const camera = new CameraClass({
        position: new PointClass({
          longitude: preset.longitude,
          latitude: preset.latitude,
          z: preset.z,
          spatialReference: { wkid: 4326 },
        }),
        heading: preset.heading,
        tilt: preset.tilt,
        fov: preset.fov,
      });
      this.hasCameraControl = true;
      await view.goTo(camera, {
        duration: CONFIG.overviewCameraDurationMs,
        easing: this.cameraEase,
      });
      if (this.isCurrent(token)) {
        this.message.set('Fire truck is driving. Camera shows the QTSC campus overview.');
      }
    } catch (error) {
      if (this.isCurrent(token) && !(error instanceof Error && error.name === 'AbortError')) {
        console.warn('[QTSC Fire Truck] Overview camera skipped:', this.describeError(error));
      }
    } finally {
      if (this.isCurrent(token) && sequence === this.cameraFocusSequence) {
        this.hasCameraControl = false;
      }
    }
  }

  private clearOverviewCameraTimer(): void {
    if (this.overviewCameraTimer !== null) {
      clearTimeout(this.overviewCameraTimer);
      this.overviewCameraTimer = null;
    }
  }

  /**
   * Khi xe DEN DICH: dung camera tuyet doi (longitude/latitude/z/heading/tilt/fov).
   * Nhan nut Focus Fire Truck: van theo toa do HIEN TAI cua xe nhu truoc.
   * Khong can thiep model GLB, lo trinh, lua, hay camera luc xe xuat hien.
   */
  private async focusCameraOnTruckIfPossible(
    token: number,
    coordinate: Coordinate,
    mode: 'manual' | 'arrival' = 'manual',
  ): Promise<void> {
    const view = this.view;
    if (!view || view.destroyed || !this.isCurrent(token)) return;
    const cameraFocusSequence = ++this.cameraFocusSequence;
    const atDestination = mode === 'arrival';
    try {
      if (atDestination) {
        // Camera da hieu chinh trong Editor. Khong dung target/scale vi se
        // lam sai vi tri nguoi quan sat va khong giu duoc FOV.
        const [{ default: CameraClass }, { default: PointClass }] = await Promise.all([
          import('@arcgis/core/Camera.js'),
          import('@arcgis/core/geometry/Point.js'),
        ]);
        if (
          !this.isCurrent(token) ||
          view.destroyed ||
          cameraFocusSequence !== this.cameraFocusSequence
        )
          return;

        const preset = CONFIG.arrivalCalibratedCamera;
        const camera = new CameraClass({
          position: new PointClass({
            longitude: preset.longitude,
            latitude: preset.latitude,
            z: preset.z,
            spatialReference: { wkid: 4326 },
          }),
          heading: preset.heading,
          tilt: preset.tilt,
          fov: preset.fov,
        });
        this.hasCameraControl = true;
        await view.goTo(camera, {
          duration: CONFIG.arrivalCameraDurationMs,
          easing: this.cameraEase,
        });
        if (
          this.isCurrent(token) &&
          cameraFocusSequence === this.cameraFocusSequence &&
          this.status() === 'completed'
        ) {
          this.message.set(
            'Fire truck arrived at the final GeoJSON waypoint. Arrival camera active.',
          );
        }
      } else {
        // Manual Focus continues to use the current truck coordinates.
        const target = this.createPoint(coordinate);
        this.hasCameraControl = true;
        await view.goTo(
          {
            target,
            scale: CONFIG.focusScale,
            heading: CONFIG.focusHeadingDegrees,
            tilt: CONFIG.focusTiltDegrees,
          },
          {
            duration: CONFIG.cameraIntroDurationMs,
            easing: this.cameraEase,
          },
        );
      }
    } catch (error) {
      if (!this.isCurrent(token)) return;
      if (!(error instanceof Error && error.name === 'AbortError')) {
        console.warn('[QTSC Fire Truck] Camera focus skipped:', this.describeError(error));
      }
    } finally {
      if (token === this.generation && cameraFocusSequence === this.cameraFocusSequence) {
        this.hasCameraControl = false;
      }
    }
  }

  private describeError(error: unknown): string {
    if (error instanceof Error) return `${error.name}: ${error.message}`;
    if (error && typeof error === 'object') {
      const record = error as { name?: unknown; message?: unknown; details?: unknown };
      const name = typeof record.name === 'string' ? record.name : 'ArcGIS Error';
      const message = typeof record.message === 'string' ? record.message : '';
      if (message) return `${name}: ${message}`;
      if (record.details !== undefined) {
        try {
          return `${name}: ${JSON.stringify(record.details)}`;
        } catch {
          /* circular object */
        }
      }
    }
    return String(error);
  }

  /** Stop and dispose every temporary vehicle resource. Flood service restores the camera. */
  stop(): void {
    ++this.generation; // Invalidates pending module imports and pending goTo calls.
    ++this.cameraFocusSequence;
    this.clearOverviewCameraTimer();
    if (this.rafId !== null) cancelAnimationFrame(this.rafId);
    this.rafId = null;
    this.previousFrameTime = null;
    this.onArrived = null;
    this.releaseRenderResources();
    this.status.set('idle');
    this.progressPercent.set(0);
    this.travelledMeters.set(0);
    this.routeLengthMeters.set(0);
    this.errorMessage.set('');
    this.message.set('Fire truck stopped. Temporary model removed.');
  }

  private animate(token: number): void {
    const step = (time: number): void => {
      if (!this.isCurrent(token) || this.status() !== 'driving') return;
      const route = this.assets?.route;
      if (!route || !this.graphic) return;
      const dt =
        this.previousFrameTime === null ? 0 : Math.min(0.1, (time - this.previousFrameTime) / 1000);
      this.previousFrameTime = time;
      const distance = Math.min(
        route.lengthMeters,
        this.travelledMeters() + (dt * this.speedKmH()) / 3.6,
      );
      this.travelledMeters.set(distance);
      this.progressPercent.set(Math.min(100, Math.round((100 * distance) / route.lengthMeters)));

      const position = sampleFireTruckRoute(route, distance);
      const heading = headingForFireTruck(route, distance);
      this.graphic.geometry = this.createPoint(position);
      this.updateHeading(normalizeHeadingDegrees(heading + CONFIG.headingOffsetDegrees));

      if (distance >= route.lengthMeters) {
        // Fire ONLY when animation actually reaches the LAST point of the
        // GeoJSON LineString, not after a fixed delay or an estimated ETA.
        this.rafId = null;
        this.clearOverviewCameraTimer();
        const destination = route.points[route.points.length - 1];
        this.graphic.geometry = this.createPoint(destination);
        this.travelledMeters.set(route.lengthMeters);
        this.progressPercent.set(100);
        this.status.set('completed');
        this.message.set('Fire truck reached the final GeoJSON waypoint. Moving camera closer...');

        // Keep the Flood scenario's completed phase/annotation behavior.
        const onArrived = this.onArrived;
        this.onArrived = null;
        try {
          onArrived?.();
        } catch (error) {
          console.warn('[QTSC Fire Truck] Arrival callback failed:', this.describeError(error));
        }

        // Do not move the camera after Stop/Restore or if the scene was replaced.
        // Keep the truck parked at the endpoint and the fire effect running.
        if (this.isCurrent(token) && this.graphic && this.status() === 'completed') {
          void this.focusCameraOnTruckIfPossible(token, destination, 'arrival');
        }
        return; // One arrival focus only; no reversing or endless follow loop.
      }
      this.rafId = requestAnimationFrame(step);
    };
    this.rafId = requestAnimationFrame(step);
  }

  /** Construct an AUTOCASTABLE symbol; no separately loaded PointSymbol3D instance. */
  private createTruckSymbol(modelHref: string, heading: number): PointSymbol3D {
    return {
      type: 'point-3d',
      symbolLayers: [
        {
          type: 'object',
          resource: { href: modelHref },
          width: CONFIG.vehicleWidthMeters,
          height: CONFIG.vehicleHeightMeters,
          depth: CONFIG.vehicleLengthMeters,
          anchor: 'bottom',
          heading,
          castShadows: true,
        },
      ],
    } as unknown as PointSymbol3D;
  }

  private updateHeading(degrees: number): void {
    const graphic = this.graphic;
    const asset = this.assets;
    if (!graphic?.symbol || !asset) return;
    const angularDiff = Math.abs(((degrees - this.currentHeading + 540) % 360) - 180);
    if (angularDiff < CONFIG.headingRefreshThresholdDegrees) return;
    // Reassign an ArcGIS-autocast JSON object instead of cloning a symbol
    // from a possibly different instance of the SDK (Vite cached deps).
    graphic.symbol = this.createTruckSymbol(asset.glbUrl, degrees);
    this.currentHeading = degrees;
  }

  private createPoint(coordinate: Coordinate): Point {
    const PointClass = this.pointClass;
    if (!PointClass) throw new Error('ArcGIS Point class has not loaded.');
    return new PointClass({
      longitude: coordinate[0],
      latitude: coordinate[1],
      z: 0,
      spatialReference: { wkid: 4326 },
    });
  }

  private assertValidGlb(bytes: ArrayBuffer): void {
    if (bytes.byteLength < 12) throw new Error('Fire truck GLB file is empty.');
    const h = new DataView(bytes);
    if (
      h.getUint32(0, true) !== 0x46546c67 ||
      h.getUint32(4, true) !== 2 ||
      h.getUint32(8, true) !== bytes.byteLength
    ) {
      throw new Error('Fire truck asset is not a valid GLB 2.0 binary.');
    }
  }

  private isCurrent(token: number): boolean {
    return token === this.generation && !!this.view && !this.view.destroyed;
  }

  private releaseRenderResources(): void {
    // Stop only an in-progress automatic/manual vehicle focus before restore.
    if (this.hasCameraControl && this.view && !this.view.destroyed) {
      this.view.animation?.stop();
    }
    this.hasCameraControl = false;
    if (this.layer) {
      this.layer.removeAll();
      const scene = this.map.getScene();
      if (scene?.layers.includes(this.layer)) scene.remove(this.layer);
      this.layer.destroy();
    }
    this.graphic = null;
    this.layer = null;
    this.view = null;
    this.pointClass = null;
  }

  private fail(message: string): void {
    this.status.set('error');
    this.errorMessage.set(message);
    this.message.set('Fire truck failed: ' + message);
    console.error('[QTSC Fire Truck]', message);
  }
}
