import { getRenderProfile } from '@core/performance/render-quality';
/**
 * Animated Fire_Smoke.glb shares the pedestrians' dual RenderNode strategy:
 * - Ordinary ArcGIS layers: native Three.js drawing on the SceneView framebuffer.
 * - QTSC Buildings Blender Metadata visible (or ArcGIS depth unavailable):
 *   uses the same independent WebGL pipeline as the pedestrian GLB actors.
 *   A conservative 3D hitTest hides it only when ALL representative flame
 *   samples are obstructed. In this fallback, individual smoke pixels are
 *   not depth-clipped; exact per-fragment occlusion needs shared building depth.
 *
 * Do not simply skip drawing when Blender changes the ArcGIS framebuffer:
 * the fallback must remain visible if the flame is in front of the building.
 * Edit and Scenario keep the same animation/mixer/model instance.
 * This file is loaded lazily by the service to remain safe with Angular SSR.
 */
import * as THREE from 'three';
import RenderNode from '@arcgis/core/views/3d/webgl/RenderNode.js';
import * as webgl from '@arcgis/core/views/3d/webgl.js';
import SpatialReference from '@arcgis/core/geometry/SpatialReference.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import Point from '@arcgis/core/geometry/Point.js';
import type Layer from '@arcgis/core/layers/Layer.js';
import type GroupLayer from '@arcgis/core/layers/GroupLayer.js';
import type { AnimatedFirePlacement } from './animated-fire-smoke-overlay.service';

type RenderNodeHost = RenderNode & { render(inputs: unknown[]): unknown };
type GeoPoint = { longitude?: number | null; latitude?: number | null; z?: number | null };
type CameraPose = { longitude: number; latitude: number; z: number; heading: number; tilt: number };

/** Mirrors the Blender-special-case pipeline used by PedestrianWalkOverlay. */
const BLENDER_METADATA_NAME = 'qtscbuildingsblendermetadata';
const OCCLUSION_INTERVAL_MS = 140;
const OCCLUSION_REFRESH_MS = 260;
const OCCLUSION_CONFIRMATIONS = 2;
const MAX_CAMERA_PAN_DEGREES = 7;
const MAX_SCREEN_DRIFT_PIXELS = 28;

export class FireRenderNode {
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.PerspectiveCamera();
  private readonly world = new THREE.Group();
  private readonly anchor = new THREE.Group();
  private readonly orientation = new THREE.Group();
  private readonly heading = new THREE.Group();
  private readonly strength = new THREE.Group();
  private readonly fit = new THREE.Group();
  private readonly bounds: THREE.Box3;
  private readonly size = new THREE.Vector3();
  private readonly centre = new THREE.Vector3();
  private node?: RenderNodeHost;
  private renderer?: THREE.WebGLRenderer;
  /** ArcGIS and Blender metadata do not always expose compatible depth buffers. */
  private isolatedRenderer?: THREE.WebGLRenderer;
  private isolatedCanvas?: HTMLCanvasElement;
  private activeMode: 'native' | 'isolated' = 'native';
  /** Never hide the fire until building occlusion is positively confirmed. */
  private hiddenByBuilding = false;
  private occlusionCandidate: { hidden: boolean; count: number } | null = null;
  private occlusionEpoch = 0;
  private blockerSignature = '';
  private occlusionPending = false;
  private nextOcclusionAt = 0;
  private nextOcclusionAllowedAt = 0;
  private warnedHitTest = false;
  private warnedMissingDepth = false;
  private readonly originRender = [0, 0, 0];
  private readonly originTransform = new THREE.Matrix4();
  private readonly localInverse = new THREE.Matrix4();
  private readonly viewMatrix = new THREE.Matrix4();
  private readonly projectionMatrix = new THREE.Matrix4();
  private readonly originMatrix = new THREE.Matrix4();
  private originPosition: [number, number, number] | null = null;
  private placement: AnimatedFirePlacement | null = null;
  private absoluteZ = 0;
  private disposed = false;
  private failedFrames = 0;
  private firstFrameRendered = false;

