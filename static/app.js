/* PCSO Lotto Analyzer - front end (no external libraries, works offline) */
const GAME_COLORS = { "6-58": "#6a4ce2", "6-55": "#f47230", "6-49": "#00b894", "6-45": "#257de0", "6-42": "#e24d8b" };
const state = { summary: null, game: localStorage.getItem("game") || "6-58", strategy: "pattern",
  count: 5, seed: 0, data: null, picks: [], boardMetric: "count" };

const $ = (s) => document.querySelector(s);
const fmtInt = (n) => Number(n).toLocaleString("en-US");
const fmtPHP = (n) => n == null ? "—" : "₱" + Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 });
const pad = (n) => String(n).padStart(2, "0");
const fmtDate = (iso) => iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "—";
const dow = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-US", { weekday: "short" });
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function api(url, opts) {
  const r = await fetch(url, opts);
  const j = await r.json().catch(() => ({ error: "Server error" }));
  if (!r.ok) throw Object.assign(new Error(j.error || "Request failed"), { body: j, status: r.status });
  return j;
}
function toast(msg, bad) {
  const t = $("#toast"); t.textContent = msg; t.className = "toast show" + (bad ? " bad" : "");
  clearTimeout(t._h); t._h = setTimeout(() => (t.className = "toast"), 3200);
}

/* ---------- tooltip ---------- */
const tip = $("#tip");
function showTip(e, html) { tip.innerHTML = html; tip.style.opacity = 1; moveTip(e); }
function moveTip(e) {
  const w = tip.offsetWidth, h = tip.offsetHeight;
  let x = e.clientX + 14, y = e.clientY - h - 10;
  if (x + w > innerWidth - 8) x = e.clientX - w - 14;
  if (y < 8) y = e.clientY + 16;
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
function hideTip() { tip.style.opacity = 0; }
document.addEventListener("mouseover", (e) => {
  const el = e.target.closest("[data-tip]"); if (el) showTip(e, el.dataset.tip);
});
document.addEventListener("mousemove", (e) => { if (e.target.closest("[data-tip]")) moveTip(e); });
document.addEventListener("mouseout", (e) => { if (e.target.closest("[data-tip]")) hideTip(); });

/* ---------- color helpers ---------- */
function hex2rgb(h) { h = h.replace("#", ""); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); }
function mix(a, b, t) { const A = hex2rgb(a), B = hex2rgb(b); return "#" + A.map((v, i) => Math.round(v + (B[i] - v) * t).toString(16).padStart(2, "0")).join(""); }
function diverge(t) { // t in [-1, 1]
  t = Math.max(-1, Math.min(1, t));
  const cold = css("--cold"), cold2 = css("--cold-2"), mid = css("--mid"), hot2 = css("--hot-2"), hot = css("--hot");
  if (t < 0) return -t < 0.5 ? mix(mid, cold2, -t * 2) : mix(cold2, cold, (-t - 0.5) * 2);
  return t < 0.5 ? mix(mid, hot2, t * 2) : mix(hot2, hot, (t - 0.5) * 2);
}
function inkFor(bg) { const [r, g, b] = hex2rgb(bg); return (0.299 * r + 0.587 * g + 0.114 * b) > 150 ? "#191919" : "#ffffff"; }

/* ---------- balls ---------- */
function ball(n, cls = "", marks = []) {
  const mk = marks.length ? `<span class="mk">${marks.map((m) => m === "hot" ? '<span class="tag hot">H</span>' : '<span class="tag due">D</span>').join("")}</span>` : "";
  return `<span class="ball ${cls}">${pad(n)}${mk}</span>`;
}

