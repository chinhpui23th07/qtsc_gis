import Point from '@arcgis/core/geometry/Point.js';
import { Injectable, signal } from '@angular/core';
import type SceneView from '@arcgis/core/views/SceneView.js';
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import type { FireRenderNode } from './fire-render-node';

/** Rendered at a fixed WGS84 3D point in metres, never a screen billboard. */
export interface AnimatedFirePlacement {
  markerOffsetMeters?: number;
  longitude: number;
  latitude: number;
  roofHeightAboveGroundMeters: number;
  roofOffsetMeters: number;
  widthMeters: number;
  depthMeters: number;
  heightMeters: number;
  headingDegrees: number;
  growthDurationMs?: number;
  initialIntensity?: number;
  peakIntensity?: number;
  flickerAmount?: number;
  /** Legacy config keys retained so existing scenario JSON stays compatible. */
  screenOffsetXPixels?: number;
  screenOffsetYPixels?: number;
  fixedScreenHeightPixels?: number;
}

@Injectable({ providedIn: 'root' })
export class AnimatedFireSmokeOverlayService {
  readonly markerDetailsOpen = signal(false);
  /** Reactive lifecycle flag used by the map-level Stop Preview control. */
  readonly active = signal(false);
  readonly markerLocation = signal<{ longitude: number; latitude: number } | null>(null);
  private marker: HTMLButtonElement | null = null;
  private markerFrame: number | null = null;
  private startMarker(view: SceneView): void {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = '🔥 B084 · Details';
    button.setAttribute('aria-label', 'Open building emergency details');
    button.style.cssText =
      'position:absolute;z-index:5;transform:translate(-50%,-100%);padding:9px 13px;border:2px solid #fca5a5;border-radius:20px;background:#991b1b;color:white;font:bold 13px sans-serif;cursor:pointer;box-shadow:0 4px 16px #0008;white-space:nowrap;';
    button.addEventListener('pointerdown', (e) => e.stopPropagation());
    button.addEventListener('click', (e) => {
      e.stopPropagation();
      this.markerDetailsOpen.set(true);
    });
    const container = view.container;
    if (!container || typeof container === 'string') return;
    container.appendChild(button);
    this.marker = button;
    const tick = () => {
      if (this.marker !== button || view.destroyed || !this.placement) {
        button.remove();
        return;
      }
      const p = this.placement;
      const screen = view.toScreen(
        new Point({
          longitude: p.longitude,
          latitude: p.latitude,
          z: this.absoluteZ(p) + (p.markerOffsetMeters ?? 20),
          spatialReference: { wkid: 4326 },
        }),
      );
      const visible =
        !!screen &&
        Number.isFinite(screen.x) &&
        Number.isFinite(screen.y) &&
        screen.x >= 0 &&
        screen.y >= 0 &&
        screen.x <= view.width &&
        screen.y <= view.height;
      button.style.display = visible ? 'block' : 'none';
      if (visible && screen) {
        button.style.left = `${screen.x}px`;
        button.style.top = `${screen.y}px`;
      }
      this.markerFrame = requestAnimationFrame(tick);
    };
    tick();
  }
  private generation = 0;
  private placementRevision = 0;
  private view: SceneView | null = null;
  private placement: AnimatedFirePlacement | null = null;
  private terrainZ = 0;
  private renderer: FireRenderNode | null = null;
  private model: THREE.Group | null = null;
  private mixer: THREE.AnimationMixer | null = null;
  private ignitionAction: THREE.AnimationAction | null = null;
  private burningAction: THREE.AnimationAction | null = null;
  private smokeAction: THREE.AnimationAction | null = null;
  private extinguishAction: THREE.AnimationAction | null = null;
  private resolveExtinguish: (() => void) | null = null;
  private extinguishing = false;
  private frameId: number | null = null;
  private lastFrameTime = 0;
  private fireStartedAt = 0;
  private warnedRenderer = false;
  private currentIntensity = 1;

  isActive(): boolean {
    return this.active();
  }

