import { Injectable, NgZone, inject, signal } from '@angular/core';

import type Graphic from '@arcgis/core/Graphic.js';
import type Layer from '@arcgis/core/layers/Layer.js';
import type FeatureLayer from '@arcgis/core/layers/FeatureLayer.js';
import type SceneLayer from '@arcgis/core/layers/SceneLayer.js';
import type GeoJSONLayer from '@arcgis/core/layers/GeoJSONLayer.js';
import type CSVLayer from '@arcgis/core/layers/CSVLayer.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import type FeatureLayerView from '@arcgis/core/views/layers/FeatureLayerView.js';
import type SceneLayerView from '@arcgis/core/views/layers/SceneLayerView.js';

import type { FeatureAttribute, FeatureInfo, FeatureKind } from '@core/arcgis/models/feature-info.model';
import { detectFeatureKind } from '@core/arcgis/utils/feature-kind.util';

type SelectableLayer = FeatureLayer | SceneLayer | GeoJSONLayer | CSVLayer;
type ObjectId = number | string;

interface Candidate {
  graphic: Graphic;
  layer: SelectableLayer;
  kind: FeatureKind;
  priority: number;
  /** 3D intersection returned by hitTest; fallback only, not a surveyed location. */
  hitMapPoint?: unknown;
}

interface PopupFieldInfo {
  fieldName?: string | null;
  label?: string | null;
  visible?: boolean | null;
}

/**
 * Read REAL feature data from ArcGIS Online instead of the limited attributes
 * embedded in a SceneView.hitTest() result.
 *
 * Data source sequence:
 * 1) FeatureLayer / SceneLayer service query (if permitted)
 * 2) LayerView.queryFeatures (cached attributes, even for SceneLayers without
 *    an associated feature service)
 * 3) SceneView.fetchPopupFeatures (the WebScene's own popup data)
 *
 * For 3D cache layers, ArcgisMapService must set outFields = ["*"] BEFORE
 * constructing SceneView, otherwise only the OID/ID will be available.
 */
@Injectable({ providedIn: 'root' })
export class ArcgisFeatureSelectionService {
  readonly selectedFeature = signal<FeatureInfo | null>(null);
  readonly loadingAttributes = signal(false);

  private readonly zone = inject(NgZone);
  private view: SceneView | null = null;
  private clickHandle?: { remove(): void };
  private highlightHandle?: { remove(): void };
  private selectedGraphic?: Graphic;
  private requestId = 0;
  private canSelect: () => boolean = () => true;

  initialize(view: SceneView, canSelect: () => boolean = () => true): void {
    if (this.view === view && this.clickHandle) {
      this.canSelect = canSelect;
      return;
    }

    this.destroy();
    this.view = view;
    this.canSelect = canSelect;
    this.clickHandle = view.on('click', (event) => {
      if (this.canSelect()) void this.handleClick({ x: event.x, y: event.y });
    });
  }

