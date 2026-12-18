import { Injectable, computed, inject, signal } from '@angular/core';
import type Graphic from '@arcgis/core/Graphic.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type PointSymbol3D from '@arcgis/core/symbols/PointSymbol3D.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import type WebScene from '@arcgis/core/WebScene.js';

import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { ScenarioAlertService } from '@features/dashboard/services/scenario-alert.service';
import { BUILDING_FIRE_CONFIG } from '@features/scenarios/flood/config/building-fire.config';
import { FireCameraSettingsService, type FireCameraSettings } from './fire-camera-settings.service';
import { AnimatedFireSmokeOverlayService } from '@features/scenarios/flood/services/animated-fire-smoke-overlay.service';
import { FireTruckScenarioService } from '@features/scenarios/fire-truck/services/fire-truck-scenario.service';
import { FLOOD_RISE_CONFIG } from '@features/scenarios/flood/config/flood-rise.config';
import {
  FLOOD_SCENARIO_CONFIG,
  type FloodLocation,
} from '@features/scenarios/flood/config/flood-scenario.config';
import type { WeatherMode } from '@features/weather/models/weather.model';
import { WeatherVisualizationService } from '@features/weather/services/weather-visualization.service';

export type FloodScenarioPhase =
  | 'idle'
  | 'starting'
  | 'raining'
  | 'rising'
  | 'flooding'
  | 'burning'
  | 'dispatching'
  | 'driving'
  | 'completed';
export type ScenarioPreview = 'rain' | 'rise' | 'flood' | 'dispatch' | 'drive';
export type FloodAssetStatus = 'unchecked' | 'checking' | 'ready' | 'failed';

interface MapSnapshot {
  view: SceneView;
  scene: WebScene;
  camera: SceneView['camera'];
  environment: ReturnType<SceneView['environment']['clone']>;
  weatherMode: WeatherMode;
}

interface RisingPuddle {
  area: FloodLocation;
  graphic: Graphic;
  startedAt: number;
  lastRenderedAt: number;
}

interface ScenarioAssets {
  floodUrl: string;
  fireSmokeUrl: string;
}

@Injectable({ providedIn: 'root' })
export class FloodScenarioService {
  private readonly map = inject(ArcgisMapService);
  private readonly incidents = inject(ScenarioAlertService);
  private readonly weather = inject(WeatherVisualizationService);
  /** Reuse the project's existing fire-truck service/config/GeoJSON/GLB and overview camera. */
  readonly fireTruck = inject(FireTruckScenarioService);
  private readonly animatedFire = inject(AnimatedFireSmokeOverlayService);
  /** Independent RenderNode/mixer for the second flame; both share the same GLB asset. */
  private readonly secondaryAnimatedFire = new AnimatedFireSmokeOverlayService();
  private readonly fireSettings = inject(FireCameraSettingsService);

  readonly phase = signal<FloodScenarioPhase>('idle');
  readonly revealedCount = signal(0);
  readonly risingCount = signal(0);
  readonly floodProgressPercent = signal(0);
  readonly assetStatus = signal<FloodAssetStatus>('unchecked');
  readonly debugMarkersEnabled = signal(false);
  readonly message = signal('Press Start to play the Rain → Flood → Fire → Fire Truck scenario.');
  readonly errorMessage = signal('');
  readonly assetUrl = signal('');

  readonly fireActive = signal(false);
  /** True while a Quick Tool fire/truck preview is running, even if its panel is closed. */
  readonly hasQuickPreview = computed(
    () => this.previewMode() !== null || (this.phase() === 'idle' && this.animatedFire.isActive()),
  );
  readonly truckStatus = computed(() => this.fireTruck.status());
  readonly truckDistanceMeters = computed(() => this.fireTruck.travelledMeters());
  readonly truckTotalDistanceMeters = computed(() => this.fireTruck.routeLengthMeters());
  readonly truckProgressPercent = computed(() => this.fireTruck.progressPercent());
  readonly truckSpeedKmH = computed(() => this.fireTruck.speedKmH());

  readonly floodLocations = signal<FloodLocation[]>(
    FLOOD_SCENARIO_CONFIG.locations.map((area) => ({ ...area })),
  );
  readonly riseDurationMs = signal<number>(FLOOD_RISE_CONFIG.riseDurationMs);
  readonly totalFloodAreas = FLOOD_SCENARIO_CONFIG.locations.length;
  readonly rainDelaySeconds = FLOOD_SCENARIO_CONFIG.rainBeforeFloodMs / 1000;
  get riseDurationSeconds(): number {
    return this.riseDurationMs() / 1000;
  }

  private waterLayer: GraphicsLayer | null = null;
  private snapshot: MapSnapshot | null = null;
  private debugMarkers: Graphic[] = [];
  private readonly activeRises = new Map<number, RisingPuddle>();
  private assets: ScenarioAssets | null = null;

  private floodAnimationFrame: number | null = null;
  private timers: ReturnType<typeof setTimeout>[] = [];
  private requestAbort: AbortController | null = null;
  private focusRequested = false;
  private generation = 0;
  private fireSequenceScheduled = false;

