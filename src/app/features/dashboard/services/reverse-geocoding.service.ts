import { Injectable } from '@angular/core';
import { GEOCODING_CONFIG } from '../config/geocoding.config';

/** Reverse-geocoded ADDRESS. It is map data, not a verified street address. */
export interface ReverseGeocodedAddress {
  fullAddress: string;
  road: string | null;
  houseNumber: string | null;
  neighborhood: string | null;
  district: string | null;
  city: string | null;
  provider: 'ArcGIS' | 'OpenStreetMap';
}

interface NominatimResponse {
  display_name?: string;
  address?: Record<string, string | undefined>;
  error?: string;
}

interface ArcGisResponse {
  address?: Record<string, string | undefined>;
  error?: { message?: string };
}

@Injectable({ providedIn: 'root' })
export class ReverseGeocodingService {
  private readonly cache = new Map<string, Promise<ReverseGeocodedAddress | null>>();
  /** The public Nominatim instance requires at most one request per second per app. */
  private lastOsmRequest = 0;
  private osmQueue: Promise<void> = Promise.resolve();

  resolve(latitude: number, longitude: number): Promise<ReverseGeocodedAddress | null> {
    if (
      !Number.isFinite(latitude) ||
      !Number.isFinite(longitude) ||
      Math.abs(latitude) > 90 ||
      Math.abs(longitude) > 180
    ) {
      return Promise.resolve(null);
    }
    const key = `${latitude.toFixed(6)},${longitude.toFixed(6)}`;
    const existing = this.cache.get(key);
    if (existing) return existing;
    const request = this.fetchAddress(latitude, longitude).catch((error: unknown) => {
      console.warn('[Geocoding] Reverse-geocoding unavailable:', error);
      return null;
    });
    this.cache.set(key, request);
    return request;
  }

  retry(latitude: number, longitude: number): Promise<ReverseGeocodedAddress | null> {
    this.cache.delete(`${latitude.toFixed(6)},${longitude.toFixed(6)}`);
    return this.resolve(latitude, longitude);
  }

  private async fetchAddress(lat: number, lon: number): Promise<ReverseGeocodedAddress | null> {
    if (GEOCODING_CONFIG.arcgisApiKey) {
      try {
        const address = await this.arcgisReverse(lat, lon);
        if (address) return address;
      } catch (error) {
        console.warn('[Geocoding] ArcGIS unavailable, using OSM fallback:', error);
      }
    }
    if (GEOCODING_CONFIG.enablePublicNominatimFallback) return this.osmReverse(lat, lon);
    return null;
  }

  private async arcgisReverse(lat: number, lon: number): Promise<ReverseGeocodedAddress | null> {
    const url = new URL(
      'https://geocode-api.arcgis.com/arcgis/rest/services/World/GeocodeServer/reverseGeocode',
    );
    url.searchParams.set('f', 'json');
    url.searchParams.set('location', `${lon},${lat}`);
    url.searchParams.set('langCode', 'en');
    url.searchParams.set('outFields', '*');
    url.searchParams.set('token', GEOCODING_CONFIG.arcgisApiKey);
    const response = await fetch(url.toString());
    if (!response.ok) throw new Error(`ArcGIS HTTP ${response.status}`);
    const body = (await response.json()) as ArcGisResponse;
    if (body.error) throw new Error(body.error.message ?? 'ArcGIS error');
    if (!body.address) return null;
    const a = body.address;
    return {
      fullAddress:
        a['LongLabel'] || a['Match_addr'] || a['Address'] || 'Detailed address unavailable',
      road: a['StName'] || a['Address'] || null,
      houseNumber: a['AddNum'] || null,
      neighborhood: a['Neighborhood'] || null,
      district: a['District'] || a['Subregion'] || null,
      city: a['City'] || a['Region'] || null,
      provider: 'ArcGIS',
    };
  }

  private async osmReverse(lat: number, lon: number): Promise<ReverseGeocodedAddress | null> {
    // Serialize and rate-limit calls to the public community-hosted OSM service.
    const previous = this.osmQueue;
    let release!: () => void;
    this.osmQueue = new Promise<void>((resolve) => {
      release = resolve;
    });
    await previous;
    try {
      const delay = Math.max(0, 1100 - (Date.now() - this.lastOsmRequest));
      if (delay) await new Promise<void>((resolve) => setTimeout(resolve, delay));
      this.lastOsmRequest = Date.now();
      const url = new URL('https://nominatim.openstreetmap.org/reverse');
      url.searchParams.set('format', 'jsonv2');
      url.searchParams.set('addressdetails', '1');
      url.searchParams.set('accept-language', 'en');
      url.searchParams.set('zoom', '18');
      url.searchParams.set('lat', String(lat));
      url.searchParams.set('lon', String(lon));
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      if (!response.ok) throw new Error(`Nominatim HTTP ${response.status}`);
      const body = (await response.json()) as NominatimResponse;
      if (body.error || !body.display_name) return null;
      const a = body.address ?? {};
      return {
        fullAddress: body.display_name,
        road: a['road'] || a['pedestrian'] || a['residential'] || a['footway'] || null,
        houseNumber: a['house_number'] || null,
        neighborhood: a['suburb'] || a['quarter'] || a['neighbourhood'] || null,
        district: a['city_district'] || a['district'] || a['county'] || null,
        city: a['city'] || a['town'] || a['state'] || null,
        provider: 'OpenStreetMap',
      };
    } finally {
      release();
    }
  }
}