  /**
   * Editor and scenario share this single instance. Resize, change heading,
   * altitude or position without restarting GLB clips / dispatch / camera.
   * The terrain elevation is queried only when lon/lat actually changes.
   */
  async updatePlacement(next: AnimatedFirePlacement): Promise<void> {
    const renderer = this.renderer;
    const view = this.view;
    if (!renderer || !view || !this.placement) return;
    const generation = this.generation;
    const revision = ++this.placementRevision;
    const moved =
      next.longitude !== this.placement.longitude || next.latitude !== this.placement.latitude;
    let terrainZ = this.terrainZ;
    if (moved) terrainZ = await this.sampleTerrain(view, next.longitude, next.latitude);
    if (
      generation !== this.generation ||
      revision !== this.placementRevision ||
      this.renderer !== renderer
    )
      return;
    this.terrainZ = terrainZ;
    this.placement = { ...next };
    this.markerLocation.set({ longitude: next.longitude, latitude: next.latitude });
    renderer.setPlacement(next, this.absoluteZ(next));
    renderer.requestRender();
  }

  /** Backwards-compatible Quick Tool movement API. */
  async updatePlacementPosition(
    longitude: number,
    latitude: number,
    roofHeightAboveGroundMeters: number,
    roofOffsetMeters: number,
  ): Promise<void> {
    if (!this.placement) return;
    await this.updatePlacement({
      ...this.placement,
      longitude,
      latitude,
      roofHeightAboveGroundMeters,
      roofOffsetMeters,
    });
  }

  async start(
    view: SceneView,
    glbUrl: string,
    placement: AnimatedFirePlacement,
    options: { showMarker?: boolean } = {},
  ): Promise<void> {
    this.stop();
    const generation = ++this.generation;
    if (view.destroyed) throw new Error('QTSC Fire: SceneView has been destroyed.');
    this.view = view;
    this.placement = { ...placement };
    try {
      this.terrainZ = await this.sampleTerrain(view, placement.longitude, placement.latitude);
      if (generation !== this.generation) return;
      const gltf = await new GLTFLoader().loadAsync(glbUrl);
      if (generation !== this.generation) {
        this.disposeObject(gltf.scene);
        return;
      }
      this.model = gltf.scene;
      const mixer = new THREE.AnimationMixer(gltf.scene);
      this.mixer = mixer;
      const clip = (name: string): THREE.AnimationClip | undefined =>
        gltf.animations.find((item) => item.name === name);
      const burning = clip('Fire_Burning_Loop');
      const ignition = clip('Fire_Ignition');
      const smoke = clip('Smoke_Puffs_Loop');
      const extinguish = clip('Fire_Extinguish');
      if (!burning) throw new Error('QTSC Fire: missing Fire_Burning_Loop in GLB.');

      // Evaluate mesh extents at mid-burn before building the 3D render tree.
      // This preserves the original model fit of the previous Fire renderer.
      const preview = mixer.clipAction(burning);
      preview.reset().play();
      mixer.setTime(burning.duration * 0.5);
      const { FireRenderNode: RenderNodeClass } = await import('./fire-render-node');
      if (generation !== this.generation) return;
      const renderer = RenderNodeClass.create(view, gltf.scene);
      if (generation !== this.generation) {
        renderer.destroy();
        return;
      }
      this.renderer = renderer;
      this.active.set(true);
      renderer.setPlacement(placement, this.absoluteZ(placement));
      preview.stop();
      mixer.setTime(0);

      this.burningAction = mixer.clipAction(burning);
      this.burningAction.setLoop(THREE.LoopRepeat, Infinity);
      if (smoke) {
        this.smokeAction = mixer.clipAction(smoke);
        this.smokeAction.setLoop(THREE.LoopRepeat, Infinity);
        this.smokeAction.reset().play();
      }
      if (extinguish) {
        this.extinguishAction = mixer.clipAction(extinguish);
        this.extinguishAction.setLoop(THREE.LoopOnce, 1);
        this.extinguishAction.clampWhenFinished = true;
      }
      if (ignition) {
        this.ignitionAction = mixer.clipAction(ignition);
        this.ignitionAction.setLoop(THREE.LoopOnce, 1);
        this.ignitionAction.clampWhenFinished = true;
        mixer.addEventListener('finished', (event) => {
          if (generation !== this.generation || event.action !== this.ignitionAction) return;
          this.ignitionAction.stop();
          if (!this.extinguishing) this.burningAction?.reset().play();
        });
        this.ignitionAction.reset().play();
      } else {
        this.burningAction.reset().play();
      }

      // Fire_Ignition starts at Fire_Root scale (0.10, 0.05, 0.10), whereas
      // the Burning preview used for Box3 fit leaves Fire_Root at full size.
      // Evaluate all active clips at t=0 BEFORE the first draw; otherwise a
      // frame at 1x slips through and looks like a large flash at Start.
      mixer.update(0);
      this.lastFrameTime = performance.now();
      this.fireStartedAt = this.lastFrameTime;
      this.currentIntensity = this.intensity(this.lastFrameTime, placement);
      // The first composited frame must never show a fully sized smoke mesh.
      // Start almost invisible, then fade in smoothly during the first 400ms.
      renderer.setIntensity(0.01);
      renderer.requestRender();
      if (options.showMarker !== false) {
        this.markerLocation.set({ longitude: placement.longitude, latitude: placement.latitude });
        this.startMarker(view);
      } else {
        this.markerLocation.set(null);
      }
      this.frameId = requestAnimationFrame(this.frame);
      console.info('[QTSC Fire RenderNode] Started world-anchored GLB', {
        anchor: [placement.longitude, placement.latitude, this.absoluteZ(placement)],
        animationNames: gltf.animations.map((item) => item.name),
      });
    } catch (error) {
      if (generation === this.generation) this.stop();
      throw error;
    }
  }

