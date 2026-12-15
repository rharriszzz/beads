Project goal: Build a Python tool that takes an input image and produces a `bead_pattern` payload compatible with the `beads.pov` case statement (essentially reversing the beads.pov rendering path). Use `beads1.jpg`-`beads7.jpg` as round-trip fixtures and `beads-photo-1.jpg`-`beads-photo-11.jpg` as the target photos.

Guidelines
- Do not use k-means.
- Use spatial variations, especially in the S channel, to identify bead locations and separate beads from the background.
- The photos have a uniform magenta-like background; shadows are part of the background.
- Once the background is clearly distinguished, fit a spline to the outer edge of the beads and another spline to the inner edge of the beads.
- The bracelet centerline should be halfway between these two closed curves.
- Identify positions of all (or many) beads.
- Estimate bead spacing along `bead_index + n`, `bead_index + n * (exact_beads_per_row + 1/2)`, and `bead_index + n * (exact_beads_per_row - 1/2)`.
- `beads1.jpg`-`beads7.jpg` must be a 100% match to one of the patterns in `beads.pov`.
- `beads-photo-2.jpg` is harder (photo, angle, shadows) and is expected to be 200-400 beads long; target a 100% match but leave it for later.
- Helicity is unknown for `beads-photo-2.jpg`.
- Analysis and matching code must be `beads.pov`-agnostic; `beads.pov` is only allowed in testing code.

Progress
- Added `pipeline.py` to segment beads using S-channel spatial variation (local variance + gradient), then extract outer/inner splines and a centerline skeleton.
- The pipeline unwraps the bracelet into a strip and estimates spacing via 2D FFT peaks to guide bead-index offsets.
- Added non-k-means color clustering, lattice direction estimation, and matching utilities (kept `beads.pov`-agnostic).
- Added unit tests for layout, periodicity, bead detection, and POV pattern parsing (tests only).
- Added multi-mask segmentation (S variation, SV variation, brightness, and V-edge fallbacks) and a lattice-based mapping attempt with row offset variants.
- Added POV-agnostic analysis tooling with sequence inference from autocorrelation and new tests for sequence inference.

Next steps
- Tune the S-variation mask thresholds per photo and confirm the splines track the bracelet edges cleanly.
- Use spacing peaks to seed bead-center candidates and build an explicit bead index grid.
- Devise a bead coordinate system from the three principal directions, and ignore edge beads whose colors are unreliable.
- Map the bead coordinate system to `bead_index` coordinates, then use autocorrelation (or similar) to infer invisible beads.
- Rebuild the end-to-end matching flow without any `beads.pov` knowledge; keep comparisons in tests only.
- Run the new POV-agnostic analyzer on fixtures and inspect `results.json` for period stability and bead counts.
