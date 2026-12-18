import { describe, expect, it } from 'vitest';
import { FeatureAttributeFormatter } from './feature-attribute-formatter.util';
import type { SelectableLayer } from './feature-attribute-formatter.util';

describe('ArcGIS feature attribute formatting', () => {
  const formatter = new FeatureAttributeFormatter();
  const layer = {
    title: 'QTSC Buildings',
    objectIdField: 'OBJECTID',
    fields: [{ name: 'Building_Name', alias: 'Building Name' }],
    popupTemplate: {
      title: '{Building_Name}',
      fieldInfos: [{ fieldName: 'Building_Name', label: 'Name' }],
    },
  } as unknown as SelectableLayer;

  it('finds equivalent names and derives feature labels', () => {
    const attributes = { BUILDING_NAME: 'QTSC 1', Building_ID: 'B084' };
    expect(formatter.findValue(attributes, ['Building Name'])).toBe('QTSC 1');
    expect(formatter.getFeatureId(attributes, layer, 'building')).toBe('B084');
    expect(formatter.getFeatureTitle(attributes, 'building', layer)).toBe('QTSC 1');
  });

  it('formats fields using ArcGIS popup labels and English values', () => {
    const fields = formatter.buildAttributeList(
      { Building_Name: 'QTSC 1', Floors: 7, Status: true },
      layer,
      'building',
    );
    expect(fields.find((f) => f.key === 'Building_Name')?.label).toBe('Name');
    expect(fields.find((f) => f.key === 'Floors')?.value).toBe('7');
    expect(fields.find((f) => f.key === 'Status')?.value).toBe('True');
    expect(formatter.formatValue(null)).toBe('—');
  });
});