  readonly previewMode = signal<ScenarioPreview | null>(null);
  private previewRiseMs: number | null = null;

  async startPreview(mode: ScenarioPreview, riseMs = 6500): Promise<void> {
    if (this.phase() !== 'idle' && !this.previewMode()) return;
    this.stop();
    await this.start(mode, riseMs);
  }

  stopPreview(): void {
    if (this.previewMode()) {
      this.stop();
      return;
    }
    // Standalone Fire & Camera preview does not create a flood snapshot. Only stop
    // it while the full Flood/Fire scenario is idle.
    if (this.phase() !== 'idle') return;
    this.animatedFire.stop();
    this.secondaryAnimatedFire.stop();
    this.fireActive.set(false);
    this.incidents.reset();
    this.message.set('Fire preview stopped. The original map view is unchanged.');
  }

  /** Persistent map-level action so a preview can be stopped after its editor is closed. */
  stopQuickPreview(): void {
    if (this.previewMode()) {
      this.stop(); // Restores the exact camera/environment snapshot captured at Preview.
      return;
    }
    if (this.phase() !== 'idle') return;
    this.animatedFire.stop();
    this.secondaryAnimatedFire.stop();
    this.fireActive.set(false);
    this.incidents.reset();
    this.message.set('Fire preview stopped. The original map view is unchanged.');
  }

  async start(preview: ScenarioPreview | null = null, riseMs = 6500): Promise<void> {
    if (this.previewMode()) this.stop();
    if (
      ['starting', 'raining', 'rising', 'flooding', 'burning', 'dispatching', 'driving'].includes(
        this.phase(),
      )
    ) {
      return;
    }

    const view = this.map.getView();
    const scene = this.map.getScene();
    if (!view || !scene || view.destroyed) {
      this.errorMessage.set('SceneView is not ready. Wait until the QTSC map loads.');
      return;
    }

    this.stop();
    this.previewMode.set(preview);
    this.previewRiseMs = preview === 'rise' ? Math.max(100, Math.min(60000, riseMs)) : null;
    const generation = ++this.generation;
    this.snapshot = {
      view,
      scene,
      camera: view.camera.clone(),
      environment: view.environment.clone(),
      weatherMode: this.weather.mode(),
    };

    this.phase.set('starting');
    this.errorMessage.set('');
    this.assetStatus.set('checking');
    this.message.set('Checking flood, combined fire/smoke, and fire-truck assets...');

    const abort = new AbortController();
    this.requestAbort = abort;

    try {
      if (preview === 'rain') {
        this.weather.setMode('rainy');
        this.phase.set('raining');
        this.message.set('Rain preview — Stop to restore weather.');
        return;
      }
      if (preview === 'dispatch') {
        await this.fireTruck.prepareAssets(abort.signal);
        if (!this.isCurrentRun(generation)) return;
        this.phase.set('dispatching');
        await this.fireTruck.start(
          () => {
            if (!this.isCurrentRun(generation)) return;
            this.phase.set('completed');
            this.message.set('Truck preview arrived.');
          },
          { keepCurrentCamera: true, stationary: true },
        );
        if (!this.isCurrentRun(generation)) return;
        if (this.fireTruck.status() === 'error') throw new Error(this.fireTruck.errorMessage());
        this.message.set('Truck spawned at route start.');
        return;
      }

      if (preview === 'drive') {
        // Match the main Fire -> Fire Truck scenario sequence exactly:
        // 1) ignite only the primary fire now;
        // 2) dispatch the truck after truckStartDelayAfterFireMs;
        // 3) ignite the secondary fire after the truck has been driving for
        //    cloudyWeatherDelayAfterTruckMs (5 seconds by default);
        // 4) extinguish both fires five seconds after the truck arrives.
        const [fireSmokeUrl] = await Promise.all([
          this.verifyGlbAsset(
            BUILDING_FIRE_CONFIG.modelPath,
            abort.signal,
            'Building fire/smoke',
          ),
          this.fireTruck.prepareAssets(abort.signal),
        ]);
        if (!this.isCurrentRun(generation)) return;

        this.assets = { floodUrl: '', fireSmokeUrl };
        this.assetUrl.set(fireSmokeUrl);
        this.assetStatus.set('ready');
        this.message.set('Starting the primary building fire. Fire truck dispatch is scheduled.');
        await this.startBuildingFire(generation);
        return;
      }
      const assets = preview
        ? {
            floodUrl: await this.verifyGlbAsset(
              FLOOD_SCENARIO_CONFIG.modelPath,
              abort.signal,
              'Flood water',
            ),
            fireSmokeUrl: '',
          }
        : await this.verifyAssets(abort.signal);
      if (!this.isCurrentRun(generation)) return;
      this.assets = assets;
      this.assetUrl.set(assets.floodUrl);
      this.assetStatus.set('ready');

      if (!preview) await this.fireTruck.prepareAssets(abort.signal);
      if (!this.isCurrentRun(generation)) return;

      const [{ default: GraphicsLayerClass }] = await Promise.all([
        import('@arcgis/core/layers/GraphicsLayer.js'),
      ]);
      if (!this.isCurrentRun(generation)) return;

      this.waterLayer = new GraphicsLayerClass({
        id: 'scenario-flood-water-temporary',
        title: 'Temporary Flood Water Visual',
        listMode: 'hide',
        visible: true,
        opacity: 1,
        elevationInfo: {
          mode: FLOOD_SCENARIO_CONFIG.elevationMode,
          offset: FLOOD_SCENARIO_CONFIG.groundOffsetMeters,
        },
      });

      scene.add(this.waterLayer);
      await view.whenLayerView(this.waterLayer);
      if (!this.isCurrentRun(generation)) return;

      await this.prepareFloodScenario(generation, assets.floodUrl);
    } catch (error) {
      if (!this.isCurrentRun(generation)) return;
      console.error('[QTSC Scenario] Failed to start scenario:', error);
      const reason = error instanceof Error ? error.message : String(error);
      this.stop();
      this.assetStatus.set('failed');
      this.errorMessage.set(reason);
      this.message.set('Scenario could not start. The original map has been restored.');
    } finally {
      if (this.requestAbort === abort) this.requestAbort = null;
    }
  }

