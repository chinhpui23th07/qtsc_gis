import { Injectable, NgZone, inject, signal } from '@angular/core';
import type Graphic from '@arcgis/core/Graphic.js';
import type Point from '@arcgis/core/geometry/Point.js';
import type GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import type {
  BuildingTripStats, JamCoordinate, JamPickMode, JamRoute, JamSnapshot, JamState,
} from '@features/traffic-jam/models/traffic-jam.model';
import { congestionColor, congestionLevel } from '@features/traffic-jam/utils/congestion.util';
import { formatTravelDuration } from '@features/traffic/utils/travel-time.util';

type Arcgis = {
  Graphic: typeof Graphic;
  Polyline: typeof import('@arcgis/core/geometry/Polyline.js').default;
  projectOperator: typeof import('@arcgis/core/geometry/operators/projectOperator.js');
  wgs84: import('@arcgis/core/geometry/SpatialReference.js').default;
};

/**
 * Traffic-jam scenario on top of the live SUMO feed: place incidents, raise demand, show congested
 * roads and suggest the fastest route under current traffic. Commands go to POST /api/traffic/command.
 */
@Injectable({ providedIn: 'root' })
export class TrafficJamService {
  readonly mode = signal<JamPickMode>('idle');
  readonly rush = signal(1);
  readonly blockedCount = signal(0);
  readonly congestedCount = signal(0);
  readonly route = signal<JamRoute | undefined>(undefined);
  readonly smart = signal(true);
  readonly reroutes = signal(0);
  readonly trips = signal<BuildingTripStats | undefined>(undefined);
  /** Named buildings for the destination picker (written by simulation/build_building_destinations.py). */
  readonly destinations = signal<readonly { id: string; name: string }[]>([]);
  /** Selected destination building id; empty = pick the destination on the map. */
  readonly destinationId = signal('');
  readonly message = signal('Turn on SUMO vehicles, then add an incident or rush hour.');

  private readonly zone = inject(NgZone);
  private view?: SceneView;
  private arcgis?: Arcgis;
  private jamLayer?: GraphicsLayer;
  private routeLayer?: GraphicsLayer;
  private stream?: EventSource;
  private clickHandle?: { remove(): void };
  private routeFrom?: JamCoordinate;
  private routeTarget?: { from: JamCoordinate; to?: JamCoordinate; building?: string };
  private refreshTimer?: ReturnType<typeof setInterval>;
  private requestId = 0;
  private drawnJam = '';

  async attach(view: SceneView): Promise<void> {
    if (this.view) return;
    this.view = view;
    const [
      { default: GraphicClass }, { default: GraphicsLayerClass }, { default: Polyline },
      projectOperator, { default: SpatialReference },
    ] = await Promise.all([
      import('@arcgis/core/Graphic.js'),
      import('@arcgis/core/layers/GraphicsLayer.js'),
      import('@arcgis/core/geometry/Polyline.js'),
      import('@arcgis/core/geometry/operators/projectOperator.js'),
      import('@arcgis/core/geometry/SpatialReference.js'),
    ]);
    if (this.view !== view) return;
    this.arcgis = { Graphic: GraphicClass, Polyline, projectOperator, wgs84: SpatialReference.WGS84 };
    // Same placement as the SUMO cars: on top of the extruded Road/Landscape polygons, not under them.
    const onTop = { mode: 'relative-to-scene' as const, offset: .25 };
    this.jamLayer = new GraphicsLayerClass({ id: 'qtsc-traffic-jam', title: 'Traffic jam', listMode: 'hide', elevationInfo: onTop });
    this.routeLayer = new GraphicsLayerClass({
      id: 'qtsc-traffic-jam-route', title: 'Suggested route', listMode: 'hide', elevationInfo: { ...onTop, offset: .45 },
    });
    view.map?.addMany([this.jamLayer, this.routeLayer]);
    fetch(new URL('traffic/building-destinations.json', document.baseURI))
      .then((response) => response.ok ? response.json() : [])
      .then((list: { id: string; name: string }[]) => this.destinations.set(list))
      .catch((error: unknown) => console.warn('[QTSC traffic jam] Could not load building list:', error));
    this.zone.runOutsideAngular(() => {
      this.stream = new EventSource(new URL('api/traffic/live', document.baseURI));
      this.stream.onmessage = (event: MessageEvent<string>) => this.apply(JSON.parse(event.data) as JamSnapshot);
    });
    // Registered last, so it runs before street view / feature selection and can stop them while picking.
    this.clickHandle = view.on('click', (event) => {
      if (this.mode() === 'idle') return;
      event.stopPropagation();
      void this.pick(event.mapPoint);
    });
  }