  private async handleClick(point: { x: number; y: number }): Promise<void> {
    const view = this.view;
    if (!view) return;
    const request = ++this.requestId;
    this.zone.run(() => this.loadingAttributes.set(true));

    try {
      const hit = await view.hitTest(point);
      if (request !== this.requestId || !this.canSelect()) return;

      const candidates: Candidate[] = [];
      for (const hitResult of hit.results) {
        if (hitResult.type !== 'graphic') continue;
        const graphic = hitResult.graphic;
        const layer = graphic.layer;
        if (!this.isSelectableLayer(layer) || !this.isLayerVisible(layer)) continue;

        const kind = detectFeatureKind(
          graphic.attributes ?? {},
          layer.title ?? '',
          layer.fields?.map((field) => field.name) ?? [],
        );
        if (kind)
          candidates.push({
            graphic,
            layer,
            kind,
            priority: kind === 'building' ? 1 : 10,
            hitMapPoint: hitResult.mapPoint ?? undefined,
          });
      }

      if (!candidates.length) {
        this.clearSelection();
        return;
      }

      // Prefer cameras and sensors over the building underneath them.
      candidates.sort((a, b) => b.priority - a.priority);
      const chosen = candidates[0];
      const attributes = await this.loadFullAttributes(view, chosen, point);
      if (request !== this.requestId || !this.canSelect()) return;

      const location =
        chosen.kind === 'camera'
          ? await this.resolveCameraCoordinates(view, chosen, attributes)
          : undefined;
      if (request !== this.requestId || !this.canSelect()) return;

      const meaningful = this.meaningfulFields(attributes);
      const warning =
        meaningful.length < 2
          ? 'ArcGIS currently provides an ID only. Check which fields were published in the SceneLayer/FeatureLayer, and inspect the browser console for failed queries.'
          : undefined;

      const feature: FeatureInfo = {
        id: this.getFeatureId(attributes, chosen.layer, chosen.kind),
        title: this.getFeatureTitle(attributes, chosen.kind, chosen.layer),
        kind: chosen.kind,
        layerName: chosen.layer.title || 'ArcGIS Layer',
        attributes,
        attributesList: this.buildAttributeList(attributes, chosen.layer, chosen.kind),
        location,
        warning,
      };
      this.removeHighlight();
      this.selectedGraphic = chosen.graphic;
      this.zone.run(() => this.selectedFeature.set(feature));
      void this.highlightFeature(view, chosen, request);
    } catch (error) {
      if (request === this.requestId) console.error('[ArcGIS Feature] Selection error:', error);
    } finally {
      if (request === this.requestId) {
        this.zone.run(() => this.loadingAttributes.set(false));
      }
    }
  }

  /**
   * ArcGIS point markers may be returned as Point, Mesh, or a hit without
   * feature geometry. Do not assume every camera has geometry.type === 'point'.
   * Priority: explicit fields > feature anchor > feature extent/query > clicked
   * symbol's 3D intersection. The last fallback is approximate only.
   */
  private async resolveCameraCoordinates(
    view: SceneView,
    candidate: Candidate,
    attributes: Record<string, unknown>,
  ): Promise<{ latitude: number; longitude: number } | undefined> {
    const fromFields = this.coordinatesFromAttributes(attributes);
    if (fromFields) return this.reportCameraPosition(candidate, fromFields, 'attribute fields');

    const fromGraphic = this.coordinatesFromGeometry(candidate.graphic.geometry);
    if (fromGraphic) return this.reportCameraPosition(candidate, fromGraphic, 'graphic geometry');

    const oid = this.getObjectId(candidate.layer, candidate.graphic);
    if (oid !== null) {
      // queryExtent works for loaded 3D meshes without fetching the full model.
      try {
        const layerView = await view.whenLayerView(candidate.layer);
        const query = this.makeQuery(candidate.layer, oid);
        const result = await (layerView as FeatureLayerView | SceneLayerView).queryExtent(query);
        const coordinates = this.coordinatesFromGeometry(result.extent);
        if (coordinates) {
          return this.reportCameraPosition(candidate, coordinates, 'layerView.queryExtent');
        }
      } catch (error) {
        console.debug('[QTSC][Camera] queryExtent unavailable:', error);
      }

      // If there is a backing feature service, fetch the actual geometry.
      try {
        const query = this.makeQuery(candidate.layer, oid);
        query.returnGeometry = true;
        const result = await candidate.layer.queryFeatures(query);
        const coordinates = this.coordinatesFromGeometry(result.features[0]?.geometry);
        if (coordinates) {
          return this.reportCameraPosition(candidate, coordinates, 'layer.queryFeatures geometry');
        }
      } catch (error) {
        console.debug('[QTSC][Camera] returnGeometry unavailable:', error);
      }
    }

    // hitMapPoint represents a point on the clicked symbol, not necessarily the
    // physical mounting point. Useful for lookup, never for certifying identity.
    const fromHit = this.coordinatesFromPoint(candidate.hitMapPoint);
    if (fromHit)
      return this.reportCameraPosition(candidate, fromHit, 'hitTest.mapPoint (approximate)');

    console.warn('[QTSC][Camera] Cannot determine coordinates:', {
      layer: candidate.layer.title,
      objectId: oid,
      geometryType: candidate.graphic.geometry?.type,
      spatialReference: candidate.graphic.geometry?.spatialReference?.wkid,
      attributes,
    });
    return undefined;
  }