  private constructor(
    private readonly view: SceneView,
    model: THREE.Group,
  ) {
    const sunlight = new THREE.DirectionalLight(0xffffff, 1.2);
    sunlight.position.set(-40, 100, 160);
    this.scene.add(new THREE.AmbientLight(0xffffff, 1.5), sunlight, this.world);
    // Measure the GLB in NATIVE Y-up axes before attaching it to a rotated
    // ArcGIS coordinate group (otherwise width/height/depth get swapped).
    model.updateMatrixWorld(true);
    this.bounds = new THREE.Box3().setFromObject(model);
    if (this.bounds.isEmpty()) throw new Error('QTSC Fire: GLB has no renderable geometry.');
    this.bounds.getSize(this.size);
    this.bounds.getCenter(this.centre);
    if (Math.min(this.size.x, this.size.y, this.size.z) <= 0.00001) {
      throw new Error('QTSC Fire: invalid 3D model bounds.');
    }
    this.world.add(this.anchor);
    // ArcGIS local axes: east X, north Y, up Z. glTF: right X, up Y, forward Z.
    this.orientation.rotation.x = Math.PI / 2;
    this.anchor.add(this.orientation);
    this.orientation.add(this.heading);
    this.heading.add(this.strength);
    this.strength.add(this.fit);
    this.fit.add(model);

    // An animated GLB may move meshes outside its bind-pose bounding sphere.
    // The pedestrian RenderNode explicitly disables frustum culling too.
    model.traverse((object) => {
      object.frustumCulled = false;
      if (!(object instanceof THREE.Mesh)) return;
      const materials = Array.isArray(object.material) ? object.material : [object.material];
      for (const material of materials) {
        if (!material) continue;
        material.depthTest = true;
        material.depthWrite = false;
        material.needsUpdate = true;
      }
    });

    // Dimensions stay in metres; camera zoom never changes GLB scale.
  }

  static create(view: SceneView, model: THREE.Group): FireRenderNode {
    const overlay = new FireRenderNode(view, model);
    // RenderNode registers itself on construction; mirrors PedestrianWalkOverlay.
    const Node = RenderNode.createSubclass({
      constructor: function (this: RenderNodeHost) {
        Object.assign(this, {
          // Same injection stage as PedestrianWalkOverlay. This stage is
          // invoked even when Blender metadata changes ArcGIS' depth pipeline.
          consumes: { required: ['composite-color'] },
          produces: 'composite-color',
        });
      },
      render: function (this: RenderNodeHost, _inputs: unknown[]) {
        return overlay.renderIntoArcGIS(this);
      },
    });
    overlay.node = new Node({ view }) as RenderNodeHost;
    overlay.node.requestRender();
    return overlay;
  }

  isHealthy(): boolean {
    return !this.disposed && this.failedFrames < 5;
  }
  hasRenderedFrame(): boolean {
    return this.firstFrameRendered;
  }
  requestRender(): void {
    if (this.disposed) return;
    this.node?.requestRender();
  }

  setPlacement(placement: AnimatedFirePlacement, absoluteZ: number): void {
    if (this.disposed) return;
    this.placement = { ...placement };
    this.absoluteZ = absoluteZ;
    const x = Math.max(0.1, placement.widthMeters) / this.size.x;
    const y = Math.max(0.1, placement.heightMeters) / this.size.y;
    const z = Math.max(0.1, placement.depthMeters) / this.size.z;
    this.fit.scale.set(x, y, z);
    // Base-centred origin. The effect grows UP from the measured rooftop.
    this.fit.position.set(-this.centre.x * x, -this.bounds.min.y * y, -this.centre.z * z);
    this.heading.rotation.y = THREE.MathUtils.degToRad(placement.headingDegrees);
    // An editor move/resize invalidates pending screen-space occlusion checks.
    this.occlusionEpoch++;
    this.occlusionCandidate = null;
    this.hiddenByBuilding = false;
    this.nextOcclusionAllowedAt = 0;
    this.node?.requestRender();
  }