/* ---------- init ---------- */
async function loadSummary() {
  state.summary = await api("/api/summary");
  const s = state.summary;
  $("#fileInfo").textContent = s.file ? `Database: ${s.file} · saved ${s.modified}` : "No Excel file yet. Click “Upload Excel” to start.";
  if (!s.games[state.game]) state.game = "6-58";
  renderTabs();
}
function renderTabs() {
  const s = state.summary;
  $("#tabs").innerHTML = Object.entries(s.games).map(([k, g]) =>
    `<button class="tab ${k === state.game ? "on" : ""}" data-k="${k}" style="--game:${GAME_COLORS[k]}">
      <span class="dot" style="background:${GAME_COLORS[k]}"></span>${g.name}
      <small>${g.draws ? fmtInt(g.draws) + (g.draws === 1 ? " draw" : " draws") : g.draws === 0 ? "no data yet" : ""}</small></button>`).join("");
  document.querySelectorAll(".tab").forEach((b) => b.onclick = () => selectGame(b.dataset.k));
}
async function selectGame(k) {
  state.game = k; state.seed = 0; localStorage.setItem("game", k);
  document.documentElement.style.setProperty("--game", GAME_COLORS[k]);
  renderTabs();
  $("#bt").innerHTML = "";
  await loadGame();
}
function showEmpty(msg) {
  state.data = null;
  $("#emptyState").innerHTML = msg;
  $("#main").classList.add("nodata");
}
async function loadGame() {
  if (!state.summary.file) { showEmpty("Upload your Excel file to begin. Click <b>⇪ Upload Excel</b> at the top."); return; }
  try {
    state.data = await api(`/api/game/${state.game}`);
  } catch (e) {
    if (e.body && e.body.not_enough) showEmpty(esc(e.message) + "<br><br>Use <b>＋ Add result</b> to enter results, or add them to the Excel sheet and upload it again.");
    else toast(e.message, true);
    return;
  }
  $("#main").classList.remove("nodata");
  renderAll();
  loadPicks();
  loadPatterns();
}

