import { Injectable, computed, effect, inject, signal } from '@angular/core';
import type SceneView from '@arcgis/core/views/SceneView.js';

import { WeatherService } from '@features/weather/services/weather.service';
import { clamp01, weatherSceneFromSnapshot } from '@features/weather/utils/weather.util';
import type {
  WeatherMode,
  WeatherSceneMode,
  WeatherSceneSupport,
  WeatherSnapshot,
} from '@features/weather/models/weather.model';

/** Applies a Weather mode to the existing SceneView without re-creating the map. */
@Injectable({ providedIn: 'root' })
export class WeatherVisualizationService {
  private readonly weather = inject(WeatherService);
  private view: SceneView | null = null;
  private availabilityHandle?: { remove(): void };

  readonly mode = signal<WeatherMode>('auto');
  readonly appliedMode = signal<WeatherSceneMode | null>(null);
  readonly support = signal<WeatherSceneSupport>('waiting');
  readonly desiredMode = computed<WeatherSceneMode | null>(() => {
    const mode = this.mode();
    if (mode !== 'auto') return mode;
    const snapshot = this.weather.snapshot();
    return snapshot ? weatherSceneFromSnapshot(snapshot) : null;
  });

  constructor() {
    // Re-apply only when the mode or a successful weather snapshot changes.
    effect(() => {
      const mode = this.mode();
      const snapshot = this.weather.snapshot();
      this.apply(mode, snapshot);
    });
  }

  async attachView(view: SceneView): Promise<void> {
    this.detachView();
    this.view = view;

    // Lighting works in both Global Scene and Local Scene.
    view.environment.atmosphereEnabled = view.qualityProfile !== 'low';
    this.updateSupport();
    this.apply(this.mode(), this.weather.snapshot());

    // weatherAvailable can change during camera tours / zooming.
    try {
      const { watch } = await import('@arcgis/core/core/reactiveUtils.js');
      if (this.view !== view) return;
      this.availabilityHandle = watch(
        () => view.environment.weatherAvailable,
        () => this.updateSupport(),
        { initial: true },
      );
    } catch (error) {
      console.warn('[QTSC Weather] Unable to observe weather availability:', error);
    }
  }

  setMode(mode: WeatherMode): void {
    this.mode.set(mode);
  }

  detachView(): void {
    this.availabilityHandle?.remove();
    this.availabilityHandle = undefined;
    this.view = null;
    this.appliedMode.set(null);
    this.support.set('waiting');
  }

  private updateSupport(): void {
    const view = this.view;
    if (!view) this.support.set('waiting');
    else if (view.viewingMode !== 'global') this.support.set('local');
    else if (!view.environment.weatherAvailable) this.support.set('high-altitude');
    else this.support.set('available');
  }

  private apply(mode: WeatherMode, snapshot: WeatherSnapshot | null): void {
    const view = this.view;
    if (!view) {
      this.appliedMode.set(null);
      return;
    }
    if (mode === 'auto' && !snapshot) {
      this.appliedMode.set(null);
      return;
    }

    const sceneMode: WeatherSceneMode =
      mode === 'auto' && snapshot ? weatherSceneFromSnapshot(snapshot) : (mode as WeatherSceneMode);

    try {
      // 1) Always apply lighting first. This gives Sunny mode a visible sun direction
      // and allows buildings to cast shadows when the scene / symbols support it.
      view.environment.lighting = {
        type: 'sun',
        date: this.resolveLightingDate(sceneMode, snapshot),
        directShadowsEnabled: sceneMode === 'sunny' && view.qualityProfile !== 'low',
      };

      // 2) Native weather is only available in Global Scene.
      if (view.viewingMode === 'global') {
        if (sceneMode === 'rainy') {
          view.environment.weather = {
            type: 'rainy',
            cloudCover:
              mode === 'auto' && snapshot
                ? clamp01(Math.max(0.55, snapshot.cloudCoverPercent / 100))
                : 0.8,
            // SDK precipitation is a 0–1 visual intensity, not millimeters.
            precipitation:
              mode === 'auto' && snapshot
                ? clamp01(Math.max(0.2, snapshot.precipitationMm / 5))
                : 0.6,
          };
        } else if (sceneMode === 'foggy') {
          view.environment.weather = { type: 'foggy', fogStrength: 0.65 };
        } else if (sceneMode === 'cloudy') {
          view.environment.weather = {
            type: 'cloudy',
            cloudCover:
              mode === 'auto' && snapshot
                ? clamp01(Math.max(0.4, snapshot.cloudCoverPercent / 100))
                : 0.75,
          };
        } else {
          view.environment.weather = {
            type: 'sunny',
            cloudCover:
              mode === 'auto' && snapshot ? clamp01(snapshot.cloudCoverPercent / 100) : 0.08,
          };
        }
      }

      this.appliedMode.set(sceneMode);
      this.updateSupport();
    } catch (error) {
      console.warn('[QTSC Weather] Could not apply SceneView weather:', error);
      this.appliedMode.set(null);
    }
  }

  /**
   * Choose a lighting time that makes sunlight readable.
   * Sunny demo mode uses brighter early-afternoon light, with real building shadows.
   */
  private resolveLightingDate(sceneMode: WeatherSceneMode, snapshot: WeatherSnapshot | null): Date {
    const now = new Date();

    if (sceneMode === 'sunny') {
      // Fixed 13:30 in Ho Chi Minh City (UTC+7), independent of viewer timezone.
      // Higher afternoon sun brightens facades while preserving real 3D shadows.
      const parts = new Intl.DateTimeFormat('en-US', {
        timeZone: 'Asia/Ho_Chi_Minh',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }).formatToParts(now);
      const partNumber = (type: string): number =>
        Number(parts.find((part) => part.type === type)?.value);

      return new Date(
        Date.UTC(
          partNumber('year'),
          partNumber('month') - 1,
          partNumber('day'),
          6,
          30,
          0, // 13:30 in QTSC = 06:30 UTC
        ),
      );
    }

    if (sceneMode === 'cloudy') {
      return new Date(now.getFullYear(), now.getMonth(), now.getDate(), 11, 0, 0, 0);
    }

    if (snapshot?.modelTime) {
      const parsed = new Date(snapshot.modelTime);
      if (!Number.isNaN(parsed.getTime())) {
        return parsed;
      }
    }

    return now;
  }
}