  setIntensity(strength: number): void {
    this.strength.scale.setScalar(Math.max(0.01, strength));
  }

  private renderInput(
    longitude: number,
    latitude: number,
    z: number,
  ): {
    value: [number, number, number];
    spatialReference: SpatialReference;
  } {
    if (this.view.viewingMode === 'local') {
      const sr = this.view.spatialReference;
      if (sr.wkid === 3857 || sr.wkid === 102100) {
        const lat = THREE.MathUtils.clamp(latitude, -85.05112878, 85.05112878);
        const rad = Math.PI / 180;
        return {
          value: [
            6378137 * longitude * rad,
            6378137 * Math.log(Math.tan(Math.PI / 4 + (lat * rad) / 2)),
            z,
          ],
          spatialReference: sr,
        };
      }
      if (sr.wkid === 4326) return { value: [longitude, latitude, z], spatialReference: sr };
      throw new Error(`Unsupported local SceneView spatial reference: ${sr.wkid}`);
    }
    return { value: [longitude, latitude, z], spatialReference: SpatialReference.WGS84 };
  }

  private initializeOrigin(placement: AnimatedFirePlacement): boolean {
    if (this.originPosition) return true;
    const worldPoint = this.renderInput(placement.longitude, placement.latitude, this.absoluteZ);
    const renderCoordinates = webgl.toRenderCoordinates(
      this.view,
      worldPoint.value,
      0,
      worldPoint.spatialReference,
      this.originRender,
      0,
      1,
    );
    const frame = webgl.renderCoordinateTransformAt(
      this.view,
      worldPoint.value,
      worldPoint.spatialReference,
    );
    if (!renderCoordinates || !frame) return false;
    this.originTransform.fromArray(frame);
    this.originTransform.setPosition(0, 0, 0);
    this.localInverse.copy(this.originTransform).invert();
    this.world.matrixAutoUpdate = false;
    this.world.matrix.copy(this.originTransform);
    this.world.matrixWorldNeedsUpdate = true;
    this.originPosition = [placement.longitude, placement.latitude, this.absoluteZ];
    return true;
  }

  private ensureRenderer(node: RenderNodeHost): THREE.WebGLRenderer {
    if (this.renderer) return this.renderer;
    const gl = node.gl;
    if (!gl) throw new Error('QTSC Fire: ArcGIS WebGL2 context is not ready.');
    node.resetWebGLState();
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    this.renderer = new THREE.WebGLRenderer({
      canvas: gl.canvas as HTMLCanvasElement,
      context: gl,
      alpha: true,
      premultipliedAlpha: true,
    });
    this.renderer.autoClear = false;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.setPixelRatio(1);
    return this.renderer;
  }

  /** Respect group-layer visibility and avoid treating roads/terrain as walls. */
  private getBuildingLayers(): { blenderVisible: boolean; blockers: Layer[] } {
    let blenderVisible = false;
    const blockers: Layer[] = [];
    const visit = (layer: Layer): void => {
      if (!layer.visible) return;
      if (layer.type === 'group') {
        for (const child of (layer as GroupLayer).layers.toArray()) visit(child);
        return;
      }
      const name = `${layer.id} ${layer.title || ''}`.toLowerCase();
      const normalized = name.replace(/[^a-z0-9]/g, '');
      const blender = normalized.includes(BLENDER_METADATA_NAME);
      if (blender) blenderVisible = true;
      const knownBuilding = /building|buildings|\bmesh\b|model.*3d/.test(name);
      const physical =
        layer.type === 'scene' ||
        layer.type === 'building-scene' ||
        layer.type === 'integrated-mesh' ||
        layer.type === 'feature' ||
        layer.type === 'graphics';
      if (
        blender ||
        layer.type === 'building-scene' ||
        layer.type === 'integrated-mesh' ||
        (physical && knownBuilding)
      ) {
        blockers.push(layer);
      }
    };
    for (const layer of this.view.map?.layers.toArray() ?? []) visit(layer);
    return { blenderVisible, blockers };
  }

