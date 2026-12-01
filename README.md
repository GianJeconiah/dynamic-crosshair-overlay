# Dynamic Crosshair Overlay

A crosshair that sits on top of every window (games included), never steals
your clicks, and whose **shape you design yourself** — from a simple dot to
multi-layer reticles or hand-drawn pixel art.

![Editor](docs/editor.png)

## Features

- **Build any shape from layers.** Stack as many layers as you like, each with
  its own colour, opacity, outline, offset and rotation:

  | Layer | What you can change |
  |---|---|
  | Cross / lines | arm length, thickness, centre gap, each arm on/off (T-shape), taper |
  | Centre dot | size, square / circle / diamond |
  | Circle / ring | radius, thickness, filled, split into segments with gaps |
  | Square / brackets | width, height, outline / corner brackets / filled, rounding |
  | Polygon / triangle | 3–12 sides, radius, outline or filled |
  | Chevron / arrow | width, height, thickness, distance from centre |
  | **Pixel art** | draw your own crosshair pixel by pixel, with mirror symmetry |
  | Image (PNG) | use any picture as a crosshair |

- **Pixel-perfect.** “Pixel snap” lines arms up with real screen pixels, so 1 px
  lines stay sharp and arms are mirrored exactly around the centre pixel. The
  preview shows the crosshair magnified, pixel for pixel, over different
  backgrounds.
- **Dynamic crosshair** (optional): it opens up while you hold the left mouse
  button or move (W A S D), then settles back. It can also hide while you aim
  with the right mouse button.
- **14 built-in presets** plus your own. Save, cycle with a hotkey, export to a
  file or share as a short text code (`DXH1:…`) that anyone can paste in.
- **Global hotkeys** that work while a game has focus.
- **Overlay that stays out of the way**: click-through, never takes focus,
  stays on top, hides in the system tray. Pick the monitor and nudge the
  position pixel by pixel.
- Works on **Windows**, **Linux** and **macOS**, handles high-DPI / scaled
  displays.

![Built-in presets](docs/presets.png)

## Getting it

### Option 1 – download a ready-made program (Windows / macOS / Linux)

Every push builds stand-alone programs on GitHub Actions — no Python needed:

1. Open the repository's **Actions** tab, then the latest **Test and build** run.
2. Under **Artifacts**, download `DynamicCrosshair-windows` (or `-macos` / `-linux`).
3. Unzip and run `DynamicCrosshair.exe`.

If you push a tag such as `v1.0.0`, the same files are attached to a GitHub
**Release** automatically.

Windows may show a SmartScreen warning because the program is not code-signed:
click **More info → Run anyway**.

### Option 2 – run from source

You need [Python 3.10 or newer](https://www.python.org/downloads/).

**Windows:** double-click `run_windows.bat`. The first run installs the
requirements into a local `.venv` folder.

**Any platform:**

```bash
pip install -r requirements.txt
```

```bash
python run_overlay.py
```

To build your own executable: run `build_windows.bat` on Windows, or

```bash
pip install -r requirements.txt pyinstaller
```

```bash
python tools/build.py
```

The program ends up in `dist/`.

## How to use it

1. Start the app. The crosshair appears in the middle of your screen and the
   editor opens.
2. Pick a preset from the drop-down, or start changing things:
   - **Whole crosshair** – scale, overall opacity, smooth edges, pixel snap.
   - **Layers** – `+ Add layer` adds a shape. The list's checkboxes show/hide
     layers; ▲ ▼ change which one is drawn on top. Select a layer to edit it.
   - **Pixel art** – add a “Pixel art” layer and draw. Left-click draws,
     right-click erases, and the symmetry option mirrors your strokes
     (4-way is great for crosshairs). The orange square is the exact centre.
3. Press **Save** to keep it under “My presets” (★). Everything else
   (position, hotkeys, last crosshair) is saved automatically.
4. Close the editor — the crosshair keeps running in the **system tray**.
   Click the tray icon to reopen the editor; right-click it to switch presets
   or quit.

### Default hotkeys

| Action | Keys |
|---|---|
| Show / hide crosshair | `Ctrl + Alt + X` |
| Next preset | `Ctrl + Alt + N` |
| Previous preset | `Ctrl + Alt + B` |
| Open the editor | `Ctrl + Alt + O` |

Change them in the **Hotkeys** tab: click a button and press the new combination.

### Sharing crosshairs

**More ▾ → Copy share code** puts a code like `DXH1:eNq…` on your clipboard.
A friend uses **More ▾ → Import share code…** to get the exact same
crosshair. You can also export/import `.json` files.

### Command-line options

```
--hidden          start minimised to the tray
--preset NAME     load a preset on start
--config-dir DIR  where settings.json is stored
--no-hooks        turn off global hotkeys and mouse/keyboard listening
```

Settings live in `%APPDATA%\DynamicCrosshairOverlay` (Windows),
`~/Library/Application Support/DynamicCrosshairOverlay` (macOS) or
`~/.config/DynamicCrosshairOverlay` (Linux). Put an empty file called
`portable` next to the program to keep settings beside it instead.

## Troubleshooting

- **The crosshair doesn't show in my game.** Set the game to **borderless** or
  **windowed** mode. Exclusive full-screen mode draws over every other window.
- **It's slightly off-centre.** Use the **Position** tab to nudge it by single
  pixels. Some games put their centre half a pixel off on even resolutions.
- **Hotkeys / dynamic spread don't work.**
  - macOS: allow the app under *System Settings → Privacy & Security →
    Accessibility* and *Input Monitoring*.
  - Linux: global input needs an X11 session; Wayland blocks it.
  - Some games running as administrator only pass keys to programs that also
    run as administrator.
- **Linux: black square around the crosshair.** Turn on your desktop's
  compositor (most desktops have it on already).
- **Anti-cheat / game rules.** The overlay is an ordinary transparent window.
  It doesn't touch the game's memory or files. Even so, some competitive games
  or tournaments don't allow crosshair overlays, so check the rules for yours.
  The dynamic mode and hotkeys only listen for key and mouse button presses;
  nothing is recorded or sent anywhere.

## Project layout

```
crosshair_overlay/
  model.py        layer types, parameters, crosshair data, share codes
  render.py       draws a crosshair (pixel snapping, outlines, layers)
  overlay.py      transparent click-through always-on-top window
  editor.py       editor window
  widgets.py      preview, pixel-art editor, colour/hotkey pickers
  dynamic.py      global hotkeys and the dynamic spread animation
  presets.py      built-in presets
  settings.py     settings and presets saved as JSON
  app.py          app controller, tray icon, entry point
tests/            pytest suite (runs headless)
tools/            icon generator and PyInstaller build script
```

Run the tests with:

```bash
pip install -r requirements.txt pytest
```

```bash
QT_QPA_PLATFORM=offscreen pytest
```

### Adding a new shape

Add a `LayerType` with its parameters in `model.py` and a builder function in
`render.py` that returns a `QPainterPath`. The editor builds the controls for
the new shape automatically.
