export type RenderQuality = 'low' | 'balanced' | 'high';
export const RENDER_PROFILES = {
  low: { isolatedScale: 0.65, farAnimationHz: 10, nearAnimationHz: 20 },
  balanced: { isolatedScale: 0.85, farAnimationHz: 15, nearAnimationHz: 30 },
  high: { isolatedScale: 1, farAnimationHz: 30, nearAnimationHz: 60 },
} as const;
let quality: RenderQuality = 'balanced';
export function getRenderProfile() {
  return RENDER_PROFILES[quality];
}
export function setRenderQuality(value: RenderQuality): void {
  quality = value;
}
export function isRenderQuality(value: string): value is RenderQuality {
  return value === 'low' || value === 'balanced' || value === 'high';
}