  /** An independent WebGL context, exactly as in PedestrianWalkOverlay.
   * Blender's ArcGIS framebuffer sometimes hides the entire fire GLB before
   * Three.js receives usable depth. This canvas avoids that failure mode.
   */
  private ensureIsolatedRenderer(node: RenderNodeHost): THREE.WebGLRenderer {
    if (this.isolatedRenderer) return this.isolatedRenderer;
    if (!node.gl) throw new Error('QTSC Fire: ArcGIS context is not ready.');
    const container = this.view.container;
    if (!(container instanceof HTMLElement)) {
      throw new Error('QTSC Fire: SceneView has no HTML container.');
    }
    const canvas = document.createElement('canvas');
    canvas.className = 'qtsc-fire-isolated-canvas';
    canvas.setAttribute('aria-hidden', 'true');
    Object.assign(canvas.style, {
      position: 'absolute',
      inset: '0',
      width: '100%',
      height: '100%',
      zIndex: '5',
      pointerEvents: 'none',
      background: 'transparent',
    });
    if (getComputedStyle(container).position === 'static') container.style.position = 'relative';
    container.appendChild(canvas);
    try {
      const renderer = new THREE.WebGLRenderer({
        canvas,
        alpha: true,
        premultipliedAlpha: true,
        antialias: true,
      });
      renderer.autoClear = true;
      renderer.setClearColor(0x000000, 0);
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.setPixelRatio(1);
      this.isolatedCanvas = canvas;
      this.isolatedRenderer = renderer;
      return renderer;
    } catch (error) {
      canvas.remove();
      throw error;
    }
  }

  private cameraPose(): CameraPose | null {
    const camera = this.view.camera;
    const position = camera?.position;
    if (position?.longitude == null || position.latitude == null) return null;
    return {
      longitude: position.longitude,
      latitude: position.latitude,
      z: position.z ?? 0,
      heading: camera.heading,
      tilt: camera.tilt,
    };
  }

  private distanceMeters(a: GeoPoint, b: GeoPoint): number {
    if (a.longitude == null || a.latitude == null || b.longitude == null || b.latitude == null)
      return Number.POSITIVE_INFINITY;
    const rad = Math.PI / 180;
    const lat = (a.latitude + b.latitude) * 0.5 * rad;
    return Math.hypot(
      (a.longitude - b.longitude) * Math.cos(lat) * 6378137 * rad,
      (a.latitude - b.latitude) * 6378137 * rad,
      (a.z ?? 0) - (b.z ?? 0),
    );
  }

  private cameraMoved(a: CameraPose, b: CameraPose): boolean {
    const headingDelta = Math.abs(((((a.heading - b.heading) % 360) + 540) % 360) - 180);
    return (
      headingDelta > MAX_CAMERA_PAN_DEGREES ||
      Math.abs(a.tilt - b.tilt) > MAX_CAMERA_PAN_DEGREES ||
      this.distanceMeters(a, b) > 6
    );
  }

  /** A single hit (including a temporarily wrong LOD) must not blink the fire. */
  private commitOcclusion(hidden: boolean): void {
    if (hidden === this.hiddenByBuilding) {
      this.occlusionCandidate = null;
      return;
    }
    const previous = this.occlusionCandidate;
    const count = previous?.hidden === hidden ? previous.count + 1 : 1;
    if (count < OCCLUSION_CONFIRMATIONS) {
      this.occlusionCandidate = { hidden, count };
      return;
    }
    this.occlusionCandidate = null;
    this.hiddenByBuilding = hidden;
    this.node?.requestRender();
  }

