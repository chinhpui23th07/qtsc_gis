from pathlib import Path
root=Path('/mnt/data/qtsc_geocode_work')
base=root/'src/app/features/dashboard'
service=base/'services/reverse-geocoding.service.ts'
service.write_text('''import { Injectable } from '@angular/core';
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
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude) ||
        Math.abs(latitude) > 90 || Math.abs(longitude) > 180) {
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
    const url = new URL('https://geocode-api.arcgis.com/arcgis/rest/services/World/GeocodeServer/reverseGeocode');
    url.searchParams.set('f', 'json');
    url.searchParams.set('location', `${lon},${lat}`);
    url.searchParams.set('langCode', 'vi');
    url.searchParams.set('outFields', '*');
    url.searchParams.set('token', GEOCODING_CONFIG.arcgisApiKey);
    const response = await fetch(url.toString());
    if (!response.ok) throw new Error(`ArcGIS HTTP ${response.status}`);
    const body = await response.json() as ArcGisResponse;
    if (body.error) throw new Error(body.error.message ?? 'ArcGIS error');
    if (!body.address) return null;
    const a = body.address;
    return {
      fullAddress: a['LongLabel'] || a['Match_addr'] || a['Address'] || 'Không có địa chỉ chi tiết',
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
    this.osmQueue = new Promise<void>(resolve => { release = resolve; });
    await previous;
    try {
      const delay = Math.max(0, 1100 - (Date.now() - this.lastOsmRequest));
      if (delay) await new Promise<void>(resolve => setTimeout(resolve, delay));
      this.lastOsmRequest = Date.now();
      const url = new URL('https://nominatim.openstreetmap.org/reverse');
      url.searchParams.set('format', 'jsonv2');
      url.searchParams.set('addressdetails', '1');
      url.searchParams.set('accept-language', 'vi');
      url.searchParams.set('zoom', '18');
      url.searchParams.set('lat', String(lat));
      url.searchParams.set('lon', String(lon));
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      if (!response.ok) throw new Error(`Nominatim HTTP ${response.status}`);
      const body = await response.json() as NominatimResponse;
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
''',encoding='utf-8')
(base/'config').mkdir(exist_ok=True)
(base/'config/geocoding.config.ts').write_text('''/** Demo settings. Public Nominatim is for low-volume testing only (1 req/s).\n * For production, configure a restricted ArcGIS API key and disable public fallback.\n * Never put a private server token in a frontend bundle.\n */\nexport const GEOCODING_CONFIG = {\n  arcgisApiKey: '',\n  enablePublicNominatimFallback: true,\n} as const;\n''',encoding='utf-8')
p=base/'services/scenario-alert.service.ts'; s=p.read_text();s=s.replace("import { Injectable, computed, signal } from '@angular/core';", "import { Injectable, computed, inject, signal } from '@angular/core';\nimport { ReverseGeocodingService, type ReverseGeocodedAddress } from './reverse-geocoding.service';")
s=s.replace('  occurredAt: string;', "  addressLookupStatus?: 'loading' | 'ready' | 'unavailable';\n  geocodedAddress?: ReverseGeocodedAddress;\n  occurredAt: string;")
s=s.replace('export class ScenarioAlertService {', 'export class ScenarioAlertService {\n  private readonly geocoding = inject(ReverseGeocodingService);')
s=s.replace('    this.incidents.update(items => [{ ...item, occurredAt }, ...items]);', '''    const shouldLookup = !!item.coordinates && (item.category === 'flood' || item.category === 'fire');
    this.incidents.update(items => [{ ...item, occurredAt, addressLookupStatus: shouldLookup ? 'loading' : undefined }, ...items]);
    if (shouldLookup && item.coordinates) {
      void this.loadAddress(item.id, item.coordinates.latitude, item.coordinates.longitude);
    }''')