/* ---------- render ---------- */
function renderAll() {
  const { stats: st, game: g, recent } = state.data;
  // tiles
  const chi = st.chi_square;
  const fair = chi.p >= 0.05;
  $("#tiles").innerHTML = `
    <div class="tile"><div class="k">Draws analyzed</div><div class="v">${fmtInt(st.draws)}</div>
      <div class="d">${fmtDate(st.first_date)} – ${fmtDate(st.last_date)}</div></div>
    <div class="tile"><div class="k">Latest result · ${fmtDate(st.last_date)}</div>
      <div class="balls" style="margin-top:6px">${st.last_numbers.map((n) => ball(n, "sm")).join("")}</div></div>
    <div class="tile"><div class="k">Jackpot odds per ticket</div><div class="v">1 in ${fmtInt(st.odds_jackpot)}</div>
      <div class="d">Same for every combination</div></div>
    <div class="tile" data-tip="Chi-square ${chi.stat} with ${chi.df} degrees of freedom, p = ${chi.p}. A p-value above 0.05 means the counts look like a fair random draw.">
      <div class="k">Randomness test (chi-square)</div><div class="v">${fair ? "Looks random" : "Unusual"}</div>
      <div class="d">p = ${chi.p} ${fair ? "· no number is truly favored" : "· some counts are far from expected"}</div></div>`;

  renderBoard();
  // lists
  const info = Object.fromEntries(st.per_number.map((x) => [x.n, x]));
  const list = (title, arr, f) => `<div class="list"><h3>${title}</h3><div class="balls">${arr.map((n) =>
    `<span data-tip="${esc(f(info[n]))}">${ball(n)}</span>`).join("")}</div></div>`;
  $("#lists").innerHTML =
    list("Hot (most drawn, last 30 draws)", st.hot, (x) => `<b>${pad(x.n)}</b>: ${x.recent} times in last 30 draws (expected ${(30 * 6 / g.max).toFixed(1)})`) +
    list("Cold (least drawn, last 30 draws)", st.cold, (x) => `<b>${pad(x.n)}</b>: ${x.recent} times in last 30 draws`) +
    list("Overdue (longest gap vs. usual)", st.overdue, (x) => `<b>${pad(x.n)}</b>: not drawn for ${x.current_gap} draws (usual gap ${x.avg_gap})`) +
    list("Most drawn overall", st.most_drawn, (x) => `<b>${pad(x.n)}</b>: ${x.count} times (expected ${st.expected_count})`) +
    list("Least drawn overall", st.least_drawn, (x) => `<b>${pad(x.n)}</b>: ${x.count} times (expected ${st.expected_count})`);

  // frequency chart
  $("#freqDesc").textContent = `Each number is expected about ${st.expected_count} times in ${fmtInt(st.draws)} draws (dashed line). Hover a bar for details.`;
  barChart("#freqChart", st.per_number.map((x) => ({
    label: pad(x.n), value: x.count, color: diverge(x.z / 2.5),
    tip: `<b>${pad(x.n)}</b><br>Drawn ${x.count} times (expected ${st.expected_count})<br>Last 30 draws: ${x.recent}<br>Current gap: ${x.current_gap} draws · usual ${x.avg_gap}<br>Last seen: ${fmtDate(x.last_date)}`,
  })), { ref: st.expected_count, height: 220, labelEvery: g.max > 50 ? 2 : 1 });

  // odd/even, low/high
  const half = Math.floor(g.max / 2);
  $("#lowDesc").textContent = `Low = 1 to ${half}, high = ${half + 1} to ${g.max}.`;
  groupedChart("#oddChart", st.odd_even.map((r) => ({ label: `${r.k}–${6 - r.k}`, a: r.observed_pct, b: r.theory_pct, tip: `<b>${r.label}</b><br>Actual: ${r.observed_pct}% (${r.observed} draws)<br>Math says: ${r.theory_pct}%` })));
  groupedChart("#lowChart", st.low_high.map((r) => ({ label: `${r.k}–${6 - r.k}`, a: r.observed_pct, b: r.theory_pct, tip: `<b>${r.label}</b><br>Actual: ${r.observed_pct}% (${r.observed} draws)<br>Math says: ${r.theory_pct}%` })));

  // sums
  const S = st.sums;
  $("#sumDesc").textContent = `Common range ${S.sweet_from}–${S.sweet_to} (shaded) holds ${S.in_sweet_pct}% of draws. Average sum ${S.mean}; math says ${S.theory_mean}.`;
  barChart("#sumChart", S.bins.map((b) => {
    const inSweet = b.to >= S.sweet_from && b.from <= S.sweet_to;
    return { label: String(b.from), value: b.count, color: inSweet ? css("--s1") : css("--cold-2"),
      tip: `<b>Sum ${b.from}–${b.to}</b><br>${b.count} draws${inSweet ? "<br>Inside common range" : ""}` };
  }), { height: 200, labelEvery: 2 });

  // pairs
  $("#pairDesc").textContent = `A given pair is expected about ${st.pair_expected} times. Hover for counts.`;
  const maxP = Math.max(...st.top_pairs.map((p) => p.count), 1);
  $("#pairs").innerHTML = st.top_pairs.slice(0, 14).map((p) => `<div class="prow" data-tip="<b>${pad(p.pair[0])} & ${pad(p.pair[1])}</b><br>Drawn together ${p.count} times (expected ${st.pair_expected})">
      ${ball(p.pair[0], "sm")}${ball(p.pair[1], "sm")}
      <div class="minibar" style="width:${(p.count / maxP) * 60}px"></div><span class="cnt">${p.count}×</span></div>`).join("") +
    (st.top_trios.length ? `<div style="grid-column:1/-1;margin-top:8px" class="muted small">Trios seen more than once: ${st.top_trios.slice(0, 5).map((t) => t.trio.map(pad).join("-") + ` (${t.count}×)`).join(", ")}</div>` : "");

  $("#repeat").innerHTML = `<p class="muted small">How many numbers carried over from the draw before.</p><table class="kv">${st.repeat_prev.map((r) =>
    `<tr><td>${r.k} repeated</td><td>${r.pct}% <span class="muted">(math ${r.theory_pct}%)</span></td></tr>`).join("")}</table>`;
  $("#consec").innerHTML = `<p class="muted small">Draws with back-to-back numbers like 14-15.</p><table class="kv">${st.consecutive.map((r) =>
    `<tr><td>${r.k === 0 ? "None" : r.k + " pair" + (r.k > 1 ? "s" : "")}</td><td>${r.pct}% <span class="muted">(${r.count})</span></td></tr>`).join("")}</table>`;
  $("#decades").innerHTML = `<p class="muted small">Total times drawn, by number group.</p><table class="kv">${st.decades.map((d) =>
    `<tr><td>${d.label}</td><td>${d.count} <span class="muted">(expected ${d.expected})</span></td></tr>`).join("")}</table>`;

  // recent
  $("#recent").innerHTML = `<thead><tr><th>Date</th><th>Numbers (as drawn)</th><th>Jackpot</th><th>Winners</th><th></th></tr></thead><tbody>${
    recent.map((r) => `<tr><td>${dow(r.date)}, ${fmtDate(r.date)}</td><td><div class="balls">${r.numbers.map((n) => ball(n, "sm")).join("")}</div></td>
      <td>${fmtPHP(r.jackpot)}</td><td>${r.winners ?? "—"}</td>
      <td><button class="del" title="Delete this row from Excel" data-row="${r.row}" data-date="${r.date}">✕</button></td></tr>`).join("")}</tbody>`;
  document.querySelectorAll(".del").forEach((b) => b.onclick = () => deleteRow(+b.dataset.row, b.dataset.date));
}