  /** Build a second fixed rooftop flame from the editor settings. East/north offsets
   * are converted to WGS84 once; subsequent animation changes only visual intensity. */
  private secondaryFirePlacement(fire: FireCameraSettings = this.fireSettings.settings()) {
    const latRad = (fire.latitude * Math.PI) / 180;
    const metersPerLat = 111132.92 - 559.82 * Math.cos(2 * latRad) + 1.175 * Math.cos(4 * latRad);
    const metersPerLon = 111412.84 * Math.cos(latRad) - 93.5 * Math.cos(3 * latRad);
    const scale = fire.secondarySizeMultiplier;
    return {
      longitude: fire.longitude + fire.secondaryOffsetEastMeters / Math.max(0.001, metersPerLon),
      latitude: fire.latitude + fire.secondaryOffsetNorthMeters / metersPerLat,
      markerOffsetMeters: fire.markerOffsetMeters,
      roofHeightAboveGroundMeters: fire.roofHeightAboveGroundMeters,
      roofOffsetMeters: fire.roofOffsetMeters,
      widthMeters: fire.widthMeters * scale,
      depthMeters: fire.depthMeters * scale,
      heightMeters: fire.heightMeters * scale,
      headingDegrees: fire.headingDegrees,
      growthDurationMs: fire.growthDurationMs,
      initialIntensity: fire.initialIntensity,
      peakIntensity: fire.peakIntensity,
      flickerAmount: fire.flickerAmount,
    };
  }

  /** Editor preview/apply hooks for the additional flame. */
  async previewSecondaryFire(
    settings: FireCameraSettings = this.fireSettings.settings(),
  ): Promise<void> {
    const view = this.map.getView();
    if (!view || view.destroyed) throw new Error('SceneView is not ready.');
    await this.secondaryAnimatedFire.start(
      view,
      new URL(BUILDING_FIRE_CONFIG.modelPath, document.baseURI).href,
      this.secondaryFirePlacement(settings),
      { showMarker: false },
    );
  }

  async applySecondaryFireSettings(
    settings: FireCameraSettings = this.fireSettings.settings(),
  ): Promise<void> {
    if (!this.secondaryAnimatedFire.isActive()) return;
    await this.secondaryAnimatedFire.updatePlacement(this.secondaryFirePlacement(settings));
  }

  stopSecondaryFirePreview(): void {
    this.secondaryAnimatedFire.stop();
  }

  /** Quick Tool may relocate an existing fire without restarting the scenario. */
  updateLiveFireLocation(longitude: number, latitude: number): void {
    if (!this.fireActive()) return;
    this.incidents.updateCoordinates('FIRE-B084', { longitude, latitude });
  }

  setTruckSpeed(speedKmH: number): void {
    this.fireTruck.setSpeed(speedKmH);
  }