  private absoluteZ(p: AnimatedFirePlacement): number {
    return this.terrainZ + p.roofHeightAboveGroundMeters + p.roofOffsetMeters;
  }

  private async sampleTerrain(
    view: SceneView,
    longitude: number,
    latitude: number,
  ): Promise<number> {
    try {
      const { default: PointClass } = await import('@arcgis/core/geometry/Point.js');
      const groundPoint = new PointClass({ longitude, latitude, spatialReference: { wkid: 4326 } });
      const sample = await view.map?.ground?.queryElevation(groundPoint);
      const z = sample?.geometry?.z;
      return typeof z === 'number' && Number.isFinite(z) ? z : 0;
    } catch (error) {
      console.warn('[QTSC Fire RenderNode] Terrain query unavailable; using 0 m.', error);
      return 0;
    }
  }

  private intensity(now: number, p: AnimatedFirePlacement): number {
    const duration = Math.max(100, p.growthDurationMs ?? 6500);
    const t = THREE.MathUtils.clamp((now - this.fireStartedAt) / duration, 0, 1);
    const smooth = t * t * (3 - 2 * t);
    const initial = Math.max(0.01, p.initialIntensity ?? 0.65);
    const peak = Math.max(initial, p.peakIntensity ?? 1.2);
    const flicker = THREE.MathUtils.clamp(p.flickerAmount ?? 0.012, 0, 0.04);
    return (
      (initial + (peak - initial) * smooth) *
      (1 + flicker * (0.6 * Math.sin(now * 0.014) + 0.4 * Math.sin(now * 0.029)))
    );
  }

