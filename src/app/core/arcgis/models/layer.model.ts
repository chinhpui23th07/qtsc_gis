import type Layer from '@arcgis/core/layers/Layer.js';

export interface LayerItem {
  id: string;
  title: string;
  visible: boolean;
  onDemand?: boolean;
}

export interface DeferredSceneLayer {
  layer: Layer;
  attach(): void;
  detach(): void;
}

export const layerDisplayNames: Record<string, string> = {
  QTSC_Campus_DigitalTwin: 'Campus',
  QTSC_Parking_MOCK: 'Parking',
  QTSC_Roads_MOCK: 'Road',
  QTSC_Trees_MOCK: 'Tree',
};

export const layerOrder = ['Campus', 'Parking', 'Road', 'Tree'];
