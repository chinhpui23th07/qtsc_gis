import {
  Component,
  inject,
  input,
  signal,
  OnDestroy,
  effect,
  untracked,
  NgZone,
} from '@angular/core';
import Graphic from '@arcgis/core/Graphic.js';
import GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import Point from '@arcgis/core/geometry/Point.js';
import Polyline from '@arcgis/core/geometry/Polyline.js';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { FloodScenarioService } from '../services/flood-scenario.service';
import { FLOOD_SCENARIO_CONFIG, type FloodLocation } from '../config/flood-scenario.config';
import { FLOOD_RISE_CONFIG } from '../config/flood-rise.config';
import { FIRE_TRUCK_SCENARIO_CONFIG as TRUCK } from '../../fire-truck/config/fire-truck-scenario.config';
import { parseFireTruckRoute, type Coordinate } from '../../fire-truck/utils/fire-truck-route.util';

@Component({
  selector: 'app-scenario-preview',
  standalone: true,
  styleUrl: './scenario-preview.component.scss',
  templateUrl: './scenario-preview.component.html',
})
export class ScenarioPreviewComponent implements OnDestroy {
  readonly mode = input.required<'rise' | 'drive'>();
  readonly scenario = inject(FloodScenarioService);
  private readonly zone = inject(NgZone);
  private readonly map = inject(ArcgisMapService);
  readonly selected = signal(0);
  readonly points = signal<Coordinate[]>([]);
  readonly editing = signal(false);
  readonly drawing = signal(false);
  readonly status = signal(
    'Edit the markers, then preview. Changes apply to the next scenario in this session.',
  );
  readonly fields: {
    key:
      | 'longitude'
      | 'latitude'
      | 'widthMeters'
      | 'depthMeters'
      | 'headingDegrees'
      | 'simulatedDepthMeters';
    label: string;
  }[] = [
    { key: 'longitude', label: 'Longitude' },
    { key: 'latitude', label: 'Latitude' },
    { key: 'widthMeters', label: 'Width (m)' },
    { key: 'depthMeters', label: 'Length (m)' },
    { key: 'headingDegrees', label: 'Rotation (°)' },
    { key: 'simulatedDepthMeters', label: 'Simulated depth (m)' },
  ];
  private layer: GraphicsLayer | null = null;
  private handles: { remove(): void }[] = [];
  private dragging = -1;
  private hoveredHandle = -1;
  private pickGeneration = 0;
  private generation = 0;
  private clickQueue: Promise<void> = Promise.resolve();
  constructor() {
    effect(() => {
      const mode = this.mode();
      untracked(() => {
        this.stopEditing();
        // Mode changes / panel remounts must not terminate an active preview.
        this.selected.set(0);
        if (mode === 'drive') void this.loadRoute();
      });
    });
  }
  blocked(): boolean {
    return this.scenario.phase() !== 'idle' && !this.scenario.previewMode();
  }
  choose(e: Event): void {
    this.selected.set(Number((e.target as HTMLSelectElement).value));
    this.draw();
  }
  changeArea(
    key: keyof Pick<
      FloodLocation,
      | 'longitude'
      | 'latitude'
      | 'widthMeters'
      | 'depthMeters'
      | 'headingDegrees'
      | 'simulatedDepthMeters'
    >,
    e: Event,
  ): void {
    if (this.blocked()) return;
    const n = (e.target as HTMLInputElement).valueAsNumber;
    if (
      !Number.isFinite(n) ||
      (key === 'longitude' && Math.abs(n) > 180) ||
      (key === 'latitude' && Math.abs(n) > 90) ||
      (['widthMeters', 'depthMeters', 'simulatedDepthMeters'].includes(key) && n <= 0)
    )
      return;
    this.scenario.stopPreview();
    this.scenario.floodLocations.update((a) =>
      a.map((v, i) => (i === this.selected() ? { ...v, [key]: n } : v)),
    );
    this.draw();
  }
  changeRise(e: Event): void {
    const n = (e.target as HTMLInputElement).valueAsNumber;
    if (!this.blocked() && Number.isFinite(n))
      this.scenario.riseDurationMs.set(Math.max(100, Math.min(60000, n * 1000)));
  }
  changeSpeed(e: Event): void {
    if (!this.blocked()) this.scenario.setTruckSpeed((e.target as HTMLInputElement).valueAsNumber);
  }
  geojson(points = this.points()) {
    return {
      type: 'FeatureCollection',
      features: [
        { type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: points } },
      ],
    };
  }
  length(): number {
    try {
      return Math.round(parseFireTruckRoute(this.geojson()).lengthMeters);
    } catch {
      return 0;
    }
  }
  async loadRoute(): Promise<void> {
    const token = ++this.generation;
    try {
      const saved = this.scenario.fireTruck.editedRoute();
      const route =
        saved ??
        parseFireTruckRoute(await (await fetch(new URL(TRUCK.routePath, document.baseURI))).json());
      if (token !== this.generation) return;
      this.points.set([...route.points]);
      this.selected.set(0);
      this.draw();
    } catch (e) {
      this.status.set(String(e));
    }
  }
  private commit(points: Coordinate[]): void {
    if (points.length < 2) {
      this.points.set(points);
      this.selected.set(0);
      this.draw();
      return;
    }
    try {
      const route = parseFireTruckRoute(this.geojson(points));
      this.points.set(route.points);
      this.scenario.fireTruck.editedRoute.set(route);
      this.selected.set(Math.min(this.selected(), route.points.length - 1));
      this.draw();
    } catch (e) {
      this.status.set(String(e));
    }
  }
  insert(): void {
    if (this.blocked()) return;
    this.scenario.stopPreview();
    const p = [...this.points()];
    const i = Math.min(this.selected(), p.length - 2);
    if (i < 0) return;
    p.splice(i + 1, 0, [(p[i][0] + p[i + 1][0]) / 2, (p[i][1] + p[i + 1][1]) / 2]);
    this.commit(p);
    this.selected.set(i + 1);
  }
  remove(): void {
    if (this.blocked() || this.points().length <= 2) return;
    this.scenario.stopPreview();
    this.commit(this.points().filter((_, i) => i !== this.selected()));
  }
  clearRoute(): void {
    if (this.blocked() || this.mode() !== 'drive') return;
    this.scenario.stopPreview();
    this.stopEditing();
    ++this.generation;
    this.points.set([]);
    this.selected.set(0);
    this.beginDrawing();
  }
  toggleDrawing(): void {
    if (this.blocked() || this.mode() !== 'drive') return;
    if (this.drawing()) {
      if (this.length() === 0) {
        this.status.set('Add at least two distinct points.');
        return;
      }
      this.commit(this.points());
      this.stopEditing();
      this.status.set('Route saved for this session.');
      return;
    }
    this.scenario.stopPreview();
    this.stopEditing();
    ++this.generation;
    this.beginDrawing();
  }
  undoPoint(): void {
    if (this.blocked() || this.mode() !== 'drive') return;
    this.scenario.stopPreview();
    if (this.drawing()) {
      this.points.set(this.points().slice(0, -1));
      this.selected.set(Math.max(0, this.points().length - 1));
      this.draw();
    } else if (this.points().length > 2) {
      this.commit(this.points().slice(0, -1));
    } else {
      return;
    }
    if (this.points().length < 2)
      this.status.set('Draft route incomplete; last valid scenario route is retained.');
  }
  private beginDrawing(): void {
    const view = this.map.getView(),
      scene = this.map.getScene();
    if (!view || !scene) {
      this.status.set('Map is not ready.');
      return;
    }
    this.layer = new GraphicsLayer({
      title: 'Fire truck route drawing',
      listMode: 'hide',
      elevationInfo: { mode: 'relative-to-scene', offset: 2 },
    });
    scene.add(this.layer);
    this.editing.set(true);
    this.drawing.set(true);
    this.draw();
    this.status.set('Click on the road to draw a new route.');
    this.handles.push(
      view.on('click', (event) => {
        if (!this.drawing() || this.blocked()) return;
        event.stopPropagation();
        const token = this.generation;
        const activeLayer = this.layer;
        const position = event.mapPoint ?? view.toMap({ x: event.x, y: event.y });
        this.clickQueue = this.clickQueue
          .catch(() => {})
          .then(async () => {
            if (!position) {
              this.zone.run(() => this.status.set('Click a visible map surface.'));
              return;
            }
            let p = position;
            if (
              p.longitude == null ||
              p.latitude == null ||
              !Number.isFinite(p.longitude) ||
              !Number.isFinite(p.latitude)
            ) {
              const [{ default: SpatialReference }, projectOperator] = await Promise.all([
                import('@arcgis/core/geometry/SpatialReference.js'),
                import('@arcgis/core/geometry/operators/projectOperator.js'),
              ]);
              if (!projectOperator.isLoaded()) await projectOperator.load();
              const projected = projectOperator.execute(p, new SpatialReference({ wkid: 4326 }));
              if (!projected || projected.type !== 'point') return;
              p = projected;
            }
            if (
              token !== this.generation ||
              activeLayer !== this.layer ||
              !this.drawing() ||
              this.blocked() ||
              view.destroyed
            )
              return;
            const lon = p.longitude,
              lat = p.latitude;
            if (lon == null || lat == null || !Number.isFinite(lon) || !Number.isFinite(lat))
              return;
            this.zone.run(() => {
              this.points.update((points) => [...points, [lon, lat]]);
              this.selected.set(this.points().length - 1);
              this.draw();
            });
          })
          .catch((error) => this.zone.run(() => this.status.set(String(error))));
      }),
    );
  }
  async toggleEdit(): Promise<void> {
    if (this.blocked()) return;
    if (this.editing()) {
      this.stopEditing();
      return;
    }
    this.scenario.stopPreview();
    const token = this.generation;
    const view = this.map.getView(),
      scene = this.map.getScene();
    if (!view || !scene) return;
    if (this.mode() === 'drive' && !this.points().length) {
      this.beginDrawing();
      return;
    }
    if (this.blocked() || view.destroyed || this.generation > token + 1) return;
    this.layer = new GraphicsLayer({
      title: 'Scenario edit handles',
      listMode: 'hide',
      elevationInfo: { mode: 'relative-to-scene', offset: 2 },
    });
    scene.add(this.layer);
    this.editing.set(true);
    this.draw();
    this.handles.push(
      view.on('pointer-down', (event) => {
        const token = ++this.pickGeneration;
        this.hoveredHandle = -1;
        const layer = this.layer;
        if (!layer) return;
        void view
          .hitTest(event, { include: [layer] })
          .then((response) => {
            if (token !== this.pickGeneration || !this.editing() || this.layer !== layer) return;
            for (const result of response.results) {
              if (result.type !== 'graphic') continue;
              const index = result.graphic.attributes?.['waypointIndex'];
              if (typeof index === 'number') {
                this.hoveredHandle = index;
                break;
              }
            }
          })
          .catch(() => {});
      }),
    );
    this.handles.push(
      view.on('drag', (event) => {
        if (!this.editing() || this.blocked()) return;
        if (event.action === 'start') {
          let best = 24;
          this.dragging = this.hoveredHandle;
          this.hoveredHandle = -1;
          ++this.pickGeneration;
          if (this.dragging < 0)
            this.coordinates().forEach((p, i) => {
              const screen = view.toScreen(new Point({ longitude: p[0], latitude: p[1] }));
              if (!screen) return;
              const d = Math.hypot(screen.x - event.x, screen.y - event.y);
              if (d < best) {
                best = d;
                this.dragging = i;
              }
            });
          if (this.dragging >= 0) this.selected.set(this.dragging);
        }
        if (this.dragging < 0) return;
        event.stopPropagation();
        const p = view.toMap({ x: event.x, y: event.y });
        if (p && Number.isFinite(p.longitude) && Number.isFinite(p.latitude)) {
          const lon = p.longitude!,
            lat = p.latitude!;
          const i = this.dragging;
          if (this.mode() === 'rise') {
            this.scenario.floodLocations.update((a) =>
              a.map((v, j) => (i === j ? { ...v, longitude: lon, latitude: lat } : v)),
            );
            this.draw();
          } else {
            const pts = [...this.points()];
            pts[i] = [lon, lat];
            this.commit(pts);
          }
        }
        if (event.action === 'end') this.dragging = -1;
      }),
    );
  }
  private coordinates(): Coordinate[] {
    return this.mode() === 'rise'
      ? this.scenario.floodLocations().map((a) => [a.longitude, a.latitude])
      : this.points();
  }
  private draw(): void {
    const layer = this.layer;
    if (!layer) return;
    const pts = this.coordinates();
    layer.removeAll();
    if (this.mode() === 'drive' && pts.length > 1)
      layer.add(
        new Graphic({
          geometry: new Polyline({
            paths: [pts.map((p) => [...p])],
            spatialReference: { wkid: 4326 },
          }),
          symbol: { type: 'simple-line', color: '#38bdf8', width: 4 },
        }),
      );
    pts.forEach((p, i) =>
      layer.add(
        new Graphic({
          geometry: new Point({ longitude: p[0], latitude: p[1] }),
          attributes: { waypointIndex: i },
          symbol: {
            type: 'simple-marker',
            color: i === this.selected() ? '#34d399' : '#38bdf8',
            size: 14,
            outline: { color: 'white', width: 2 },
          },
        }),
      ),
    );
  }
  private stopEditing(): void {
    ++this.pickGeneration;
    this.hoveredHandle = -1;
    this.handles.forEach((h) => h.remove());
    this.handles = [];
    if (this.layer) {
      this.map.getScene()?.remove(this.layer);
      this.layer.destroy();
      this.layer = null;
    }
    this.dragging = -1;
    this.editing.set(false);
    this.drawing.set(false);
  }
  start(): void {
    if (this.blocked() || (this.mode() === 'drive' && (this.length() === 0 || this.drawing())))
      return;
    this.stopEditing();
    void this.scenario.startPreview(this.mode(), this.scenario.riseDurationMs());
  }
  stop(): void {
    this.stopEditing();
    this.scenario.stopPreview();
  }
  resetRoute(): void {
    if (this.blocked()) return;
    this.stop();
    this.scenario.fireTruck.editedRoute.set(null);
    void this.loadRoute();
  }
  reset(): void {
    if (this.blocked()) return;
    this.stop();
    if (this.mode() === 'rise') {
      this.scenario.floodLocations.set(FLOOD_SCENARIO_CONFIG.locations.map((a) => ({ ...a })));
      this.scenario.riseDurationMs.set(FLOOD_RISE_CONFIG.riseDurationMs);
    } else {
      this.scenario.fireTruck.editedRoute.set(null);
      this.scenario.setTruckSpeed(TRUCK.initialSpeedKmH);
      void this.loadRoute();
    }
  }
  copy(): void {
    void navigator.clipboard
      .writeText(
        JSON.stringify(
          this.mode() === 'rise'
            ? {
                locations: this.scenario.floodLocations(),
                riseDurationMs: this.scenario.riseDurationMs(),
              }
            : this.geojson(),
          null,
          2,
        ),
      )
      .then(() => this.status.set('Copied JSON.'))
      .catch(() => this.status.set('Clipboard unavailable.'));
  }
  exportRoute(): void {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(this.geojson(), null, 2)], { type: 'application/geo+json' }),
    );
    const a = document.createElement('a');
    a.href = url;
    a.download = 'fire-truck-route.geojson';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  ngOnDestroy(): void {
    ++this.generation;
    // Remove only route-editing handles/layers. The simulation is owned by
    // FloodScenarioService and continues until the explicit Stop action.
    this.stopEditing();
  }
}