s=s.replace('  update(id: string, changes:', '''  retryAddress(id: string): void {
    const item = this.incidents().find(x => x.id === id);
    if (!item?.coordinates) return;
    const { latitude, longitude } = item.coordinates;
    this.incidents.update(items => items.map(x => x.id === id ? { ...x, addressLookupStatus: 'loading' as const } : x));
    void this.loadAddress(id, latitude, longitude, true);
  }

  private async loadAddress(id: string, latitude: number, longitude: number, retry = false): Promise<void> {
    const result = retry
      ? await this.geocoding.retry(latitude, longitude)
      : await this.geocoding.resolve(latitude, longitude);
    // Ignore results from old scenario runs or events removed by Reset.
    this.incidents.update(items => items.map(item => item.id === id ? {
      ...item,
      geocodedAddress: result ?? undefined,
      addressLookupStatus: result ? 'ready' as const : 'unavailable' as const,
    } : item));
  }

  update(id: string, changes:''')
p.write_text(s,encoding='utf-8')
p=base/'dashboard.component.html';s=p.read_text();needle='''              @if (incident.category === 'flood') {'''; replacement='''              @if (incident.coordinates && (incident.category === 'flood' || incident.category === 'fire')) {
                <div class="incident-address-block">
                  <div class="incident-address-header"><span>ĐỊA CHỈ GẦN VỊ TRÍ SỰ CỐ</span>
                    @if (incident.addressLookupStatus === 'unavailable') {
                      <button type="button" (click)="incidents.retryAddress(incident.id)" aria-label="Tra cứu lại địa chỉ">Thử lại</button>
                    }
                  </div>
                  @if (incident.addressLookupStatus === 'loading') {
                    <span class="incident-address-muted">Đang tra cứu địa chỉ từ bản đồ…</span>
                  } @else if (incident.geocodedAddress; as address) {
                    <div class="incident-data-row"><span>Tên đường</span><strong>{{ address.road || 'Chưa có dữ liệu' }}</strong></div>
                    <div class="incident-data-row"><span>Số nhà</span><strong>{{ address.houseNumber || 'Chưa xác định' }}</strong></div>
                    @if (address.neighborhood) { <div class="incident-data-row"><span>Khu vực</span><strong>{{ address.neighborhood }}</strong></div> }
                    @if (address.district) { <div class="incident-data-row"><span>Quận / Huyện</span><strong>{{ address.district }}</strong></div> }
                    <p class="incident-full-address">{{ address.fullAddress }}</p>
                    <span class="incident-geocode-source">Địa chỉ bản đồ gần nhất · {{ address.provider }}{{ address.provider === 'OpenStreetMap' ? ' © OpenStreetMap contributors' : '' }} · Chưa xác minh thực địa</span>
                  } @else {
                    <span class="incident-address-muted">Chưa tìm được địa chỉ. Vẫn có thể xem tọa độ WGS84 bên dưới.</span>
                  }
                </div>
              }
''' + needle
assert needle in s;s=s.replace(needle,replacement,1);p.write_text(s,encoding='utf-8')
p=base/'dashboard.component.scss';s=p.read_text();s+='''
/* Location lookup: maps may return a nearby address rather than an exact house number. */
.incident-address-block { margin-top:10px; padding:10px; border:1px solid rgba(125,190,230,.22); border-radius:9px; background:rgba(4,24,42,.42); }
.incident-address-header { display:flex; justify-content:space-between; gap:8px; align-items:center; color:#91c8e6; font-size:9px; font-weight:750; letter-spacing:.45px; }
.incident-address-header button { font:inherit; cursor:pointer; border:1px solid rgba(115,188,228,.35); border-radius:5px; padding:4px 7px; background:rgba(65,133,174,.22); color:#bfe8fa; }
.incident-address-muted { display:block; color:#9fb9cb; font-size:10px; margin-top:8px; line-height:1.5; }
.incident-full-address { overflow-wrap:anywhere; color:#e2f2fb !important; }
.incident-geocode-source { display:block; color:#7fa7bc; font-size:9px; line-height:1.45; margin-top:8px; }
''';p.write_text(s,encoding='utf-8')
print('Updated files:',*[str(p.relative_to(root)) for p in [service,base/'config/geocoding.config.ts',base/'services/scenario-alert.service.ts',base/'dashboard.component.html',base/'dashboard.component.scss']],sep='\n')
