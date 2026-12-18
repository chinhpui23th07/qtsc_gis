import { getRenderProfile } from '@core/performance/render-quality';
/** Stable isolated GLB rendering; building layers only affect occlusion. */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { clone as cloneSkinned } from 'three/addons/utils/SkeletonUtils.js';
import RenderNode from '@arcgis/core/views/3d/webgl/RenderNode.js';
import * as webgl from '@arcgis/core/views/3d/webgl.js';
import SpatialReference from '@arcgis/core/geometry/SpatialReference.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import type Point from '@arcgis/core/geometry/Point.js';
import type Layer from '@arcgis/core/layers/Layer.js';
import type GroupLayer from '@arcgis/core/layers/GroupLayer.js';
import type { PedestrianModelConfig } from '../config/pedestrian-simulation.config';

export type WalkPosition = {
  id: string;
  longitude: number;
  latitude: number;
  elevationMeters: number; // absolute terrain elevation in map units, NOT a screen offset
  headingDegrees: number;
  model: PedestrianModelConfig;
  speedMetersPerSecond: number;
};

type Walker = { object: THREE.Group; mixer: THREE.AnimationMixer; pendingAnimation: number };
type SceneAsset = { scene: THREE.Group; animations: THREE.AnimationClip[] };
type RenderNodeHost = RenderNode & { render(inputs: unknown[]): unknown };
type GeoPoint = { longitude?: number | null; latitude?: number | null; z?: number | null };
type CameraPose = { longitude: number; latitude: number; z: number; heading: number; tilt: number };
const BLENDER_METADATA_NAME = 'qtscbuildingsblendermetadata';
const OCCLUSION_INTERVAL_MS = 150;
const OCCLUSION_ACTOR_REFRESH_MS = 300;
const OCCLUSION_CONCURRENCY = 3;
/** Changes from visible to hidden (and back) require consecutive agreements. */
const OCCLUSION_CONFIRMATIONS = 2;
/** A result from an old camera position is not authoritative after a large pan. */
const OCCLUSION_MAX_CAMERA_PAN_DEGREES = 7;
const OCCLUSION_MAX_SCREEN_DRIFT_PIXELS = 28;

export class PedestrianWalkOverlay {
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.PerspectiveCamera();
  private readonly world = new THREE.Group();
  private readonly people = new Map<string, Walker>();
  private readonly templates = new Map<string, Promise<SceneAsset>>();
  private readonly loader = new GLTFLoader();
  private readonly ktx2 = new KTX2Loader();
  private readonly sceneView: SceneView;
  private node?: RenderNodeHost;
  private renderer?: THREE.WebGLRenderer;
  /** GLBs that have actually rendered in the currently active pipeline. */
  private renderedActorIds = new Set<string>();
  private activeMode: 'native' | 'isolated' = 'isolated';
  private blockerKey: string | null = null;
  private lastRenderedMode: 'native' | 'isolated' | null = null;
  private isolatedRenderer?: THREE.WebGLRenderer;
  private isolatedCanvas?: HTMLCanvasElement;
  private pointCtor?: typeof Point;
  private hiddenByBuilding = new Map<string, boolean>();
  /** Hysteresis prevents one erroneous 3D hit (e.g. LOD transition) from blinking a walker. */
  private occlusionCandidate = new Map<string, { hidden: boolean; count: number }>();
  private occlusionPending = new Map<string, number>();
  private occlusionCheckedAt = new Map<string, number>();
  private occlusionEpoch = 0;
  private nextOcclusionAt = 0;
  private noHitTestWarningShown = false;
  private readonly scratchRenderCoordinates = [0, 0, 0];
  private readonly scratchLocal = new THREE.Vector3();
  private disposed = false;
  private visible = true;
  private failedFrames = 0;
  private positions: WalkPosition[] = [];
  private deltaSeconds = 0;
  private originPosition: [number, number, number] | null = null;
  private readonly originRender = [0, 0, 0];
  private readonly originTransform = new THREE.Matrix4();
  private readonly localInverse = new THREE.Matrix4();
  private readonly originMatrix = new THREE.Matrix4();
  private readonly projectionMatrix = new THREE.Matrix4();
  private readonly viewMatrix = new THREE.Matrix4();

