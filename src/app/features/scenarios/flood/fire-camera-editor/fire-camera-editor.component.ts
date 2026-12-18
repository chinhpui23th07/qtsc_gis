import { Component, EventEmitter, Output, inject, signal, OnDestroy } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { ScenarioPreviewComponent } from '../scenario-preview/scenario-preview.component';
import Camera from '@arcgis/core/Camera.js';
import Point from '@arcgis/core/geometry/Point.js';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import {
  AnimatedFireSmokeOverlayService,
  type AnimatedFirePlacement,
} from '../services/animated-fire-smoke-overlay.service';
import {
  FireCameraSettingsService,
  type FireCameraSettings,
} from '../services/fire-camera-settings.service';
import { BUILDING_FIRE_CONFIG } from '../config/building-fire.config';
import { FloodScenarioService } from '../services/flood-scenario.service';

@Component({
  selector: 'app-fire-camera-editor',
  standalone: true,
  imports: [ScenarioPreviewComponent, DecimalPipe],
  templateUrl: './fire-camera-editor.component.html',
  styleUrl: './fire-camera-editor.component.scss',
})
export class FireCameraEditorComponent implements OnDestroy {
  @Output() readonly closed = new EventEmitter<void>();
  private readonly map = inject(ArcgisMapService);
  readonly overlay = inject(AnimatedFireSmokeOverlayService);
  private readonly store = inject(FireCameraSettingsService);
  private readonly flood = inject(FloodScenarioService);
  readonly tab = signal<'fire' | 'rise' | 'drive'>('fire');
  selectTab(tab: 'fire' | 'rise' | 'drive'): void {
    if (this.busy()) return;
    this.cancelPick();
    this.stopPreview();
    this.flood.stopPreview();
    this.tab.set(tab);
  }
  draft: FireCameraSettings = { ...this.store.settings() };
  readonly busy = signal(false);
  readonly status = signal('Adjust the settings and select Preview Fire.');
  readonly picking = signal(false);
  readonly pickingTarget = signal<'primary' | 'secondary' | null>(null);
  private pickHandle: { remove(): void } | null = null;
  private previewed = false;
  moveStepMeters = 2;
  readonly moveSteps = [0.5, 1, 2, 5, 10];

  fields: { key: keyof FireCameraSettings; label: string; step: string }[] = [
    { key: 'markerOffsetMeters', label: 'Building marker height offset (m)', step: '1' },
    { key: 'longitude', label: 'Longitude', step: '0.000001' },
    { key: 'latitude', label: 'Latitude', step: '0.000001' },
    { key: 'roofHeightAboveGroundMeters', label: 'Roof height above ground (m)', step: '0.5' },
    { key: 'roofOffsetMeters', label: 'Roof offset (m)', step: '0.5' },
    { key: 'widthMeters', label: 'Fire width (m)', step: '0.5' },
    { key: 'depthMeters', label: 'Depth (m)', step: '0.5' },
    { key: 'heightMeters', label: 'Height (m)', step: '0.5' },
    { key: 'headingDegrees', label: 'Fire rotation (°)', step: '1' },
    { key: 'growthDurationMs', label: 'Growth duration (ms)', step: '100' },
    { key: 'initialIntensity', label: 'Initial intensity', step: '0.05' },
    { key: 'peakIntensity', label: 'Peak intensity', step: '0.05' },
    { key: 'flickerAmount', label: 'Flicker (0–0.04)', step: '0.001' },
  ];
  secondaryFields: { key: keyof FireCameraSettings; label: string; step: string }[] = [
    { key: 'secondaryOffsetEastMeters', label: 'Offset East (m)', step: '0.5' },
    { key: 'secondaryOffsetNorthMeters', label: 'Offset North (m)', step: '0.5' },
    { key: 'secondarySizeMultiplier', label: 'Size multiplier (0.1–2)', step: '0.05' },
  ];
  cameraFields: { key: keyof FireCameraSettings; label: string; step: string }[] = [
    { key: 'cameraLongitude', label: 'Camera longitude', step: '0.000001' },
    { key: 'cameraLatitude', label: 'Camera latitude', step: '0.000001' },
    { key: 'cameraZ', label: 'Camera altitude Z (m)', step: '1' },
    { key: 'cameraHeading', label: 'Camera heading (°)', step: '1' },
    { key: 'cameraTilt', label: 'Camera tilt (°)', step: '1' },
    { key: 'cameraFov', label: 'Camera FOV (°)', step: '1' },
  ];