  private async prepareFloodScenario(generation: number, modelHref: string): Promise<void> {
    // IMPORTANT: avoid lazy-loading separate PointSymbol3D classes with Vite.
    // Graphic.symbol will autocast plain 3D-symbol configuration objects using
    // the same ArcGIS runtime as the Graphic itself.
    const [{ default: GraphicClass }, { default: PointClass }] = await Promise.all([
      import('@arcgis/core/Graphic.js'),
      import('@arcgis/core/geometry/Point.js'),
    ]);
    if (!this.isCurrentRun(generation) || !this.waterLayer) return;

    const buildRiseSymbol = (area: FloodLocation, progress: number): PointSymbol3D => {
      const t = Math.max(0, Math.min(1, progress));
      const eased = t * t * (3 - 2 * t);
      const footprint =
        FLOOD_RISE_CONFIG.initialFootprintRatio +
        (1 - FLOOD_RISE_CONFIG.initialFootprintRatio) * eased;
      const height =
        FLOOD_RISE_CONFIG.initialWaterHeightMeters +
        (FLOOD_SCENARIO_CONFIG.waterHeightMeters - FLOOD_RISE_CONFIG.initialWaterHeightMeters) *
          eased;
      // ArcGIS autocasting: type = 'point-3d' + symbol layer type = 'object'.
      // NEVER pass a 'new PointSymbol3DClass(...)' instance across a cached
      // Vite module boundary: duplicate class identities cause Accessor#set errors.
      return {
        type: 'point-3d',
        symbolLayers: [
          {
            type: 'object',
            resource: { href: modelHref },
            width: Math.max(0.1, area.widthMeters * footprint),
            depth: Math.max(0.1, area.depthMeters * footprint),
            height: Math.max(0.02, height),
            anchor: 'bottom',
            heading: area.headingDegrees,
            castShadows: false,
          },
        ],
      } as unknown as PointSymbol3D;
    };

    this.debugMarkers = [];
    const waterGraphics: Graphic[] = [];
    for (const area of this.floodLocations()) {
      const geometry = new PointClass({
        longitude: area.longitude,
        latitude: area.latitude,
        z: 0,
        spatialReference: { wkid: 4326 },
      });
      waterGraphics.push(
        new GraphicClass({
          geometry,
          symbol: buildRiseSymbol(area, 0),
          attributes: { id: area.id, name: area.label, type: 'scenario-flood-water' },
        }),
      );
      this.debugMarkers.push(
        new GraphicClass({
          geometry: geometry.clone(),
          symbol: {
            type: 'point-3d',
            symbolLayers: [
              {
                type: 'object',
                resource: { primitive: 'cylinder' },
                material: { color: '#ff9e19' },
                width: 2.5,
                depth: 2.5,
                height: 12,
                anchor: 'bottom',
                castShadows: false,
              },
            ],
          } as unknown as PointSymbol3D,
          attributes: { id: `${area.id}-debug`, type: 'scenario-flood-marker' },
        }),
      );
    }

    const preview = this.previewMode();
    if (preview === 'flood') {
      waterGraphics.forEach((graphic, index) => {
        graphic.symbol = buildRiseSymbol(this.floodLocations()[index], 1);
      });
      this.waterLayer.addMany(waterGraphics);
      this.revealedCount.set(waterGraphics.length);
      this.floodProgressPercent.set(100);
      this.phase.set('flooding');
      this.message.set('Full-size flood preview.');
      return;
    }
    if (!preview) this.weather.setMode('rainy');
    this.phase.set(preview ? 'rising' : 'raining');
    this.message.set('Rain started. Water will appear after the configured delay.');

    waterGraphics.forEach((graphic, index) => {
      const delay =
        (preview ? 0 : FLOOD_SCENARIO_CONFIG.rainBeforeFloodMs) +
        index * FLOOD_SCENARIO_CONFIG.floodStepMs;
      this.schedule(() => {
        if (!this.isCurrentRun(generation) || !this.waterLayer) return;
        const area = this.floodLocations()[index];
        graphic.symbol = buildRiseSymbol(area, 0);
        this.waterLayer.add(graphic);
        this.incidents.report({
          id: area.id,
          category: 'flood',
          severity: 'warning',
          status: 'active',
          title: `Flood detected · ${area.id}`,
          location: area.label,
          detail: 'Water levels are rising in the simulation; this is not live sensor data.',
          coordinates: { longitude: area.longitude, latitude: area.latitude },
          simulatedWaterDepthMeters: 0,
          targetWaterDepthMeters: area.simulatedDepthMeters,
          footprint: { widthMeters: area.widthMeters, lengthMeters: area.depthMeters },
        });
        this.activeRises.set(index, {
          area,
          graphic,
          startedAt: performance.now(),
          lastRenderedAt: -Infinity,
        });
        this.risingCount.set(this.activeRises.size);
        this.phase.set('rising');
        this.message.set(
          `Rain is continuing; GLB water is rising at ${this.activeRises.size} location(s)...`,
        );
        if (index === 0 && FLOOD_SCENARIO_CONFIG.autoFocusFirstFlood) {
          void this.focusOnFlood();
        }
        this.ensureRiseAnimation(generation, buildRiseSymbol);
      }, delay);
    });
  }

