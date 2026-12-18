import { Injectable } from '@angular/core';
import {
  YOUTUBE_CAMERA_BY_ID,
  extractYoutubeVideoId,
  normalizeCameraId,
  validateYoutubeCameraMap,
  type YoutubeCameraSource,
} from '@features/camera-live/config/camera-live.config';

export type ResolvedYoutubeCamera = YoutubeCameraSource &
  Readonly<{
    cameraId: string;
    videoId: string;
    pageUrl: string;
  }>;

@Injectable({ providedIn: 'root' })
export class CameraLiveService {
  constructor() {
    validateYoutubeCameraMap(YOUTUBE_CAMERA_BY_ID);
  }

  getSource(cameraId: string): ResolvedYoutubeCamera {
    const id = normalizeCameraId(cameraId);
    const source = YOUTUBE_CAMERA_BY_ID[id];
    if (!source) {
      throw new Error(
        `No YouTube video configured for ${id}. Edit YOUTUBE_CAMERA_BY_ID in camera-live.config.ts.`,
      );
    }
    const videoId = extractYoutubeVideoId(source.videoUrl);
    return {
      ...source,
      cameraId: id,
      videoId,
      pageUrl: `https://www.youtube.com/watch?v=${videoId}`,
    };
  }

  /** Build embed URLs only from validated video IDs; do not trust external URLs. */
  getEmbedUrl(videoId: string, normalDomain = false): string {
    if (!/^[a-zA-Z0-9_-]{11}$/.test(videoId)) throw new Error('Invalid YouTube ID');
    const host = normalDomain ? 'www.youtube.com' : 'www.youtube-nocookie.com';
    // Muted autoplay reduces the chance of browser autoplay blocking.
    return `https://${host}/embed/${videoId}?autoplay=1&mute=1&playsinline=1&controls=1&rel=0`;
  }
}
