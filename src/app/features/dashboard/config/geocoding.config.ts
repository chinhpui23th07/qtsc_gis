/** Demo settings. Public Nominatim is for low-volume testing only (1 req/s).
 * For production, configure a restricted ArcGIS API key and disable public fallback.
 * Never put a private server token in a frontend bundle.
 */
export const GEOCODING_CONFIG = {
  arcgisApiKey: '',
  enablePublicNominatimFallback: true,
} as const;
