(() => {
  "use strict";
  const { cycleView, isInCycle, searchCards, DECK_SIZE } = window.Engine;

  // ---- Game rules (edit here if Supercell changes them) ----
  const RULES = {
    secondsPerElixir: 2.8, // at 1x
    maxElixir: 10,
    startElixir: 5,
    regularTime: 180, // seconds
    regularDoubleAt: 60, // 2x when this many seconds are left in regular time
    overtime: 120,
    overtimeTripleAt: 60, // 3x when this many seconds are left in overtime (2x before)
  };

  const $ = (id) => document.getElementById(id);
  const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const esc = (s) => String(s).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch]);
  const store = {
    get(key, fallback) {
      try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
    },
    set(key, value) {
      try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage unavailable */ }
    },
  };
  const KEY_COSTS = "crec-cost-overrides";
  const KEY_CUSTOM = "crec-custom-cards";

  // ---- Cards ----
  const costOverrides = store.get(KEY_COSTS, {});
  const customCards = store.get(KEY_CUSTOM, []);
  let CARDS = [];
  const byId = new Map();
  function loadCards() {
    CARDS = [...window.CARDS, ...customCards].map((c) => ({ ...c, id: c.id || slug(c.name) }));
    byId.clear();
    for (const c of CARDS) byId.set(c.id, c);
  }
  loadCards();

  // ---- State ----
  const S = {
    elixir: RULES.startElixir,
    rate: 1,
    running: false,
    overtime: false,
    timeLeft: RULES.regularTime,
    spent: 0,
    leaked: 0,
    plays: [], // { id, name, type, cost, before, time }
    last: performance.now(),
  };

  const lastPlay = () => S.plays[S.plays.length - 1];

  // Current cost of a card. Mirror costs the last played card + 1.
  function costOf(card) {
    if (!card) return null;
    if (card.id === "mirror") {
      const lp = lastPlay();
      return lp ? Math.min(RULES.maxElixir, lp.cost + 1) : null;
    }
    if (card.id && card.id in costOverrides) return costOverrides[card.id];
    return card.cost;
  }

  function fmtTime(t) {
    t = Math.max(0, Math.ceil(t));
    return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
  }

  let toastTimer;
  function toast(msg, warn = false) {
    const t = $("toast");
    t.textContent = msg;
    t.className = `toast show${warn ? " warn" : ""}`;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.className = "toast"), warn ? 5000 : 2500);
  }

  // ---- Actions ----
  function play(card) {
    const cost = costOf(card) ?? 0;
    const { deck } = cycleView(S.plays);
    const warns = [];
    if (isInCycle(S.plays, card.id)) {
      warns.push(`${card.name} should still be in their cycle. Was an earlier play logged wrong?`);
    }
    if (card.id && !deck.includes(card.id) && deck.length >= DECK_SIZE) {
      warns.push("That's a 9th different card. Check the log for a mistake.");
    }
    if (cost > S.elixir + 0.25) {
      warns.push(`They had at least ${cost} elixir but the counter showed ${S.elixir.toFixed(1)}, so it was behind.`);
    }

    S.plays.push({ id: card.id, name: card.name, type: card.type, cost, before: S.elixir, time: fmtTime(S.timeLeft) });
    S.elixir = Math.max(0, S.elixir - cost);
    S.spent += cost;

    const fresh = !S.running && !S.overtime && S.plays.length === 1 && S.timeLeft === RULES.regularTime;
    if (fresh) setRunning(true);

    if (warns.length) toast(warns.join(" "), true);
    else if (fresh) toast("Clock started. Press Space at the start of the next battle for exact timing.");
    renderLists();
  }

  function removePlay(i) {
    const [p] = S.plays.splice(i, 1);
    if (!p) return;
    S.elixir = Math.min(RULES.maxElixir, S.elixir + p.cost);
    S.spent -= p.cost;
    renderLists();
  }
  const undo = () => removePlay(S.plays.length - 1);

  function adjust(d) {
    S.elixir = Math.min(RULES.maxElixir, Math.max(0, Math.round(S.elixir) + d));
  }

  function setRunning(on) {
    S.running = on;
    S.last = performance.now();
  }
  function toggleRun() {
    if (!S.running && S.timeLeft <= 0) {
      toast(S.overtime ? "The match is over. Press Reset for a new one." : "Time's up. Press Overtime if it's a tie.");
      return;
    }
    setRunning(!S.running);
  }

  function setRate(r) {
    S.rate = r;
    document.querySelectorAll("#phase button").forEach((b) => b.classList.toggle("active", Number(b.dataset.rate) === r));
  }
  function autoRate() {
    if (!$("autoPhase").checked) return;
    const r = S.overtime
      ? (S.timeLeft <= RULES.overtimeTripleAt ? 3 : 2)
      : (S.timeLeft <= RULES.regularDoubleAt ? 2 : 1);
    if (r !== S.rate) setRate(r);
  }

  function startOvertime() {
    S.overtime = true;
    S.timeLeft = RULES.overtime;
    if ($("autoPhase").checked) autoRate();
    else setRate(2);
    setRunning(true);
  }

  function reset() {
    if (S.plays.length && !confirm("Clear this match and start a new one?")) return;
    Object.assign(S, {
      elixir: RULES.startElixir, running: false, overtime: false,
      timeLeft: RULES.regularTime, spent: 0, leaked: 0, plays: [],
    });
    setRate(1);
    renderLists();
  }

  function askCost(msg, def) {
    const v = prompt(msg, def ?? "");
    if (v == null || v.trim() === "") return null;
    const n = Number(v);
    if (!Number.isInteger(n) || n < 1 || n > 10) {
      toast("Elixir cost must be a whole number from 1 to 10.", true);
      return null;
    }
    return n;
  }

  function editCost(card) {
    if (card.id === "mirror") {
      toast("Mirror always costs the last card played + 1.");
      return;
    }
    const n = askCost(`Elixir cost of ${card.name}?`, costOf(card));
    if (n == null) return;
    if (n === card.cost) delete costOverrides[card.id];
    else costOverrides[card.id] = n;
    store.set(KEY_COSTS, costOverrides);
    renderLists();
  }

  // ---- Time ----
  function advance(dt) {
    S.timeLeft -= dt;
    autoRate();
    const gain = (dt * S.rate) / RULES.secondsPerElixir;
    const room = RULES.maxElixir - S.elixir;
    if (gain > room) S.leaked += gain - room;
    S.elixir = Math.min(RULES.maxElixir, S.elixir + gain);
    if (S.timeLeft <= 0) {
      S.timeLeft = 0;
      S.running = false;
    }
  }

  function tick(now) {
    if (S.running) {
      // Small steps so a phase change (1x -> 2x) mid-gap is counted correctly,
      // e.g. after the tab was in the background.
      let dt = Math.min((now - S.last) / 1000, 600);
      while (dt > 0 && S.running) {
        const step = Math.min(dt, 0.1);
        advance(step);
        dt -= step;
      }
    }
    S.last = now;
    updateLive();
    requestAnimationFrame(tick);
  }

  // ---- Rendering ----
  const el = (tag, cls, html) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  };

  function tile({ name, type = "unknown", cost, tag = "div", key, sub, cls = "" }) {
    const t = el(tag, `tile t-${type} ${cls}`);
    if (tag === "button") t.type = "button";
    t.innerHTML =
      (cost != null ? `<span class="cost">${cost}</span>` : "") +
      (key != null ? `<kbd>${key}</kbd>` : "") +
      `<span class="nm">${esc(name)}</span>` +
      (sub != null ? `<span class="sub">${esc(sub)}</span>` : "");
    return t;
  }

  // How to show a play (or a never-seen card when p is null).
  function showPlay(p) {
    if (!p) return { name: "?", type: "unknown", cost: null };
    if (!p.id) return { name: "?", type: "unknown", cost: p.cost };
    const card = byId.get(p.id);
    return { name: card ? card.name : p.name, type: p.type, cost: costOf(card) ?? p.cost };
  }

  const bar = $("bar");
  for (let i = 0; i < RULES.maxElixir; i++) {
    const seg = el("div", "seg");
    seg.append(document.createElement("i"));
    bar.append(seg);
  }

  // Rebuilt only when plays or costs change (not every frame, so clicks are never lost).
  function renderLists() {
    const v = cycleView(S.plays);

    const hand = $("hand");
    hand.replaceChildren();
    for (const id of v.hand) {
      const card = byId.get(id);
      const cost = costOf(card);
      const t = tile({ name: card.name, type: card.type, cost: cost ?? "?", sub: "" });
      if (cost != null) t.dataset.cost = cost;
      hand.append(t);
    }
    for (let i = 0; i < v.unknownInHand; i++) hand.append(tile({ name: "?", sub: "not seen yet" }));
    $("handHint").textContent = v.exact
      ? "exact"
      : v.hand.length > 4
        ? `4 of these ${v.hand.length} (an unknown card was logged)`
        : `${v.hand.length} of 4 known`;

    const queue = $("queue");
    queue.replaceChildren();
    v.queue.forEach((p, i) => {
      const t = tile({ ...showPlay(p), sub: i === 0 ? "back next" : `back in ${i + 1} plays` });
      if (i === 0) t.classList.add("next");
      queue.append(t);
    });

    const deck = $("deck");
    deck.replaceChildren();
    for (let i = 0; i < DECK_SIZE; i++) {
      const id = v.deck[i];
      if (!id) {
        const t = tile({ tag: "button", name: "+ new card", cls: "empty" });
        t.onclick = () => openPicker();
        deck.append(t);
        continue;
      }
      const card = byId.get(id);
      const inHand = v.hand.includes(id);
      const qi = v.queue.findIndex((p) => p && p.id === id);
      const where = inHand ? "in hand" : qi === 0 ? "back next" : qi > 0 ? `back in ${qi + 1}` : "";
      const t = tile({
        tag: "button", name: card.name, type: card.type, cost: costOf(card) ?? "?",
        key: i + 1, sub: where, cls: inHand ? "" : "cycling",
      });
      t.onclick = () => play(card);
      const edit = el("span", "edit", "✎");
      edit.title = "Change elixir cost";
      edit.onclick = (e) => { e.stopPropagation(); editCost(card); };
      t.append(edit);
      deck.append(t);
    }
    $("deckCount").textContent = `${v.deck.length}/${DECK_SIZE}`;

    const log = $("log");
    log.replaceChildren();
    for (let i = S.plays.length - 1; i >= 0; i--) {
      const p = S.plays[i];
      const li = el("li", null,
        `<span>${p.time}</span><span class="lc">${esc(p.name)} <b>${p.cost}</b></span><span>had ${p.before.toFixed(1)}</span>`);
      const x = el("button", "x", "×");
      x.title = "Remove this play";
      x.onclick = () => removePlay(i);
      li.append(x);
      log.append(li);
    }
    $("cards").textContent = S.plays.length;
    updateLive();
  }

  // Cheap updates, every frame.
  function updateLive() {
    const e = S.elixir;
    const whole = Math.floor(e + 1e-9);
    const frac = Math.floor((e - whole) * 10 + 1e-9);
    $("count").innerHTML = `${whole}<span class="frac">.${frac}</span>`;

    for (let i = 0; i < RULES.maxElixir; i++) {
      bar.children[i].firstChild.style.width = `${Math.min(1, Math.max(0, e - i)) * 100}%`;
    }
    const leaking = S.running && e >= RULES.maxElixir;
    bar.classList.toggle("leaking", leaking);

    const st = $("status");
    st.classList.toggle("leak", leaking);
    if (leaking) st.textContent = "Full: they're wasting elixir!";
    else if (S.running) st.textContent = `Next elixir in ${(((1 - (e % 1)) * RULES.secondsPerElixir) / S.rate).toFixed(1)}s`;
    else if (S.timeLeft <= 0) st.textContent = S.overtime ? "Match over" : "Time's up. Overtime?";
    else if (S.plays.length || S.timeLeft < RULES.regularTime || S.overtime) st.textContent = "Paused";
    else st.textContent = "Press Start (Space) when the battle begins";

    for (const t of document.querySelectorAll("#hand .tile[data-cost]")) {
      const cost = Number(t.dataset.cost);
      const ok = cost <= e + 1e-9;
      t.classList.toggle("ok", ok);
      t.querySelector(".sub").textContent = ok
        ? "can play now"
        : S.running
          ? `in ${(((cost - e) * RULES.secondsPerElixir) / S.rate).toFixed(1)}s`
          : `needs ${(cost - e).toFixed(1)} more`;
    }

    $("timer").textContent = fmtTime(S.timeLeft);
    $("periodLabel").textContent = S.overtime ? "Overtime" : "Regular time";
    const sb = $("startBtn");
    sb.textContent = S.running ? "Pause" : "Start";
    sb.classList.toggle("running", S.running);
    $("spent").textContent = S.spent;
    $("leaked").textContent = S.leaked.toFixed(1);
  }

  // ---- Card picker ----
  const dlg = $("picker");
  const q = $("q");
  const results = $("results");
  let current = [];
  let sel = 0;

  function openPicker(prefill = "") {
    q.value = prefill;
    refreshResults();
    if (!dlg.open) dlg.showModal();
    q.focus();
    q.setSelectionRange(q.value.length, q.value.length);
  }

  function refreshResults() {
    const query = q.value.trim();
    current = [];
    if (/^\d+$/.test(query)) {
      const n = Number(query);
      if (n >= 1 && n <= 10) current.push({ id: null, name: `Unknown ${n}-elixir card`, type: "unknown", cost: n });
    }
    current.push(...searchCards(CARDS, query));
    if (query && !/^\d+$/.test(query) && current.length === 0) current.push({ custom: true, name: query });
    sel = 0;
    drawResults();
  }

  function drawResults() {
    results.replaceChildren();
    current.forEach((c, i) => {
      const li = el("li", i === sel ? "sel" : "");
      const cost = c.custom ? "+" : costOf(c) ?? "?";
      const label = c.custom ? `Add custom card “${esc(c.name)}”` : esc(c.name);
      li.innerHTML = `<span class="rc t-${c.custom ? "unknown" : c.type}">${cost}</span><span>${label}</span><small>${c.custom ? "" : c.type}</small>`;
      li.onclick = () => choose(c);
      results.append(li);
    });
    results.children[sel]?.scrollIntoView({ block: "nearest" });
  }

  function choose(c) {
    if (!c) return;
    if (c.custom) {
      const cost = askCost(`Elixir cost of “${c.name}”?`);
      if (cost == null) return;
      const id = "custom-" + slug(c.name);
      if (!byId.has(id)) {
        customCards.push({ id, name: c.name, cost, type: "troop" });
        store.set(KEY_CUSTOM, customCards);
        loadCards();
      }
      dlg.close();
      play(byId.get(id));
      return;
    }
    dlg.close();
    play(c);
  }

  q.addEventListener("input", refreshResults);
  q.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowDown") { sel = Math.min(current.length - 1, sel + 1); drawResults(); ev.preventDefault(); }
    else if (ev.key === "ArrowUp") { sel = Math.max(0, sel - 1); drawResults(); ev.preventDefault(); }
    else if (ev.key === "Enter") { ev.preventDefault(); choose(current[sel]); }
  });
  dlg.addEventListener("click", (ev) => { if (ev.target === dlg) dlg.close(); });

  // ---- Wiring ----
  $("startBtn").onclick = toggleRun;
  $("otBtn").onclick = startOvertime;
  $("resetBtn").onclick = reset;
  $("undoBtn").onclick = undo;
  $("newBtn").onclick = () => openPicker();
  $("plusBtn").onclick = () => adjust(1);
  $("minusBtn").onclick = () => adjust(-1);
  $("autoPhase").onchange = autoRate;
  document.querySelectorAll("#phase button").forEach((b) =>
    b.addEventListener("click", () => {
      $("autoPhase").checked = false;
      setRate(Number(b.dataset.rate));
    }));

  $("timerBox").onclick = () => {
    const v = prompt("Time left on the game clock (m:ss):", fmtTime(S.timeLeft));
    if (v == null) return;
    const m = /^\s*(\d+)(?::(\d{1,2}))?\s*$/.exec(v);
    if (!m) return toast("Use m:ss, like 1:45.", true);
    S.timeLeft = m[2] != null ? Number(m[1]) * 60 + Number(m[2]) : Number(m[1]);
    autoRate();
  };
  $("count").onclick = () => {
    const v = prompt("Set their elixir (0–10):", Math.round(S.elixir));
    if (v == null) return;
    const n = Number(v);
    if (Number.isNaN(n) || n < 0 || n > 10) return toast("Elixir must be 0 to 10.", true);
    S.elixir = n;
  };

  document.addEventListener("keydown", (ev) => {
    if (dlg.open || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const k = ev.key;
    if (k >= "1" && k <= "8") {
      const id = cycleView(S.plays).deck[Number(k) - 1];
      if (id) play(byId.get(id));
      else openPicker();
    } else if (/^[a-z]$/i.test(k)) {
      ev.preventDefault();
      openPicker(k);
    } else if (k === "/") {
      ev.preventDefault();
      openPicker();
    } else if (k === " ") {
      ev.preventDefault();
      document.activeElement?.blur();
      toggleRun();
    } else if (k === "Backspace" || k === "Delete") {
      ev.preventDefault();
      undo();
    } else if (k === "+" || k === "=") adjust(1);
    else if (k === "-" || k === "_") adjust(-1);
  });

  renderLists();
  requestAnimationFrame(tick);
})();
