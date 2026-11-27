import { TestBed } from '@angular/core/testing';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { FireSimService } from './fire-sim.service';

describe('FireSimService clock with a scenario', () => {
  let fire: FireSimService;

  beforeEach(() => {
    vi.stubGlobal('requestAnimationFrame', vi.fn(() => 1));
    vi.stubGlobal('cancelAnimationFrame', vi.fn());
    TestBed.configureTestingModule({
      providers: [{ provide: ArcgisMapService, useValue: { getView: () => null, getScene: () => null } }],
    });
    fire = TestBed.inject(FireSimService);
    fire.status.set('ready');
    fire.duration.set(150);
  });

  afterEach(() => vi.unstubAllGlobals());

  it('seek caps at the FDS duration without a scenario', () => {
    fire.seek(500);
    expect(fire.time()).toBe(150);
  });

  it('seek reaches the scenario end', () => {
    fire.scenarioEnd.set(1100);
    fire.seek(1000);
    expect(fire.time()).toBe(1000);
  });

  it('extinguish(at) sets the moment without starting playback', () => {
    fire.extinguish(900);
    expect(fire.extinguishedAt()).toBe(900);
    expect(fire.playing()).toBe(false);
  });

  it('extinguish() without a time plays as before', () => {
    fire.time.set(200);
    fire.extinguish();
    expect(fire.extinguishedAt()).toBe(200);
    expect(fire.playing()).toBe(true);
  });

  it('close resets the scenario end', () => {
    fire.scenarioEnd.set(1100);
    fire.close();
    expect(fire.scenarioEnd()).toBeNull();
  });
});
