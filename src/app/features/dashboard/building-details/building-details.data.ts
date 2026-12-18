export interface DemoFloor {
  level: number;
  people: number;
  capacity: number;
}
// Illustrative only: not surveyed QTSC floor geometry or live occupancy.
export const DEMO_FLOORS: readonly DemoFloor[] = [
  { level: 1, people: 24, capacity: 60 },
  { level: 2, people: 38, capacity: 60 },
  { level: 3, people: 42, capacity: 60 },
  { level: 4, people: 31, capacity: 60 },
  { level: 5, people: 27, capacity: 60 },
  { level: 6, people: 18, capacity: 60 },
];
