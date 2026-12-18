import { Injectable, signal } from '@angular/core';
import { FIRE_TRUCK_SCENARIO_CONFIG } from '../../fire-truck/config/fire-truck-scenario.config';

/** Dedicated camera for the fire-truck appearance; independent from the fire placement. */
export interface FireTruckCameraPreset {
  longitude: number;
  latitude: number;
  z: number;
  heading: number;
  tilt: number;
  fov: number;
}

const DEFAULT_TRUCK_CAMERA: FireTruckCameraPreset = {
  ...FIRE_TRUCK_SCENARIO_CONFIG.overviewCalibratedCamera,
};

@Injectable({ providedIn: 'root' })
export class FireTruckCameraSettingsService {
  private readonly key = 'qtsc.fire-truck-overview-camera.v1';
  readonly camera = signal<FireTruckCameraPreset>(this.load());

  private valid(value: FireTruckCameraPreset): boolean {
    return (
      Object.values(value).every((n) => typeof n === 'number' && Number.isFinite(n)) &&
      Math.abs(value.longitude) <= 180 &&
      Math.abs(value.latitude) <= 90 &&
      value.z > -10000 &&
      value.tilt >= 0 &&
      value.tilt <= 180 &&
      value.fov > 0 &&
      value.fov < 180
    );
  }

  private load(): FireTruckCameraPreset {
    try {
      const raw = localStorage.getItem(this.key);
      if (!raw) return { ...DEFAULT_TRUCK_CAMERA };
      const parsed = JSON.parse(raw) as Partial<FireTruckCameraPreset>;
      const value: FireTruckCameraPreset = { ...DEFAULT_TRUCK_CAMERA };
      for (const key of Object.keys(value) as (keyof FireTruckCameraPreset)[]) {
        if (typeof parsed[key] === 'number' && Number.isFinite(parsed[key]))
          value[key] = parsed[key];
      }
      return this.valid(value) ? value : { ...DEFAULT_TRUCK_CAMERA };
    } catch {
      return { ...DEFAULT_TRUCK_CAMERA };
    }
  }

  save(value: FireTruckCameraPreset): boolean {
    if (!this.valid(value)) return false;
    this.camera.set({ ...value });
    try {
      localStorage.setItem(this.key, JSON.stringify(value));
    } catch (error) {
      console.warn('[Truck Camera] Unable to save localStorage settings', error);
    }
    return true;
  }

  reset(): void {
    this.camera.set({ ...DEFAULT_TRUCK_CAMERA });
    try {
      localStorage.removeItem(this.key);
    } catch {
      /* no storage */
    }
  }
}
