export interface LayerItem {
  id: string;
  title: string;
  visible: boolean;
}

export const layerDisplayNames: Record<string, string> = {
  QTSC_Campus_DigitalTwin: 'Campus',
  QTSC_Parking_MOCK: 'Parking',
  QTSC_Roads_MOCK: 'Road',
  QTSC_Trees_MOCK: 'Tree',
};

export const layerOrder = ['Campus', 'Parking', 'Road', 'Tree'];
