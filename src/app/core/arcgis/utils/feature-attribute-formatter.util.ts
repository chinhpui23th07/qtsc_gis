import type Graphic from '@arcgis/core/Graphic.js';
import type FeatureLayer from '@arcgis/core/layers/FeatureLayer.js';
import type SceneLayer from '@arcgis/core/layers/SceneLayer.js';
import type GeoJSONLayer from '@arcgis/core/layers/GeoJSONLayer.js';
import type CSVLayer from '@arcgis/core/layers/CSVLayer.js';
import type { FeatureAttribute, FeatureKind } from '@core/arcgis/models/feature-info.model';

export type SelectableLayer = FeatureLayer | SceneLayer | GeoJSONLayer | CSVLayer;
type ObjectId = number | string;

interface PopupFieldInfo {
  fieldName?: string | null;
  label?: string | null;
  visible?: boolean | null;
}

/** Normalizes ArcGIS field metadata and formats attributes without mutating application state. */
export class FeatureAttributeFormatter {
  normalize(value: string | null | undefined): string {
    return (value ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');
  }

  findValue(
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

  getObjectId(layer: SelectableLayer, graphic: Graphic): ObjectId | null {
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

  mergeAttributes(
    target: Record<string, unknown>,
    incoming: Record<string, unknown> | null | undefined,
  ): void {
    if (!incoming) return;
    for (const [key, value] of Object.entries(incoming)) {
      if (value !== null && value !== undefined && value !== '') target[key] = value;
    }
  }

  meaningfulFields(attrs: Record<string, unknown>): string[] {
    // Ignore technical fields: one such field alone doesn't mean attributes loaded.
    return Object.keys(attrs).filter(
      (key) => !/^(objectid|fid|id|globalid|shapearea|shapelength)$/i.test(this.normalize(key)),
    );
  }

  makeQuery(layer: SelectableLayer, objectId: ObjectId) {
    const query = layer.createQuery();
    query.objectIds = typeof objectId === 'number' ? [objectId] : [objectId];
    query.outFields = ['*'];
    query.returnGeometry = false;
    return query;
  }
  getFeatureId(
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

  getFeatureTitle(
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

  getPopupFieldInfos(layer: SelectableLayer): PopupFieldInfo[] {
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

  buildAttributeList(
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

  formatValue(value: unknown): string {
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
}