  /**
   * Keep a known visibility decision while the camera moves. Sample the
   * actual *rendered* lower flame (not the unscaled 70 m smoke top) and only
   * hide when both samples have building surfaces closer to the camera.
   * If hitTest is unsupported/ambiguous, retain the fire rather than making
   * it vanish for every angle when Blender Metadata is switched on.
   */
  private updateIsolatedOcclusion(blockers: Layer[]): void {
    const placement = this.placement;
    if (this.disposed || this.activeMode !== 'isolated' || !placement || this.occlusionPending)
      return;
    const now = performance.now();
    if (now < this.nextOcclusionAt || now < this.nextOcclusionAllowedAt) return;
    this.nextOcclusionAt = now + OCCLUSION_INTERVAL_MS;
    if (!blockers.length || typeof this.view.hitTest !== 'function') {
      if (!this.warnedHitTest) {
        console.warn('[QTSC Fire] No 3D building hitTest available; keeping fire visible.');
        this.warnedHitTest = true;
      }
      return;
    }
    const camera = this.cameraPose();
    if (!camera) return;

    // Fire grows using strength.scale, so unscaled height is NOT its real height.
    // Keep the ignition fade visible. A just-created fire has strength 0.01,
    // so sampling at its tiny instantaneous height would incorrectly put both
    // rays inside the roof and mark the ENTIRE growing fire as obstructed.
    if (this.strength.scale.y < 0.08) return;
    const activeHeight = Math.max(1, placement.heightMeters * this.strength.scale.y);
    // Three heights plus two side rays: partial obstruction stays visible.
    const targetZ = [0.26, 0.55, 0.82].map((fraction) => this.absoluteZ + activeHeight * fraction);
    const midpointZ = this.absoluteZ + activeHeight * 0.55;
    // Side samples are essential for wide fire GLBs (some QTSC presets exceed
    // 100 m). The centre may be behind a wall while the sides remain exposed.
    // Using heading + scale gives conservative, world-space sample points.
    const halfWidth = Math.max(1, placement.widthMeters * this.strength.scale.x * 0.42);
    const theta = THREE.MathUtils.degToRad(placement.headingDegrees);
    const east = halfWidth * Math.cos(theta);
    const north = halfWidth * Math.sin(theta);
    const longitudePerMeter =
      1 / (111320 * Math.max(0.01, Math.cos(THREE.MathUtils.degToRad(placement.latitude))));
    const latitudePerMeter = 1 / 111320;
    const samplePoints = [
      ...targetZ.map((z) => ({ longitude: placement.longitude, latitude: placement.latitude, z })),
      {
        longitude: placement.longitude - east * longitudePerMeter,
        latitude: placement.latitude - north * latitudePerMeter,
        z: midpointZ,
      },
      {
        longitude: placement.longitude + east * longitudePerMeter,
        latitude: placement.latitude + north * latitudePerMeter,
        z: midpointZ,
      },
    ];
    const samples = samplePoints.map((position) => {
      const geo = new Point({ ...position, spatialReference: { wkid: 4326 } });
      const screen = this.view.toScreen(geo);
      return { geo, screen };
    });
    if (
      samples.some(
        ({ screen }) =>
          !screen ||
          !Number.isFinite(screen.x) ||
          !Number.isFinite(screen.y) ||
          screen.x < 0 ||
          screen.y < 0 ||
          screen.x >= this.view.width ||
          screen.y >= this.view.height,
      )
    )
      return;

    const epoch = this.occlusionEpoch;
    const referenceHeight = activeHeight;
    this.occlusionPending = true;
    this.nextOcclusionAllowedAt = now + OCCLUSION_REFRESH_MS;
    void Promise.all(
      samples.map(async ({ geo, screen }) => {
        if (!screen) return false;
        const hits = await this.view.hitTest({ x: screen.x, y: screen.y }, { include: blockers });
        const fireDistance = this.distanceMeters(camera, geo);
        return hits.results.some((result) => {
          if (result.type !== 'graphic') return false;
          const hit = result as { distance?: number; mapPoint?: GeoPoint };
          // Exclude building footprints on the terrain without discarding a
          // real facade below the roof. Such facades can occlude rooftop fire.
          const groundZ =
            this.absoluteZ - placement.roofHeightAboveGroundMeters - placement.roofOffsetMeters;
          if (hit.mapPoint?.z != null && hit.mapPoint.z < groundZ + 1.2) return false;
          const surfaceDistance =
            typeof hit.distance === 'number' && Number.isFinite(hit.distance)
              ? hit.distance
              : hit.mapPoint
                ? this.distanceMeters(camera, hit.mapPoint)
                : Number.POSITIVE_INFINITY;
          return Number.isFinite(surfaceDistance) && surfaceDistance + 1.5 < fireDistance;
        });
      }),
    )
      .then((blocked) => {
        if (
          this.disposed ||
          epoch !== this.occlusionEpoch ||
          this.activeMode !== 'isolated' ||
          !this.placement
        )
          return;
        const currentCamera = this.cameraPose();
        if (
          !currentCamera ||
          this.cameraMoved(camera, currentCamera) ||
          Math.abs(
            referenceHeight - Math.max(1, this.placement.heightMeters * this.strength.scale.y),
          ) > 1.5
        ) {
          this.nextOcclusionAllowedAt = 0; // refresh on next good viewpoint
          return;
        }
        for (const { geo, screen } of samples) {
          const projected = this.view.toScreen(geo);
          if (
            !screen ||
            !projected ||
            Math.hypot(projected.x - screen.x, projected.y - screen.y) > MAX_SCREEN_DRIFT_PIXELS
          ) {
            this.nextOcclusionAllowedAt = 0;
            return;
          }
        }
        this.commitOcclusion(blocked.every(Boolean));
      })
      .catch((error: unknown) => {
        if (!this.warnedHitTest) {
          console.warn(
            '[QTSC Fire] Building hitTest failed; preserving current fire visibility:',
            error,
          );
          this.warnedHitTest = true;
        }
        this.nextOcclusionAllowedAt = 0;
      })
      .finally(() => {
        this.occlusionPending = false;
      });
  }

