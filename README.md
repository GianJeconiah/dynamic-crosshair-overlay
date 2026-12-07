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

Costs are in `cards.js`, checked against the official API in December 2026. They can go out of date after balance changes; the deck fetcher uses the API's current cost for any card it loads. To fix a cost, click ✎ on a deck card (saved in your browser) or edit the file. Cards that aren't in the list can be added from the search box.

Not modeled: elixir from Elixir Collector or Elixir Golem, and special modes with different rules. The rule numbers (elixir rate, start elixir, when 2x/3x starts) are at the top of `app.js`.

## Deck fetcher (Android app)

Looks up the deck your opponent has equipped, so all 8 cards show from the start of the battle.

1. **Get an API key (once).** Sign in at [developer.clashroyale.com](https://developer.clashroyale.com) and create a key. For its allowed IP address, enter the RoyaleAPI proxy's IP, `45.79.218.79`. Check [RoyaleAPI's proxy docs](https://docs.royaleapi.com/proxy.html) in case it has changed. In the app, tap **Find their deck → Settings** and paste the key.
2. **In a battle,** tap **Find their deck**. Type the opponent's name and clan exactly as the loading screen shows them, or their player tag, then tap **Find deck**. If several players match, pick the right one.

Good to know:
- **Why the clan is needed:** Supercell's API can't search players by name, only clans. Players without a clan can only be found by tag.
- **Accuracy:** the API returns the deck the player has selected, which is normally the one they're using. If they play a card that isn't in it, the app warns you. Tap × next to "Their deck" to clear it.
- **Where your key goes:** it's saved on your device and sent with each search to the API server in Settings (by default RoyaleAPI's proxy, which passes requests on to Supercell).
- **Browsers:** the fetcher doesn't work in a browser, because the API doesn't allow browser requests. Use the Android app.
- **Automatic reading:** the app doesn't read names off your screen; you type them.

## Android app

`android/` holds a small Android app that shows the counter full screen and keeps the screen on. It works offline; the internet permission is only used by the deck fetcher. To build the APK yourself (needs the Android SDK, or open `android/` in Android Studio):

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
