const test = require("node:test");
const assert = require("node:assert/strict");
const { makeClient, findByName, findByTag, cleanTag, FetchError } = require("../deckfetch.js");
const { cycleView } = require("../engine.js");

const deck = (...names) => names.map((name) => ({ name, elixirCost: 3, level: 11 }));

// A fake API server with the official response shapes.
function fakeApi(routes) {
  const calls = [];
  const transport = async (url, key) => {
    calls.push({ url, key });
    const path = url.replace(/^https:\/\/[^/]+\/v1/, "");
    if (!(path in routes)) return { status: 404, body: JSON.stringify({ reason: "notFound" }) };
    const r = routes[path];
    return typeof r === "number" ? { status: r, body: JSON.stringify({ reason: r === 403 ? "accessDenied.invalidIp" : "x" }) } : { status: 200, body: JSON.stringify(r) };
  };
  return { get: makeClient({ base: "https://proxy.example/v1/", key: "KEY", transport }), calls };
}

const HOG = deck("Hog Rider", "The Log", "Musketeer", "Ice Spirit", "Skeletons", "Cannon", "Fireball", "Ice Golem");

test("finds a player by name + clan", async () => {
  const { get, calls } = fakeApi({
    "/clans?name=royal%20kings&limit=50": { items: [{ tag: "#AAA", name: "Royal Kings" }, { tag: "#BBB", name: "Royal Kings 2" }] },
    "/clans/%23AAA/members": { items: [{ tag: "#P1", name: "Bob" }, { tag: "#P2", name: "Alice" }] },
    "/players/%23P2": { tag: "#P2", name: "Alice", trophies: 7000, clan: { name: "Royal Kings" }, currentDeck: HOG },
  });
  const [p, ...rest] = await findByName(get, " alice ", "royal kings");
  assert.equal(rest.length, 0);
  assert.equal(p.name, "Alice");
  assert.equal(p.clan, "Royal Kings");
  assert.equal(p.deck.length, 8);
  assert.deepEqual(p.deck[0], { name: "Hog Rider", cost: 3 });
  // Only the exact-name clan was searched, and the key was sent.
  assert.ok(!calls.some((c) => c.url.includes("%23BBB")));
  assert.ok(calls.every((c) => c.key === "KEY"));
});

test("returns every player with that name across same-named clans", async () => {
  const { get } = fakeApi({
    "/clans?name=Legends&limit=50": { items: [{ tag: "#C1", name: "Legends" }, { tag: "#C2", name: "LEGENDS" }] },
    "/clans/%23C1/members": { items: [{ tag: "#X1", name: "Max" }] },
    "/clans/%23C2/members": { items: [{ tag: "#X2", name: "max" }] },
    "/players/%23X1": { tag: "#X1", name: "Max", currentDeck: HOG },
    "/players/%23X2": { tag: "#X2", name: "max", currentDeck: HOG },
  });
  const players = await findByName(get, "Max", "Legends");
  assert.deepEqual(players.map((p) => p.tag), ["#X1", "#X2"]);
});

test("explains a missing player and a short clan name", async () => {
  const { get } = fakeApi({
    "/clans?name=Royal%20Kings&limit=50": { items: [{ tag: "#AAA", name: "Royal Kings" }] },
    "/clans/%23AAA/members": { items: [{ tag: "#P1", name: "Bob" }] },
  });
  await assert.rejects(findByName(get, "Zed", "Royal Kings"), /No "Zed" found/);
  await assert.rejects(findByName(get, "Zed", "RK"), /at least 3 letters/);
  await assert.rejects(findByName(get, "", "Royal Kings"), /Enter the opponent's name/);
});

test("finds by tag, fixing a typed letter O", async () => {
  const { get } = fakeApi({ "/players/%232PYL0Q": { tag: "#2PYL0Q", name: "T", currentDeck: HOG } });
  const [p] = await findByTag(get, "#2pylOq");
  assert.equal(p.tag, "#2PYL0Q");
  assert.equal(cleanTag(" #abc "), "ABC");
  await assert.rejects(findByTag(get, "#ZZZZ"), /doesn't look like a player tag/);
  await assert.rejects(findByTag(get, "#2222"), /No player with tag #2222/);
});

test("turns API errors into plain messages", async () => {
  const { get } = fakeApi({ "/players/%23222": 403 });
  await assert.rejects(findByTag(get, "222"), (e) => e instanceof FetchError && /IP address/.test(e.message));
  const noKey = makeClient({ key: "", transport: async () => ({ status: 200, body: "{}" }) });
  await assert.rejects(noKey("/cards"), /API key/);
});

test("a fetched deck counts as known cards before they're played", () => {
  const preset = ["a", "b", "c", "d", "e", "f", "g", "h"];
  const P = (...ids) => ids.map((id) => ({ id, cost: 3 }));
  let v = cycleView(P("a", "b"), preset);
  assert.equal(v.deck.length, 8);
  assert.equal(v.exact, false); // 2 of the 6 left are still in the starting queue
  assert.deepEqual(v.hand, ["c", "d", "e", "f", "g", "h"]);
  v = cycleView(P("a", "b", "c", "d"), preset);
  assert.equal(v.exact, true);
  assert.deepEqual(v.hand, ["e", "f", "g", "h"]);
});
