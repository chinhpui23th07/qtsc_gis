import type { FeatureKind } from '@core/arcgis/models/feature-info.model';

/** Normalizes ArcGIS field keys for schema matching (not user-facing translation). */
function normalizeFieldName(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]/g, '');
}

/**
 * Classifies supported GIS features by real attribute keys and layer titles.
 * Keep the legacy Vietnamese title aliases: published GIS source data may still use them.
 */
export function detectFeatureKind(
  attributes: Record<string, unknown>,
  title: string,
  fieldNames: string[],
): FeatureKind | null {
  const keys = new Set(
    [...Object.keys(attributes), ...fieldNames].map((key) => normalizeFieldName(key)),
  );
  const has = (...names: string[]) => names.some((name) => keys.has(normalizeFieldName(name)));
  if (
    has('Camera_ID', 'Camera_Name', 'Camera_Type', 'CAM_ID') ||
    /camera|cctv|traffic.cam|giám sát giao thông|giam sat giao thong/i.test(title)
  ) {
    return 'camera';
  }
  if (
    has('Sensor_ID', 'Sensor_Name', 'Sensor_Type', 'Current_Value') ||
    /sensor|iot|cảm biến|cam bien/i.test(title)
  ) {
    return 'sensor';
  }
  if (/road|street|tree|parking|route.editor|đường|cây xanh|bãi xe/i.test(title)) return null;
  if (
    has(
      'Building_ID',
      'Building_Name',
      'Floors',
      'Height_m',
      'Roof_Typology',
      'building:levels',
    ) ||
    /building|campus|tòa nhà|toa nha|công trình|cong trinh/i.test(title)
  ) {
    return 'building';
  }
  return null;
}
