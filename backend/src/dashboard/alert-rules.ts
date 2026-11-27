import type { Building } from '../buildings/building.model.js';
import type { Reading } from '../telemetry/reading.model.js';
import type { AlertSeverity, AlertType } from './dashboard.model.js';

/** Fixed-temperature heat detector trip point (UL 521 ordinary / EN 54-5 class A1). */
export const ALARM_HEAT_C = 57;

/** A building with no reading for this long counts as offline. */
export const OFFLINE_AFTER_MS = 2 * 60_000;

export const ALERT_INFO: Record<AlertType, { severity: AlertSeverity; message: string }> = {
  fire_alarm: { severity: 'critical', message: 'Fire alarm' },
  fire_fault: { severity: 'warning', message: 'Fire panel fault' },
  high_energy: { severity: 'warning', message: 'High energy consumption' },
  poor_air: { severity: 'info', message: 'Poor ventilation (CO₂ > 1000 ppm)' },
  offline: { severity: 'warning', message: 'Building offline' },
};

/**
 * What one reading says about each alert it can decide: true = condition present, false = cleared.
 * Thresholds clear a little below where they trigger, so a value hovering at the limit does not flap.
 * Offline is decided by time, in DashboardService.
 */
export function evaluate(reading: Reading, building: Building, isActive: (type: AlertType) => boolean): Partial<Record<AlertType, boolean>> {
  const m = reading.metrics;
  switch (reading.type) {
    case 'fire':
      return {
        // Latched like a real panel: once on, only a reset turns it off.
        fire_alarm: isActive('fire_alarm') ? m['fire_status'] !== 'reset' : (m['heat_c'] as number) >= ALARM_HEAT_C,
        fire_fault: m['fire_status'] === 'fault',
      };
    case 'meter': {
      const ratio = (m['power_kw'] as number) / building.ratedPowerKw;
      return { high_energy: isActive('high_energy') ? ratio > 1.2 : ratio > 1.3 };
    }
    case 'env': {
      const co2 = m['co2_ppm'] as number;
      return { poor_air: isActive('poor_air') ? co2 > 900 : co2 > 1000 };
    }
    default:
      return {};
  }
}