  private reportCameraPosition(
    candidate: Candidate,
    position: { latitude: number; longitude: number },
    origin: string,
  ): { latitude: number; longitude: number } {
    console.info('[QTSC][Camera] position:', {
      camera: candidate.graphic.attributes?.['Camera_ID'],
      ...position,
      origin,
    });
    return position;
  }

  private coordinatesFromAttributes(
    attributes: Record<string, unknown>,
  ): { latitude: number; longitude: number } | undefined {
    const rawLat = this.findValue(attributes, [
      'Latitude',
      'Lat',
      'Camera_Latitude',
      'Camera_Lat',
      'GPS_Lat',
      'Y_WGS84',
    ]);
    const rawLon = this.findValue(attributes, [
      'Longitude',
      'Lon',
      'Lng',
      'Camera_Longitude',
      'Camera_Lon',
      'GPS_Lon',
      'X_WGS84',
    ]);
    if (rawLat === null || rawLon === null) return undefined;
    return this.checkedCoordinates(Number(rawLat), Number(rawLon));
  }

  private checkedCoordinates(latitude: number, longitude: number) {
    return Number.isFinite(latitude) &&
      Number.isFinite(longitude) &&
      Math.abs(latitude) <= 90 &&
      Math.abs(longitude) <= 180
      ? { latitude, longitude }
      : undefined;
  }

  private coordinatesFromGeometry(
    geometry: unknown,
  ): { latitude: number; longitude: number } | undefined {
    if (!geometry || typeof geometry !== 'object') return undefined;
    const g = geometry as {
      type?: string;
      origin?: unknown;
      center?: unknown;
      extent?: unknown;
      xmin?: number;
      xmax?: number;
      ymin?: number;
      ymax?: number;
      spatialReference?: unknown;
    };
    if (g.type === 'point') return this.coordinatesFromPoint(g);

    // A 3D Mesh usually has an origin and/or an Extent.
    if (g.origin) {
      const anchor = this.coordinatesFromPoint(g.origin);
      if (anchor) return anchor;
    }
    if (g.extent) {
      const fromExtent = this.coordinatesFromGeometry(g.extent);
      if (fromExtent) return fromExtent;
    }
    if (g.center) {
      const fromCenter = this.coordinatesFromPoint(g.center);
      if (fromCenter) return fromCenter;
    }
    if (
      [g.xmin, g.xmax, g.ymin, g.ymax].every(
        (value) => typeof value === 'number' && Number.isFinite(value),
      )
    ) {
      return this.coordinatesFromPoint({
        x: (g.xmin! + g.xmax!) / 2,
        y: (g.ymin! + g.ymax!) / 2,
        spatialReference: g.spatialReference,
      });
    }
    return undefined;
  }

  private coordinatesFromPoint(
    value: unknown,
  ): { latitude: number; longitude: number } | undefined {
    if (!value || typeof value !== 'object') return undefined;
    const point = value as {
      latitude?: number;
      longitude?: number;
      x?: number;
      y?: number;
      spatialReference?: {
        wkid?: number;
        latestWkid?: number;
        isWGS84?: boolean;
        isWebMercator?: boolean;
      };
    };
    if (typeof point.latitude === 'number' && typeof point.longitude === 'number') {
      const coords = this.checkedCoordinates(point.latitude, point.longitude);
      if (coords) return coords;
    }

    const wkid = point.spatialReference?.latestWkid ?? point.spatialReference?.wkid;
    const x = point.x;
    const y = point.y;
    if (typeof x !== 'number' || typeof y !== 'number') return undefined;

    if (point.spatialReference?.isWGS84 || wkid === 4326) {
      return this.checkedCoordinates(y, x);
    }
    if (
      point.spatialReference?.isWebMercator ||
      wkid === 3857 ||
      wkid === 102100 ||
      wkid === 102113
    ) {
      const longitude = ((x / 6378137) * 180) / Math.PI;
      const latitude = ((2 * Math.atan(Math.exp(y / 6378137)) - Math.PI / 2) * 180) / Math.PI;
      return this.checkedCoordinates(latitude, longitude);
    }
    // Do not misinterpret projected/local map coordinates as longitude/latitude.
    return undefined;
  }

