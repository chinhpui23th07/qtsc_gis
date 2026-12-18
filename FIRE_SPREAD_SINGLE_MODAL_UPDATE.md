# Fire spread: single marker and live building details

## Behavior

- The primary B084 fire remains the only source of the `B084 · Details` map marker.
- The secondary flame still renders at its independently configured location, but does not create a second marker/modal trigger.
- When the weather changes to cloudy and the secondary flame starts, the existing `FIRE-B084` incident is updated with two fire points.
- The already-open Building Details modal reacts to the same incident signal and updates its Fire Spread table without opening another modal.
- When suppression finishes, both fire points change to `Extinguished`.

## Data limitation

The current scenario config defines one building (`QTSC 1 / B084`) and a second nearby rooftop fire point. It does not identify a separate neighboring building ID. The table therefore correctly lists both points under B084 instead of inventing another building identity.

## Validation

`npm run verify` includes a static regression check for marker suppression and the live fire-spread table.
