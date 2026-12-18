/**
 * Three.js GLB vehicle renderer hosted by an ArcGIS RenderNode.
 * The coordinate conversion and camera rebasing intentionally follow the
 * pedestrian GLB overlay so both simulations share the same SceneView space.
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import RenderNode from '@arcgis/core/views/3d/webgl/RenderNode.js';
import * as webgl from '@arcgis/core/views/3d/webgl.js';
import SpatialReference from '@arcgis/core/geometry/SpatialReference.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import type Point from '@arcgis/core/geometry/Point.js';
import type { TrafficVehicleModelConfig } from '../config/traffic-vehicle.config';

export type TrafficVehiclePosition = {
  id: string;
  longitude: number;
  latitude: number;
  elevationMeters: number;
  headingDegrees: number;
  model: TrafficVehicleModelConfig;
};

type RenderNodeHost = RenderNode & { render(inputs: unknown[]): unknown };
type VehicleObject = { object: THREE.Group };

export class TrafficVehicleOverlay {
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.PerspectiveCamera();
  private readonly world = new THREE.Group();
  private readonly vehicles = new Map<string, VehicleObject>();
  private readonly templates = new Map<string, Promise<THREE.Group>>();
  private readonly loader = new GLTFLoader();
  private readonly ktx2 = new KTX2Loader();
  private readonly sceneView: SceneView;
  private node?: RenderNodeHost;
  private renderer?: THREE.WebGLRenderer;
  private positions: TrafficVehiclePosition[] = [];
  private originPosition: [number, number, number] | null = null;
  private readonly originRender = [0, 0, 0];
  private readonly originTransform = new THREE.Matrix4();
  private readonly localInverse = new THREE.Matrix4();
  private readonly originMatrix = new THREE.Matrix4();
  private readonly projectionMatrix = new THREE.Matrix4();
  private readonly viewMatrix = new THREE.Matrix4();
  private readonly renderedActorIds = new Set<string>();
  private disposed = false;
  private failedFrames = 0;
  private lastSuccessfulFrame = false;
  private actorGeneration = 0;

  private constructor(view: SceneView) {
    this.sceneView = view;
    this.scene.add(this.world);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x66717c, 1.1));
    const sun = new THREE.DirectionalLight(0xffffff, 1.15);
    sun.position.set(-12, 18, 24);
    this.scene.add(sun);
    this.loader.setMeshoptDecoder(MeshoptDecoder);
    this.loader.setKTX2Loader(this.ktx2);
  }

  static async create(view: SceneView, PointClass: typeof Point): Promise<TrafficVehicleOverlay> {
    const overlay = new TrafficVehicleOverlay(view);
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

  private ensureRenderer(node: RenderNodeHost): void {
    if (this.renderer) return;
    const gl = node.gl;
    if (!gl) throw new Error('ArcGIS WebGL context is not ready for vehicle rendering.');
    this.renderer = new THREE.WebGLRenderer({
      canvas: gl.canvas as HTMLCanvasElement,
      context: gl,
      alpha: true,
      premultipliedAlpha: true,
    });
    this.renderer.autoClear = false;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.setPixelRatio(1);
    this.ktx2.setTranscoderPath(new URL('assets/ktx2/', document.baseURI).href);
    this.ktx2.detectSupport(this.renderer);
  }

  async add(position: TrafficVehiclePosition): Promise<boolean> {
    if (this.disposed) return false;
    const generation = this.actorGeneration;
    try {
      // RenderNode receives its WebGL context on its first render callback.
      for (let attempt = 0; attempt < 100 && !this.renderer && !this.disposed; attempt++) {
        this.node?.requestRender();
        await new Promise<void>((resolve) => setTimeout(resolve, 50));
      }
      if (this.disposed || generation !== this.actorGeneration || !this.renderer) return false;

      let templatePromise = this.templates.get(position.model.modelPath);
      if (!templatePromise) {
        const url = new URL(position.model.modelPath, document.baseURI).href;
        templatePromise = this.loader.loadAsync(url).then((gltf) => gltf.scene);
        this.templates.set(position.model.modelPath, templatePromise);
      }
      const template = await templatePromise;
      if (this.disposed || generation !== this.actorGeneration) return false;

      const vehicle = template.clone(true);
      vehicle.updateMatrixWorld(true);
      const bounds = new THREE.Box3().setFromObject(vehicle);
      const nativeWidth = Math.max(0.001, bounds.max.x - bounds.min.x);
      const scale = position.model.widthMeters / nativeWidth;
      vehicle.scale.setScalar(scale);
      vehicle.position.y = -bounds.min.y * scale;
      vehicle.traverse((part) => {
        part.frustumCulled = false;
        if (part instanceof THREE.Mesh) {
          part.castShadow = true;
          part.receiveShadow = true;
        }
      });

      // GLB convention: +Y up, +Z forward. Convert up to ArcGIS local +Z;
      // the parent yaw then maps the model nose to the route's compass heading.
      const axis = new THREE.Group();
      axis.rotation.x = Math.PI / 2;
      axis.add(vehicle);
      const anchor = new THREE.Group();
      anchor.add(axis);
      this.world.add(anchor);
      this.vehicles.set(position.id, { object: anchor });
      this.node?.requestRender();
      return true;
    } catch (error) {
      console.warn(
        `[Traffic GLB] Could not load ${position.model.modelPath}; native fallback remains visible.`,
        error,
      );
      return false;
    }
  }

  render(positions: TrafficVehiclePosition[]): void {
    if (this.disposed) return;
    this.positions = positions;
    this.node?.requestRender();
  }

  clearActors(): void {
    if (this.disposed) return;
    this.actorGeneration++;
    for (const actor of this.vehicles.values()) this.world.remove(actor.object);
    this.vehicles.clear();
    this.positions = [];
    this.renderedActorIds.clear();
    this.lastSuccessfulFrame = false;
    this.node?.requestRender();
  }

  hasRenderedFrame(actorId: string): boolean {
    return this.lastSuccessfulFrame && this.renderedActorIds.has(actorId);
  }

  isHealthy(): boolean {
    return !this.disposed && this.failedFrames < 4;
  }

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
        const clampedLat = THREE.MathUtils.clamp(latitude, -85.05112878, 85.05112878);
        const radians = Math.PI / 180;
        return {
          value: [
            6378137 * longitude * radians,
            6378137 * Math.log(Math.tan(Math.PI / 4 + (clampedLat * radians) / 2)),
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

  private renderIntoArcGIS(node: RenderNodeHost): ReturnType<RenderNode['bindRenderTarget']> {
    const output = node.bindRenderTarget();
    if (this.disposed) return output;
    try {
      this.ensureRenderer(node);
      const renderer = this.renderer;
      const rc = node.camera;
      if (!renderer || !rc?.projectionMatrix || !rc.viewMatrix || this.positions.length === 0) {
        this.lastSuccessfulFrame = false;
        return output;
      }

      if (!this.originPosition) {
        const first = this.positions[0];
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
          this.lastSuccessfulFrame = false;
          return output;
        }
        this.originTransform.fromArray(frame);
        this.originTransform.setPosition(0, 0, 0);
        this.localInverse.copy(this.originTransform).invert();
        this.world.matrixAutoUpdate = false;
        this.world.matrix.copy(this.originTransform);
      }

      const renderCoordinates = [0, 0, 0];
      const local = new THREE.Vector3();
      for (const position of this.positions) {
        const actor = this.vehicles.get(position.id);
        if (!actor) continue;
        const point = this.renderInput(
          position.longitude,
          position.latitude,
          position.elevationMeters,
        );
        const transformed = webgl.toRenderCoordinates(
          this.sceneView,
          point.value,
          0,
          point.spatialReference,
          renderCoordinates,
          0,
          1,
        );
        if (!transformed) {
          actor.object.visible = false;
          continue;
        }
        local.set(
          renderCoordinates[0] - this.originRender[0],
          renderCoordinates[1] - this.originRender[1],
          renderCoordinates[2] - this.originRender[2],
        );
        local.applyMatrix4(this.localInverse);
        actor.object.visible = true;
        actor.object.position.copy(local);
        actor.object.rotation.z =
          Math.PI -
          THREE.MathUtils.degToRad(position.headingDegrees + position.model.headingOffsetDegrees);
      }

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
      this.camera.matrixWorld.copy(this.camera.matrixWorldInverse).invert();

      const gl = node.gl;
      if (!gl) throw new Error('ArcGIS GL context became unavailable.');
      renderer.setViewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight);
      renderer.resetState();
      node.bindRenderTarget();
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      renderer.render(this.scene, this.camera);
      renderer.resetState();
      node.resetWebGLState();

      this.renderedActorIds.clear();
      for (const position of this.positions) {
        if (this.vehicles.get(position.id)?.object.visible) this.renderedActorIds.add(position.id);
      }
      this.lastSuccessfulFrame = true;
      this.failedFrames = 0;
    } catch (error) {
      this.failedFrames++;
      this.lastSuccessfulFrame = false;
      if (this.failedFrames <= 4) console.warn('[Traffic GLB] RenderNode frame error:', error);
    }
    return output;
  }

  destroy(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.positions = [];
    this.vehicles.clear();
    this.templates.clear();
    this.node?.destroy();
    this.node = undefined;
    this.ktx2.dispose();
    this.renderer?.dispose();
    this.renderer = undefined;
    this.renderedActorIds.clear();
  }
}