  private updateRenderingMode(hasDepth: boolean): void {
    const { blenderVisible, blockers } = this.getBuildingLayers();
    // RenderNode may lose an available depth attachment across layer/LOD
    // changes. Do NOT fail closed / return before a frame is rendered.
    // Both Building and Blender use isolated: shared depth can suppress the GLB.
    // A depth-less native framebuffer also falls back to isolated instead of
    // either hiding fire entirely or drawing it through every 3D building.
    const mode = blenderVisible || blockers.length > 0 || !hasDepth ? 'isolated' : 'native';
    const signature = blockers
      .map((layer) => layer.id)
      .sort()
      .join('|');
    const blockersChanged = signature !== this.blockerSignature;
    this.blockerSignature = signature;
    if (!hasDepth && !this.warnedMissingDepth) {
      this.warnedMissingDepth = true;
      console.warn(
        '[QTSC Fire] ArcGIS composite-color missing depth; using isolated GLB fallback.',
      );
    }
    if (mode !== this.activeMode || blockersChanged) {
      this.activeMode = mode;
      this.occlusionEpoch++;
      this.occlusionCandidate = null;
      this.hiddenByBuilding = false;
      this.nextOcclusionAt = 0;
      this.nextOcclusionAllowedAt = 0;
      // Reuse same model, geometry and AnimationMixer; only WebGL target switches.
      const reason = blenderVisible
        ? 'Blender metadata visible'
        : blockers.length
          ? 'Building layer visible'
          : hasDepth
            ? 'native scene depth available'
            : 'ArcGIS depth unavailable';
      console.info(`[QTSC Fire] Render mode: ${mode} (${reason})`);
    }
    if (this.isolatedCanvas) {
      this.isolatedCanvas.style.display = mode === 'isolated' ? 'block' : 'none';
    }
    if (mode === 'isolated') this.updateIsolatedOcclusion(blockers);
  }

