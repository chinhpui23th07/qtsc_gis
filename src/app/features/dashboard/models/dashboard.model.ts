export interface MetricPoint {
  label: string;
  value: number;
}
export interface DashboardMetric {
  label: string;
  value: string;
  unit: string;
  trend: string;
  color: string;
  series: MetricPoint[];
}
export interface AlertItem {
  title: string;
  detail: string;
  severity: 'warning' | 'info';
}
export interface DashboardData {
  energy: DashboardMetric;
  airQuality: number;
  occupancy: number;
  buildingsOnline: number;
  buildingsTotal: number;
  alerts: AlertItem[];
}
