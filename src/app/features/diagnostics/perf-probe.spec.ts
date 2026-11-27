import { describe, expect, it } from 'vitest';
import { frameStats, summarize } from './perf-probe';

const MB = 1024 * 1024;

describe('summarize', () => {
  it('reports memory in MB, flags reduced quality and lists the heaviest layers first', () => {
    const report = summarize({
      usedMemory: 900 * MB, totalMemory: 1000 * MB, quality: 0.6, terrainMemory: 50 * MB, edgesMemory: 0,
      layerPerformanceInfos: [
        { layer: { title: 'Roads' }, memory: 20 * MB, displayedNumberOfFeatures: 10, maximumNumberOfFeatures: 0, totalNumberOfFeatures: 10 },
        { layer: { title: 'Buildings_Blender' }, memory: 700 * MB, displayedNumberOfFeatures: 0, maximumNumberOfFeatures: 0, totalNumberOfFeatures: 0 },
      ],
    });
    expect(report.memory).toBe('900 / 1000 MB (90%)');
    expect(report.quality).toContain('ArcGIS is dropping detail');
    expect(report.layers.map((l) => l.layer)).toEqual(['Buildings_Blender', 'Roads']);
    expect(report.layers[0].memoryMB).toBe(700);
  });

  it('says quality is full when nothing is dropped', () => {
    const report = summarize({ usedMemory: 0, totalMemory: MB, quality: 1, terrainMemory: 0, edgesMemory: 0, layerPerformanceInfos: [] });
    expect(report.quality).toBe('1 (full)');
  });
});

describe('frameStats', () => {
  it('gives frames per second and the longest frame', () => {
    expect(frameStats([0, 16, 33, 50, 250], 2000)).toEqual({ fps: 2.5, worstFrameMs: 200 });
  });
});

describe('urlQualityProfile', () => {
  it('keeps low by default and accepts only known profiles', async () => {
    const { urlQualityProfile } = await import('@core/arcgis/services/arcgis-map.service');
    expect(urlQualityProfile('')).toBe('low');
    expect(urlQualityProfile('?quality=medium')).toBe('medium');
    expect(urlQualityProfile('?quality=high&perf=1')).toBe('high');
    expect(urlQualityProfile('?quality=ultra')).toBe('low');
  });
});
