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
- **Third-person aim point.** In third person many games fire from the gun
  barrel, not the camera, so shots land beside the screen centre — and on the
  other side when you swap shoulders. The crosshair follows the game's camera
  (it listens for the same keys you press) and sits where your shots really go.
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

### Third-person games: put the crosshair where shots really land

In first person your shots go to the exact centre of the screen. In many
third-person games the bullet leaves the **gun barrel**, which sits beside the
camera, so it hits to one side of the centre (and the other side after a
shoulder swap). The **Camera** tab fixes this:

![Camera tab](docs/camera.png)

1. Tick **Move the crosshair for the third-person camera**.
2. Under **Follow the game's camera controls**, click each button and press the
   key or mouse button the *game* uses — e.g. `V` to switch first/third person,
   `Q` to swap shoulders. If the game zooms with the mouse wheel, set
   *Go to first person* = wheel up and *Go to third person* = wheel down. Tick
   **Right mouse held = first person** if aiming down sights is first person.
3. Line it up: in the game, go to third person, shoot a wall, and press
   `Ctrl + Shift + arrow keys` to move the crosshair onto the bullet holes
   (1 px per press, saved automatically for that camera mode). The other
   shoulder is mirrored for you.

If the crosshair ever gets out of step with the game (for example after
respawning), press `Ctrl + Alt + C` to step through the modes, pick the mode
in the tray menu, or click it in the Camera tab.

Note: the gap between the centre and where shots land gets smaller the farther
away the target is, so line it up at the distance you usually fight at.

### Default hotkeys

| Action | Keys |
|---|---|
| Show / hide crosshair | `Ctrl + Alt + X` |
| Next preset | `Ctrl + Alt + N` |
| Previous preset | `Ctrl + Alt + B` |
| Open the editor | `Ctrl + Alt + O` |
| Next camera mode | `Ctrl + Alt + C` |
| Move crosshair 1 px (calibrate) | `Ctrl + Shift + ← → ↑ ↓` |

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

## Scroll After Aim (separate tool)

`scroll_after_aim.py` is a small, separate program that has nothing to do with
the crosshair: **when you let go of the right mouse button after holding it,
it scrolls the mouse wheel down 6 notches**, and (Windows) **Shift is blocked
while you hold right-click** so sprinting can't stop you aiming. It's for games where aiming (holding
right-click) zooms into first person and you scroll to get back to third
person.

- **Windows:** download `ScrollAfterAim-windows` from the same Actions run as
  the crosshair (see [Getting it](#getting-it)), unzip, and run
  `ScrollAfterAim.exe`. A small console window opens; leave it open while you
  play and close it to stop.
- **From source:** `pip install pynput`, then `python scroll_after_aim.py`.

On first run it creates `scroll_after_aim.ini` next to itself. Open it in
Notepad to change the settings, then restart the program:

| Setting | Default | Meaning |
|---|---|---|
| `notches` | `6` | how many wheel notches to scroll |
| `direction` | `down` | `down` or `up` |
| `min_hold_ms` | `150` | right-clicks shorter than this are ignored |
| `delay_ms` | `30` | wait after letting go before scrolling (raise it if the game misses the scroll) |
| `window_title` | `Roblox` | only scroll while the active window's title contains this (empty = any window) |
| `toggle_hotkey` | `<ctrl>+<alt>+z` | pauses / resumes everything |

### Shift doesn't stop you aiming (Windows)

In some games you can't aim while sprinting (holding Shift). Scroll After Aim
fixes that: **while you hold right-click, Shift is blocked.**

- Already sprinting when you right-click? Shift is let go first (the game sees
  you stop sprinting), then your right-click goes through ~30 ms later.
- Pressing Shift while aiming does nothing.
- Let go of right-click while still holding Shift and it is pressed again, so
  you keep sprinting.

These settings were added to `scroll_after_aim.ini` (an older file gets them
appended automatically, keeping your values):

| Setting | Default | Meaning |
|---|---|---|
| `block_shift_while_aiming` | `yes` | block Shift while right-click is held |
| `resume_shift_after_aim` | `yes` | press Shift again after aiming if you're still holding it |
| `shift_release_lead_ms` | `30` | gap between letting go of Shift and the right-click; raise it if aiming still sometimes fails while sprinting |

Like the scroll, it only acts while the window title contains `Roblox`, and
`Ctrl + Alt + Z` pauses everything.

This sends real input to the game and changes what it receives. Some games'
rules forbid macros, so check yours.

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
  The dynamic mode, camera following and hotkeys only listen for key and mouse
  button presses; nothing is recorded or sent anywhere.
- **The crosshair switched camera mode when the game didn't** (or the other
  way round), e.g. because you typed the key in chat. Press `Ctrl + Alt + C`
  until it matches again.

## Project layout

```
crosshair_overlay/
  model.py        layer types, parameters, crosshair data, share codes
  render.py       draws a crosshair (pixel snapping, outlines, layers)
  overlay.py      transparent click-through always-on-top window
  editor.py       editor window
  widgets.py      preview, pixel-art editor, colour/hotkey pickers
  dynamic.py      global hotkeys, input listening, dynamic spread animation
  camera.py       third-person camera modes and their aim-point offsets
  presets.py      built-in presets
  settings.py     settings and presets saved as JSON
  app.py          app controller, tray icon, entry point
tests/            pytest suite (runs headless)
tools/            icon generator and PyInstaller build script
scroll_after_aim.py   separate scroll-after-right-click tool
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
