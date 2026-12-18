import { describe, expect, it } from 'vitest';
import { extractYoutubeVideoId, normalizeCameraId } from './camera-live.config';

describe('camera source validation', () => {
  it('normalizes GIS camera identifiers', () => {
    expect(normalizeCameraId('cam-1')).toBe('CAM_01');
    expect(normalizeCameraId('CAM_010')).toBe('CAM_010');
  });

  it('accepts HTTPS YouTube sources', () => {
    expect(extractYoutubeVideoId('https://youtu.be/gsZSF7y71FY')).toBe('gsZSF7y71FY');
  });

  it('rejects untrusted external iframe URLs', () => {
    expect(() => extractYoutubeVideoId('https://example.com/watch?v=gsZSF7y71FY')).toThrow();
    expect(() => extractYoutubeVideoId('http://youtube.com/watch?v=gsZSF7y71FY')).toThrow();
  });
});
