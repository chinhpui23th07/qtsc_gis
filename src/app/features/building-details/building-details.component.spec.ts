import { describe, expect, it } from 'vitest';
import { BuildingDetailsComponent } from './building-details.component';

describe('building details presentation', () => {
  it('renders missing operational values in English without inventing data', () => {
    const component = new BuildingDetailsComponent();
    component.feature = {
      id: 'B028',
      title: 'Building B028',
      kind: 'building',
      layerName: 'Buildings',
      attributes: { Building_ID: 'B028', Floor_Count: 4 },
      attributesList: [],
    };
    expect(component.buildingTypeLabel).toBe('Unclassified');
    expect(component.operationRows.every((row) => row.value === 'Not connected')).toBe(true);
    expect(component.overviewRows.find((row) => row.key === 'floors')?.value).toBe('4');
  });
});
