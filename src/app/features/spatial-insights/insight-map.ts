import type SceneView from '@arcgis/core/views/SceneView.js';
import type Graphic from '@arcgis/core/Graphic.js';
import type { Level } from './energy-client';
import { arcgisRings, evidenceFor, proposalPoint, type Analysis, type CheckId, type Evidence, type Position } from './insight-client';

const colors = { pass: '#39e5ae', fail: '#ff596c', review: '#ffc14d', unknown: '#b8cad8' };
const areaColors: Record<string, string> = {
  vertex: '#63ddff', draft: '#63ddff', spatial_conflict: '#ff835e',
  spatial_gap: '#ffc14d', cross_layer: '#42e9c2',
  spatial_anomaly: '#c489ff',
  energy_high: '#ff657a', energy_warning: '#ffba45', energy_normal: '#39d6ad',
  tree: '#36e0a1', added_shade: '#62caff', selected_tree: '#ffcd57', selected_shade: '#ffcd57',
};

/** Attach only while the panel is mounted. The existing scene owns navigation. */
export async function attachInsights(view: SceneView, onPoint: (p: Position | null) => void) {
  const [{default: GraphicsLayer}, {default: GraphicClass}, {default: Point},
    {default: Polyline}, {default: Polygon}, {default: SpatialReference}] = await Promise.all([
    import('@arcgis/core/layers/GraphicsLayer.js'),
    import('@arcgis/core/Graphic.js'),
    import('@arcgis/core/geometry/Point.js'),
    import('@arcgis/core/geometry/Polyline.js'),
    import('@arcgis/core/geometry/Polygon.js'),
    import('@arcgis/core/geometry/SpatialReference.js'),
  ]);
  const wgs84 = new SpatialReference({wkid: 4326});
  const sr = view.spatialReference;
  const projection = sr.isWGS84 || sr.isWebMercator ? null :
    await import('@arcgis/core/geometry/operators/projectOperator.js');
  if (projection && !projection.isLoaded()) await projection.load();
  const scene = view.map;
  if (view.destroyed || !scene) throw new Error('Scene unavailable.');
  const layer = new GraphicsLayer({
    id: 'spatial-insights', title: 'Spatial Insights', listMode: 'hide',
    elevationInfo: {mode: 'on-the-ground'},
  });
  scene.add(layer);
  let mapPick: ((id: string) => void) | undefined;
  let pins: InstanceType<typeof GraphicsLayer> | undefined;
  let restorePadding: (() => void) | undefined;
  function reservePanel(panel?: HTMLElement | null) {
    const container = view.container;
    if (!panel || !container || restorePadding) return;
    const original = {...view.padding};
    const fit = () => {
      if (view.destroyed || !panel.isConnected) return;
      const box = panel.getBoundingClientRect();
      const map = container.getBoundingClientRect();
      const narrow = box.width > map.width / 2;
      const left = narrow ? original.left : Math.max(original.left ?? 0, Math.ceil(box.right - map.left + 12));
      const bottom = narrow ? Math.max(original.bottom ?? 0, Math.ceil(map.bottom - box.top + 12)) : original.bottom;
      if (view.padding.left !== left || view.padding.bottom !== bottom) {
        view.padding = {...original, left, bottom};
      }
    };
    fit();
    const resize = new ResizeObserver(fit);
    resize.observe(panel);
    resize.observe(container);
    restorePadding = () => {
      resize.disconnect();
      if (!view.destroyed) view.padding = original;
      restorePadding = undefined;
    };
  }
  const click = view.on('click', event => {
    event.stopPropagation();
    if (mapPick) {
      const pick = mapPick;
      void view.hitTest(event, {include: pins ? [pins, layer] : layer}).then(hit => {
        if (pick !== mapPick) return;
        const result = hit.results.find(r => r.type === 'graphic' &&
          (r.graphic.layer === layer || (pins && r.graphic.layer === pins)) && r.graphic.attributes.id !== 'scope');
        if (result?.type === 'graphic') {
          pick(pins ? result.graphic.attributes.id : result.graphic.attributes.treeId);
        }
      }).catch(() => { /* The view may have closed while picking. */ });
      return;
    }
    const mapPoint = event.mapPoint ?? view.toMap({x: event.x, y: event.y});
    if (!mapPoint) return onPoint(null);
    let p;
    try {
      p = projection ? projection.execute(mapPoint, wgs84) : mapPoint;
    } catch {
      return onPoint(null);
    }
    if (p?.type !== 'point' || p.longitude == null || p.latitude == null ||
        !Number.isFinite(p.longitude) || !Number.isFinite(p.latitude)) return onPoint(null);
    onPoint([p.longitude, p.latitude]);
  });

  function graphic(feature: Evidence, result?: Analysis): Graphic {
    const {geometry: g, properties: {kind, check}} = feature;
    const status = check && result?.checks[check].status;
    const color = status ? colors[status] : areaColors[kind] ?? (kind === 'proposal' ? '#52dcff' : '#ffbd57');
    const coords = g.type === 'Point'
      ? new Point({ x: g.coordinates[0], y: g.coordinates[1], spatialReference: wgs84 })
      : g.type === 'LineString'
        ? new Polyline({ paths: [g.coordinates], spatialReference: wgs84 })
        : new Polygon({ rings: arcgisRings(g), spatialReference: wgs84 });
    const geometry = projection ? projection.execute(coords, sr) : coords;
    if (!geometry) throw new Error('Unable to project evidence.');
    const item = new GraphicClass({ geometry, attributes: { id: feature.id,
      treeId: feature.properties.target_id ?? feature.id } });
    if (g.type === 'Point') {
      item.symbol = {type: 'simple-marker', size: kind === 'measurement' || kind === 'selected_tree' ? 17 : 11,
        style: kind === 'other' ? 'diamond' : 'circle',
        color, outline: {color: '#ffffff', width: 1.5}};
    } else if (g.type === 'LineString') {
      item.symbol = {type: 'simple-line', color: kind === 'measurement' ? '#ffffff' : color,
        width: kind === 'measurement' || kind === 'draft' ? 2 : 4,
        style: kind === 'measurement' || kind === 'draft' ? 'dash' : 'solid'};
    } else {
      const fill = [1, 3, 5].map(offset => parseInt(color.slice(offset, offset + 2), 16));
      const shade = kind === 'added_shade' || kind === 'selected_shade';
      const energy = kind.startsWith('energy_');
      item.symbol = {type: 'simple-fill', color: [...fill, energy ? 0.58 : shade ? 0.66 : kind === 'boundary' ? 0 : 0.22],
        outline: {color: kind === 'boundary' ? '#60dafe' : color, width: shade ? 0.7 : kind === 'boundary' ? 1 : 2}};
    }
    return item;
  }

  function clearPins() {
    if (!pins) return;
    if (!view.destroyed) scene!.remove(pins);
    if (!pins.destroyed) pins.destroy();
    pins = undefined;
  }

  function replace(items: Graphic[], zoom: false | 'point' | 'evidence', focus = items) {
    mapPick = undefined;
    clearPins();
    layer.removeAll();
    layer.addMany(items);
    if (zoom && focus.length) {
      const target = zoom === 'point'
        ? {target: items[items.length - 1], scale: 350, tilt: 10}
        : {target: focus, tilt: 10};
      void view.goTo(target, {animate: false}).catch(() => {
        // The user may have started navigating during the request.
      });
    }
  }
  return {
    showTrees(features: Evidence[], selected: string | null, onPick: (id: string) => void, panel?: HTMLElement | null) {
      reservePanel(panel);
      const graphics = features.map(f => {
        const active = selected && (f.id === selected || f.properties.target_id === selected);
        if (!active) return graphic(f);
        const kind = f.geometry.type === 'Point' ? 'selected_tree' : 'selected_shade';
        return graphic({...f, properties: {...f.properties, kind}});
      });
      replace(graphics, selected ? 'point' : 'evidence');
      mapPick = id => onPick(id);
    },
    showEnergy(scope: Evidence, buildings: {feature: Evidence; marker: Position; level: Level}[],
               onPick: (id: string) => void, panel: HTMLElement | null, fit: boolean) {
      reservePanel(panel);
      const boundary = graphic(scope);
      const shapes = new Map<string, Graphic>();
      const markers = new Map<string, Graphic>();
      const tones = new Map<string, string>();
      for (const {feature, marker, level} of buildings) {
        const kind = 'energy_' + level;
        shapes.set(feature.id, graphic({...feature, properties: {kind}}));
        markers.set(feature.id, graphic({id: feature.id, geometry: {type: 'Point', coordinates: marker},
          properties: {kind}}));
        tones.set(feature.id, areaColors[kind]);
      }
      replace([boundary, ...shapes.values()], fit && 'evidence', [boundary]);
      if (buildings.length) {
        // Ground footprints can be hidden by the 3D buildings. Keep a second pick target on the scene.
        pins = new GraphicsLayer({id: 'energy-markers', title: 'Building readings', listMode: 'hide',
          elevationInfo: {mode: 'relative-to-scene', offset: 2, unit: 'meters'}});
        scene.add(pins);
        pins.addMany([...markers.values()]);
      }
      const pick = (id: string) => { if (shapes.has(id)) onPick(id); };
      mapPick = pick;
      let active: string | null = null;
      function emphasize(id: string, selected: boolean) {
        const color = tones.get(id)!;
        const fill = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16));
        shapes.get(id)!.symbol = {type: 'simple-fill', color: [...fill, selected ? 0.86 : 0.58],
          outline: {color: selected ? '#ffffff' : color, width: selected ? 3 : 2}};
        markers.get(id)!.symbol = {type: 'simple-marker', style: selected ? 'diamond' : 'circle',
          size: selected ? 19 : 11, color, outline: {color: '#ffffff', width: selected ? 2.5 : 1.5}};
      }
      return (id: string | null) => {
        if (pick !== mapPick || (id && !shapes.has(id))) return;
        if (active) emphasize(active, false);
        active = id;
        if (active) emphasize(active, true);
        void view.goTo({target: [id ? shapes.get(id)! : boundary], tilt: 10}, {animate: false})
          .catch(() => { /* Navigation was interrupted. */ });
      };
    },
    drawArea(vertices: Position[]) {
      if (!vertices.length) restorePadding?.();
      const points = vertices.map((coordinates, i) => graphic({
        id: 'vertex-' + i, geometry: {type: 'Point', coordinates}, properties: {kind: 'vertex'},
      }));
      if (vertices.length >= 2) {
        const coordinates = vertices.length > 2 ? [...vertices, vertices[0]] : vertices;
        points.unshift(graphic({
          id: 'outline', geometry: {type: 'LineString', coordinates}, properties: {kind: 'draft'},
        }));
      }
      replace(points, false);
    },
    showArea(features: Evidence[], zoom = false, panel?: HTMLElement | null) {
      if (features.length) reservePanel(panel);
      else restorePadding?.();
      const graphics = features.map(feature => graphic(feature));
      const selected = graphics.filter((_, i) => features[i].id !== 'scope');
      replace(graphics, zoom && 'evidence', selected.length ? selected : graphics);
    },
    mark(point: Position | null) {
      restorePadding?.();
      replace(point ? [graphic({id: 'proposal', geometry: {type: 'Point', coordinates: point},
        properties: {kind: 'proposal'}})] : [], false);
    },
    show(result: Analysis, selected: CheckId | null, zoom = false, other?: Analysis) {
      const features = evidenceFor(result, selected);
      if (other) {
        const from = proposalPoint(result);
        const to = proposalPoint(other);
        features.push(
          {id: 'shift', geometry: {type: 'LineString', coordinates: [from, to]}, properties: {kind: 'shift'}},
          {id: 'other', geometry: {type: 'Point', coordinates: to}, properties: {kind: 'other'}},
        );
      }
      // Keep the proposed point above the draped evidence.
      features.sort((a, b) => Number(a.id === 'proposal') - Number(b.id === 'proposal'));
      replace(features.map(f => graphic(f, result)), zoom && (selected ? 'evidence' : 'point'));
    },
    destroy() {
      restorePadding?.();
      mapPick = undefined;
      clearPins();
      click.remove();
      if (!view.destroyed) scene.remove(layer);
      if (!layer.destroyed) layer.destroy();
    },
  };
}