  private ensureRiseAnimation(
    generation: number,
    buildRiseSymbol: (area: FloodLocation, progress: number) => PointSymbol3D,
  ): void {
    if (this.floodAnimationFrame !== null) return;

    const frame = (now: number): void => {
      this.floodAnimationFrame = null;
      const layer = this.waterLayer;
      if (!this.isCurrentRun(generation) || !layer) return;

      let partialProgress = 0;
      for (const [index, growing] of this.activeRises) {
        const progress = Math.min(
          1,
          Math.max(
            0,
            (now - growing.startedAt) / Math.max(100, this.previewRiseMs ?? this.riseDurationMs()),
          ),
        );

        if (progress >= 1) {
          growing.graphic.symbol = buildRiseSymbol(growing.area, 1);
          if (this.debugMarkersEnabled()) layer.add(this.debugMarkers[index]);
          this.activeRises.delete(index);
          this.incidents.update(growing.area.id, {
            simulatedWaterDepthMeters: growing.area.simulatedDepthMeters,
            detail: 'The simulated target water level has been reached.',
          });
          this.revealedCount.update((value) => value + 1);
        } else {
          partialProgress += progress;
          if (now - growing.lastRenderedAt >= FLOOD_RISE_CONFIG.frameIntervalMs) {
            growing.graphic.symbol = buildRiseSymbol(growing.area, progress);
            growing.lastRenderedAt = now;
            const eased = progress * progress * (3 - 2 * progress);
            this.incidents.update(growing.area.id, {
              simulatedWaterDepthMeters:
                Math.round(growing.area.simulatedDepthMeters * eased * 100) / 100,
            });
          }
        }
      }

      this.risingCount.set(this.activeRises.size);
      const finished = this.revealedCount();
      this.floodProgressPercent.set(
        Math.round((100 * (finished + partialProgress)) / Math.max(1, this.totalFloodAreas)),
      );

      if (finished === this.totalFloodAreas && !this.fireSequenceScheduled) {
        this.fireSequenceScheduled = true;
        this.phase.set('flooding');
        this.floodProgressPercent.set(100);
        this.message.set(
          `All ${this.totalFloodAreas} flood GLBs reached full size. Building fire starts next...`,
        );
        if (this.previewMode()) {
          this.message.set('Water rise preview complete. Stop to restore map.');
          return;
        }
        this.schedule(() => {
          if (this.isCurrentRun(generation)) void this.startBuildingFire(generation);
        }, BUILDING_FIRE_CONFIG.fireStartDelayAfterFloodMs);
      } else if (this.activeRises.size > 0) {
        this.phase.set(finished > 0 ? 'flooding' : 'rising');
        this.message.set(
          `GLB water rising at ${this.activeRises.size} area(s); full-size: ${finished}/${this.totalFloodAreas}.`,
        );
      } else if (finished > 0) {
        this.phase.set('flooding');
      }

      if (this.activeRises.size > 0) {
        this.floodAnimationFrame = requestAnimationFrame(frame);
      }
    };

    this.floodAnimationFrame = requestAnimationFrame(frame);
  }

  /** Spawn one world-anchored Fire_Smoke.glb RenderNode after all floods rise.
   * Editor preview uses the same service: no DOM billboard or separate GLB path. */
  private async startBuildingFire(generation: number): Promise<void> {
    if (!this.isCurrentRun(generation) || !this.assets) return;
    const snapshot = this.snapshot;
    if (!snapshot || snapshot.view.destroyed) return;

    const fire = this.fireSettings.settings();
    const [lon, lat] = [fire.longitude, fire.latitude];

    try {
      await this.animatedFire.start(snapshot.view, this.assets.fireSmokeUrl, {
        longitude: lon,
        latitude: lat,
        markerOffsetMeters: fire.markerOffsetMeters,
        roofHeightAboveGroundMeters: fire.roofHeightAboveGroundMeters,
        roofOffsetMeters: fire.roofOffsetMeters,
        widthMeters: fire.widthMeters,
        depthMeters: fire.depthMeters,
        heightMeters: fire.heightMeters,
        headingDegrees: fire.headingDegrees,
        growthDurationMs: fire.growthDurationMs,
        initialIntensity: fire.initialIntensity,
        peakIntensity: fire.peakIntensity,
        flickerAmount: fire.flickerAmount,
      });
    } catch (error) {
      if (!this.isCurrentRun(generation)) return;
      const reason = error instanceof Error ? error.message : String(error);
      this.errorMessage.set(`Animated Fire_Smoke.glb failed: ${reason}`);
      console.error('[QTSC Animated Fire] Could not play GLB animation:', error);
      return;
    }
    if (!this.isCurrentRun(generation)) return;

    this.incidents.report({
      id: 'FIRE-B084',
      category: 'fire',
      severity: 'critical',
      status: 'active',
      title: 'Fire alert · QTSC 1',
      location: BUILDING_FIRE_CONFIG.buildingLabel,
      coordinates: { longitude: fire.longitude, latitude: fire.latitude },
      fireLocations: [
        {
          id: 'primary',
          label: 'Initial fire point',
          state: 'burning',
          coordinates: { longitude: fire.longitude, latitude: fire.latitude },
        },
      ],
      detail: 'Fire_Smoke.glb is active in ArcGIS RenderNode 3D. Awaiting fire-truck dispatch.',
    });
    this.fireActive.set(true);
    this.phase.set('burning');
    this.message.set(
      `${BUILDING_FIRE_CONFIG.buildingLabel} is burning with the original GLB animation.`,
    );

    if (BUILDING_FIRE_CONFIG.autoFocusBuildingFire) {
      await this.focusOnBuildingFire().catch(() => undefined);
    }
    if (!this.isCurrentRun(generation)) return;

    this.message.set(
      `${BUILDING_FIRE_CONFIG.buildingLabel} is burning. Dispatching fire truck soon...`,
    );
    this.schedule(() => {
      if (this.isCurrentRun(generation)) void this.startFireTruck(generation);
    }, BUILDING_FIRE_CONFIG.truckStartDelayAfterFireMs);
  }

