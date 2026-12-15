# Setup Guide

## Install dependencies

Use Python 3.14 with Tk support. From the repository root, create the
environment once and activate it in each new shell.

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r image-to-pattern/requirements.txt
python -m pip check
```

## Environment (Matplotlib cache)
To avoid font cache warnings, set:
```
export XDG_CACHE_HOME=$PWD/image-to-pattern/debug-output/mpl-cache
export MPLCONFIGDIR=$PWD/image-to-pattern/debug-output/mpl-cache
```
You can add these to your shell rc or use `direnv` with a `.envrc`.
Direnv quickstart:
- Install (`brew install direnv` or `sudo port install direnv`).
- Add to shell rc (zsh): `eval "$(direnv hook zsh)"`.
- In repo root, run `direnv allow` (uses the provided .envrc) to auto-set these vars on entry.

## Running the pipeline CLI
From repo root:
```
python image-to-pattern/image_to_pattern/cli.py --image beads-photo-2.jpg \
  --expected-beads 672 \
  --color-config beads-photo-2.json
```
- `--color-config` (optional) uses manual masks/annotations.
- If omitted, palette inference/k-means path is used (not recommended).
- Spacing/radius auto-tune from geometry unless provided.

## Manual color annotation
### GUI (Tk + matplotlib)
```
XDG_CACHE_HOME=./image-to-pattern/debug-output/mpl-cache \
MPLCONFIGDIR=./image-to-pattern/debug-output/mpl-cache \
python image-to-pattern/color_config_gui.py --image beads-photo-2.jpg --config beads-photo-2.json
```
- Manage colors, draw rectangles, preview mask/overlay, swatches.
- Save to JSON; overlaps are checked on save.

### Terminal editor
```
python image-to-pattern/color_config_editor.py --image beads-photo-2.jpg --config beads-photo-2.json
```
- Menu-driven; draw rectangles in a matplotlib window.
- Optional overlap resolution command `(o)`.

### Generate masks/overlays from config
```
python image-to-pattern/color_masks_from_config.py beads-photo-2.json --outdir image-to-pattern/debug-output
```
- Writes per-color mask PNGs and overlays (`other` mask included).

## Tests
Run the full suite:
```
python -m unittest discover -s image-to-pattern/tests
```

## Notes / gotchas
- k-means color detection performs poorly on these images (merges bead colors with background); prefer manual masks or histogram/peak-based methods.
- GUI requires Tk; if unavailable, use the terminal editor and mask generator.
- Use the Matplotlib cache env vars for quiet, reliable runs.

## Tk/Tkinter setup for GUI
- The GUI (`color_config_gui.py`) needs a Python build with Tk support. If you see `RuntimeError: Tkinter/TkAgg backend not available`, install Tkinter for your Python:
  - MacPorts: `sudo port install py314-tkinter` (matching your Python version).
  - Homebrew users can install `python-tk@3.14`.
- If you change Python installations, move the old environment aside and
  repeat the setup steps with the Tk-enabled interpreter.
- Verify Tk works:
  ```
  python - <<'PY'
  import tkinter
  print("Tk OK:", tkinter.TkVersion)
  PY
  ```
- If Tk isn’t available, use the terminal editor (`color_config_editor.py`) and `color_masks_from_config.py`.
