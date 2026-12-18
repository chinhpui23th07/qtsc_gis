import { Injectable, signal } from '@angular/core';
import { BUILDING_FIRE_CONFIG } from '../config/building-fire.config';

export interface FireCameraSettings {
  markerOffsetMeters: number;
  longitude: number;
  latitude: number;
  roofHeightAboveGroundMeters: number;
  roofOffsetMeters: number;
  widthMeters: number;
  depthMeters: number;
  heightMeters: number;
  headingDegrees: number;
  growthDurationMs: number;
  initialIntensity: number;
  peakIntensity: number;
  flickerAmount: number;
  secondaryOffsetEastMeters: number;
  secondaryOffsetNorthMeters: number;
  secondarySizeMultiplier: number;
  cameraLongitude: number;
  cameraLatitude: number;
  cameraZ: number;
  cameraHeading: number;
  cameraTilt: number;
  cameraFov: number;
}

const defaults: FireCameraSettings = {
  markerOffsetMeters: 20,
  longitude: BUILDING_FIRE_CONFIG.rooftopCenter.longitude,
  latitude: BUILDING_FIRE_CONFIG.rooftopCenter.latitude,
  roofHeightAboveGroundMeters: BUILDING_FIRE_CONFIG.roofHeightAboveGroundMeters,
  roofOffsetMeters: BUILDING_FIRE_CONFIG.rooftopOffsetMeters,
  widthMeters: BUILDING_FIRE_CONFIG.effect.widthMeters,
  depthMeters: BUILDING_FIRE_CONFIG.effect.depthMeters,
  heightMeters: BUILDING_FIRE_CONFIG.effect.heightMeters,
  headingDegrees: BUILDING_FIRE_CONFIG.effect.headingDegrees,
  growthDurationMs: BUILDING_FIRE_CONFIG.fireGrowthDurationMs,
  initialIntensity: BUILDING_FIRE_CONFIG.fireInitialIntensity,
  peakIntensity: BUILDING_FIRE_CONFIG.firePeakIntensity,
  flickerAmount: BUILDING_FIRE_CONFIG.fireFlickerAmount,
  secondaryOffsetEastMeters: BUILDING_FIRE_CONFIG.secondaryFire.offsetEastMeters,
  secondaryOffsetNorthMeters: BUILDING_FIRE_CONFIG.secondaryFire.offsetNorthMeters,
  secondarySizeMultiplier: BUILDING_FIRE_CONFIG.secondaryFire.sizeMultiplier,
  cameraLongitude: BUILDING_FIRE_CONFIG.calibratedCamera.longitude,
  cameraLatitude: BUILDING_FIRE_CONFIG.calibratedCamera.latitude,
  cameraZ: BUILDING_FIRE_CONFIG.calibratedCamera.z,
  cameraHeading: BUILDING_FIRE_CONFIG.calibratedCamera.heading,
  cameraTilt: BUILDING_FIRE_CONFIG.calibratedCamera.tilt,
  cameraFov: BUILDING_FIRE_CONFIG.calibratedCamera.fov,
};

@Injectable({ providedIn: 'root' })
export class FireCameraSettingsService {
  private readonly storageKey = 'qtsc.fire-camera-editor.v1';
  readonly settings = signal<FireCameraSettings>(this.load());
  readonly defaults = defaults;

  private load(): FireCameraSettings {
    try {
      const stored = localStorage.getItem(this.storageKey);
      if (!stored) return { ...defaults };
      const candidate = JSON.parse(stored) as Partial<FireCameraSettings>;
      const merged = { ...defaults };
      for (const key of Object.keys(defaults) as (keyof FireCameraSettings)[]) {
        const value = candidate[key];
        if (typeof value === 'number' && Number.isFinite(value)) merged[key] = value;
      }
      return merged;
    } catch {
      return { ...defaults };
    }
  }

  save(settings: FireCameraSettings): void {
    this.settings.set({ ...settings });
    try {
      localStorage.setItem(this.storageKey, JSON.stringify(settings));
    } catch (error) {
      console.warn('[Fire Editor] Could not persist settings', error);
    }
  }

  reset(): void {
    this.settings.set({ ...defaults });
    try {
      localStorage.removeItem(this.storageKey);
    } catch {
      /* storage unavailable */
    }
  }
}