  /** Manual focus: after the truck appears, return to its CURRENT map position. */
  async focusOnFireTruck(): Promise<void> {
    await this.fireTruck.focusOnTruck();
  }

  /** Use the existing fire-truck route and GLB; overview camera 3 s after appearance. */
  private async startFireTruck(generation: number): Promise<void> {
    if (!this.isCurrentRun(generation)) return;
    this.phase.set('dispatching');
    this.message.set(
      'Fire truck appearing. Camera will change to the wide view after 3 seconds...',
    );

    await this.fireTruck.start(
      () => {
        if (!this.isCurrentRun(generation)) return;
        // Keep fire + smoke burning for 5 seconds AFTER the truck arrives.
        // This scheduled timeout is automatically cleared by Stop & Restore Map.
        this.incidents.update('TRUCK-01', {
          status: 'resolved',
          severity: 'success',
          title: 'Fire truck has arrived',
          detail: 'The truck is on scene. Fire suppression starts in five seconds.',
        });
        this.incidents.update('FIRE-B084', {
          status: 'responding',
          detail: 'The truck has arrived; preparing to suppress the fire.',
        });
        this.message.set('Fire truck reached QTSC 1. Fire suppression begins in 5 seconds...');
        this.schedule(() => {
          if (!this.isCurrentRun(generation)) return;
          this.incidents.update('FIRE-B084', { detail: 'Fire suppression animation is running.' });
          this.message.set('Fire truck is extinguishing the fire...');
          void Promise.all([
            this.animatedFire.extinguish(),
            this.secondaryAnimatedFire.extinguish(),
          ]).then(() => {
            if (!this.isCurrentRun(generation)) return;
            this.incidents.update('FIRE-B084', {
              status: 'resolved',
              severity: 'success',
              title: 'Fire extinguished · QTSC 1',
              detail: 'Fire suppression animation completed.',
              fireLocations: (
                this.incidents.incidents().find((item) => item.id === 'FIRE-B084')?.fireLocations ??
                []
              ).map((point) => ({ ...point, state: 'extinguished' as const })),
            });
            this.fireActive.set(false);
            this.phase.set('completed');
            this.message.set('Fire extinguished. Press Stop & Restore Map to reset the map.');
          });
        }, 5000);
      },
      { keepCurrentCamera: BUILDING_FIRE_CONFIG.keepFireCameraDuringTruck },
    );

    if (!this.isCurrentRun(generation)) return;
    if (this.fireTruck.status() === 'driving') {
      this.incidents.report({
        id: 'TRUCK-01',
        category: 'truck',
        severity: 'info',
        status: 'responding',
        title: 'Fire truck en route',
        location: BUILDING_FIRE_CONFIG.buildingLabel,
        coordinates: BUILDING_FIRE_CONFIG.rooftopCenter,
        detail: 'The vehicle has appeared and is moving along the simulated route.',
      });
      this.phase.set('driving');
      this.message.set(
        BUILDING_FIRE_CONFIG.keepFireCameraDuringTruck
          ? 'Fire truck is driving; camera stays on QTSC 1.'
          : 'Fire truck is driving; camera will pan to the QTSC overview after 3 seconds.',
      );

      // Start this countdown ONLY after the truck has actually begun moving.
      // schedule() registers the timeout in this.timers, so Stop & Restore Map
      // automatically cancels it. The generation guard also prevents an older
      // scenario run from changing the weather during a newer run.
      this.schedule(() => {
        if (!this.isCurrentRun(generation) || this.fireTruck.status() !== 'driving') return;
        const view = this.snapshot?.view;
        if (!view || view.destroyed || !this.assets?.fireSmokeUrl) return;

        this.weather.setMode('cloudy');
        const fire = this.fireSettings.settings();
        const spreadPlacement = this.secondaryFirePlacement(fire);
        if (!BUILDING_FIRE_CONFIG.secondaryFire.enabled) {
          this.message.set('Cloudy weather. The primary fire remains active until suppression.');
          return;
        }

        this.message.set('Fire truck is en route. Secondary rooftop fire is igniting...');
        void this.secondaryAnimatedFire
          .start(view, this.assets.fireSmokeUrl, spreadPlacement, { showMarker: false })
          .then(() => {
            if (!this.isCurrentRun(generation)) {
              this.secondaryAnimatedFire.stop();
              return;
            }
            const primaryCoordinates = this.incidents
              .incidents()
              .find((item) => item.id === 'FIRE-B084')?.coordinates;
            if (primaryCoordinates) {
              this.incidents.update('FIRE-B084', {
                detail: 'The primary fire has spread to a second rooftop position while the fire truck is responding.',
                fireLocations: [
                  {
                    id: 'primary',
                    label: 'Initial fire point',
                    state: 'burning',
                    coordinates: primaryCoordinates,
                  },
                  {
                    id: 'secondary' as const,
                    label: 'Fire spread point',
                    state: 'burning' as const,
                    coordinates: {
                      longitude: spreadPlacement.longitude,
                      latitude: spreadPlacement.latitude,
                    },
                  },
                ],
              });
            }
            this.message.set('Secondary rooftop fire is active. Fire truck is continuing to the incident.');
          })
          .catch((error) =>
            console.error('[QTSC Scenario] Could not start secondary fire:', error),
          );
      }, BUILDING_FIRE_CONFIG.cloudyWeatherDelayAfterTruckMs);
    } else if (this.fireTruck.status() === 'error') {
      this.errorMessage.set(this.fireTruck.errorMessage());
      this.message.set('The fire truck could not start.');
    }
  }

