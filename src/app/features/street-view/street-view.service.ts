import { Injectable } from '@angular/core';

import type Camera from '@arcgis/core/Camera.js';
import type SceneView from '@arcgis/core/views/SceneView.js';

/** Eye height above the clicked road surface, in meters. */
const EYE_HEIGHT_M = 1.7;
const LOOK_DEG_PER_PX = 0.2;

/** Camera tilt after a vertical mouse drag; 90 = horizon, kept away from straight down/up. */
export function lookTilt(tilt: number, dyPx: number): number {
  return Math.min(160, Math.max(20, tilt - dyPx * LOOK_DEG_PER_PX));
}

/** Road layers from the Web Scene (e.g. QTSC_Roads_MOCK). Keep Vietnamese aliases for source data. */
export function isRoadLayerTitle(title: string): boolean {
  return /road|street|đường|duong/i.test(title);
}

/**
 * Click a road to drop the camera to pedestrian eye level at that spot.
 * Street mode: mouse drag looks around, Escape returns to the camera used
 * before the first street-level jump.
 */
@Injectable({ providedIn: 'root' })
export class StreetViewService {
  private view: SceneView | null = null;
  private handles: { remove(): void }[] = [];
  private previousCamera: Camera | null = null;
  private canActivate: () => boolean = () => true;
  private lastDrag: { x: number; y: number } | null = null;

  private readonly onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Escape') void this.exit();
  };

  initialize(view: SceneView, canActivate: () => boolean = () => true): void {
    this.destroy();
    this.view = view;
    this.canActivate = canActivate;
    this.handles = [
      view.on('click', (event) => {
        if (this.canActivate()) void this.handleClick({ x: event.x, y: event.y });
      }),
      // Drag looks around in place instead of panning the map.
      view.on('drag', (event) => {
        if (!this.previousCamera) return;
        event.stopPropagation();
        if (event.action === 'start' || !this.lastDrag) {
          this.lastDrag = { x: event.x, y: event.y };
          return;
        }
        const camera = view.camera.clone();
        camera.heading += (event.x - this.lastDrag.x) * LOOK_DEG_PER_PX;
        camera.tilt = lookTilt(camera.tilt, event.y - this.lastDrag.y);
        view.camera = camera;
        this.lastDrag = event.action === 'end' ? null : { x: event.x, y: event.y };
      }),
      // Zooming would lift the camera off the street.
      view.on('mouse-wheel', (event) => {
        if (this.previousCamera) event.stopPropagation();
      }),
      view.on('double-click', (event) => {
        if (this.previousCamera) event.stopPropagation();
      }),
    ];
    document.addEventListener('keydown', this.onKeyDown);
  }

  destroy(): void {
    // Not initialized (e.g. during SSR, where `document` does not exist).
    if (!this.view) return;
    this.handles.forEach((handle) => handle.remove());
    this.handles = [];
    document.removeEventListener('keydown', this.onKeyDown);
    this.view = null;
    this.previousCamera = null;
    this.lastDrag = null;
  }

  private async handleClick(point: { x: number; y: number }): Promise<void> {
    const view = this.view;
    if (!view) return;

    const hit = await view.hitTest(point);
    const roadHit = hit.results.find(
      (result) =>
        result.type === 'graphic' &&
        result.graphic.layer?.visible !== false &&
        isRoadLayerTitle(result.graphic.layer?.title ?? ''),
    );
    const ground = roadHit?.mapPoint;
    if (!ground || view !== this.view) return;

    const eye = ground.clone();
    eye.z = (ground.z ?? 0) + EYE_HEIGHT_M;

    this.previousCamera ??= view.camera.clone();
    // Keep the current heading so the user keeps orientation; tilt 90 = looking at the horizon.
    const camera = view.camera.clone();
    camera.position = eye;
    camera.tilt = 90;
    await view.goTo(camera, { duration: 1500 }).catch(() => undefined); // interrupted by a newer navigation
  }

  private async exit(): Promise<void> {
    const view = this.view;
    const camera = this.previousCamera;
    if (!view || !camera) return;
    this.previousCamera = null;
    this.lastDrag = null;
    await view.goTo(camera, { duration: 1500 }).catch(() => undefined);
  }
}