  private readonly frame = (now: number): void => {
    const renderer = this.renderer;
    const view = this.view;
    const placement = this.placement;
    if (!renderer || !view || view.destroyed || !placement) {
      this.frameId = null;
      return;
    }
    const delta = Math.max(0, Math.min(0.075, (now - this.lastFrameTime) / 1000));
    this.lastFrameTime = now;
    this.mixer?.update(delta);
    // Keep the exact pre-suppression scale instead of jumping to 1× when
    // the Fire_Extinguish clip starts (particularly if peakIntensity < 1).
    if (!this.extinguishing) this.currentIntensity = this.intensity(now, placement);
    const ignitionFade = THREE.MathUtils.smoothstep(now - this.fireStartedAt, 0, 400);
    renderer.setIntensity(Math.max(0.01, this.currentIntensity * ignitionFade));
    renderer.requestRender();
    if (!renderer.isHealthy() && !this.warnedRenderer) {
      this.warnedRenderer = true;
      console.warn(
        '[QTSC Fire RenderNode] Repeated frame errors. Check SceneView and WebGL console.',
      );
    }
    this.frameId = requestAnimationFrame(this.frame);
  };

  /** Finish the Fire_Extinguish GLB clip at truck arrival. */
  extinguish(): Promise<void> {
    if (this.extinguishing) return Promise.resolve();
    const mixer = this.mixer;
    const action = this.extinguishAction;
    if (!mixer || !action) {
      console.warn('[QTSC Fire] Fire_Extinguish animation is unavailable.');
      return Promise.resolve();
    }
    this.extinguishing = true;
    this.ignitionAction?.stop();
    this.burningAction?.stop();
    const duration = Math.max(0.1, action.getClip().duration);
    this.smokeAction?.fadeOut(Math.min(1.5, duration));
    action.reset();
    action.enabled = true;
    action.setEffectiveWeight(1);
    action.setEffectiveTimeScale(1);
    action.play();
    return new Promise<void>((resolve) => {
      const finish = (): void => {
        mixer.removeEventListener('finished', onFinished);
        if (this.resolveExtinguish === finish) this.resolveExtinguish = null;
        this.smokeAction?.stop();
        resolve();
      };
      const onFinished = (event: { action: THREE.AnimationAction }): void => {
        if (event.action === action) finish();
      };
      this.resolveExtinguish = finish;
      mixer.addEventListener('finished', onFinished);
    });
  }

  stop(): void {
    this.active.set(false);
    if (this.markerFrame !== null) cancelAnimationFrame(this.markerFrame);
    this.markerFrame = null;
    this.marker?.remove();
    this.marker = null;
    this.markerDetailsOpen.set(false);
    this.markerLocation.set(null);
    this.resolveExtinguish?.();
    this.resolveExtinguish = null;
    ++this.generation;
    ++this.placementRevision;
    if (this.frameId !== null) cancelAnimationFrame(this.frameId);
    this.frameId = null;
    this.mixer?.stopAllAction();
    if (this.mixer) this.mixer.uncacheRoot(this.mixer.getRoot());
    this.mixer = null;
    this.ignitionAction = null;
    this.burningAction = null;
    this.smokeAction = null;
    this.extinguishAction = null;
    this.renderer?.destroy();
    this.renderer = null;
    if (this.model) this.disposeObject(this.model);
    this.model = null;
    this.view = null;
    this.placement = null;
    this.terrainZ = 0;
    this.lastFrameTime = 0;
    this.fireStartedAt = 0;
    this.extinguishing = false;
    this.warnedRenderer = false;
    this.currentIntensity = 1;
  }

  private disposeObject(object: THREE.Object3D): void {
    const geometries = new Set<THREE.BufferGeometry>();
    const materials = new Set<THREE.Material>();
    const textures = new Set<THREE.Texture>();
    const skeletons = new Set<THREE.Skeleton>();
    object.traverse((node) => {
      if (node instanceof THREE.SkinnedMesh) skeletons.add(node.skeleton);
      if (!(node instanceof THREE.Mesh)) return;
      geometries.add(node.geometry);
      for (const material of Array.isArray(node.material) ? node.material : [node.material]) {
        materials.add(material);
        for (const value of Object.values(material)) {
          if (value instanceof THREE.Texture) textures.add(value);
        }
      }
    });
    skeletons.forEach((skeleton) => skeleton.dispose());
    textures.forEach((texture) => texture.dispose());
    materials.forEach((material) => material.dispose());
    geometries.forEach((geometry) => geometry.dispose());
  }
}