  private isSelectableLayer(layer: unknown): layer is SelectableLayer {
    if (!layer || typeof layer !== 'object' || !('type' in layer)) return false;
    return (
      layer.type === 'feature' ||
      layer.type === 'scene' ||
      layer.type === 'geojson' ||
      layer.type === 'csv'
    );
  }

  private isLayerVisible(layer: Layer): boolean {
    let current: Layer | null = layer;
    while (current) {
      if (!current.visible) return false;
      const parentCandidate: unknown = current.parent;
      current =
        parentCandidate &&
        typeof parentCandidate === 'object' &&
        'type' in parentCandidate &&
        parentCandidate.type === 'group'
          ? (parentCandidate as Layer)
          : null;
    }
    return true;
  }

  private normalize(value: string | null | undefined): string {
    return (value ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');
  }

  private findValue(
    attributes: Record<string, unknown>,
    names: (string | null | undefined)[],
  ): unknown {
    for (const name of names) {
      if (!name) continue;
      const found = Object.entries(attributes).find(
        ([key]) => this.normalize(key) === this.normalize(name),
      );
      if (found && found[1] !== null && found[1] !== undefined && String(found[1]).trim()) {
        return found[1];
      }
    }
    return null;
  }

  private getObjectId(layer: SelectableLayer, graphic: Graphic): ObjectId | null {
    // getObjectId() is the most reliable way to fetch unique IDs in SDK 5.x.
    const id = graphic.getObjectId();
    if (typeof id === 'number' || typeof id === 'string') return id;

    const fieldFromSchema = layer.fields?.find((field) => field.type === 'oid')?.name;
    const fallback = this.findValue(graphic.attributes ?? {}, [
      layer.objectIdField,
      fieldFromSchema,
      'OBJECTID',
      'FID',
      'ID',
    ]);
    return typeof fallback === 'number' || typeof fallback === 'string' ? fallback : null;
  }

  private mergeAttributes(
    target: Record<string, unknown>,
    incoming: Record<string, unknown> | null | undefined,
  ): void {
    if (!incoming) return;
    for (const [key, value] of Object.entries(incoming)) {
      if (value !== null && value !== undefined && value !== '') target[key] = value;
    }
  }

  private meaningfulFields(attrs: Record<string, unknown>): string[] {
    // Ignore technical fields: one such field alone doesn't mean attributes loaded.
    return Object.keys(attrs).filter(
      (key) => !/^(objectid|fid|id|globalid|shapearea|shapelength)$/i.test(this.normalize(key)),
    );
  }

  private makeQuery(layer: SelectableLayer, objectId: ObjectId) {
    const query = layer.createQuery();
    query.objectIds = typeof objectId === 'number' ? [objectId] : [objectId];
    query.outFields = ['*'];
    query.returnGeometry = false;
    return query;
  }

  private async loadFullAttributes(
    view: SceneView,
    candidate: Candidate,
    point: { x: number; y: number },
  ): Promise<Record<string, unknown>> {
    const { layer, graphic } = candidate;
    const attrs: Record<string, unknown> = { ...(graphic.attributes ?? {}) };
    const issues: string[] = [];
    let availableFields: string[] | undefined;

    try {
      await layer.load();
    } catch (error) {
      issues.push('layer.load(): ' + String(error));
    }

    const oid = this.getObjectId(layer, graphic);

    if (oid !== null) {
      // Server-side query: includes non-cached fields if Feature Service exists.
      try {
        const result = await layer.queryFeatures(this.makeQuery(layer, oid));
        this.mergeAttributes(attrs, result.features[0]?.attributes);
      } catch (error) {
        issues.push('layer.queryFeatures(): ' + String(error));
      }

      // Client-side query: required when SceneLayer has NO associated FeatureLayer.
      // outFields = ['*'] must have been assigned BEFORE SceneView initialization.
      try {
        const layerView = await view.whenLayerView(layer);
        const queryable = layerView as FeatureLayerView | SceneLayerView;
        availableFields = queryable.availableFields ?? undefined;
        const result = await queryable.queryFeatures(this.makeQuery(layer, oid));
        this.mergeAttributes(attrs, result.features[0]?.attributes);
      } catch (error) {
        issues.push('layerView.queryFeatures(): ' + String(error));
      }
    } else {
      issues.push('Unable to resolve a valid object ID.');
    }

    // SDK 5.1 helper retrieves the same fields the WebScene popup displays.
    // Use as fallback if neither query returned useful attributes.
    const configuredPopupFields = this.getPopupFieldInfos(layer).filter(
      (field) => field.visible !== false && !!field.fieldName,
    ).length;
    if (this.meaningfulFields(attrs).length < Math.max(3, configuredPopupFields - 1)) {
      try {
        let examined = 0;
        for await (const popupGraphic of view.fetchPopupFeatures(point)) {
          if (++examined > 30) break;
          const popupLayer = popupGraphic.layer;
          if (!popupLayer || popupLayer.id !== layer.id) continue;
          const popupOid = popupGraphic.getObjectId();
          // Never combine attributes from two different objects in the same layer.
          if (
            oid !== null &&
            popupOid !== null &&
            popupOid !== undefined &&
            String(popupOid) !== String(oid)
          )
            continue;
          this.mergeAttributes(attrs, popupGraphic.attributes ?? {});
          break;
        }
      } catch (error) {
        issues.push('view.fetchPopupFeatures(): ' + String(error));
      }
    }

    if (this.meaningfulFields(attrs).length < 2) {
      console.warn('[QTSC][ArcGIS] No descriptive attributes available:', {
        layerName: layer.title,
        layerId: layer.id,
        layerType: layer.type,
        serviceUrl: 'url' in layer ? layer.url : undefined,
        objectIdField: layer.objectIdField,
        objectId: oid,
        schemaFields: layer.fields?.map((field) => field.name),
        clientAvailableFields: availableFields,
        attributesFromHitTest: graphic.attributes,
        attributesAfterQueries: attrs,
        errors: issues,
      });
    } else if (issues.length > 0) {
      console.debug('[QTSC][ArcGIS] Attribute fallback information:', layer.title, issues);
    }
    return attrs;
  }

  private getFeatureId(
    attrs: Record<string, unknown>,
    layer: SelectableLayer,
    kind: FeatureKind,
  ): string {
    const field =
      kind === 'building' ? 'Building_ID' : kind === 'camera' ? 'Camera_ID' : 'Sensor_ID';
    return String(
      this.findValue(attrs, [field, layer.objectIdField, 'OBJECTID', 'ID']) ?? 'Unknown',
    );
  }

  private getFeatureTitle(
    attrs: Record<string, unknown>,
    kind: FeatureKind,
    layer: SelectableLayer,
  ): string {
    const fields =
      kind === 'camera'
        ? ['Camera_Name', 'name', 'Name']
        : kind === 'sensor'
          ? ['Sensor_Name', 'name', 'Name']
          : ['Building_Name', 'name', 'name:vi', 'name:en'];
    const name = this.findValue(attrs, fields);
    if (name !== null) return String(name);

    // Some WebScenes use a custom PopupTemplate title instead of a name field.
    const templateTitle = layer.popupTemplate?.title;
    if (typeof templateTitle === 'string' && templateTitle.trim()) {
      const interpolated = templateTitle.replace(/\{([^{}]+)\}/g, (_match, field: string) =>
        String(this.findValue(attrs, [field]) ?? ''),
      );
      if (interpolated.trim()) return interpolated;
    }
    return layer.title || kind.toUpperCase();
  }

  private getPopupFieldInfos(layer: SelectableLayer): PopupFieldInfo[] {
    const infos: PopupFieldInfo[] = [];
    const popup = layer.popupTemplate;
    if (!popup) return infos;

    for (const info of popup.fieldInfos ?? []) infos.push(info);

    // ArcGIS Online often persists fields INSIDE PopupTemplate.content, not
    // PopupTemplate.fieldInfos. Also read these so labels/order match ArcGIS.
    const content: unknown = popup.content;
    if (Array.isArray(content)) {
      for (const element of content) {
        if (
          element &&
          typeof element === 'object' &&
          'fieldInfos' in element &&
          Array.isArray(element.fieldInfos)
        ) {
          infos.push(...(element.fieldInfos as PopupFieldInfo[]));
        }
      }
    }
    return infos;
  }

  private buildAttributeList(
    attrs: Record<string, unknown>,
    layer: SelectableLayer,
    kind: FeatureKind,
  ): FeatureAttribute[] {
    const preferred: Record<FeatureKind, string[]> = {
      camera: [
        'Camera_ID',
        'Camera_Name',
        'Camera_Type',
        'Description',
        'Height_m',
        'Status',
        'name',
      ],
      sensor: [
        'Campus',
        'Current_Value',
        'Description',
        'Parameter',
        'Sensor_ID',
        'Sensor_Name',
        'Sensor_Type',
        'Status',
        'Type',
        'name',
      ],
      building: [
        'Building_ID',
        'Building_Name',
        'Data_Status',
        'Floors',
        'Function_Group',
        'Height_m',
        'Notes',
        'Roof_Typology',
        'Texture_Usage',
        'Tint_Color_Hex',
        'name',
      ],
    };

    const popupInfos = this.getPopupFieldInfos(layer);
    const explicitlyVisible = popupInfos
      .filter((f) => f.visible !== false && !!f.fieldName)
      .map((f) => f.fieldName ?? '');
    const hidden = new Set(
      popupInfos.filter((f) => f.visible === false).map((f) => this.normalize(f.fieldName)),
    );
    const ordered = [...explicitlyVisible, ...preferred[kind], ...Object.keys(attrs)];

    const result: FeatureAttribute[] = [];
    const used = new Set<string>();
    for (const fieldName of ordered) {
      const found = Object.keys(attrs).find(
        (key) => this.normalize(key) === this.normalize(fieldName),
      );
      if (!found || used.has(found) || hidden.has(this.normalize(found))) continue;
      const explicit = explicitlyVisible.some(
        (key) => this.normalize(key) === this.normalize(found),
      );
      if (!explicit && /^(objectid|globalid|shapearea|shapelength)$/i.test(this.normalize(found))) {
        continue;
      }

      used.add(found);
      const info = popupInfos.find((f) => this.normalize(f.fieldName) === this.normalize(found));
      const field = layer.fields?.find((f) => this.normalize(f.name) === this.normalize(found));
      result.push({
        key: found,
        label: info?.label || field?.alias || found,
        value: this.formatValue(attrs[found]),
      });
    }
    return result;
  }

  private formatValue(value: unknown): string {
    if (value === null || value === undefined || value === '') return '—';
    if (typeof value === 'number') {
      return Number.isFinite(value)
        ? value.toLocaleString('en-US', { maximumFractionDigits: 6 })
        : '—';
    }
    if (typeof value === 'string') return value.trim() || '—';
    if (typeof value === 'boolean') return value ? 'True' : 'False';
    try {
      return JSON.stringify(value) ?? String(value);
    } catch {
      return String(value);
    }
  }

  private async highlightFeature(
    view: SceneView,
    candidate: Candidate,
    request: number,
  ): Promise<void> {
    try {
      const layerView = await view.whenLayerView(candidate.layer);
      if (request !== this.requestId) return;
      const highlightable = layerView as FeatureLayerView | SceneLayerView;
      this.removeHighlight();
      this.highlightHandle = highlightable.highlight(candidate.graphic);
    } catch (error) {
      console.warn('[QTSC][ArcGIS] Highlight unavailable:', error);
    }
  }

  async zoomToSelection(): Promise<void> {
    if (!this.view || !this.selectedGraphic) return;
    try {
      await this.view.goTo(this.selectedGraphic, { duration: 850 });
    } catch (error) {
      console.warn('[QTSC][ArcGIS] Zoom unavailable:', error);
    }
  }

  private removeHighlight(): void {
    this.highlightHandle?.remove();
    this.highlightHandle = undefined;
  }

  clearSelection(): void {
    ++this.requestId;
    this.removeHighlight();
    this.selectedGraphic = undefined;
    this.zone.run(() => {
      this.selectedFeature.set(null);
      this.loadingAttributes.set(false);
    });
  }

  destroy(): void {
    this.clearSelection();
    this.clickHandle?.remove();
    this.clickHandle = undefined;
    this.view = null;
  }
}
