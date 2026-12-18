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

  it('uses clearly labelled demo operations and GIS data only for TMA Tower Lab 6', () => {
    const component = new BuildingDetailsComponent();
    component.feature = {
      id: 'B137',
      title: 'TMA Tower - Lab 6 (Toà nhà TMA)',
      kind: 'building',
      layerName: 'Buildings_Blender',
      attributes: { Building_ID: 'B137' },
      attributesList: [],
    };

    expect(component.dataQuality).toBe('SIMULATED');
    expect(component.operationRows.find((row) => row.key === 'building-status')?.value).toBe(
      'Operational',
    );
    expect(component.operationRows.find((row) => row.key === 'fire-alarm')?.value).toBe('Normal');
    expect(component.gisRows.find((row) => row.key === 'model')?.value).toBe('Blender 3D Model');
    expect(component.gisRows.find((row) => row.key === 'spatial-reference')?.value).toBe(
      'VN-2000 (Demo)',
    );
  });
});