  detach(): void {
    this.clearRoute();
    this.stream?.close();
    this.clickHandle?.remove();
    if (this.jamLayer) this.view?.map?.removeMany([this.jamLayer, this.routeLayer!]);
    this.jamLayer?.destroy();
    this.routeLayer?.destroy();
    this.view = this.arcgis = this.jamLayer = this.routeLayer = this.stream = this.clickHandle = undefined;
    this.drawnJam = '';
    this.mode.set('idle');
  }

  startIncident(): void {
    this.mode.set('block');
    this.message.set('Click a road to place an incident (cars pass at 1 m/s in both directions).');
  }

  startRoute(): void {
    this.mode.set('route-from');
    this.routeFrom = undefined;
    const building = this.destinations().find(({ id }) => id === this.destinationId());
    this.message.set(building ? `Click the start point; the route goes to ${building.name}.`
      : 'Click the start point on a road, then a building or road as destination.');
  }

  cancelPick(): void {
    this.mode.set('idle');
    this.message.set('');
  }

  clearIncidents(): void {
    void this.send({ type: 'clear' }, 'Incidents cleared; queues will dissolve over the next minute.');
  }

  setRush(factor: number): void {
    this.rush.set(factor);
    void this.send({ type: 'rush', factor }, factor > 1 ? `Rush hour: ${factor}× normal demand.` : 'Normal demand.');
  }

  setSmart(enabled: boolean): void {
    this.smart.set(enabled);
    void this.send({ type: 'smart', enabled },
      enabled ? 'Smart rerouting on: cars re-plan every 15 s around congestion.' : 'Smart rerouting off: cars keep their first route.');
  }

  clearRoute(): void {
    this.requestId++;
    clearInterval(this.refreshTimer);
    this.refreshTimer = this.routeTarget = undefined;
    this.route.set(undefined);
    this.routeLayer?.removeAll();
  }

  private async pick(point: Point | null | undefined): Promise<void> {
    const lonLat = await this.toLonLat(point);
    if (!lonLat) {
      this.message.set('Click on the ground or a road, not the sky.');
      return;
    }
    const mode = this.mode();
    if (mode === 'block') {
      this.mode.set('idle');
      await this.send({ type: 'block', lon: lonLat[0], lat: lonLat[1] }, 'Incident placed. Watch the queue grow.');
    } else if (mode === 'route-from' && this.destinationId()) {
      this.mode.set('idle');
      await this.requestRoute({ from: lonLat, building: this.destinationId() });
    } else if (mode === 'route-from') {
      this.routeFrom = lonLat;
      this.mode.set('route-to');
      this.message.set('Now click the destination (a building or a road).');
    } else if (mode === 'route-to' && this.routeFrom) {
      this.mode.set('idle');
      await this.requestRoute({ from: this.routeFrom, to: lonLat });
    }
  }

  private async requestRoute(target: { from: JamCoordinate; to?: JamCoordinate; building?: string }): Promise<void> {
    this.clearRoute();
    this.routeTarget = target;
    await this.send({ type: 'route', id: this.requestId, ...target }, 'Finding the fastest route under current traffic…');
    // Live guidance: re-plan every 15 s, like the simulated cars, so the line follows the congestion.
    this.refreshTimer = setInterval(() => {
      if (!this.routeTarget) return;
      this.requestId++;
      void this.send({ type: 'route', id: this.requestId, ...this.routeTarget });
    }, 15_000);
  }

