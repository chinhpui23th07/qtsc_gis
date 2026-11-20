/** Attribute displayed in the information panel. */
export interface FeatureAttribute {
  key: string;
  label: string;
  value: string;
}

export type FeatureKind = 'building' | 'camera' | 'sensor';

/** One selected ArcGIS feature (not mock dashboard data). */
export interface FeatureInfo {
  id: string;
  title: string;
  kind: FeatureKind;
  layerName: string;
  attributes: Record<string, unknown>;
  attributesList: FeatureAttribute[];
  /** Shown if the ArcGIS layer does not provide its descriptive attributes. */
  warning?: string;
  /** Physical map location, only populated for point cameras where available. */
  location?: { latitude: number; longitude: number };
}
