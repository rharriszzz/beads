Project goal: Build a Python tool that takes an input image and produces a `bead_pattern` payload compatible with the `beads.pov` case statement (essentially reversing the beads.pov rendering path). Use `beads1.jpg`-`beads7.jpg` as round-trip fixtures and `beads-photo-1.jpg`-`beads-photo-11.jpg` as the target photos.

Guidelines
- Do not use k-means.
- Use spatial variations, especially in the S channel, to identify bead locations and separate beads from the background.
- The photos have a uniform magenta-like background; shadows are part of the background.
- Once the background is clearly distinguished, fit a spline to the outer edge of the beads and another spline to the inner edge of the beads.
- The bracelet centerline should be halfway between these two closed curves.
- Identify positions of all (or many) beads.
- Estimate bead spacing along `bead_index + n`, `bead_index + n * (exact_beads_per_row + 1/2)`, and `bead_index + n * (exact_beads_per_row - 1/2)`.