  stop(): void {
    this.previewMode.set(null);
    this.previewRiseMs = null;
    ++this.generation;
    this.requestAbort?.abort();
    this.requestAbort = null;
    for (const timer of this.timers) clearTimeout(timer);
    this.timers = [];
    if (this.floodAnimationFrame !== null) cancelAnimationFrame(this.floodAnimationFrame);
    this.floodAnimationFrame = null;
    this.activeRises.clear();
    this.fireSequenceScheduled = false;
    this.incidents.reset();

    // Stop the existing vehicle service first, before camera restoration.
    this.fireTruck.stop();
    this.animatedFire.stop();
    this.secondaryAnimatedFire.stop();
    const snapshot = this.snapshot;
    const layers = [this.waterLayer].filter(Boolean) as GraphicsLayer[];
    this.waterLayer = null;
    this.debugMarkers = [];

    for (const layer of layers) {
      layer.removeAll();
      const scene = snapshot?.scene ?? this.map.getScene();
      if (scene?.layers.includes(layer)) scene.remove(layer);
      layer.destroy();
    }

    if (snapshot) {
      this.weather.setMode(snapshot.weatherMode);
      const { view } = snapshot;
      if (!view.destroyed) {
        try {
          if (this.focusRequested) view.animation?.stop();
          view.camera = snapshot.camera.clone();
          const savedEnv = snapshot.environment;
          view.environment.weather = savedEnv.weather;
          view.environment.lighting = savedEnv.lighting;
          view.environment.atmosphereEnabled = savedEnv.atmosphereEnabled;
          view.environment.starsEnabled = savedEnv.starsEnabled;
          view.environment.background = savedEnv.background;
        } catch (error) {
          console.warn('[QTSC Scenario] Could not restore complete scene snapshot:', error);
        }
      }
    }

    this.focusRequested = false;
    this.snapshot = null;
    this.assets = null;
    this.revealedCount.set(0);
    this.risingCount.set(0);
    this.floodProgressPercent.set(0);
    this.debugMarkersEnabled.set(false);
    this.assetStatus.set('unchecked');
    this.assetUrl.set('');
    this.fireActive.set(false);
    this.phase.set('idle');
    this.errorMessage.set('');
    this.message.set('Stopped. Original camera, weather and map have been restored.');
  }

  destroy(): void {
    this.stop();
  }

  async focusOnFlood(): Promise<void> {
    const snapshot = this.snapshot;
    if (!snapshot || snapshot.view.destroyed || this.phase() === 'idle') return;
    const generation = this.generation;
    const area = this.floodLocations()[0];
    try {
      const { default: PointClass } = await import('@arcgis/core/geometry/Point.js');
      if (!this.isCurrentRun(generation)) return;
      const point = new PointClass({
        longitude: area.longitude,
        latitude: area.latitude,
        spatialReference: { wkid: 4326 },
      });
      this.focusRequested = true;
      await snapshot.view.goTo(
        { target: point, scale: FLOOD_SCENARIO_CONFIG.focusScale, heading: 25, tilt: 55 },
        { duration: 1400 },
      );
    } catch (error) {
      if (
        this.isCurrentRun(generation) &&
        !(error instanceof Error && error.name === 'AbortError')
      ) {
        console.warn('[QTSC Scenario] Focus flood failed:', error);
      }
    }
  }

