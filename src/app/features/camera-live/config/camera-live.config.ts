/**
 * QTSC Digital Twin - YouTube demo videos mapped to individual Camera_ID values.
 *
 * IMPORTANT:
 * - Each Camera_ID has its OWN unique YouTube URL.
 * - These public videos are for demonstration only, NOT real QTSC cameras.
 * - YouTube streams may end or may not allow embedding (errors 101/150/403).
 * - To change a video, paste a youtube.com/watch?v=..., youtu.be/..., or /live/... URL
 *   into the matching Camera_ID videoUrl entry. No component or service changes needed.
 */
export interface YoutubeCameraSource {
  readonly kind: 'youtube';
  readonly videoUrl: string;
  readonly title: string;
  readonly owner: string;
  readonly location: string;
  readonly isMock: true;
}

function youtube(
  videoUrl: string,
  title: string,
  location: string,
  owner = 'Public YouTube source',
): YoutubeCameraSource {
  return { kind: 'youtube', videoUrl, title, owner, location, isMock: true };
}

/**
 * ONLY EDIT THIS MAPPING when changing the video link for a camera.
 * Links come from user input and public webcam directories.
 * No API key, Windy, MediaMTX, or camera:api backend is required.
 */
export const YOUTUBE_CAMERA_BY_ID: Readonly<Record<string, YoutubeCameraSource>> = {
  CAM_01: youtube(
    'https://youtu.be/gsZSF7y71FY',
    'User-selected YouTube demo',
    'Location unverified',
  ),
  CAM_02: youtube(
    'https://www.youtube.com/watch?v=sJvEFrG0wq0',
    'Nguyen Hue School Gate',
    'Da Nang, Vietnam',
  ),
  CAM_03: youtube(
    'https://www.youtube.com/watch?v=G_G8A6JU_LI',
    'Phuong Tran Intersection',
    'Da Nang, Vietnam',
  ),
  CAM_04: youtube(
    'https://www.youtube.com/watch?v=oif_zZFIfB4',
    'Hospital C - Rear Entrance',
    'Da Nang, Vietnam',
  ),
  CAM_05: youtube(
    'https://www.youtube.com/watch?v=x8tUUv-NGXs',
    'Da Nang Hospital Construction Site',
    'Da Nang, Vietnam',
  ),
  CAM_06: youtube(
    'https://www.youtube.com/watch?v=n8lmPY3dEfA',
    'Nha Trang Beach',
    'Khanh Hoa, Vietnam',
  ),
  CAM_07: youtube(
    'https://www.youtube.com/watch?v=flG3RySvr3k',
    'Cat Tien Lake',
    'Dong Nai, Vietnam',
  ),
  CAM_08: youtube(
    'https://www.youtube.com/watch?v=WgbjVRzJZec',
    'Cat Tien Forest Edge',
    'Dong Nai, Vietnam',
  ),
  CAM_09: youtube(
    'https://www.youtube.com/watch?v=ZN4gh5IOowM',
    'Tokyo Marunouchi Station',
    'Tokyo, Japan',
  ),
  CAM_10: youtube(
    'https://www.youtube.com/watch?v=dYpspgeXSaQ',
    'Haneda Airport - Terminal 2',
    'Tokyo, Japan',
  ),
};

/** Normalize CAM_1, CAM-1, or CAM01 to CAM_01. */
export function normalizeCameraId(value: string): string {
  const match = /^CAM[_-]?(\d{1,3})$/i.exec(value.trim());
  if (!match) throw new Error(`Invalid Camera_ID: ${value}`);
  return `CAM_${match[1].padStart(2, '0')}`;
}

/**
 * Allow only valid YouTube URLs; never embed arbitrary links.
 * Supported formats: youtube.com/watch?v=..., youtu.be/..., /embed/..., /live/..., /shorts/...
 */
export function extractYoutubeVideoId(value: string): string {
  const trimmed = value.trim();
  if (/^[a-zA-Z0-9_-]{11}$/.test(trimmed)) return trimmed;

  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error('Invalid YouTube link.');
  }

  if (parsed.protocol !== 'https:') throw new Error('YouTube video URLs must use HTTPS.');
  const host = parsed.hostname.toLowerCase();
  let id: string | null = null;
  if (host === 'youtu.be' || host === 'www.youtu.be') {
    id = parsed.pathname.split('/')[1] || null;
  } else if (
    ['youtube.com', 'www.youtube.com', 'm.youtube.com', 'www.youtube-nocookie.com'].includes(host)
  ) {
    if (parsed.pathname === '/watch') id = parsed.searchParams.get('v');
    else if (/^\/(?:embed|live|shorts)\//.test(parsed.pathname))
      id = parsed.pathname.split('/')[2] || null;
  }
  if (!id || !/^[a-zA-Z0-9_-]{11}$/.test(id)) {
    throw new Error('Could not extract an 11-character YouTube Video ID.');
  }
  return id;
}

/** Check for duplicate video IDs so each camera uses a distinct video. */
export function validateYoutubeCameraMap(
  mapping: Readonly<Record<string, YoutubeCameraSource>>,
): void {
  const seen = new Map<string, string>();
  for (const [cameraId, source] of Object.entries(mapping)) {
    const id = extractYoutubeVideoId(source.videoUrl);
    const existing = seen.get(id);
    if (existing) {
      throw new Error(`${cameraId} and ${existing} share the same YouTube Video ID ${id}.`);
    }
    seen.set(id, cameraId);
  }
}
