# Clash Royale Elixir Counter

A small web app that tracks your **opponent's elixir** during a Clash Royale battle. It needs no install and no account, and works on phone or desktop.

## How to use

1. Open `index.html` in a browser (or host it with GitHub Pages).
2. Press **Start** (or `Space`) when the battle begins. The opponent starts at 5 elixir.
3. Every time the opponent plays a card, tap its elixir cost (or press `1`–`9`, `0` for 10).
4. The counter regenerates elixir in real time and warns you when the opponent is full and leaking.

## Features

- Live elixir bar with tenths, plus a countdown to the next elixir
- Match timer that switches 1x → 2x → 3x automatically (or set the phase by hand)
- Overtime button
- Undo, and ±1 sync buttons to correct drift
- Play log with total elixir spent, cards played and elixir leaked
- Keyboard shortcuts

| Key | Action |
| --- | --- |
| `1`–`9`, `0` | Opponent played a card of that cost (`0` = 10) |
| `Space` | Start / pause |
| `U` | Undo last play |
| `+` / `-` | Nudge elixir up / down by 1 |
| `R` | Reset match |

## Adjusting the rules

Elixir rate, start elixir and phase timings are constants at the top of the `<script>` in `index.html`. Edit them if Supercell changes the rules or a special game mode uses different ones.

## Hosting on GitHub Pages

In the repo, go to **Settings → Pages**, choose **Deploy from a branch**, then pick the branch and `/ (root)`. The counter will be live at `https://<user>.github.io/<repo>/`.
