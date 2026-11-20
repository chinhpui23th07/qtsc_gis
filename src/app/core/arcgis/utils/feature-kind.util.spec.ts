import { describe, expect, it } from 'vitest';
import { detectFeatureKind } from './feature-kind.util';

describe('ArcGIS feature classification', () => {
  it('recognizes buildings by published field keys', () => {
    expect(detectFeatureKind({ Building_ID: 'B028' }, 'Unnamed', [])).toBe('building');
  });
  it('prioritizes cameras and sensors over generic building titles', () => {
    expect(detectFeatureKind({ Camera_ID: 'CAM_01' }, 'Building Camera', [])).toBe('camera');
    expect(detectFeatureKind({}, 'IoT sensors', [])).toBe('sensor');
  });
  it('never misclassifies a road as a building', () => {
    expect(detectFeatureKind({}, 'Roads', [])).toBeNull();
  });
});
