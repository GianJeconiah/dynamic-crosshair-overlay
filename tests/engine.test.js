const test = require("node:test");
const assert = require("node:assert/strict");
const { cycleView, isInCycle, searchCards } = require("../engine.js");
const CARDS = require("../cards.js");

const P = (...ids) => ids.map((id) => ({ id, cost: 3 }));

test("before any play, everything is unknown", () => {
  const v = cycleView([]);
  assert.deepEqual(v.hand, []);
  assert.equal(v.unknownInHand, 4);
  assert.deepEqual(v.queue, [null, null, null, null]);
});

test("first plays fill the back of the queue", () => {
  const v = cycleView(P("a", "b"));
  assert.deepEqual(v.queue.map((p) => p && p.id), [null, null, "a", "b"]);
  assert.deepEqual(v.hand, []);
});

test("5th play brings the first card back to hand", () => {
  const v = cycleView(P("a", "b", "c", "d", "e"));
  assert.deepEqual(v.hand, ["a"]);
  assert.equal(v.unknownInHand, 3);
  assert.deepEqual(v.queue.map((p) => p.id), ["b", "c", "d", "e"]);
});

test("full deck gives the exact hand", () => {
  const v = cycleView(P("a", "b", "c", "d", "e", "f", "g", "h", "a", "c"));
  assert.ok(v.deckComplete);
  assert.deepEqual(v.queue.map((p) => p.id), ["g", "h", "a", "c"]);
  assert.deepEqual(v.hand.sort(), ["b", "d", "e", "f"]);
  assert.equal(v.unknownInHand, 0);
});

test("unknown plays take a queue slot without adding to the deck", () => {
  const v = cycleView([{ id: null, cost: 4 }, ...P("a")]);
  assert.deepEqual(v.deck, ["a"]);
  assert.equal(v.queue[2].cost, 4);
});

test("an unknown play with a full deck makes the hand a guess", () => {
  const v = cycleView([...P("a", "b", "c", "d", "e", "f", "g", "h"), { id: null, cost: 2 }]);
  assert.equal(v.exact, false);
  assert.deepEqual(v.hand.sort(), ["a", "b", "c", "d", "e"]);
  assert.equal(cycleView(P("a", "b", "c", "d", "e", "f", "g", "h")).exact, true);
});

test("a card in the last 4 plays can't be played", () => {
  const plays = P("a", "b", "c", "d", "e");
  assert.equal(isInCycle(plays, "b"), true);
  assert.equal(isInCycle(plays, "a"), false);
  assert.equal(isInCycle(plays, null), false);
});

test("search finds cards by name, nickname and initials", () => {
  const top = (q) => searchCards(CARDS, q)[0].name;
  assert.equal(top("hog"), "Hog Rider");
  assert.equal(top("mk"), "Mega Knight");
  assert.equal(top("pekka"), "P.E.K.K.A");
  assert.equal(top("log"), "The Log");
  assert.equal(top("giant"), "Giant");
  assert.equal(top("ewiz"), "Electro Wizard");
  assert.equal(top("xbow"), "X-Bow");
  assert.equal(searchCards(CARDS, "zzzz").length, 0);
});

test("card data is sane", () => {
  const names = new Set();
  for (const c of CARDS) {
    assert.ok(!names.has(c.name), `duplicate ${c.name}`);
    names.add(c.name);
    if (c.name !== "Mirror") assert.ok(Number.isInteger(c.cost) && c.cost >= 1 && c.cost <= 10, c.name);
  }
});
