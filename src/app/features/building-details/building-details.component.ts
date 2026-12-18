import { ChangeDetectionStrategy, Component, Input } from '@angular/core';

import type { FeatureInfo } from '@core/arcgis/models/feature-info.model';

export type BuildingTab = 'overview' | 'operations' | 'gis';

type MissingValue = '—' | 'Not connected' | 'Not provided';

interface BuildingDetailRow {
  readonly key: string;
  readonly label: string;
  readonly value: string;
  readonly missing: boolean;
  /** A color is shown only for a valid HEX value supplied by ArcGIS. */
  readonly swatch?: string;
}

/**
 * Content for one ArcGIS-selected building. The actual popup shell, highlight,
 * loading indicator, Close button and Zoom to button live in FeatureDetailsComponent.
 *
 * Only attributes present on the selected ArcGIS feature are displayed as facts.
 * Missing IoT/operations fields are NEVER simulated in this component.
 */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-building-details',
  standalone: true,
  templateUrl: './building-details.component.html',
  styleUrl: './building-details.component.scss',
})
export class BuildingDetailsComponent {
  private _feature: FeatureInfo | null = null;

  @Input({ required: true })
  set feature(value: FeatureInfo) {
    const previousKey = this._feature ? `${this._feature.layerName}:${this._feature.id}` : null;
    const nextKey = `${value.layerName}:${value.id}`;
    this._feature = value;
    if (previousKey !== nextKey) {
      this.activeTab = 'overview';
    }
    this.prepareRows(value);
  }

  get feature(): FeatureInfo {
    return this._feature!;
  }

  activeTab: BuildingTab = 'overview';
  overviewRows: BuildingDetailRow[] = [];
  operationRows: BuildingDetailRow[] = [];
  gisRows: BuildingDetailRow[] = [];
  dataQuality = 'UNVERIFIED';
  dataQualityHint = 'Data accuracy has not been verified.';
  isEstimated = false;
  isMockBuilding = false;
  operationFieldCount = 0;
  buildingTypeLabel = 'Unclassified';

  setTab(tab: BuildingTab): void {
    this.activeTab = tab;
  }