  setNumberFromInput(key: keyof FireCameraSettings, event: Event): void {
    const element = event.target;
    if (!(element instanceof HTMLInputElement) || element.value.trim() === '') return;
    const value = element.valueAsNumber;
    if (Number.isFinite(value)) {
      this.draft = { ...this.draft, [key]: value };
      // Editing a running preview updates the SAME RenderNode instance; never
      // reload the GLB or restart its animation for a size/position change.
      if (this.previewed && this.overlay.isActive() && this.isValid()) {
        void this.overlay.updatePlacement(this.firePlacement());
        void this.flood.applySecondaryFireSettings(this.draft);
      }
    }
  }

  setMoveStep(event: Event): void {
    const el = event.target;
    if (el instanceof HTMLSelectElement) {
      const step = Number(el.value);
      if (Number.isFinite(step) && step > 0) this.moveStepMeters = step;
    }
  }

  /** Screen-relative movement using the CURRENT SceneView camera orientation.
   * Up/down moves in the screen-facing vertical plane (forward + altitude).
   */
  async moveFire(direction: 'left' | 'right' | 'up' | 'down' | 'raise' | 'lower'): Promise<void> {
    const view = this.map.getView();
    if (!view) return void this.status.set('The map is not ready.');
    const step = this.moveStepMeters;
    if (!Number.isFinite(step) || step <= 0) return;
    const heading = (view.camera.heading * Math.PI) / 180;
    const tilt = (view.camera.tilt * Math.PI) / 180;
    const forwardEast = Math.sin(heading);
    const forwardNorth = Math.cos(heading);
    const rightEast = Math.cos(heading);
    const rightNorth = -Math.sin(heading);
    let east = 0,
      north = 0,
      up = 0;
    if (direction === 'left' || direction === 'right') {
      const sign = direction === 'right' ? 1 : -1;
      east = sign * step * rightEast;
      north = sign * step * rightNorth;
    } else if (direction === 'up' || direction === 'down') {
      const sign = direction === 'up' ? 1 : -1;
      east = sign * step * Math.cos(tilt) * forwardEast;
      north = sign * step * Math.cos(tilt) * forwardNorth;
      up = sign * step * Math.sin(tilt);
    } else {
      up = direction === 'raise' ? step : -step;
    }
    // Convert small local offsets (metres ENU) to WGS84 degrees.
    const latRadians = (this.draft.latitude * Math.PI) / 180;
    const metersPerDegreeLat =
      111132.92 - 559.82 * Math.cos(2 * latRadians) + 1.175 * Math.cos(4 * latRadians);
    const metersPerDegreeLon = 111412.84 * Math.cos(latRadians) - 93.5 * Math.cos(3 * latRadians);
    this.draft = {
      ...this.draft,
      longitude: this.draft.longitude + east / Math.max(0.001, metersPerDegreeLon),
      latitude: this.draft.latitude + north / metersPerDegreeLat,
      roofOffsetMeters: this.draft.roofOffsetMeters + up,
    };
    if (this.overlay.isActive()) {
      try {
        await this.overlay.updatePlacement(this.firePlacement());
        this.flood.updateLiveFireLocation(this.draft.longitude, this.draft.latitude);
      } catch (error) {
        this.status.set('Unable to move the preview: ' + String(error));
        return;
      }
    }
    this.status.set(`Moved ${step} m relative to the camera. Select Save to keep this position.`);
  }

