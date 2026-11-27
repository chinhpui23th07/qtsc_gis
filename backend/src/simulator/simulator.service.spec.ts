import { estimateBuilding } from '../buildings/building-estimates.js';
import type { BuildingsService } from '../buildings/buildings.service.js';
import type { Reading } from '../telemetry/reading.model.js';
import { TelemetryService } from '../telemetry/telemetry.service.js';
import { SimulatorService } from './simulator.service.js';

const qtsc1 = estimateBuilding({ id: 'B035', name: 'Tòa nhà QTSC1', lat: 0, lon: 0 });
const scenario = { buildingId: 'B035', floor: 'F03', timeS: 70, extinguishedAtS: null, active: true };

describe('SimulatorService fire scenario', () => {
  let telemetry: TelemetryService;
  let simulator: SimulatorService;
  let fireReadings: Reading[];

  beforeEach(() => {
    vi.useFakeTimers();
    telemetry = new TelemetryService();
    simulator = new SimulatorService({ findAll: () => [qtsc1] } as unknown as BuildingsService, telemetry);
    simulator.onApplicationBootstrap();
    fireReadings = [];
    telemetry.readings$.subscribe((r) => r.type === 'fire' && fireReadings.push(r));
  });

  afterEach(() => {
    simulator.onModuleDestroy();
    vi.useRealTimers();
  });

  it('resets the panel when the web stops reporting for 60 s (tab closed mid-fire)', () => {
    simulator.setFireScenario(scenario);
    expect(fireReadings.at(-1)?.metrics.heat_c).toBeGreaterThanOrEqual(57);
    vi.advanceTimersByTime(50_000);
    expect(fireReadings.some((r) => r.metrics.fire_status === 'reset')).toBe(false);
    vi.advanceTimersByTime(20_000);
    expect(fireReadings.at(-1)?.metrics).toEqual({ heat_c: 26, fire_status: 'reset' });
  });

  it('keeps the scenario while the web keeps reporting', () => {
    simulator.setFireScenario(scenario);
    for (let i = 0; i < 6; i++) {
      vi.advanceTimersByTime(15_000);
      simulator.setFireScenario(scenario); // heartbeat while paused
    }
    expect(fireReadings.some((r) => r.metrics.fire_status === 'reset')).toBe(false);
  });
});