function renderBoard() {
  const { stats: st } = state.data;
  const m = state.boardMetric;
  const desc = { count: "Color shows all-time count against expected.", recent: "Color shows the last 30 draws against expected.", overdue: "Color shows the current gap against each number's usual gap." };
  $("#boardDesc").textContent = desc[m] + " Hover for details.";
  $("#board").innerHTML = st.per_number.map((x) => {
    const t = m === "count" ? x.z / 2.5 : m === "recent" ? (x.recent_ratio - 1) / 1.5 : Math.log2(Math.max(x.overdue, 0.05)) / 2;
    const bg = diverge(t);
    return `<div class="cell" style="background:${bg};color:${inkFor(bg)}" data-tip="<b>${pad(x.n)}</b><br>All-time: ${x.count} (expected ${st.expected_count})<br>Last 30 draws: ${x.recent}<br>Gap now: ${x.current_gap} · usual ${x.avg_gap} · longest ${x.max_gap}">${pad(x.n)}</div>`;
  }).join("");
  const lbl = { count: ["Drawn less", "Drawn more"], recent: ["Cold", "Hot"], overdue: ["Seen recently", "Overdue"] }[m];
  $("#boardLegend").innerHTML = `<span>${lbl[0]}</span><div class="bar" style="background:linear-gradient(90deg,${css("--cold")},${css("--cold-2")},${css("--mid")},${css("--hot-2")},${css("--hot")})"></div><span>${lbl[1]}</span>`;
}

/* ---------- SVG charts ---------- */
function niceMax(v) { const p = Math.pow(10, Math.floor(Math.log10(v || 1))); const m = Math.ceil(v / p * 2) / 2 * p; return m >= 4 ? Math.ceil(m / 4) * 4 : m; }
function barChart(sel, items, { ref = null, height = 200, labelEvery = 1 } = {}) {
  const el = $(sel), W = Math.max(el.clientWidth, 300), H = height, L = 30, R = 6, T = 10, B = 22;
  const max = niceMax(Math.max(...items.map((d) => d.value), ref || 0) * 1.05);
  const n = items.length, step = (W - L - R) / n, bw = Math.max(2, step - 2);
  const y = (v) => T + (H - T - B) * (1 - v / max);
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img">`;
  for (let i = 0; i <= 4; i++) { const v = max * i / 4, yy = y(v); s += `<line class="gridl" x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}"/><text x="${L - 6}" y="${yy + 3.5}" text-anchor="end">${Math.round(v)}</text>`; }
  items.forEach((d, i) => {
    const x = L + i * step + (step - bw) / 2, yy = y(d.value), h = Math.max(0, H - B - yy), r = Math.min(3, bw / 2, h);
    s += `<g class="m" data-tip="${esc(d.tip)}"><rect class="hit" x="${L + i * step}" y="${T}" width="${step}" height="${H - T - B}"/>` +
      (h > 0 ? `<path class="mark" fill="${d.color}" d="M${x},${H - B} V${yy + r} Q${x},${yy} ${x + r},${yy} H${x + bw - r} Q${x + bw},${yy} ${x + bw},${yy + r} V${H - B} Z"/>` : "") + `</g>`;
    if (i % labelEvery === 0) s += `<text x="${x + bw / 2}" y="${H - 6}" text-anchor="middle">${d.label}</text>`;
  });
  if (ref != null) s += `<line class="ref" x1="${L}" x2="${W - R}" y1="${y(ref)}" y2="${y(ref)}"/><text x="${W - R}" y="${y(ref) - 4}" text-anchor="end">expected ${ref}</text>`;
  el.innerHTML = s + "</svg>";
}
function groupedChart(sel, items, height = 200) {
  const el = $(sel), W = Math.max(el.clientWidth, 300), H = height, L = 34, R = 6, T = 10, B = 22;
  const max = niceMax(Math.max(...items.flatMap((d) => [d.a, d.b])) * 1.08);
  const n = items.length, step = (W - L - R) / n, bw = Math.min(26, (step - 10) / 2);
  const y = (v) => T + (H - T - B) * (1 - v / max);
  const bar = (x, v, c) => { const yy = y(v), h = H - B - yy, r = Math.min(3, h); return h > 0 ? `<path class="mark" fill="${c}" d="M${x},${H - B} V${yy + r} Q${x},${yy} ${x + r},${yy} H${x + bw - r} Q${x + bw},${yy} ${x + bw},${yy + r} V${H - B} Z"/>` : ""; };
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img">`;
  for (let i = 0; i <= 4; i++) { const v = max * i / 4, yy = y(v); s += `<line class="gridl" x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}"/><text x="${L - 6}" y="${yy + 3.5}" text-anchor="end">${Math.round(v)}%</text>`; }
  items.forEach((d, i) => {
    const cx = L + i * step + step / 2;
    s += `<g class="m" data-tip="${esc(d.tip)}"><rect class="hit" x="${L + i * step}" y="${T}" width="${step}" height="${H - T - B}"/>${bar(cx - bw - 1, d.a, css("--s1"))}${bar(cx + 1, d.b, css("--s2"))}</g>`;
    s += `<text x="${cx}" y="${H - 6}" text-anchor="middle">${d.label}</text>`;
  });
  el.innerHTML = s + "</svg>";
}