  /** Move only the second flame on the ground plane; the primary anchor is unchanged. */
  async moveSecondaryFire(direction: 'left' | 'right' | 'up' | 'down'): Promise<void> {
    const view = this.map.getView();
    if (!view) return void this.status.set('The map is not ready.');
    const step = this.moveStepMeters;
    if (!Number.isFinite(step) || step <= 0) return;

    const heading = (view.camera.heading * Math.PI) / 180;
    const tilt = (view.camera.tilt * Math.PI) / 180;
    const forwardEast = Math.sin(heading);
    const forwardNorth = Math.cos(heading);
    const rightEast = Math.cos(heading);
    const rightNorth = -Math.sin(heading);
    let east = 0;
    let north = 0;

    if (direction === 'left' || direction === 'right') {
      const sign = direction === 'right' ? 1 : -1;
      east = sign * step * rightEast;
      north = sign * step * rightNorth;
    } else {
      // Project screen up/down onto the horizontal ground plane. The secondary
      // flame remains at the same roof elevation; only its geographic anchor moves.
      const sign = direction === 'up' ? 1 : -1;
      east = sign * step * Math.cos(tilt) * forwardEast;
      north = sign * step * Math.cos(tilt) * forwardNorth;
    }

    const nextEast = this.draft.secondaryOffsetEastMeters + east;
    const nextNorth = this.draft.secondaryOffsetNorthMeters + north;
    if (Math.hypot(nextEast, nextNorth) > 100) {
      this.status.set('The second flame must stay within 100 m of the primary flame.');
      return;
    }

    this.draft = {
      ...this.draft,
      secondaryOffsetEastMeters: nextEast,
      secondaryOffsetNorthMeters: nextNorth,
    };
    await this.applySecondaryFireDraft();
    this.status.set(
      `Moved the second flame ${step} m. The primary flame was not moved. Select Save to keep this position.`,
    );
  }

  /** Pick an independent map location for the second flame, relative to the primary anchor. */
  pickSecondaryOnMap(): void {
    const view = this.map.getView();
    if (!view) return void this.status.set('The map is not ready.');
    this.cancelPick();
    this.picking.set(true);
    this.pickingTarget.set('secondary');
    this.status.set(
      'Click the map to place the second flame. The primary flame will stay in place.',
    );
    this.pickHandle = view.on('click', (evt) => {
      const point = view.toMap({ x: evt.x, y: evt.y });
      if (point && Number.isFinite(point.longitude) && Number.isFinite(point.latitude)) {
        const latRadians = (this.draft.latitude * Math.PI) / 180;
        const metersPerDegreeLat =
          111132.92 - 559.82 * Math.cos(2 * latRadians) + 1.175 * Math.cos(4 * latRadians);
        const metersPerDegreeLon =
          111412.84 * Math.cos(latRadians) - 93.5 * Math.cos(3 * latRadians);
        const longitudeDelta = point.longitude! - this.draft.longitude;
        const normalizedLongitudeDelta = ((longitudeDelta + 540) % 360) - 180;
        const east = normalizedLongitudeDelta * metersPerDegreeLon;
        const north = (point.latitude! - this.draft.latitude) * metersPerDegreeLat;
        if (Math.hypot(east, north) > 100) {
          this.status.set('Choose a point within 100 m of the primary flame.');
        } else {
          this.draft = {
            ...this.draft,
            secondaryOffsetEastMeters: east,
            secondaryOffsetNorthMeters: north,
          };
          void this.applySecondaryFireDraft();
          this.status.set(
            'Second flame location selected. The primary flame remains unchanged. Select Save to reuse it.',
          );
        }
      }
      this.cancelPick();
    });
  }

  /** Current WGS84 coordinates calculated from the primary anchor and ENU offsets. */
  secondaryCoordinates(): { longitude: number; latitude: number } {
    const latRadians = (this.draft.latitude * Math.PI) / 180;
    const metersPerDegreeLat =
      111132.92 - 559.82 * Math.cos(2 * latRadians) + 1.175 * Math.cos(4 * latRadians);
    const metersPerDegreeLon = 111412.84 * Math.cos(latRadians) - 93.5 * Math.cos(3 * latRadians);
    return {
      longitude:
        this.draft.longitude +
        this.draft.secondaryOffsetEastMeters / Math.max(0.001, metersPerDegreeLon),
      latitude: this.draft.latitude + this.draft.secondaryOffsetNorthMeters / metersPerDegreeLat,
    };
  }

  private async applySecondaryFireDraft(): Promise<void> {
    if (!this.isValid()) return;
    try {
      // This updates the existing second RenderNode when it is active. If the
      // scenario has not spawned it yet, Save persists the values for spawn time.
      await this.flood.applySecondaryFireSettings(this.draft);
    } catch (error) {
      this.status.set('Unable to move the second flame: ' + String(error));
    }
  }

