// Deck fetcher: find an opponent's current deck through the Clash Royale API.
// No DOM here; the app passes in a transport that does the HTTP request.
//
// The official API has no "search player by name", so a name lookup goes:
//   clan name -> GET /clans?name=...          (clans with that name)
//             -> GET /clans/{tag}/members     (find the player by name)
//             -> GET /players/{tag}           (their currentDeck)
// A player tag skips straight to the last step.
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.DeckFetch = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const DEFAULT_BASE = "https://proxy.royaleapi.dev/v1";
  const MAX_CLANS = 10; // clans with the same name to search
  const MAX_PLAYERS = 5; // matching players to load

  class FetchError extends Error {}

  const normName = (s) => String(s || "").normalize("NFKC").toLowerCase().replace(/\s+/g, " ").trim();

  // Tags only use these characters; people often type the letter O for zero.
  const TAG_CHARS = /^[0289PYLQGRJCUV]+$/;
  function cleanTag(tag) {
    return String(tag || "").trim().toUpperCase().replace(/^#/, "").replace(/O/g, "0");
  }
  function tagPath(tag) {
    return "%23" + cleanTag(tag);
  }

  function explain(status, body) {
    let reason = "";
    try { reason = JSON.parse(body).reason || ""; } catch { /* not JSON */ }
    switch (status) {
      case 0: return "Couldn't reach the API server. Check your internet connection.";
      case 400: return "The API didn't accept that search. Clan names need at least 3 letters.";
      case 403: return reason === "accessDenied.invalidIp"
        ? "API key rejected: it doesn't allow this server's IP address. Create a key that lists the proxy's IP (see Deck fetcher settings)."
        : "API key rejected. Check the key in Deck fetcher settings.";
      case 404: return "Not found.";
      case 429: return "Too many requests. Wait a moment and try again.";
      case 503: return "Clash Royale is in maintenance. Try again later.";
      default: return `API error ${status}${reason ? ` (${reason})` : ""}.`;
    }
  }

  // transport(url, key) -> Promise<{ status, body }>
  function makeClient({ base = DEFAULT_BASE, key, transport }) {
    return async function get(path) {
      if (!key) throw new FetchError("Add your Clash Royale API key in Deck fetcher settings first.");
      const url = String(base || DEFAULT_BASE).replace(/\/+$/, "") + path;
      const { status, body } = await transport(url, key);
      if (status !== 200) {
        const err = new FetchError(explain(status, body));
        err.status = status;
        throw err;
      }
      try { return JSON.parse(body); } catch { throw new FetchError("The API sent a response that isn't valid data."); }
    };
  }

  function summarize(p) {
    return {
      tag: p.tag,
      name: p.name,
      clan: p.clan ? p.clan.name : "",
      trophies: p.trophies,
      deck: (p.currentDeck || []).map((c) => ({
        name: c.name,
        cost: Number.isInteger(c.elixirCost) ? c.elixirCost : null,
      })),
    };
  }

  async function findByTag(get, tag) {
    const t = cleanTag(tag);
    if (t.length < 3 || !TAG_CHARS.test(t)) {
      throw new FetchError("That doesn't look like a player tag. Tags only use 0 2 8 9 P Y L Q G R J C U V.");
    }
    try {
      return [summarize(await get(`/players/${tagPath(t)}`))];
    } catch (e) {
      if (e.status === 404) throw new FetchError(`No player with tag #${t}.`);
      throw e;
    }
  }

  async function findByName(get, name, clanName) {
    const n = normName(name);
    const cn = normName(clanName);
    if (!n) throw new FetchError("Enter the opponent's name.");
    if (cn.length < 3) {
      throw new FetchError("Enter their clan name (at least 3 letters). Players without a clan can only be found by tag.");
    }

    const res = await get(`/clans?name=${encodeURIComponent(String(clanName).trim())}&limit=50`);
    let clans = res.items || [];
    const exact = clans.filter((c) => normName(c.name) === cn);
    if (exact.length) clans = exact;
    if (!clans.length) throw new FetchError(`No clan called "${clanName.trim()}".`);
    clans = clans.slice(0, MAX_CLANS);

    const memberLists = await Promise.all(
      clans.map((c) => get(`/clans/${tagPath(c.tag)}/members`).then((r) => r.items || [], () => [])));
    const tags = [];
    for (const members of memberLists) {
      for (const m of members) if (normName(m.name) === n && !tags.includes(m.tag)) tags.push(m.tag);
    }
    if (!tags.length) {
      throw new FetchError(`No "${name.trim()}" found in ${clans.length === 1 ? "that clan" : `${clans.length} clans with that name`}. Check the spelling, or use their tag.`);
    }

    const players = await Promise.all(tags.slice(0, MAX_PLAYERS).map((t) => get(`/players/${tagPath(t)}`)));
    return players.map(summarize);
  }

  return { DEFAULT_BASE, FetchError, cleanTag, makeClient, findByName, findByTag, explain };
});