/* ---------- picks ---------- */
async function loadPicks() {
  $("#picks").innerHTML = `<div class="muted">Crunching combinations…</div>`;
  try {
    const r = await api(`/api/picks/${state.game}?strategy=${state.strategy}&count=${state.count}&seed=${state.seed}`);
    state.picks = r.picks;
    $("#stratSeg").innerHTML = Object.entries(r.strategies).map(([k, v]) => `<button data-s="${k}" class="${k === state.strategy ? "on" : ""}">${v.label}</button>`).join("");
    document.querySelectorAll("#stratSeg button").forEach((b) => b.onclick = () => { state.strategy = b.dataset.s; state.seed = 0; loadPicks(); });
    $("#stratDesc").textContent = r.strategies[state.strategy].desc;
    const half = Math.floor(state.data.game.max / 2);
    $("#picks").innerHTML = r.picks.map((p, i) => `<div class="pick">
      <div class="rank">#${i + 1}</div>
      <div class="balls">${p.numbers.map((n) => `<span data-tip="<b>${pad(n)}</b><br>Drawn ${p.detail[n].count} times<br>Gap now: ${p.detail[n].gap} draws">${ball(n, "big", p.tags[n])}</span>`).join("")}</div>
      <div class="meta"><span>Sum <b>${p.sum}</b></span><span>Odd/even <b>${p.odd}–${6 - p.odd}</b></span>
        <span>Low/high <b>${p.low}–${6 - p.low}</b></span><span>Past pairs <b>${p.pair_hits}</b></span>
        ${state.strategy !== "random" ? `<span data-tip="Higher means the numbers lean more toward the chosen strategy. It is not a win probability.">Score <b>${p.score}</b></span>` : ""}</div>
      <button class="btn copy1" data-i="${i}">Copy</button></div>`).join("") || `<div class="muted">No combinations found.</div>`;
    document.querySelectorAll(".copy1").forEach((b) => b.onclick = () => copyText(state.picks[+b.dataset.i].numbers.map(pad).join("-")));
  } catch (e) { $("#picks").innerHTML = `<div class="err">${esc(e.message)}</div>`; }
}
function copyText(t) {
  (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(() => toast("Copied: " + t.split("\n")[0] + (t.includes("\n") ? " …" : "")))
    .catch(() => { prompt("Copy these numbers:", t); });
}
$("#reshuffle").onclick = () => { state.seed++; loadPicks(); };
$("#countSel").onchange = (e) => { state.count = +e.target.value; loadPicks(); };
$("#copyPicks").onclick = () => copyText(`${state.data.game.name} – suggested combinations\n` + state.picks.map((p, i) => `${i + 1}. ${p.numbers.map(pad).join("-")}`).join("\n"));
document.querySelectorAll("#boardSeg button").forEach((b) => b.onclick = () => {
  state.boardMetric = b.dataset.m;
  document.querySelectorAll("#boardSeg button").forEach((x) => x.classList.toggle("on", x === b));
  renderBoard();
});

/* ---------- pattern finder ---------- */
async function loadPatterns() {
  const game = state.game;
  $("#pat").innerHTML = `<div class="muted">Looking for patterns…</div>`;
  try {
    const r = await api(`/api/patterns/${game}`);
    if (game !== state.game) return;
    const best = Math.max(...r.methods.map((m) => m.avg_hits), r.chance);
    $("#pat").innerHTML = `
      <div class="balls" style="margin-bottom:6px">${r.top10.map((x, i) => `<span data-tip="<b>#${i + 1}: ${pad(x.n)}</b><br>Pattern score ${x.score} (2.0 is average)<br>Drawn ${x.count} times (expected ${r.expected_count})<br>Last 30 draws: ${x.recent}<br>Draws since seen: ${x.gap}">${ball(x.n)}</span>`).join("")}</div>
      <p class="muted small">Hover a number for its score. The <b>Pattern</b> strategy above builds its combinations from these numbers.</p>
      <h3 style="margin-top:14px">Did any pattern beat chance?</h3>
      <p class="muted small">Average numbers matched per draw by each method's top 10, over ${r.draws_tested} past draws. Pure chance gives <b>${r.chance}</b>; differences under ±${r.noise} are just luck.</p>
      <table class="kv">${r.methods.map((m) => `<tr><td>${esc(m.label)}</td><td><div class="minibar" style="display:inline-block;width:${(m.avg_hits / best) * 120}px;vertical-align:middle"></div>
        <b>${m.avg_hits}</b> <span class="muted">(${m.vs_chance_pct >= 0 ? "+" : ""}${m.vs_chance_pct}% vs chance${m.beats_chance ? ", above noise" : ""})</span></td></tr>`).join("")}</table>
      <div class="muted" style="margin-top:10px">${r.any_beats
        ? "One method came out above the noise level in this sample. With several methods tested, one can do this by luck, so treat it with care."
        : "Verdict: no pattern beat chance. The draws behave like a fair random draw, so these numbers are as likely as any others."}</div>`;
  } catch (e) { $("#pat").innerHTML = `<div class="err">${esc(e.message)}</div>`; }
}

/* ---------- backtest ---------- */
$("#btBtn").onclick = async () => {
  const btn = $("#btBtn"); btn.disabled = true; btn.textContent = "Running…";
  $("#bt").innerHTML = `<div class="muted">Replaying draws, this takes a few seconds…</div>`;
  try {
    const r = await api(`/api/backtest/${state.game}?strategy=${state.strategy}`);
    const better = r.avg_matches > r.random_expected;
    $("#bt").innerHTML = `<div class="bt-grid">
      <div><div class="muted small">Strategy “${esc(r.strategy)}”, ${r.tickets} tickets over ${r.draws_tested} draws</div>
        <div class="bt-big">${r.avg_matches} <span class="muted" style="font-size:15px;font-weight:600">matches per ticket</span></div>
        <div class="muted">Random tickets average <b>${r.random_expected}</b>. ${better ? "Slightly above, which is normal luck for a sample this small." : "At or below random, as expected."}</div></div>
      <div><div class="legend" style="margin-bottom:4px"><span class="sw" style="background:var(--s1)"></span>These picks <span class="sw" style="background:var(--s2)"></span>Any random ticket</div><div id="btChart" class="chart"></div></div></div>`;
    groupedChart("#btChart", r.hist.filter((h) => h.k <= 4).map((h) => ({ label: `${h.k} match${h.k === 1 ? "" : "es"}`, a: h.pct, b: h.theory_pct,
      tip: `<b>${h.k} matched</b><br>These picks: ${h.pct}% (${h.count} tickets)<br>Random: ${h.theory_pct}%` })), 170);
  } catch (e) { $("#bt").innerHTML = `<div class="err">${esc(e.message)}</div>`; }
  btn.disabled = false; btn.textContent = "Run test";
};

/* ---------- add result ---------- */
const addDlg = $("#addDlg");
function buildNumInputs() {
  $("#fNums").innerHTML = Array.from({ length: 6 }, (_, i) => `<input type="number" min="1" inputmode="numeric" aria-label="Number ${i + 1}" data-i="${i}">`).join("");
  const ins = [...document.querySelectorAll("#fNums input")];
  ins.forEach((inp, i) => inp.addEventListener("input", () => {
    if (inp.value.length >= 2 && i < 5) ins[i + 1].focus();
  }));
}
function updateRange() {
  const g = state.summary.games[$("#fGame").value];
  $("#fRange").textContent = `(1 to ${g.max}) · drawn ${g.days}`;
  document.querySelectorAll("#fNums input").forEach((i) => i.max = g.max);
}
$("#addBtn").onclick = () => {
  if (!state.summary.file) { toast("Upload your Excel file first.", true); return; }
  $("#fGame").innerHTML = Object.entries(state.summary.games).map(([k, g]) => `<option value="${k}" ${k === state.game ? "selected" : ""}>${g.name}</option>`).join("");
  const now = new Date(); $("#fDate").value = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  buildNumInputs(); updateRange();
  $("#fJack").value = ""; $("#fWin").value = ""; $("#fErr").textContent = "";
  addDlg.showModal(); document.querySelector("#fNums input").focus();
};
$("#fGame").onchange = updateRange;
$("#fCancel").onclick = () => addDlg.close();
$("#addForm").onsubmit = async (e) => {
  e.preventDefault();
  await saveResult(false);
};
async function saveResult(overwrite) {
  const body = { game: $("#fGame").value, date: $("#fDate").value,
    numbers: [...document.querySelectorAll("#fNums input")].map((i) => i.value),
    jackpot: $("#fJack").value, winners: $("#fWin").value, overwrite };
  $("#fSave").disabled = true; $("#fErr").textContent = "";
  try {
    const r = await api("/api/result", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    addDlg.close();
    toast(`Saved to Excel (sheet ${r.sheet}, row ${r.row})`);
    await loadSummary();
    await selectGame(body.game);
  } catch (err) {
    if (err.body && err.body.duplicate && confirm(err.message + "\nReplace it with these numbers?")) { $("#fSave").disabled = false; return saveResult(true); }
    $("#fErr").textContent = err.message;
  }
  $("#fSave").disabled = false;
}
async function deleteRow(row, date) {
  if (!confirm(`Delete the ${state.data.game.name} result of ${fmtDate(date)} from the Excel file?\nA backup copy is kept in the backups folder.`)) return;
  try {
    await api(`/api/result/${state.game}/${row}`, { method: "DELETE" });
    toast("Row deleted from Excel");
    await loadSummary(); await loadGame();
  } catch (e) { toast(e.message, true); }
}

/* ---------- upload ---------- */
const upDlg = $("#upDlg");
$("#uploadBtn").onclick = () => { $("#upErr").textContent = ""; $("#dropText").textContent = "Drop your .xlsx file here, or click to choose"; upDlg.showModal(); };
$("#upCancel").onclick = () => upDlg.close();
const drop = $("#drop");
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => { if (e.dataTransfer.files[0]) uploadFile(e.dataTransfer.files[0]); });
$("#upFile").onchange = (e) => { if (e.target.files[0]) uploadFile(e.target.files[0]); };
async function uploadFile(f) {
  $("#dropText").textContent = `Uploading ${f.name}…`; $("#upErr").textContent = "";
  const fd = new FormData(); fd.append("file", f);
  try {
    const r = await api("/api/upload", { method: "POST", body: fd });
    upDlg.close();
    toast(`Loaded ${f.name}: ${Object.values(r.draws).reduce((a, b) => a + b, 0)} results`);
    if (r.problems.length) console.warn(r.problems);
    await loadSummary(); await loadGame();
  } catch (e) { $("#upErr").textContent = e.message; $("#dropText").textContent = "Drop your .xlsx file here, or click to choose"; }
  $("#upFile").value = "";
}

/* ---------- theme ---------- */
const savedTheme = localStorage.getItem("theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
document.documentElement.dataset.theme = savedTheme;
$("#themeBtn").onclick = () => {
  const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = t; localStorage.setItem("theme", t);
  if (state.data) renderAll();
};
let rz; addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => state.data && renderAll(), 150); });

(async () => {
  document.documentElement.style.setProperty("--game", GAME_COLORS[state.game]);
  try { await loadSummary(); await loadGame(); } catch (e) { toast(e.message, true); }
})();
