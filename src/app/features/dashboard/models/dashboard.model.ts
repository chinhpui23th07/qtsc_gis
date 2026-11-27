export interface MetricPoint { label: string; value: number }
export interface DashboardMetric { label: string; value: string; unit: string; trend: string; color: string; series: MetricPoint[] }
export interface AlertItem { id: string; title: string; detail: string; severity: 'critical' | 'warning' | 'info'; active: boolean }
export interface DashboardData {
  energy: DashboardMetric;
  airQuality: number;
  airQualityLabel: string;
  occupancy: number;
  buildingsOnline: number;
  buildingsTotal: number;
  alerts: AlertItem[];
}

// shortcut: hand copy of backend/src/dashboard/dashboard.model.ts; share one package if the contract starts changing often.
/** What the backend sends on GET /api/dashboard and /api/dashboard/live. */
export interface DashboardSnapshot {
  ts: string;
  energy: { last24hKwh: number; trendPct: number | null; hourly: { hourStart: string; kwh: number }[] };
  airQuality: { aqi: number; label: string; pm25: number };
  occupancy: { people: number; capacity: number; pct: number };
  buildings: { online: number; total: number };
  alerts: {
    id: string;
    buildingId: string;
    buildingName: string;
    type: string;
    severity: 'critical' | 'warning' | 'info';
    message: string;
    startedAt: string;
    resolvedAt: string | null;
  }[];
}
