# Clash Royale Elixir Counter

A web app that tracks your opponent during a Clash Royale battle:

- **Elixir:** how much they have right now, counted in real time (1x / 2x / 3x)
- **Hand:** which 4 cards they're holding, and how soon they can afford each one
- **Cycle:** the cards they just played, in the order they come back to their hand
- **Deck:** their 8 cards, filled in as you see them

There's nothing to install and no account. It runs in any browser, on a phone, tablet or PC.

## How it works

Clash Royale's card cycle is fixed: you hold 4 cards, and the other 4 wait in a queue. A played card goes to the back of the queue, and the card at the front comes into your hand. So once you know the order the opponent played their cards, their hand and cycle follow exactly. You log each card they play, and the app works out the rest.

The app doesn't read your game screen. Clash Royale never shows the opponent's cards, only their troops in the arena, so automatic tracking would need an image-recognition model trained on gameplay footage.

## Using it

1. Open `index.html`, or the GitHub Pages link (see below). On a phone or tablet next to your game is easiest.
2. Press **Start** (or `Space`) when the battle begins. They start at 5 elixir.
3. Each time they play a card:
   - **New card:** start typing its name and press `Enter`. Nicknames work: `hog`, `mk`, `pekka`, `ewiz`, `log`, `xbow`…
   - **Card already in their deck:** tap it, or press its number key `1`–`8`.
   - **Didn't see what it was:** type its elixir cost (like `4`) to log an unknown card.
4. Read their elixir, hand and cycle at a glance. Green-bordered cards in their hand are ones they can afford right now.

| Key | Action |
| --- | --- |
| `1`–`8` | Log that deck card |
| letters | Search for a card |
| `/` | Open the card search |
| `Backspace` | Undo the last play |
| `Space` | Start / pause the clock |
| `+` / `-` | Nudge their elixir by 1 |

More controls:
- **Set the clock:** click the clock to set the exact time left.
- **Set their elixir:** click the elixir number.
- **Remove a mistake:** click × next to any play in the log.

If you log a card that should still be cycling, or a 9th different card, the app warns you that an earlier play was probably logged wrong.

## Card costs

Costs are in `cards.js`. They may be out of date after balance changes. To fix a cost, click ✎ on a deck card (saved in your browser) or edit the file. Cards that aren't in the list can be added from the search box.

Not modeled: elixir from Elixir Collector or Elixir Golem, and special modes with different rules. The rule numbers (elixir rate, start elixir, when 2x/3x starts) are at the top of `app.js`.

## Android app

`android/` holds a small Android app that shows the counter full screen and keeps the screen on. It works offline and needs no permissions. To build the APK yourself (needs the Android SDK, or open `android/` in Android Studio):

```bash
cd android && ./gradlew assembleRelease
```

The APK lands in `android/app/build/outputs/apk/release/`. It's signed with a debug key for sideloading, not for the Play Store.

## Hosting on GitHub Pages

In the repo, open **Settings → Pages**, choose **Deploy from a branch**, then pick your branch and `/ (root)`. The app goes live at `https://<user>.github.io/<repo>/`.

## Development

The cycle and search logic is in `engine.js`, with tests in `tests/`:

```bash
npm test
```

## Note on fair play

Supercell's terms restrict third-party tools that give an advantage in battles. Using any tracker during ranked play is at your own risk.
