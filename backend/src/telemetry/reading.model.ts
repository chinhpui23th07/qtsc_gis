export type DeviceType = 'meter' | 'env' | 'people' | 'fire';

/** Fire panel health. `reset` is sent once when an operator (or the scenario) resets a latched alarm. */
export type FireStatus = 'normal' | 'fault' | 'reset';

/**
 * One message from one device: the same shape a real gateway will publish over MQTT in step 5.
 * meter:  power_kw, energy_kwh_total
 * env:    temperature_c, humidity_pct, co2_ppm, pm25_ugm3
 * people: occupancy_count
 * fire:   heat_c (heat detector), fire_status
 */
export interface Reading {
  deviceId: string;
  buildingId: string;
  type: DeviceType;
  /** Where the device is mounted, e.g. 'F03'. */
  floor?: string;
  ts: string;
  metrics: Record<string, number | FireStatus>;
}
