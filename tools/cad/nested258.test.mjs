import test from 'node:test';
import { trial } from './nested258.mjs';

// Compare geometry within tolerance. The byte offsets and sketch numbers in state/h258.json can change.
for (const top of [true, false]) {
  test(`a fillet follows either seam of a chamfer against the ${top ? 'top' : 'side'} after an edit`, () => {
    trial(top);
  });
}
