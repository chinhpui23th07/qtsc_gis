import { Injectable, computed, inject, signal } from '@angular/core';
import { ReverseGeocodingService, type ReverseGeocodedAddress } from './reverse-geocoding.service';

export type IncidentSeverity = 'warning' | 'critical' | 'info' | 'success';
export type IncidentState = 'active' | 'responding' | 'resolved';

export interface ScenarioFireLocation {
  id: 'primary' | 'secondary';
  label: string;
  state: 'burning' | 'extinguished';
  coordinates: { longitude: number; latitude: number };
}

export interface ScenarioIncident {
  id: string;
  category: 'flood' | 'fire' | 'truck';
  severity: IncidentSeverity;
  status: IncidentState;
  title: string;
  location: string;
  detail: string;
  /** WGS84 position of incident; optional for moving vehicles. */
  coordinates?: { longitude: number; latitude: number };
  /** Scenario-only estimated water depth; no claim of on-site measurement. */
  simulatedWaterDepthMeters?: number;
  /** The intended target water depth for the current scenario. */
  targetWaterDepthMeters?: number;
  /** Approximate GLB footprint dimensions; NOT a measured inundation area. */
  footprint?: { widthMeters: number; lengthMeters: number };
  /** Simulated fire points for one building; displayed in the single building-details modal. */
  fireLocations?: ScenarioFireLocation[];
  addressLookupStatus?: 'loading' | 'ready' | 'unavailable';
  geocodedAddress?: ReverseGeocodedAddress;
  occurredAt: string;
}

/** Scenario-only event store. No fake live sensor or emergency-dispatch connection. */
@Injectable({ providedIn: 'root' })
export class ScenarioAlertService {
  private readonly geocoding = inject(ReverseGeocodingService);
  private generation = 0;
  readonly incidents = signal<ScenarioIncident[]>([]);
  readonly activeCount = computed(
    () => this.incidents().filter((x) => x.status !== 'resolved').length,
  );
  readonly criticalCount = computed(
    () =>
      this.incidents().filter((x) => x.severity === 'critical' && x.status !== 'resolved').length,
  );

  reset(): void {
    this.generation++;
    this.incidents.set([]);
  }

  report(item: Omit<ScenarioIncident, 'occurredAt'>): void {
    // A repeated animation or redraw must not create duplicate incident cards.
    if (this.incidents().some((x) => x.id === item.id)) return;
    const occurredAt = new Date().toLocaleTimeString('en-GB', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
    const shouldLookup =
      !!item.coordinates && (item.category === 'flood' || item.category === 'fire');
    this.incidents.update((items) => [
      { ...item, occurredAt, addressLookupStatus: shouldLookup ? 'loading' : undefined },
      ...items,
    ]);
    if (shouldLookup && item.coordinates) {
      void this.loadAddress(item.id, item.coordinates.latitude, item.coordinates.longitude);
    }
  }

  retryAddress(id: string): void {
    const item = this.incidents().find((x) => x.id === id);
    if (!item?.coordinates) return;
    const { latitude, longitude } = item.coordinates;
    this.incidents.update((items) =>
      items.map((x) => (x.id === id ? { ...x, addressLookupStatus: 'loading' as const } : x)),
    );
    void this.loadAddress(id, latitude, longitude, true);
  }

  private async loadAddress(
    id: string,
    latitude: number,
    longitude: number,
    retry = false,
  ): Promise<void> {
    const generation = this.generation;
    const result = retry
      ? await this.geocoding.retry(latitude, longitude)
      : await this.geocoding.resolve(latitude, longitude);
    // Ignore results from old scenario runs or events removed by Reset.
    if (generation !== this.generation) return;
    this.incidents.update((items) =>
      items.map((item) =>
        item.id === id &&
        item.coordinates?.latitude === latitude &&
        item.coordinates?.longitude === longitude
          ? {
              ...item,
              geocodedAddress: result ?? undefined,
              addressLookupStatus: result ? ('ready' as const) : ('unavailable' as const),
            }
          : item,
      ),
    );
  }

  /** Keep the fire alert in sync when Quick Tool moves the live RenderNode. */
  updateCoordinates(id: string, coordinates: { longitude: number; latitude: number }): void {
    const current = this.incidents().find((item) => item.id === id);
    if (
      !current ||
      (current.coordinates?.longitude === coordinates.longitude &&
        current.coordinates?.latitude === coordinates.latitude)
    )
      return;
    this.incidents.update((items) =>
      items.map((item) =>
        item.id === id
          ? {
              ...item,
              coordinates,
              geocodedAddress: undefined,
              fireLocations: item.fireLocations?.map((point) =>
                point.id === 'primary' ? { ...point, coordinates } : point,
              ),
              addressLookupStatus: 'loading' as const,
            }
          : item,
      ),
    );
    void this.loadAddress(id, coordinates.latitude, coordinates.longitude, true);
  }

  update(
    id: string,
    changes: Partial<
      Pick<
        ScenarioIncident,
        'status' | 'severity' | 'detail' | 'title' | 'simulatedWaterDepthMeters' | 'fireLocations'
      >
    >,
  ): void {
    this.incidents.update((items) =>
      items.map((item) => (item.id === id ? { ...item, ...changes } : item)),
    );
  }
}