  private async toLonLat(point: Point | null | undefined): Promise<JamCoordinate | undefined> {
    if (!point) return undefined;
    if (point.longitude != null && point.latitude != null) return [point.longitude, point.latitude];
    const projector = this.arcgis?.projectOperator;
    if (!projector || !this.arcgis) return undefined;
    if (!projector.isLoaded()) await projector.load();
    const geographic = projector.execute(point, this.arcgis.wgs84) as Point | null;
    return geographic?.longitude != null && geographic.latitude != null
      ? [geographic.longitude, geographic.latitude] : undefined;
  }

  private async send(command: object, success?: string): Promise<void> {
    try {
      const response = await fetch(new URL('api/traffic/command', document.baseURI), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(command),
      });
      if (!response.ok) this.message.set('SUMO is not running. Turn on SUMO vehicles first.');
      else if (success) this.message.set(success);
    } catch (error) {
      console.warn('[QTSC traffic jam] Could not reach the simulation:', error);
      this.message.set('Could not reach the simulation server.');
    }
  }

  private apply(snapshot: JamSnapshot): void {
    if (snapshot.jam) this.drawJam(snapshot.jam);
    if (snapshot.trips) this.trips.set(snapshot.trips);
    const answer = snapshot.route;
    const shown = this.route();
    if (answer && answer.id === this.requestId && shown?.id !== answer.id) {
      this.route.set(answer);
      if (answer.ok) {
        const changed = shown?.ok && shown.fastestMeters !== answer.fastestMeters;
        this.drawGuidance(answer);
        // First answer for this trip: bring the whole route into view, like a navigation app.
        if (!shown && this.view) {
          void this.view.goTo(this.routeLayer!.graphics.toArray(), { duration: 1200 }).catch(() => undefined);
        }
        const target = answer.destination ? ` to ${answer.destination}` : '';
        this.message.set(changed ? `Traffic changed: route${target} updated.`
          : answer.avoided.length ? `Route${target} avoids the incident.` : '');
      } else {
        this.message.set(answer.error);
      }
    }
  }

  private drawJam(jam: JamState): void {
    this.rush.set(jam.rush);
    this.smart.set(jam.smart);
    this.reroutes.set(jam.reroutes);
    // Both directions of a street share one centreline: draw each street once, in its worst state.
    const roads = new Map<string, { level: number; line: readonly JamCoordinate[] }>();
    for (const [edge, ratio, , line] of jam.congested) {
      const road = edge.replace(/-[fr]$/, '');
      const level = congestionLevel(ratio);
      if (level > (roads.get(road)?.level ?? 0)) roads.set(road, { level, line });
    }
    const incidents = new Map(jam.blocked.map(([edge, line]) => [edge.replace(/-[fr]$/, ''), line]));
    this.blockedCount.set(incidents.size);
    this.congestedCount.set(roads.size);
    // Redraw only when a street changes level, not on every small speed change (no flicker).
    const key = JSON.stringify([[...incidents.keys()], [...roads].map(([road, { level }]) => [road, level])]);
    if (key === this.drawnJam || !this.jamLayer || !this.arcgis) return;
    this.drawnJam = key;
    this.jamLayer.removeAll();
    for (const [road, { level, line }] of roads) {
      if (!incidents.has(road)) this.jamLayer.add(this.line(line, [{ color: congestionColor(level), size: 4.5 }]));
    }
    for (const line of incidents.values()) {
      this.jamLayer.add(this.line(line, [{ color: '#7f1d1d', size: 5 }]));
      this.jamLayer.add(this.marker(line[Math.floor(line.length / 2)], WARNING_ICON, 30, 'Incident'));
    }
  }

  /** Navigation-style route: one blue line with a darker casing, usual route faint only when it differs. */
  private drawGuidance(route: Extract<JamRoute, { ok: true }>): void {
    const layer = this.routeLayer;
    const line = route.fastest;
    if (!layer || line.length < 2) return;
    layer.removeAll();
    if (JSON.stringify(route.usual) !== JSON.stringify(line) && route.usual.length > 1) {
      layer.add(this.line(route.usual, [{ color: [100, 116, 139, .75], size: 3.5, dash: true }]));
    }
    layer.add(this.line(line, [{ color: '#174ea6', size: 10 }, { color: '#4285f4', size: 6.5 }]));
    layer.add(this.dot(line[0]));
    const eta = `${route.destination ?? 'Destination'} · ${formatTravelDuration(route.fastestSeconds)}`;
    layer.add(this.marker(line[line.length - 1], PIN_ICON, 34, eta));
  }

  private line(
    path: readonly JamCoordinate[], strokes: { color: string | number[]; size: number; dash?: boolean }[],
  ): Graphic {
    const { Graphic: GraphicClass, Polyline } = this.arcgis!;
    return new GraphicClass({
      geometry: new Polyline({ paths: [path.map(([lon, lat]) => [lon, lat])], spatialReference: { wkid: 4326 } }),
      symbol: {
        type: 'line-3d',
        // Layers draw in order inside one symbol, so the casing never fights the line for depth.
        symbolLayers: strokes.map(({ color, size, dash }) => ({
          type: 'line' as const, size, material: { color }, cap: 'round' as const, join: 'round' as const,
          pattern: { type: 'style' as const, style: dash ? 'dash' as const : 'solid' as const },
        })),
      },
    });
  }

  /** Start of the route: white dot with a blue ring. */
  private dot([lon, lat]: JamCoordinate): Graphic {
    const { Graphic: GraphicClass } = this.arcgis!;
    return new GraphicClass({
      geometry: { type: 'point', longitude: lon, latitude: lat, spatialReference: { wkid: 4326 } },
      symbol: {
        type: 'point-3d',
        symbolLayers: [{
          type: 'icon', size: 15, resource: { primitive: 'circle' }, material: { color: 'white' },
          outline: { color: '#174ea6', size: 3 },
        }],
      },
    });
  }

  /** Icon standing above the road on a short stem, with a readable label (incident warning, destination pin). */
  private marker([lon, lat]: JamCoordinate, icon: string, size: number, label: string): Graphic {
    const { Graphic: GraphicClass } = this.arcgis!;
    return new GraphicClass({
      geometry: { type: 'point', longitude: lon, latitude: lat, spatialReference: { wkid: 4326 } },
      symbol: {
        type: 'point-3d',
        symbolLayers: [
          { type: 'icon', size, anchor: 'bottom', resource: { href: icon } },
          {
            type: 'text', text: label, size: 11, verticalAlignment: 'bottom',
            material: { color: '#111827' }, halo: { color: 'white', size: 2 },
            font: { family: 'sans-serif', weight: 'bold' },
          },
        ],
        verticalOffset: { screenLength: 18, maxWorldLength: 60, minWorldLength: 2 },
        callout: { type: 'line', size: 1.5, color: [255, 255, 255, .9], border: { color: [17, 24, 39, .6] } },
      },
    });
  }
}

const svg = (body: string) => `data:image/svg+xml;charset=utf-8,${encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">${body}</svg>`)}`;
const WARNING_ICON = svg('<path d="M32 5 61 57H3Z" fill="#f59e0b" stroke="#fff" stroke-width="4" stroke-linejoin="round"/>'
  + '<rect x="29" y="22" width="6" height="19" rx="3" fill="#111827"/><circle cx="32" cy="48" r="3.6" fill="#111827"/>');
const PIN_ICON = svg('<path d="M32 62C32 62 10 38 10 24a22 22 0 0 1 44 0c0 14-22 38-22 38Z" fill="#ea4335" stroke="#fff" stroke-width="3"/>'
  + '<circle cx="32" cy="24" r="8" fill="#fff"/>');