  /**
   * Focus on the CENTER OF B084 (not the roof fire and smoke).
   * Use terrain Z when available; handle missing map/ground/Z safely.
   * Restore the previous camera on Stop & Restore Map.
   */
  async focusOnBuildingFire(): Promise<void> {
    const snapshot = this.snapshot;
    if (!snapshot || snapshot.view.destroyed || this.phase() === 'idle') return;

    const generation = this.generation;
    const view = snapshot.view;
    const saved = this.fireSettings.settings();
    try {
      this.focusRequested = true;
      const [{ default: CameraClass }, { default: PointClass }] = await Promise.all([
        import('@arcgis/core/Camera.js'),
        import('@arcgis/core/geometry/Point.js'),
      ]);
      if (!this.isCurrentRun(generation)) return;
      await view.goTo(
        new CameraClass({
          position: new PointClass({
            longitude: saved.cameraLongitude,
            latitude: saved.cameraLatitude,
            z: saved.cameraZ,
            spatialReference: { wkid: 4326 },
          }),
          heading: saved.cameraHeading,
          tilt: saved.cameraTilt,
          fov: saved.cameraFov,
        }),
        { duration: BUILDING_FIRE_CONFIG.focusDurationMs },
      );
      return;
    } catch (error) {
      if (this.isCurrentRun(generation))
        console.warn('[Fire Camera] Saved camera not available', error);
    }

    try {
      const { default: PointClass } = await import('@arcgis/core/geometry/Point.js');
      if (!this.isCurrentRun(generation)) return;

      const [focusLongitude, focusLatitude] = this.offsetMetersToLonLat(
        BUILDING_FIRE_CONFIG.rooftopCenter.longitude,
        BUILDING_FIRE_CONFIG.rooftopCenter.latitude,
        BUILDING_FIRE_CONFIG.focusTargetOffsetXMeters,
        BUILDING_FIRE_CONFIG.focusTargetOffsetYMeters,
      );

      // Read only the building XY; these are not the fire origin coordinates.
      const groundPoint = new PointClass({
        longitude: focusLongitude,
        latitude: focusLatitude,
        spatialReference: { wkid: 4326 },
      });

      // SceneView.map may be null during initialization or teardown.
      // Missing terrain elevation must not prevent camera focus.
      let groundZ = 0;
      const ground = view.map?.ground;
      if (ground) {
        try {
          const elevation = await ground.queryElevation(groundPoint);
          const sampledZ = elevation.geometry.z;
          if (typeof sampledZ === 'number' && Number.isFinite(sampledZ)) {
            groundZ = sampledZ;
          }
        } catch (error) {
          console.warn('[QTSC Scenario] Ground elevation unavailable, using Z=0:', error);
        }
      }

      if (!this.isCurrentRun(generation)) return;

      // The target is inside B084 rather than on the roof or within the fire/smoke.
      const target = groundPoint.clone();
      target.z = groundZ + BUILDING_FIRE_CONFIG.focusBuildingCenterHeightMeters;

      this.focusRequested = true;
      await view.goTo(
        {
          target,
          scale: BUILDING_FIRE_CONFIG.focusScale,
          heading: BUILDING_FIRE_CONFIG.focusHeading,
          tilt: BUILDING_FIRE_CONFIG.focusTilt,
        },
        { duration: BUILDING_FIRE_CONFIG.focusDurationMs },
      );
    } catch (error) {
      if (
        this.isCurrentRun(generation) &&
        !(error instanceof Error && error.name === 'AbortError')
      ) {
        console.warn('[QTSC Scenario] Focus B084 failed:', error);
      }
    }
  }

  toggleDebugMarkers(): void {
    const layer = this.waterLayer;
    if (!layer) return;
    const enabled = !this.debugMarkersEnabled();
    this.debugMarkersEnabled.set(enabled);
    for (const graphic of this.debugMarkers.slice(0, this.revealedCount())) {
      if (enabled && !layer.graphics.includes(graphic)) layer.add(graphic);
      if (!enabled && layer.graphics.includes(graphic)) layer.remove(graphic);
    }
  }

  /** Validate only flood GLB and the ONE combined fire + smoke GLB. */
  private async verifyAssets(signal: AbortSignal): Promise<ScenarioAssets> {
    const [floodUrl, fireSmokeUrl] = await Promise.all([
      this.verifyGlbAsset(FLOOD_SCENARIO_CONFIG.modelPath, signal, 'Flood water'),
      this.verifyGlbAsset(BUILDING_FIRE_CONFIG.modelPath, signal, 'Original animated fire/smoke'),
    ]);
    return { floodUrl, fireSmokeUrl };
  }

  private async verifyGlbAsset(path: string, signal: AbortSignal, label: string): Promise<string> {
    const href = new URL(path, document.baseURI).href;
    const response = await fetch(href, { cache: 'no-store', signal });
    if (!response.ok) throw new Error(`${label} GLB HTTP ${response.status}: ${href}`);
    const bytes = await response.arrayBuffer();
    if (bytes.byteLength < 12) throw new Error(`${label} GLB is empty: ${href}`);
    const header = new DataView(bytes);
    if (header.getUint32(0, true) !== 0x46546c67 || header.getUint32(4, true) !== 2) {
      throw new Error(`${label} URL is not a glTF 2.0 binary (.glb): ${href}`);
    }
    if (header.getUint32(8, true) !== bytes.byteLength) {
      throw new Error(`${label} GLB length does not match binary data: ${href}`);
    }
    return href;
  }

  private offsetMetersToLonLat(
    baseLon: number,
    baseLat: number,
    eastMeters: number,
    northMeters: number,
  ): [number, number] {
    const latRadians = (baseLat * Math.PI) / 180;
    const deltaLat = northMeters / 110540;
    const deltaLon = eastMeters / (111320 * Math.cos(latRadians));
    return [baseLon + deltaLon, baseLat + deltaLat];
  }

  private isCurrentRun(generation: number): boolean {
    return generation === this.generation && this.snapshot !== null;
  }

  private schedule(callback: () => void, delayMs: number): void {
    this.timers.push(setTimeout(callback, delayMs));
  }
}
