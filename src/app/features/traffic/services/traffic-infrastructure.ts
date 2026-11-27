import Graphic from '@arcgis/core/Graphic.js';
import Point from '@arcgis/core/geometry/Point.js';
import Polygon from '@arcgis/core/geometry/Polygon.js';
import GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import FillSymbol3DLayer from '@arcgis/core/symbols/FillSymbol3DLayer.js';
import ObjectSymbol3DLayer from '@arcgis/core/symbols/ObjectSymbol3DLayer.js';
import PointSymbol3D from '@arcgis/core/symbols/PointSymbol3D.js';
import PolygonSymbol3D from '@arcgis/core/symbols/PolygonSymbol3D.js';
import type { Crosswalk, LngLat, SignalHead, TrafficSnapshot } from './traffic-snapshot';

const METERS_PER_LATITUDE = 111_132;
const METERS_PER_LONGITUDE = 109_294;
const WGS84 = { wkid: 4326 };
const COLORS = { red: '#ff3c43', amber: '#ffba36', green: '#35e173' } as const;
type Lamp = keyof typeof COLORS;

function offset([lon, lat]: LngLat, east: number, north: number): [number, number] {
  return [lon + east / METERS_PER_LONGITUDE, lat + north / METERS_PER_LATITUDE];
}

function signalLamp(state: string, kind: SignalHead[4]): Lamp {
  if (state === 'G' || state === 'g') return 'green';
  if (kind === 'vehicle' && (state === 'y' || state === 'Y')) return 'amber';
  return 'red';
}

function markings([, line, width]: Crosswalk): Polygon | undefined {
  const from = line[0];
  const to = line.at(-1);
  if (!from || !to) return;
  const east = (to[0] - from[0]) * METERS_PER_LONGITUDE;
  const north = (to[1] - from[1]) * METERS_PER_LATITUDE;
  const length = Math.hypot(east, north);
  if (length < 2.4) return;
  const ux = east / length;
  const uy = north / length;
  const rings: number[][][] = [];
  const stripeCount = Math.max(2, Math.floor((length - 1.4) / .77));
  const first = (length - (stripeCount - 1) * .77) / 2;
  for (let i = 0; i < stripeCount; i++) {
    const center = first + i * .77;
    const corner = (s: number, w: number) => offset(from, ux * s + uy * w, uy * s - ux * w);
    const ring = [corner(center - .21, width / 2), corner(center - .21, -width / 2),
      corner(center + .21, -width / 2), corner(center + .21, width / 2)];
    rings.push([...ring, ring[0]]);
  }
  return new Polygon({ rings, spatialReference: WGS84 });
}

function marker(
  primitive: 'sphere' | 'cube' | 'cylinder', width: number, depth: number, height: number,
  heading: number, color: string, lit = false,
): PointSymbol3D {
  return new PointSymbol3D({ symbolLayers: [new ObjectSymbol3DLayer({
    resource: { primitive }, width, depth, height, heading, anchor: 'bottom', castShadows: false,
    material: { color, ...(lit ? { emissive: { source: 'color', strength: .5 } } : {}) },
  })] });
}

function graphicAt([lon, lat]: LngLat, z: number, symbol: PointSymbol3D): Graphic {
  return new Graphic({
    geometry: new Point({ longitude: lon, latitude: lat, z, spatialReference: WGS84 }), symbol,
  });
}

interface SignalGraphic {
  lamp: Lamp;
  setLamp: (lamp: Lamp) => void;
}

export class TrafficInfrastructure {
  readonly layer = new GraphicsLayer({
    id: 'qtsc-sumo-signals', title: 'SUMO crossings and signals', listMode: 'hide',
    elevationInfo: { mode: 'relative-to-scene', offset: .035 },
  });
  private readonly signals = new Map<string, SignalGraphic>();
  private readonly crossings = new Map<string, Point>();
  private hasMarkings = false;
  private crossingIndex = 0;

  nextCrossing(): Point | undefined {
    const targets = Array.from(this.crossings.values());
    if (!targets.length) return;
    return targets[this.crossingIndex++ % targets.length];
  }

  update(snapshot: TrafficSnapshot): void {
    if (!this.hasMarkings && snapshot.crosswalks?.length) {
      const material = new PolygonSymbol3D({
        symbolLayers: [new FillSymbol3DLayer({ material: { color: [248, 248, 244, 0.95] } })],
      });
      for (const crosswalk of snapshot.crosswalks) {
        const polygon = markings(crosswalk);
        if (polygon) this.layer.add(new Graphic({ geometry: polygon, symbol: material }));
        const [a, b] = crosswalk[1];
        const controller = crosswalk[0].replace(/_c\d+$/, '');
        if (!this.crossings.has(controller) && a && b) {
          this.crossings.set(controller, new Point({ longitude: (a[0] + b[0]) / 2,
            latitude: (a[1] + b[1]) / 2, spatialReference: WGS84 }));
        }
      }
      this.hasMarkings = true;
    }
    for (const head of snapshot.signals ?? []) {
      const lamp = signalLamp(head[5], head[4]);
      const current = this.signals.get(head[0]);
      if (!current) this.signals.set(head[0], this.add(head, lamp));
      else if (current.lamp !== lamp) {
        current.setLamp(lamp);
        current.lamp = lamp;
      }
    }
  }

  clear(): void {
    this.layer.removeAll();
    this.signals.clear();
    this.crossings.clear();
    this.hasMarkings = false;
    this.crossingIndex = 0;
  }

  private add([, lon, lat, heading, kind]: SignalHead, initial: Lamp): SignalGraphic {
    const position: LngLat = [lon, lat];
    const vehicle = kind === 'vehicle';
    const base = vehicle ? 2.66 : 1.94;
    const labels: Lamp[] = vehicle ? ['green', 'amber', 'red'] : ['green', 'red'];
    const lampFront = heading * Math.PI / 180;
    const face = offset(position, Math.sin(lampFront) * .16, Math.cos(lampFront) * .16);
    const lights = labels.map((_, i) => graphicAt(face, base + .045 + .196 * i,
      marker('sphere', .15, .08, .15, heading, '#253238')));
    this.layer.addMany([
      graphicAt(position, 0, marker('cylinder', .095, .095, base + .025, 0, '#464e51')),
      graphicAt(position, base, marker('cube', .34, .27, vehicle ? .63 : .44, heading, '#232a2c')),
      ...lights,
    ]);
    const setLamp = (lamp: Lamp) => {
      lights.forEach((light, i) => {
        const on = labels[i] === lamp;
        light.symbol = marker('sphere', .15, .08, .15, heading, on ? COLORS[lamp] : '#293237', on);
      });
    };
    setLamp(initial);
    return { lamp: initial, setLamp };
  }
}
