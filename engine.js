// Pure tracking logic (no DOM), shared by the app and the tests.
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.Engine = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const HAND_SIZE = 4;
  const DECK_SIZE = 8;

  // Known cards: a fetched deck (preset) if any, then cards seen played.
  // A play is { id, cost, ... }; id is null for a card logged as "unknown".
  function deckFromPlays(plays, preset = []) {
    const deck = [...preset];
    for (const p of plays) if (p.id && !deck.includes(p.id)) deck.push(p.id);
    return deck;
  }

  /*
   * Clash Royale cycle: 4 cards in hand, 4 waiting in a queue. Playing a card
   * sends it to the back of the queue and the front card comes into hand.
   * So after n plays the queue is the last 4 plays (front = next back to hand),
   * padded at the front with never-seen cards while n < 4, and the hand is
   * every other card of the deck. With a fetched deck and fewer than 4 plays,
   * "hand" lists more than 4 candidates: some are still in the starting queue.
   */
  function cycleView(plays, preset = []) {
    const deck = deckFromPlays(plays, preset);
    const recent = plays.slice(-HAND_SIZE);
    const queue = new Array(HAND_SIZE - recent.length).fill(null).concat(recent);
    const queued = new Set(recent.map((p) => p.id).filter(Boolean));
    // Can be more than 4 when an "unknown" play in the queue was really one of these.
    const hand = deck.filter((id) => !queued.has(id));
    const unknownQueued = recent.filter((p) => !p.id).length;
    const deckComplete = deck.length >= DECK_SIZE;
    return {
      deck,
      queue,
      hand,
      unknownInHand: Math.max(0, HAND_SIZE - hand.length),
      deckComplete,
      exact: deckComplete && unknownQueued === 0 && hand.length === HAND_SIZE,
    };
  }

  // A card among the last 4 plays is still in the queue, so it can't be played yet.
  function isInCycle(plays, id) {
    return Boolean(id) && plays.slice(-HAND_SIZE).some((p) => p.id === id);
  }

  // ---- Card search ----
  const norm = (s) => String(s).toLowerCase().replace(/[^a-z0-9]/g, "");
  const words = (s) => String(s).toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
  const initials = (s) => words(s).map((w) => w[0]).join("");

  // Lower is better; -1 means no match.
  function matchScore(card, q) {
    const name = norm(card.name);
    const aka = (card.aka || []).map(norm);
    if (name === q || aka.includes(q)) return 0;
    if (name.startsWith(q)) return 1;
    if (aka.some((a) => a.startsWith(q))) return 2;
    if (words(card.name).some((w) => w.startsWith(q))) return 3;
    if (initials(card.name).startsWith(q)) return 4;
    if (name.includes(q)) return 5;
    return -1;
  }

  function searchCards(cards, query) {
    const q = norm(query);
    const byName = (a, b) => a.name.localeCompare(b.name);
    if (!q) return [...cards].sort(byName);
    return cards
      .map((card) => ({ card, score: matchScore(card, q) }))
      .filter((r) => r.score >= 0)
      .sort((a, b) => a.score - b.score || a.card.name.length - b.card.name.length || byName(a.card, b.card))
      .map((r) => r.card);
  }

  return { HAND_SIZE, DECK_SIZE, deckFromPlays, cycleView, isInCycle, searchCards };
});