  private constructor(view: SceneView) {
    this.sceneView = view;
    this.scene.add(this.world);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x64707c, 1.05));
    const sun = new THREE.DirectionalLight(0xffffff, 1.25);
    sun.position.set(-10, 20, 30);
    this.scene.add(sun);
    this.loader.setMeshoptDecoder(MeshoptDecoder);
    this.loader.setKTX2Loader(this.ktx2);
    this.ktx2.setWorkerLimit(1);
  }

  static async create(view: SceneView, PointClass: typeof Point): Promise<PedestrianWalkOverlay> {
    const overlay = new PedestrianWalkOverlay(view);
    overlay.pointCtor = PointClass;
    // A new RenderNode is registered by ArcGIS when constructed with a view.
    // The class itself is deliberately constructed lazily to prevent using DOM during SSR.
    const Node = RenderNode.createSubclass({
      constructor: function (this: RenderNodeHost) {
        Object.assign(this, {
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

  /** Hide only the rendered pedestrians; route positions and animation keep advancing. */
  setVisible(visible: boolean): void {
    if (this.disposed || this.visible === visible) return;
    this.visible = visible;
    if (this.isolatedCanvas) this.isolatedCanvas.style.display = visible ? 'block' : 'none';
    this.node?.requestRender();
  }

  private ensureRenderer(node: RenderNodeHost): void {
    if (this.renderer) return;
    const gl = node.gl;
    if (!gl) throw new Error('SceneView WebGL2 context is not ready');
    const canvas = gl.canvas as HTMLCanvasElement;
    // ArcGIS and Three.js share this context. 3D texture uploads require both flags off.
    node.resetWebGLState();
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    try {
      this.renderer = new THREE.WebGLRenderer({
        canvas,
        context: gl,
        alpha: true,
        premultipliedAlpha: true,
      });
    } finally {
      node.resetWebGLState();
    }
    this.renderer.autoClear = false;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.setPixelRatio(1);
    this.ktx2.setTranscoderPath(new URL('assets/ktx2/', document.baseURI).href);
    this.ktx2.detectSupport(this.renderer);
  }

  /** Find Blender metadata and build a list of actual 3D building occluders.
   * Respect parent GroupLayer visibility, not just the child layer checkbox.
   */
  private getBuildingLayers(): { blenderVisible: boolean; blockers: Layer[] } {
    let blenderVisible = false;
    const blockers: Layer[] = [];
    const visit = (layer: Layer, parentVisible: boolean): void => {
      if (!parentVisible || !layer.visible) return;
      if (layer.type === 'group') {
        for (const child of (layer as GroupLayer).layers.toArray()) visit(child, true);
        return;
      }
      const name = `${layer.id} ${layer.title || ''}`.toLowerCase();
      const normalizedName = name.replace(/[^a-z0-9]/g, '');
      const blender = normalizedName.includes(BLENDER_METADATA_NAME);
      if (blender) blenderVisible = true;
      // Do NOT include every SceneLayer: roads, pavement and landscaping also
      // use SceneLayer, and their hit tests incorrectly hid walkers in open air.
      // Restrict ray hits to known building/mesh layers (including Blender).
      const buildingName = /building|buildings|\bmesh\b|model.*3d/.test(name);
      const buildingType =
        layer.type === 'scene' ||
        layer.type === 'building-scene' ||
        layer.type === 'integrated-mesh' ||
        layer.type === 'feature' ||
        layer.type === 'graphics';
      if (
        blender ||
        layer.type === 'building-scene' ||
        layer.type === 'integrated-mesh' ||
        (buildingType && buildingName)
      ) {
        blockers.push(layer);
      }
    };
    for (const layer of this.sceneView.map?.layers.toArray() ?? []) visit(layer, true);
    return { blenderVisible, blockers };
  }

  /** Separate canvas avoids Blender metadata corrupting the RenderNode depth
   * state, while preserving skeletal GLB animation in the v4 renderer.
   */
  private ensureIsolatedRenderer(node: RenderNodeHost): THREE.WebGLRenderer {
    if (this.isolatedRenderer) return this.isolatedRenderer;
    if (!node.gl) throw new Error('SceneView WebGL context is not ready');
    const container = this.sceneView.container;
    if (!(container instanceof HTMLElement)) {
      throw new Error('SceneView container is not an HTMLElement');
    }
    const canvas = document.createElement('canvas');
    canvas.className = 'pedestrian-walk-isolated-canvas';
    Object.assign(canvas.style, {
      position: 'absolute',
      inset: '0',
      width: '100%',
      height: '100%',
      pointerEvents: 'none',
      zIndex: '5',
      display: this.visible ? 'block' : 'none',
      background: 'transparent',
    });
    if (getComputedStyle(container).position === 'static') container.style.position = 'relative';
    container.appendChild(canvas);
    try {
      const renderer = new THREE.WebGLRenderer({
        canvas,
        alpha: true,
        premultipliedAlpha: true,
        antialias: false,
      });
      renderer.autoClear = true;
      renderer.setClearColor(0x000000, 0);
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.setPixelRatio(1);
      this.ktx2.setTranscoderPath(new URL('assets/ktx2/', document.baseURI).href);
      this.ktx2.detectSupport(renderer);
      this.isolatedCanvas = canvas;
      this.isolatedRenderer = renderer;
      return renderer;
    } catch (error) {
      canvas.remove();
      throw error;
    }
  }

  private cameraPose(): CameraPose | null {
    const camera = this.sceneView.camera;
    const position = camera?.position;
    if (!position || position.longitude == null || position.latitude == null) return null;
    return {
      longitude: position.longitude,
      latitude: position.latitude,
      z: position.z ?? 0,
      heading: camera.heading,
      tilt: camera.tilt,
    };
  }

  private distanceMeters(a: GeoPoint, b: GeoPoint): number {
    if (a.longitude == null || a.latitude == null || b.longitude == null || b.latitude == null) {
      return Number.POSITIVE_INFINITY;
    }
    const rad = Math.PI / 180;
    const latitude = (a.latitude + b.latitude) * 0.5 * rad;
    return Math.hypot(
      (a.longitude - b.longitude) * Math.cos(latitude) * 6378137 * rad,
      (a.latitude - b.latitude) * 6378137 * rad,
      (a.z ?? 0) - (b.z ?? 0),
    );
  }

  private cameraChangedTooFar(a: CameraPose, b: CameraPose): boolean {
    const headingDiff = Math.abs(((((a.heading - b.heading) % 360) + 540) % 360) - 180);
    return (
      headingDiff > OCCLUSION_MAX_CAMERA_PAN_DEGREES ||
      Math.abs(a.tilt - b.tilt) > OCCLUSION_MAX_CAMERA_PAN_DEGREES ||
      this.distanceMeters(a, b) > 6
    );
  }

  /**
   * Do NOT discard known visibility when orbiting. V5 cleared the occlusion map
   * every time the camera moved ~1.5 degrees, so the GLB vanished while the
   * ArcGIS fallback toggled in and out. Keep the last confirmed state until a
   * newer, validated hit test actually changes it.
   */
  private commitOcclusion(actorId: string, hidden: boolean): void {
    const previous = this.hiddenByBuilding.get(actorId);
    if (previous === hidden) {
      this.occlusionCandidate.delete(actorId);
      return;
    }
    if (previous === undefined) {
      // First valid test resolves the initial native-graphic fallback.
      this.hiddenByBuilding.set(actorId, hidden);
      this.occlusionCandidate.delete(actorId);
      this.node?.requestRender();
      return;
    }
    const candidate = this.occlusionCandidate.get(actorId);
    const count = candidate?.hidden === hidden ? candidate.count + 1 : 1;
    if (count < OCCLUSION_CONFIRMATIONS) {
      this.occlusionCandidate.set(actorId, { hidden, count });
      return;
    }
    this.occlusionCandidate.delete(actorId);
    this.hiddenByBuilding.set(actorId, hidden);
    this.node?.requestRender();
  }

  /**
   * ArcGIS 3D hitTest is async. Never use one failed/stale request to switch
   * back to the nonanimated ArcGIS symbol. Test building geometry only; keep
   * successful occlusion results stable during camera navigation, and refresh
   * them without waiting for SceneView.stationary to become true.
   */
  private updateIsolatedOcclusion(blockers: Layer[]): void {
    const PointClass = this.pointCtor;
    if (this.disposed || this.activeMode !== 'isolated' || !PointClass) return;
    const now = performance.now();
    if (now < this.nextOcclusionAt) return;
    this.nextOcclusionAt = now + OCCLUSION_INTERVAL_MS;
    if (!blockers.length) {
      for (const position of this.positions) this.hiddenByBuilding.set(position.id, false);
      return;
    }
    if (typeof this.sceneView.hitTest !== 'function') {
      if (!this.noHitTestWarningShown) {
        console.warn('[Pedestrians] Cannot verify Blender building occlusion (no hitTest/layers).');
        this.noHitTestWarningShown = true;
      }
      // Unknown actors continue using ArcGIS 3D fallback, not a canvas that
      // would draw them through a building. Do not erase existing known states.
      return;
    }
    const camera = this.cameraPose();
    if (!camera) return;
    const candidates = [...this.positions].sort(
      (a, b) =>
        (this.occlusionCheckedAt.get(a.id) ?? -1) - (this.occlusionCheckedAt.get(b.id) ?? -1),
    );
    for (const position of candidates) {
      if (this.occlusionPending.size >= OCCLUSION_CONCURRENCY) break;
      if (this.occlusionPending.has(position.id)) continue;
      if (
        now - (this.occlusionCheckedAt.get(position.id) ?? -Infinity) <
        OCCLUSION_ACTOR_REFRESH_MS
      )
        continue;
      const point = new PointClass({
        longitude: position.longitude,
        latitude: position.latitude,
        z: position.elevationMeters + position.model.heightMeters * 0.5,
        spatialReference: { wkid: 4326 },
      });
      const screen = this.sceneView.toScreen(point);
      if (
        !screen ||
        !Number.isFinite(screen.x) ||
        !Number.isFinite(screen.y) ||
        screen.x < 0 ||
        screen.y < 0 ||
        screen.x >= this.sceneView.width ||
        screen.y >= this.sceneView.height
      ) {
        // Don't turn an offscreen actor into a persistent 'building hidden' hit.
        // A later in-screen sample will decide its actual building occlusion.
        continue;
      }
      const requestEpoch = this.occlusionEpoch;
      const projected = { ...position };
      const testScreen = { x: screen.x, y: screen.y };
      this.occlusionPending.set(position.id, requestEpoch);
      this.occlusionCheckedAt.set(position.id, now);
      void this.sceneView
        .hitTest(testScreen, { include: blockers })
        .then((hits) => {
          if (
            this.disposed ||
            requestEpoch !== this.occlusionEpoch ||
            this.activeMode !== 'isolated'
          )
            return;
          const latest = this.positions.find((p) => p.id === position.id);
          const currentCamera = this.cameraPose();
          if (
            !latest ||
            !currentCamera ||
            this.cameraChangedTooFar(camera, currentCamera) ||
            this.distanceMeters(projected, latest) > 1.5
          ) {
            // Discard only this stale result; keep the last stable visibility.
            this.occlusionCheckedAt.delete(position.id);
            return;
          }
          const currentPoint = new PointClass({
            longitude: latest.longitude,
            latitude: latest.latitude,
            z: latest.elevationMeters + latest.model.heightMeters * 0.5,
            spatialReference: { wkid: 4326 },
          });
          const currentScreen = this.sceneView.toScreen(currentPoint);
          if (
            !currentScreen ||
            Math.hypot(currentScreen.x - screen.x, currentScreen.y - screen.y) >
              OCCLUSION_MAX_SCREEN_DRIFT_PIXELS
          ) {
            this.occlusionCheckedAt.delete(position.id);
            return;
          }
          const walkerPoint: GeoPoint = {
            longitude: projected.longitude,
            latitude: projected.latitude,
            z: projected.elevationMeters + projected.model.heightMeters * 0.5,
          };
          const walkerDistance = this.distanceMeters(camera, walkerPoint);
          const hidden = hits.results.some((result) => {
            if (result.type !== 'graphic') return false;
            const hit = result as { distance?: number; mapPoint?: GeoPoint };
            // Ground/footprint surfaces sometimes belong to a buildings-named
            // layer. They are not a facade in front of the walker's chest.
            if (hit.mapPoint?.z != null && hit.mapPoint.z < projected.elevationMeters + 0.2)
              return false;
            const surfaceDistance =
              typeof hit.distance === 'number' && Number.isFinite(hit.distance)
                ? hit.distance
                : hit.mapPoint?.z != null
                  ? this.distanceMeters(camera, hit.mapPoint)
                  : Number.POSITIVE_INFINITY;
            return Number.isFinite(surfaceDistance) && surfaceDistance + 0.8 < walkerDistance;
          });
          this.commitOcclusion(position.id, hidden);
        })
        .catch((error: unknown) => {
          if (requestEpoch !== this.occlusionEpoch || this.disposed) return;
          this.occlusionCheckedAt.delete(position.id);
          if (!this.noHitTestWarningShown) {
            console.warn('[Pedestrians] 3D occlusion hitTest failed:', error);
            this.noHitTestWarningShown = true;
          }
        })
        .finally(() => {
          if (this.occlusionPending.get(position.id) === requestEpoch) {
            this.occlusionPending.delete(position.id);
          }
        });
    }
  }

  async add(position: WalkPosition): Promise<boolean> {
    if (this.disposed) return false;
    try {
      // Wait for the isolated renderer to initialize its KTX2 capabilities.
      for (let i = 0; i < 100 && !this.isolatedRenderer && !this.disposed; i++) {
        this.node?.requestRender();
        await new Promise<void>((resolve) => setTimeout(resolve, 50));
      }
      if (this.disposed || !this.isolatedRenderer) return false;
      let asset = this.templates.get(position.model.modelPath);
      if (!asset) {
        const url = new URL(position.model.modelPath, document.baseURI).href;
        asset = this.loader.loadAsync(url).then((gltf) => ({
          scene: gltf.scene,
          animations: gltf.animations,
        }));
        this.templates.set(position.model.modelPath, asset);
      }
      const template = await asset;
      if (this.disposed) return false;
      const clip = template.animations.find(
        (item) => item.name.toLowerCase() === position.model.walkAnimationName.toLowerCase(),
      );
      if (!clip) throw new Error(`Missing walk animation in ${position.model.modelPath}`);

      const person = cloneSkinned(template.scene);
      const bounds = new THREE.Box3().setFromObject(person);
      const nativeHeight = Math.max(0.001, bounds.max.y - bounds.min.y);
      const scale = position.model.heightMeters / nativeHeight;
      person.scale.setScalar(scale);
      person.position.y = -bounds.min.y * scale;
      person.traverse((part) => {
        part.frustumCulled = false;
      });

      // ArcGIS local render coordinates: east(X), north(Y), up(Z).
      // GLB: right(X), up(Y), forward(Z).
      const orientation = new THREE.Group();
      orientation.rotation.x = Math.PI / 2;
      orientation.add(person);
      const anchor = new THREE.Group();
      anchor.add(orientation);
      this.world.add(anchor);
      const mixer = new THREE.AnimationMixer(person);
      mixer.clipAction(clip).setLoop(THREE.LoopRepeat, Infinity).play();
      this.people.set(position.id, { object: anchor, mixer, pendingAnimation: 0 });
      this.node?.requestRender();
      return true;
    } catch (error) {
      console.warn('[Pedestrian RenderNode] GLB unavailable, retaining ArcGIS graphic:', error);
      return false;
    }
  }

  isHealthy(): boolean {
    return !this.disposed && this.failedFrames < 4;
  }

  /** Only use the ArcGIS 3D graphic before a GLB has rendered or before the
   * very first Blender occlusion sample; never toggle it during camera orbit.
   */
  hasRenderedFrame(actorId: string): boolean {
    return this.lastRenderedMode === this.activeMode && this.renderedActorIds.has(actorId);
  }

  render(positions: WalkPosition[], deltaSeconds: number): void {
    if (this.disposed) return;
    this.positions = positions;
    this.deltaSeconds = Math.min(0.1, this.deltaSeconds + Math.max(0, deltaSeconds));
    const { blockers } = this.getBuildingLayers();
    const key = blockers
      .map((layer) => layer.id)
      .sort()
      .join('|');
    if (key !== this.blockerKey) {
      this.blockerKey = key;
      this.occlusionEpoch++;
      this.occlusionCandidate.clear();
      this.occlusionPending.clear();
      this.occlusionCheckedAt.clear();
      this.nextOcclusionAt = 0;
      // Recheck hidden actors immediately when an occluder is removed.
      this.hiddenByBuilding.clear();
    }
    this.updateIsolatedOcclusion(blockers);
    this.node?.requestRender();
  }

  /** WGS84 inputs must be projected in a local 3857 SceneView. */
  private renderInput(
    longitude: number,
    latitude: number,
    z: number,
  ): {
    value: [number, number, number];
    spatialReference: SpatialReference;
  } {
    if (this.sceneView.viewingMode === 'local') {
      const sr = this.sceneView.spatialReference;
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
      if (sr.wkid === 4326) {
        return { value: [longitude, latitude, z], spatialReference: sr };
      }
      throw new Error(`Unsupported local SceneView spatial reference: ${sr.wkid}`);
    }
    return { value: [longitude, latitude, z], spatialReference: SpatialReference.WGS84 };
  }

  private renderIntoArcGIS(node: RenderNodeHost): ReturnType<RenderNode['bindRenderTarget']> {
    const output = node.bindRenderTarget();
    if (this.disposed) return output;
    if (!this.visible) {
      if (this.isolatedCanvas) this.isolatedCanvas.style.display = 'none';
      return output;
    }
    if (this.isolatedCanvas) this.isolatedCanvas.style.display = 'block';
    try {
      if (this.activeMode === 'isolated') {
        this.ensureIsolatedRenderer(node);
      } else {
        this.ensureRenderer(node);
      }
      const rc = node.camera;
      if (!rc) return output;
      const cameraProjection = rc.projectionMatrix;
      const cameraView = rc.viewMatrix;
      if (!cameraProjection || !cameraView) return output;

      // Single double-precision geographic origin close to all QTSC paths.
      if (!this.originPosition) {
        const first = this.positions[0];
        if (!first) return output;
        this.originPosition = [first.longitude, first.latitude, first.elevationMeters];
        const origin = this.renderInput(...this.originPosition);
        const transformed = webgl.toRenderCoordinates(
          this.sceneView,
          origin.value,
          0,
          origin.spatialReference,
          this.originRender,
          0,
          1,
        );
        const frame = webgl.renderCoordinateTransformAt(
          this.sceneView,
          origin.value,
          origin.spatialReference,
        );
        if (!transformed || !frame) {
          this.originPosition = null;
          return output;
        }
        this.originTransform.fromArray(frame);
        this.originTransform.setPosition(0, 0, 0);
        this.localInverse.copy(this.originTransform).invert();
        this.world.matrixAutoUpdate = false;
        this.world.matrix.copy(this.originTransform);
      }

      const renderCoordinates = this.scratchRenderCoordinates;
      const local = this.scratchLocal;
      const profile = getRenderProfile();
      const cameraPosition = this.sceneView.camera.position;
      for (const p of this.positions) {
        const walker = this.people.get(p.id);
        if (!walker) continue;
        const point = this.renderInput(p.longitude, p.latitude, p.elevationMeters);
        const res = webgl.toRenderCoordinates(
          this.sceneView,
          point.value,
          0,
          point.spatialReference,
          renderCoordinates,
          0,
          1,
        );
        if (!res) {
          walker.object.visible = false;
          continue;
        }
        local.set(
          renderCoordinates[0] - this.originRender[0],
          renderCoordinates[1] - this.originRender[1],
          renderCoordinates[2] - this.originRender[2],
        );
        local.applyMatrix4(this.localInverse);
        // Never paint an isolated GLB through a visible building. Keep native
        // mode behavior exactly as the original refactor.
        walker.object.visible =
          this.activeMode !== 'isolated' || this.hiddenByBuilding.get(p.id) !== true;
        walker.object.position.copy(local);
        // +Z in a GLB points backwards after our X-axis axis conversion.
        walker.object.rotation.z = Math.PI - THREE.MathUtils.degToRad(p.headingDegrees);
        const walkRate = THREE.MathUtils.clamp(p.speedMetersPerSecond / 1.15, 0.65, 1.6);
        // Hidden walkers do not need skeletal evaluation. Resume their walk
        // cycle when visible again; route movement remains independent.
        if (walker.object.visible && this.deltaSeconds > 0) {
          const lat = cameraPosition.latitude;
          const lon = cameraPosition.longitude;
          const distance =
            typeof lat === 'number' && typeof lon === 'number'
              ? Math.hypot(
                  (lat - p.latitude) * 111320,
                  (lon - p.longitude) * 111320 * Math.cos((p.latitude * Math.PI) / 180),
                  (cameraPosition.z ?? p.elevationMeters) - p.elevationMeters,
                )
              : 0;
          const hz = distance > 250 ? profile.farAnimationHz : profile.nearAnimationHz;
          walker.pendingAnimation += this.deltaSeconds;
          if (walker.pendingAnimation >= 1 / hz) {
            walker.mixer.update(walker.pendingAnimation * walkRate);
            walker.pendingAnimation = 0;
          }
        } else if (!walker.object.visible) {
          walker.pendingAnimation = 0;
        }
      }

      this.deltaSeconds = 0;
      this.projectionMatrix.fromArray(cameraProjection);
      this.viewMatrix.fromArray(cameraView);
      // Camera must use the same rebased origin as the actor positions.
      this.originMatrix.makeTranslation(
        this.originRender[0],
        this.originRender[1],
        this.originRender[2],
      );
      this.viewMatrix.multiply(this.originMatrix);
      this.camera.projectionMatrix.copy(this.projectionMatrix);
      this.camera.projectionMatrixInverse.copy(this.camera.projectionMatrix).invert();
      this.camera.matrixAutoUpdate = false;
      this.camera.matrixWorldInverse.copy(this.viewMatrix);
      this.camera.matrixWorld.copy(this.camera.matrixWorldInverse).invert();

      if (this.activeMode === 'isolated') {
        const isolated = this.ensureIsolatedRenderer(node);
        const width = Math.max(1, Math.round(this.sceneView.width));
        const height = Math.max(1, Math.round(this.sceneView.height));
        const ratio = getRenderProfile().isolatedScale;
        if (isolated.getPixelRatio() !== ratio) isolated.setPixelRatio(ratio);
        if (
          this.isolatedCanvas?.width !== Math.floor(width * ratio) ||
          this.isolatedCanvas?.height !== Math.floor(height * ratio)
        ) {
          isolated.setSize(width, height, false);
        }
        // Clear every frame so a newly occluded walker is removed immediately.
        isolated.render(this.scene, this.camera);
        // Successful frame counts even when the actor is intentionally hidden by
        // a facade: don't show a second, static ArcGIS fallback on top of it.
        this.renderedActorIds = new Set(
          this.positions
            .filter((position) => this.people.has(position.id))
            .map((position) => position.id),
        );
      } else {
        // Original refactor render path, unchanged when Blender is not visible.
        const renderer = this.renderer;
        if (!renderer) return output;
        const gl = node.gl;
        const width = gl.drawingBufferWidth;
        const height = gl.drawingBufferHeight;
        renderer.setViewport(0, 0, width, height);
        renderer.resetState();
        node.bindRenderTarget();
        gl.enable(gl.DEPTH_TEST);
        gl.depthMask(true);
        renderer.render(this.scene, this.camera);
        renderer.resetState();
        node.resetWebGLState();
        this.renderedActorIds = new Set(
          this.positions
            .filter((position) => this.people.get(position.id)?.object.visible)
            .map((position) => position.id),
        );
      }
      this.lastRenderedMode = this.activeMode;
      this.failedFrames = 0;
    } catch (error) {
      this.failedFrames++;
      if (this.failedFrames <= 4) console.warn('[Pedestrian RenderNode] Frame error:', error);
    } finally {
      node.resetWebGLState();
    }
    return output;
  }

  destroy(): void {
    if (this.disposed) return;
    this.disposed = true;
    for (const person of this.people.values()) {
      person.mixer.stopAllAction();
      const root = person.mixer.getRoot();
      person.mixer.uncacheRoot(root);
      person.object.traverse((part: THREE.Object3D) => {
        if (part instanceof THREE.SkinnedMesh) part.skeleton.dispose();
      });
    }
    this.world.clear();
    // Clones share template geometry/material/texture: dispose once, including late loads.
    for (const pending of this.templates.values()) {
      void pending
        .then(({ scene }) => {
          const geometries = new Set<THREE.BufferGeometry>();
          const materials = new Set<THREE.Material>();
          const textures = new Set<THREE.Texture>();
          scene.traverse((part) => {
            if (!(part instanceof THREE.Mesh)) return;
            geometries.add(part.geometry);
            for (const material of Array.isArray(part.material) ? part.material : [part.material]) {
              materials.add(material);
              for (const value of Object.values(material)) {
                if (value instanceof THREE.Texture) textures.add(value);
              }
            }
            if (part instanceof THREE.SkinnedMesh) part.skeleton.dispose();
          });
          textures.forEach((texture) => texture.dispose());
          materials.forEach((material) => material.dispose());
          geometries.forEach((geometry) => geometry.dispose());
        })
        .catch(() => undefined);
    }
    this.templates.clear();
    this.people.clear();
    this.positions = [];
    this.node?.destroy();
    this.node = undefined;
    this.ktx2.dispose();
    this.renderer?.dispose();
    this.renderer = undefined;
    this.isolatedRenderer?.dispose();
    this.isolatedRenderer?.forceContextLoss();
    this.isolatedRenderer = undefined;
    this.isolatedCanvas?.remove();
    this.isolatedCanvas = undefined;
    this.hiddenByBuilding.clear();
    this.occlusionPending.clear();
    this.occlusionCheckedAt.clear();
    this.occlusionCandidate.clear();
    this.occlusionEpoch++;
    this.renderedActorIds.clear();
  }
}