  /** Case, underscore, dash and diacritic insensitive field lookup. */
  private normalize(key: string): string {
    return key
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-zA-Z0-9]/g, '')
      .toLowerCase();
  }

  private raw(feature: FeatureInfo, ...keys: string[]): unknown {
    const fields = Object.entries(feature.attributes ?? {});
    for (const key of keys) {
      const found = fields.find(([field]) => this.normalize(field) === this.normalize(key));
      const value = found?.[1];
      if (value !== null && value !== undefined && String(value).trim() !== '') return value;
    }
    return undefined;
  }

  private display(value: unknown): string | null {
    if (value === null || value === undefined) return null;
    if (typeof value === 'number') {
      return Number.isFinite(value)
        ? value.toLocaleString('en-US', { maximumFractionDigits: 3 })
        : null;
    }
    if (typeof value === 'boolean') return value ? 'Yes' : 'No';
    const text = typeof value === 'string' ? value.trim() : String(value);
    return text.length && text !== '—' ? text : null;
  }

  private formatWithUnit(value: unknown, unit: string): string | null {
    const displayed = this.display(value);
    if (!displayed) return null;
    // Avoid '10.5 m m' if the value is already formatted in ArcGIS.
    if (/[a-zA-Z%°]/.test(displayed)) return displayed;
    return `${displayed} ${unit}`;
  }

  private row(
    key: string,
    label: string,
    value: unknown,
    empty: MissingValue = '—',
    swatch?: string,
  ): BuildingDetailRow {
    const text = this.display(value);
    return { key, label, value: text ?? empty, missing: !text, swatch };
  }

  private prepareRows(feature: FeatureInfo): void {
    const status = this.display(this.raw(feature, 'Data_Status', 'Data_Quality'));
    const normalizedStatus = this.normalize(status ?? '');
    const identity = this.normalize(
      [
        feature.id,
        feature.title,
        this.display(this.raw(feature, 'Building_ID', 'BuildingID')) ?? '',
        this.display(this.raw(feature, 'Building_Name', 'name', 'name:vi')) ?? '',
      ].join(' '),
    );
    // Demo fixture is intentionally limited to the TMA Tower - Lab 6 feature (B137).
    this.isMockBuilding =
      identity.includes('b137') || (identity.includes('tma') && identity.includes('lab6'));
    this.isEstimated = /uocluong|estimated|estimate|macdinh|default|approx|suydoan/.test(
      normalizedStatus,
    );
    this.dataQuality = this.isMockBuilding
      ? 'SIMULATED'
      : this.isEstimated
        ? 'ESTIMATED'
        : 'UNVERIFIED';
    this.dataQualityHint = this.isMockBuilding
      ? 'Demo-only simulated values. Not connected to live building systems.'
      : (status ?? 'The ArcGIS feature has no Data_Status attribute.');

    const floors = this.display(
      this.raw(feature, 'Floors', 'Floor_Count', 'Building_Levels', 'building:levels'),
    );
    const height = this.formatWithUnit(
      this.raw(feature, 'Height_m', 'Building_Height', 'height'),
      'm',
    );
    const id = this.display(this.raw(feature, 'Building_ID', 'BuildingID')) ?? feature.id;
    const name =
      this.display(this.raw(feature, 'Building_Name', 'name', 'name:vi')) ?? feature.title;
    const qualitySuffix = this.isEstimated ? ' (estimated)' : '';

    this.buildingTypeLabel =
      this.display(
        this.raw(feature, 'Function_Group', 'Building_Type', 'Building_Use', 'building:use'),
      ) ?? 'Unclassified';

    this.overviewRows = [
      this.row('building-id', 'Building ID', id),
      this.row('building-name', 'Building Name', name),
      this.row(
        'building-type',
        'Function Group',
        this.buildingTypeLabel === 'Unclassified' ? null : this.buildingTypeLabel,
      ),
      this.row('floors', 'Floors', floors ? floors + qualitySuffix : null),
      this.row('height', 'Height', height ? height + qualitySuffix : null),
      this.row('data-status', 'Data Status', status, 'Not provided'),
      this.row('notes', 'Notes', this.raw(feature, 'Notes', 'Description')),
    ];

    const operations: Array<{ key: string; label: string; fields: string[]; unit?: string }> = [
      {
        key: 'building-status',
        label: 'Building Status',
        fields: ['Building_Status', 'Operating_Status', 'Operation_Status'],
      },
      {
        key: 'occupancy',
        label: 'Occupancy',
        fields: ['Occupancy', 'Occupancy_Count', 'People_Count', 'Current_Occupancy'],
      },
      {
        key: 'energy',
        label: 'Energy Consumption',
        fields: ['Energy_kWh', 'Energy_Consumption_kWh', 'Electricity_kWh'],
        unit: 'kWh',
      },
      {
        key: 'temperature',
        label: 'Indoor Temperature',
        fields: ['Temperature_C', 'Indoor_Temperature_C', 'Sensor_Temperature'],
        unit: '°C',
      },
      { key: 'air-quality', label: 'Air Quality', fields: ['Air_Quality', 'AQI', 'Indoor_AQI'] },
      {
        key: 'fire-alarm',
        label: 'Fire Alarm',
        fields: ['Fire_Alarm_Status', 'Fire_Status', 'FAS_Status'],
      },
      { key: 'camera-count', label: 'Cameras', fields: ['Camera_Count', 'CCTV_Count'] },
      { key: 'sensor-count', label: 'Sensors', fields: ['Sensor_Count', 'IoT_Sensor_Count'] },
      {
        key: 'sensor-updated',
        label: 'Last Sensor Update',
        fields: ['Sensor_Last_Updated', 'Last_Sensor_Update', 'IoT_Last_Updated'],
      },
    ];
    this.operationFieldCount = 0;
    this.operationRows = operations.map(({ key, label, fields, unit }) => {
      const value = this.raw(feature, ...fields);
      if (this.display(value) !== null) this.operationFieldCount++;
      return this.row(key, label, unit ? this.formatWithUnit(value, unit) : value, 'Not connected');
    });

    if (this.isMockBuilding) {
      const simulatedOperations: Array<[string, string, unknown]> = [
        ['building-status', 'Building Status', 'Operational'],
        ['occupancy', 'Occupancy', '186 / 240 (77.5%)'],
        ['energy', 'Energy Consumption', '428.6 kWh'],
        ['temperature', 'Indoor Temperature', '24.6 °C'],
        ['air-quality', 'Air Quality', 'Good (AQI 32)'],
        ['fire-alarm', 'Fire Alarm', 'Normal'],
        ['camera-count', 'Cameras', '24 Online'],
        ['sensor-count', 'Sensors', '18 Online'],
        ['sensor-updated', 'Last Sensor Update', '30 Nov 2026 – 16:50'],
      ];
      this.operationRows = simulatedOperations.map(([key, label, value]) =>
        this.row(key, label, value),
      );
      this.operationFieldCount = simulatedOperations.length;
    }

    const tint = this.display(this.raw(feature, 'Tint_Color_Hex', 'Model_Color_Hex', 'Color_Hex'));
    const validTint = tint && /^#[0-9a-f]{3}(?:[0-9a-f]{3})?$/i.test(tint) ? tint : undefined;
    const roof = this.display(this.raw(feature, 'Roof_Typology', 'Roof_Type', 'roof:shape'));
    // Numeric roof codes are source codes, not a human-readable roof classification.
    const roofText = roof && /^\d+$/.test(roof) ? `Code ${roof} (not mapped)` : roof;

    this.gisRows = [
      this.row('layer', 'ArcGIS Layer', feature.layerName),
      this.row(
        'source',
        'Data Source',
        this.raw(feature, 'Data_Source', 'Source', 'Source_Name'),
        'Not provided',
      ),
      this.row(
        'model',
        'Model Type',
        this.raw(feature, 'Model_Type', 'Geometry_Model', 'Model_Format'),
        'Not provided',
      ),
      this.row('lod', 'LOD', this.raw(feature, 'LOD', 'Level_Of_Detail'), 'Not provided'),
      this.row('roof', 'Roof Typology', roofText, 'Not provided'),
      this.row(
        'texture',
        'Texture Usage',
        this.raw(feature, 'Texture_Usage', 'Facade_Material', 'building:material'),
        'Not provided',
      ),
      this.row('tint', 'Tint Color', tint, 'Not provided', validTint),
      this.row(
        'update',
        'Last Updated',
        this.raw(feature, 'Last_Updated', 'Updated_At', 'Update_Date'),
        'Not provided',
      ),
    ];

    if (this.isMockBuilding) {
      this.gisRows = [
        this.row('layer', 'ArcGIS Layer', feature.layerName || 'Buildings_Blender'),
        this.row('source', 'Data Source', 'QTSC Building Inventory – Demo'),
        this.row('model', 'Model Type', 'Blender 3D Model'),
        this.row('lod', 'LOD', 'LOD 2'),
        this.row('roof', 'Roof Typology', 'Flat Roof'),
        this.row('texture', 'Texture Usage', 'Glass Curtain Wall / Aluminum Composite'),
        this.row('tint', 'Tint Color', '#35D9D0', 'Not provided', '#35D9D0'),
        this.row('model-status', '3D Model Status', 'Loaded'),
        this.row('geometry', 'Geometry Type', '3D Polygon'),
        this.row('spatial-reference', 'Spatial Reference', 'VN-2000 (Demo)'),
        this.row('model-update', 'Last Model Update', '30 Nov 2026'),
      ];
    }
  }
}
