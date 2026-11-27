import { CAMERA_TOUR_CONFIG } from '../config/camera-tour.config';
import {
  mix, smootherstep, smoothOrbitProgress, bearing, lookTilt,
  pointAtDistance, pathDistances, type Vec3,
} from './camera-tour-geometry.util';

export interface CameraPose {
  position: Vec3;
  focus?: Vec3;
  heading?: number;
  tilt: number;
}

export interface FlightSegment {
  label: string;
  duration: number;
  sample: (t: number) => CameraPose;
}

interface FlightPlanContext {
  current: Vec3;
  currentFocus: Vec3;
  currentHeading?: number;
  currentTilt?: number;
  qtscFocus: Vec3;
  tmaFocus: Vec3;
  overview: Vec3;
  overviewTilt: number;
  points: Vec3[];
  orbitStart: Vec3;
  orbitEnd: Vec3;
  radius: number;
  altitude: number;
  approachAngle: number;
}

const LOOK_AHEAD_METERS = 40;

function blendHeading(a: number, b: number, t: number): number {
  return (a + (((b - a + 540) % 360) - 180) * t + 360) % 360;
}

/** Builds the same ordered camera-shot timeline from prepared geometry. */
export function createCameraTourFlightPlan({
  current, currentFocus, currentHeading, currentTilt, qtscFocus, tmaFocus, overview,
  overviewTilt, points, orbitStart, orbitEnd, radius, altitude, approachAngle,
}: FlightPlanContext): FlightSegment[] {
    const duration = CAMERA_TOUR_CONFIG.phaseDurations;
    const segments: FlightSegment[] = [];

    // 1. First shot: transition from user's current camera to a high, wide
    //    QTSC overview, then HOLD before descending to the road.
    segments.push({
      label: 'Opening panorama of the whole QTSC campus',
      duration: duration.initialOverview,
      sample: (t) => {
        const arrivalRatio = Math.max(
          0.2,
          Math.min(0.95, CAMERA_TOUR_CONFIG.initialOverviewArrivalRatio),
        );
        const travel = smootherstep(Math.min(1, t / arrivalRatio));
        const p = mix(current, overview, travel);


        return {
          position: p,
          heading: blendHeading(currentHeading ?? bearing(current, currentFocus), bearing(overview, qtscFocus), travel),
          tilt: (currentTilt ?? lookTilt(current, currentFocus)) + (overviewTilt - (currentTilt ?? lookTilt(current, currentFocus))) * travel,
        };
      },
    });

    // 2. Approach the FIRST GeoJSON point from the panorama; then follow
    //    the route at uniform distance-based speed.
    const first = points[0];
    const pathLengths = pathDistances(points);
    const totalLength = pathLengths[pathLengths.length - 1];
    const routeDuration = duration.roadFlight * 0.78;
    const entryDuration = duration.roadFlight - routeDuration;
    const roadHeading = (distance: number): number => {
      const behind = pointAtDistance(points, pathLengths, Math.max(0, distance - LOOK_AHEAD_METERS * 0.35));
      const ahead = pointAtDistance(points, pathLengths, Math.min(totalLength, distance + LOOK_AHEAD_METERS));
      if (Math.hypot(ahead.x - behind.x, ahead.y - behind.y) < 0.1) {
        return bearing(points[0], points[1]);
      }
      return bearing(behind, ahead);
    };

    segments.push({
      label: 'Descending from QTSC overview to the road',
      duration: entryDuration,
      sample: (t) => {
        const eased = smootherstep(t);
        const p = mix(overview, first, eased);

        return {
          position: p,
          heading: blendHeading(bearing(overview, qtscFocus), roadHeading(0), eased),
          tilt: overviewTilt + (CAMERA_TOUR_CONFIG.camera.roadTilt - overviewTilt) * eased,
        };
      },
    });

    segments.push({
      label: 'Flying along the GeoJSON road route',
      duration: routeDuration,
      sample: (t) => {
        const distance = smoothOrbitProgress(t, 0.15) * totalLength;
        const point = pointAtDistance(points, pathLengths, distance);
        return {
          position: point,
          heading: roadHeading(distance),
          tilt: CAMERA_TOUR_CONFIG.camera.roadTilt,
        };
      },
    });

    const approachEnd = points[points.length - 1];

    // Ascend to a higher altitude.
    segments.push({
      label: 'Ascending toward TMA Tower',
      duration: duration.ascent,

      sample: (t) => {
        const eased = smootherstep(t);
        const p = mix(approachEnd, orbitStart, eased);

        return {
          position: p,
          heading: blendHeading(roadHeading(totalLength), bearing(orbitStart, tmaFocus), eased),
          tilt: CAMERA_TOUR_CONFIG.camera.roadTilt + (lookTilt(orbitStart, tmaFocus) - CAMERA_TOUR_CONFIG.camera.roadTilt) * eased,
        };
      },
    });

    // Smooth, continuous circle: 0/25/50/75% of the orbit are four facade
    // views 90° apart. The camera always aims at the same TMA focus point.
    // If the direction or starting facade needs changing, edit CONFIG only.
    const orbitDirection = CAMERA_TOUR_CONFIG.orbitClockwise ? -1 : 1;
    segments.push({
      label: 'Orbiting TMA: front, side, back and opposite side',
      duration: duration.orbit,

      sample: (t) => {
        // Ramp the angular velocity up/down. This avoids a sudden lurch
        // as the approach finishes and as the final overview begins.
        const traveled = smoothOrbitProgress(t, CAMERA_TOUR_CONFIG.orbitAccelerationRatio);
        const angle =
          approachAngle +
          (orbitDirection * (CAMERA_TOUR_CONFIG.orbitDegrees * Math.PI * traveled)) / 180;

        const p: Vec3 = {
          x: tmaFocus.x + radius * Math.cos(angle),
          y: tmaFocus.y + radius * Math.sin(angle),
          z: altitude,
        };

        return {
          position: p,
          focus: tmaFocus,
          // True look-at tilt, avoiding the camera looking over the roof.
          tilt: lookTilt(p, tmaFocus),
        };
      },
    });

    // 4. Final shot: return to the SAME exact QTSC overview used at Start.
    segments.push({
      label: 'Revealing the full QTSC campus overview',
      duration: duration.overview,

      sample: (t) => {
        const eased = smootherstep(t);
        const p = mix(orbitEnd, overview, eased);
        // Pan the visual target smoothly from TMA to the whole QTSC campus.


        return {
          position: p,
          heading: blendHeading(bearing(orbitEnd, tmaFocus), bearing(overview, qtscFocus), eased),
          tilt: lookTilt(orbitEnd, tmaFocus) + (overviewTilt - lookTilt(orbitEnd, tmaFocus)) * eased,
        };
      },
    });

    const actual = segments.reduce((total, part) => total + part.duration, 0);

    // The reference branch treats durationSeconds as a minimum.
    // Phase timings are configured independently.
    if (actual < CAMERA_TOUR_CONFIG.durationSeconds) {
      throw new Error(
        `Camera tour must last at least ${CAMERA_TOUR_CONFIG.durationSeconds}s. Actual: ${actual}s.`,
      );
    }

  return segments;
}