  captureCamera(): void {
    const camera = this.map.getView()?.camera;
    if (!camera) return void this.status.set('The map is not ready.');
    const pos = camera.position;
    this.draft = {
      ...this.draft,
      cameraLongitude: pos.longitude ?? this.draft.cameraLongitude,
      cameraLatitude: pos.latitude ?? this.draft.cameraLatitude,
      cameraZ: pos.z ?? this.draft.cameraZ,
      cameraHeading: camera.heading,
      cameraTilt: camera.tilt,
      cameraFov: camera.fov,
    };
    this.status.set('Current camera captured. Select Save to use it in the next scenario.');
  }

  async goToCamera(): Promise<void> {
    const view = this.map.getView();
    if (!view) return;
    try {
      await view.goTo(
        new Camera({
          position: new Point({
            longitude: this.draft.cameraLongitude,
            latitude: this.draft.cameraLatitude,
            z: this.draft.cameraZ,
            spatialReference: { wkid: 4326 },
          }),
          heading: this.draft.cameraHeading,
          tilt: this.draft.cameraTilt,
          fov: this.draft.cameraFov,
        }),
        { duration: 700 },
      );
    } catch (error) {
      this.status.set('Unable to move the camera: ' + String(error));
    }
  }

  pickOnMap(): void {
    const view = this.map.getView();
    if (!view) return void this.status.set('The map is not ready.');
    this.cancelPick();
    this.picking.set(true);
    this.pickingTarget.set('primary');
    this.status.set('Click the map to place the primary fire.');
    this.pickHandle = view.on('click', (evt) => {
      const point = view.toMap({ x: evt.x, y: evt.y });
      if (point && Number.isFinite(point.longitude) && Number.isFinite(point.latitude)) {
        this.draft = { ...this.draft, longitude: point.longitude!, latitude: point.latitude! };
        if (this.overlay.isActive()) void this.applyToLiveFire();
        this.status.set('Location selected. Select Save to reuse it in future runs.');
      }
      this.cancelPick();
    });
  }

  private cancelPick(): void {
    this.pickHandle?.remove();
    this.pickHandle = null;
    this.picking.set(false);
    this.pickingTarget.set(null);
  }

  private isValid(): boolean {
    const d = this.draft;
    const allFinite = Object.values(d).every((v) => typeof v === 'number' && Number.isFinite(v));
    if (
      !allFinite ||
      Math.abs(d.longitude) > 180 ||
      Math.abs(d.latitude) > 90 ||
      Math.abs(d.cameraLongitude) > 180 ||
      Math.abs(d.cameraLatitude) > 90 ||
      d.widthMeters <= 0 ||
      d.depthMeters <= 0 ||
      d.heightMeters <= 0 ||
      d.growthDurationMs < 100 ||
      d.initialIntensity <= 0 ||
      d.peakIntensity < d.initialIntensity ||
      d.flickerAmount < 0 ||
      d.flickerAmount > 0.04 ||
      d.secondarySizeMultiplier < 0.1 ||
      d.secondarySizeMultiplier > 2 ||
      Math.hypot(d.secondaryOffsetEastMeters, d.secondaryOffsetNorthMeters) > 100 ||
      d.cameraFov <= 0 ||
      d.cameraFov >= 180 ||
      d.cameraTilt < 0 ||
      d.cameraTilt > 180
    )
      return false;
    return true;
  }

  private validate(): boolean {
    if (this.isValid()) return true;
    this.status.set(
      'Invalid settings. Check coordinates, dimensions, intensity, and field of view.',
    );
    return false;
  }

  private firePlacement(): AnimatedFirePlacement {
    const d = this.draft;
    return {
      markerOffsetMeters: d.markerOffsetMeters,
      longitude: d.longitude,
      latitude: d.latitude,
      roofHeightAboveGroundMeters: d.roofHeightAboveGroundMeters,
      roofOffsetMeters: d.roofOffsetMeters,
      widthMeters: d.widthMeters,
      depthMeters: d.depthMeters,
      heightMeters: d.heightMeters,
      headingDegrees: d.headingDegrees,
      growthDurationMs: d.growthDurationMs,
      initialIntensity: d.initialIntensity,
      peakIntensity: d.peakIntensity,
      flickerAmount: d.flickerAmount,
    };
  }

