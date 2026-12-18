import { CAMERA_TOUR_CONFIG } from '../config/camera-tour.config';
import {
  mix,
  smootherstep,
  smoothOrbitProgress,
  bearing,
  lookTilt,
  pointAtDistance,
  pathDistances,
  type Vec3,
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
  mode?: 'all' | 'road' | 'fountain';
}

const LOOK_AHEAD_METERS = 40;

function blendHeading(a: number, b: number, t: number): number {
  return (a + (((b - a + 540) % 360) - 180) * t + 360) % 360;
}

/** Builds the same ordered camera-shot timeline from prepared geometry. */
export function createCameraTourFlightPlan({
  current,
  currentFocus,
  currentHeading,
  currentTilt,
  qtscFocus,
  tmaFocus,
  overview,
  overviewTilt,
  points,
  orbitStart,
  orbitEnd,
  radius,
  altitude,
  approachAngle,
  mode = 'all',
}: FlightPlanContext): FlightSegment[] {
  const duration = CAMERA_TOUR_CONFIG.phaseDurations;
  const segments: FlightSegment[] = [];
  const pathLengths = points.length >= 2 ? pathDistances(points) : [];
  const totalLength = pathLengths.length ? pathLengths[pathLengths.length - 1] : 0;
  const roadHeading = (distance: number): number => {
    if (points.length < 2) return currentHeading ?? bearing(current, currentFocus);
    const behind = pointAtDistance(
      points,
      pathLengths,
      Math.max(0, distance - LOOK_AHEAD_METERS * 0.35),
    );
    const ahead = pointAtDistance(
      points,
      pathLengths,
      Math.min(totalLength, distance + LOOK_AHEAD_METERS),
    );
    if (Math.hypot(ahead.x - behind.x, ahead.y - behind.y) < 0.1)
      return bearing(points[0], points[1]);
    return bearing(behind, ahead);
  };

  if (mode === 'all') {
    // Legacy combined tour only: show the campus overview before entering
    // the GeoJSON route. Standalone Road Tour deliberately skips this shot.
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
          heading: blendHeading(
            currentHeading ?? bearing(current, currentFocus),
            bearing(overview, qtscFocus),
            travel,
          ),
          tilt:
            (currentTilt ?? lookTilt(current, currentFocus)) +
            (overviewTilt - (currentTilt ?? lookTilt(current, currentFocus))) * travel,
        };
      },
    });

    const first = points[0];
    segments.push({
      label: 'Descending from QTSC overview to the road',
      duration: duration.roadFlight * 0.22,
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
  }

  if (mode !== 'fountain') {
    // Standalone Road Tour starts directly on the first GeoJSON point and
    // follows the route. No campus overview or preliminary camera pan.
    const routeDuration = mode === 'road' ? duration.roadFlight : duration.roadFlight * 0.78;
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
  }

  const approachEnd = mode === 'fountain' ? current : points[points.length - 1];

  if (mode !== 'road') {
    // Ascend to a higher altitude.
    segments.push({
      label: 'Moving to the central fountain orbit',
      duration: duration.ascent,

      sample: (t) => {
        const eased = smootherstep(t);
        const p = mix(approachEnd, orbitStart, eased);

        return {
          position: p,
          heading: blendHeading(
            mode === 'fountain'
              ? (currentHeading ?? bearing(current, currentFocus))
              : roadHeading(totalLength),
            bearing(orbitStart, tmaFocus),
            eased,
          ),
          tilt:
            (mode === 'fountain'
              ? (currentTilt ?? lookTilt(current, currentFocus))
              : CAMERA_TOUR_CONFIG.camera.roadTilt) +
            (lookTilt(orbitStart, tmaFocus) -
              (mode === 'fountain'
                ? (currentTilt ?? lookTilt(current, currentFocus))
                : CAMERA_TOUR_CONFIG.camera.roadTilt)) *
              eased,
        };
      },
    });

    // Smooth, continuous circle: 0/25/50/75% of the orbit are four facade
    // views 90° apart. The camera always aims at the same TMA focus point.
    // If the direction or starting facade needs changing, edit CONFIG only.
    const orbitDirection = CAMERA_TOUR_CONFIG.orbitClockwise ? -1 : 1;
    segments.push({
      label: 'Orbiting central fountain: 360-degree view',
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

    if (mode === 'all') {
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
            tilt:
              lookTilt(orbitEnd, tmaFocus) + (overviewTilt - lookTilt(orbitEnd, tmaFocus)) * eased,
          };
        },
      });
    }
  }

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