  private renderIntoArcGIS(node: RenderNodeHost): ReturnType<RenderNode['bindRenderTarget']> {
    // Native mode uses shared depth. Blender mode or a depth-less FBO draws
    // into the same isolated WebGL context strategy as PedestrianWalkOverlay.
    const output = node.bindRenderTarget();
    if (this.disposed || this.view.destroyed || !this.placement) return output;
    try {
      const depthAttachment = output.getAttachment(node.gl.DEPTH_STENCIL_ATTACHMENT);
      this.updateRenderingMode(Boolean(depthAttachment));
      const rc = node.camera;
      if (!rc?.projectionMatrix || !rc.viewMatrix || !this.initializeOrigin(this.placement)) {
        return output;
      }
      const p = this.renderInput(this.placement.longitude, this.placement.latitude, this.absoluteZ);
      const coordinate = [0, 0, 0];
      if (!webgl.toRenderCoordinates(this.view, p.value, 0, p.spatialReference, coordinate, 0, 1))
        return output;
      const local = new THREE.Vector3(
        coordinate[0] - this.originRender[0],
        coordinate[1] - this.originRender[1],
        coordinate[2] - this.originRender[2],
      );
      local.applyMatrix4(this.localInverse);
      this.anchor.position.copy(local);
      this.anchor.visible = true;

      this.projectionMatrix.fromArray(rc.projectionMatrix);
      this.viewMatrix.fromArray(rc.viewMatrix);
      this.originMatrix.makeTranslation(
        this.originRender[0],
        this.originRender[1],
        this.originRender[2],
      );
      this.viewMatrix.multiply(this.originMatrix);
      this.camera.projectionMatrix.copy(this.projectionMatrix);
      this.camera.projectionMatrixInverse.copy(this.projectionMatrix).invert();
      this.camera.matrixAutoUpdate = false;
      this.camera.matrixWorldInverse.copy(this.viewMatrix);
      this.camera.matrixWorld.copy(this.viewMatrix).invert();

      if (this.activeMode === 'isolated') {
        const isolated = this.ensureIsolatedRenderer(node);
        const width = Math.max(1, Math.round(this.view.width));
        const height = Math.max(1, Math.round(this.view.height));
        const ratio = getRenderProfile().isolatedScale;
        if (isolated.getPixelRatio() !== ratio) isolated.setPixelRatio(ratio);
        if (
          this.isolatedCanvas?.width !== Math.floor(width * ratio) ||
          this.isolatedCanvas?.height !== Math.floor(height * ratio)
        ) {
          isolated.setSize(width, height, false);
        }
        // Blender visibility alone must NEVER hide the fire. Only a stable,
        // positively confirmed 3D building occlusion may hide the whole GLB.
        this.anchor.visible = !this.hiddenByBuilding;
        isolated.render(this.scene, this.camera);
      } else {
        const renderer = this.ensureRenderer(node);
        const gl = node.gl;
        renderer.resetState();
        // Rebind ArcGIS's framebuffer AFTER resetting Three's cached GL state.
        // Rendering to the default framebuffer here would defeat scene depth.
        node.bindRenderTarget();
        const viewport = gl.getParameter(gl.VIEWPORT) as Int32Array;
        renderer.setViewport(viewport[0], viewport[1], viewport[2], viewport[3]);
        gl.enable(gl.DEPTH_TEST);
        gl.depthMask(false);
        renderer.render(this.scene, this.camera);
        renderer.resetState();
        node.resetWebGLState();
      }
      this.firstFrameRendered = true;
      this.failedFrames = 0;
    } catch (error) {
      this.failedFrames++;
      if (this.failedFrames <= 4) console.warn('[QTSC Fire RenderNode] Frame failed:', error);
      try {
        node.resetWebGLState();
      } catch {
        /* context might already be lost */
      }
    }
    return output;
  }

  destroy(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.node?.destroy();
    this.node = undefined;
    this.occlusionEpoch++;
    this.renderer?.dispose();
    this.renderer = undefined;
    this.isolatedRenderer?.dispose();
    // Only lose the owned canvas context, never ArcGIS shared WebGL.
    this.isolatedRenderer?.forceContextLoss();
    this.isolatedRenderer = undefined;
    this.isolatedCanvas?.remove();
    this.isolatedCanvas = undefined;
    this.scene.clear();
  }
}