  /** Applies changes to the existing preview OR active scenario, preserving
   * its fire animation, fire truck timeline and current SceneView camera. */
  async applyToLiveFire(): Promise<void> {
    if (!this.validate()) return;
    if (!this.overlay.isActive()) {
      this.status.set('No active fire. Select Preview Fire or start the scenario.');
      return;
    }
    this.busy.set(true);
    try {
      await this.overlay.updatePlacement(this.firePlacement());
      await this.flood.applySecondaryFireSettings(this.draft);
      this.flood.updateLiveFireLocation(this.draft.longitude, this.draft.latitude);
      this.status.set('Active 3D fire updated without restarting its animation.');
    } catch (error) {
      this.status.set('Unable to update the fire: ' + String(error));
    } finally {
      this.busy.set(false);
    }
  }

  async preview(): Promise<void> {
    const view = this.map.getView();
    if (!view || !this.validate()) return;
    if (this.flood.phase() !== 'idle') {
      this.status.set(
        'Stop and restore the Flood Scenario before previewing to avoid interrupting the active animation.',
      );
      return;
    }
    this.busy.set(true);
    this.status.set('Loading the original Fire_Smoke.glb animation…');
    try {
      await this.overlay.start(
        view,
        new URL(BUILDING_FIRE_CONFIG.modelPath, document.baseURI).href,
        this.firePlacement(),
      );
      await this.flood.previewSecondaryFire(this.draft);
      this.previewed = true;
      this.status.set('Preview ready. Adjust the settings, then preview again or save.');
    } catch (error) {
      this.status.set('Unable to display the GLB: ' + String(error));
    } finally {
      this.busy.set(false);
    }
  }

  save(): void {
    if (!this.validate()) return;
    this.store.save(this.draft);
    if (this.overlay.isActive()) {
      void this.applyToLiveFire();
    } else {
      this.status.set('Saved. The next scenario run will use these RenderNode settings.');
    }
  }

  reset(): void {
    this.store.reset();
    this.draft = { ...this.store.settings() };
    this.status.set('Default configuration restored.');
    if (this.overlay.isActive()) void this.applyToLiveFire();
  }

  copyConfig(): void {
    if (!this.validate()) return;
    const d = this.draft;
    const config = {
      fire: {
        markerOffsetMeters: d.markerOffsetMeters,
        longitude: d.longitude,
        latitude: d.latitude,
        roofHeightAboveGroundMeters: d.roofHeightAboveGroundMeters,
        roofOffsetMeters: d.roofOffsetMeters,
        widthMeters: d.widthMeters,
        depthMeters: d.depthMeters,
        heightMeters: d.heightMeters,
        headingDegrees: d.headingDegrees,
        growthDurationMs: d.growthDurationMs,
        initialIntensity: d.initialIntensity,
        peakIntensity: d.peakIntensity,
        flickerAmount: d.flickerAmount,
      },
      secondaryFire: {
        offsetEastMeters: d.secondaryOffsetEastMeters,
        offsetNorthMeters: d.secondaryOffsetNorthMeters,
        sizeMultiplier: d.secondarySizeMultiplier,
      },
      calibratedCamera: {
        longitude: d.cameraLongitude,
        latitude: d.cameraLatitude,
        z: d.cameraZ,
        heading: d.cameraHeading,
        tilt: d.cameraTilt,
        fov: d.cameraFov,
      },
    };
    void navigator.clipboard.writeText(JSON.stringify(config, null, 2)).then(
      () => this.status.set('JSON copied.'),
      () => this.status.set('Clipboard access was blocked. Use HTTPS or localhost.'),
    );
  }
  stopPreview(): void {
    if (this.flood.previewMode()) {
      this.flood.stopPreview();
      this.previewed = false;
      this.status.set('Preview stopped. Original camera and map have been restored.');
      return;
    }
    if (this.flood.phase() !== 'idle') {
      this.status.set('A full scenario is running. Use its Stop & Restore control.');
      return;
    }
    if (this.overlay.isActive()) {
      this.overlay.stop();
      this.flood.stopSecondaryFirePreview();
      this.previewed = false;
      this.status.set('Fire preview stopped. Original map view is unchanged.');
    } else {
      this.status.set('No preview is currently running.');
    }
  }
  close(): void {
    // Closing the panel is presentation-only. The map-level Stop Preview control
    // owns the simulation lifecycle and remains available after this component is destroyed.
    this.closed.emit();
  }
  ngOnDestroy(): void {
    this.cancelPick();
    // Do not stop fire/truck previews here: closing or switching panels must not
    // terminate a simulation. Explicit Stop Preview performs full cleanup.
  }
}
