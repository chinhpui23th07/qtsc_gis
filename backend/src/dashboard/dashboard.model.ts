export type AlertType = 'fire_alarm' | 'fire_fault' | 'high_energy' | 'poor_air' | 'offline';
export type AlertSeverity = 'critical' | 'warning' | 'info';

export interface Alert {
  id: string;
  buildingId: string;
  buildingName: string;
  type: AlertType;
  severity: AlertSeverity;
  message: string;
  startedAt: string;
  /** null while the alert is still active. */
  resolvedAt: string | null;
}

/** What GET /api/dashboard and the /api/dashboard/live stream send. Numbers only; the web formats them. */
export interface DashboardSnapshot {
  ts: string;
  energy: {
    last24hKwh: number;
    /** Last full hour compared with the same hour yesterday, in %. null until both hours exist. */
    trendPct: number | null;
    /** Last 8 full hours, oldest first. */
    hourly: { hourStart: string; kwh: number }[];
  };
  airQuality: { aqi: number; label: string; pm25: number };
  occupancy: { people: number; capacity: number; pct: number };
  buildings: { online: number; total: number };
  /** Active alerts first, then the most recently resolved. At most 10. */
  alerts: Alert[];
}
