"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const els = {
  status: $("status"), cook: $("cook"), lang: $("lang"), mic: $("mic"), micLabel: $("mic-label"),
  micHint: $("mic-hint"), transcript: $("transcript"), interim: $("interim"), go: $("go"),
  sample: $("sample"), inputPanel: $("input-panel"), workPanel: $("work-panel"), timer: $("timer"),
  liveTrace: $("live-trace"), cardPanel: $("card-panel"), card: $("card"), again: $("again"),
  print: $("print"), saved: $("saved"),
};

/* ---------- Health ---------- */

async function checkHealth() {
  try {
    const h = await (await fetch("/api/health")).json();
    if (!h.ollama) return setStatus("Ollama isn't running. Open the Ollama app, then refresh this page.", true);
    if (!h.model_ready) return setStatus(`Model ${h.model} isn't downloaded. Run: ollama pull ${h.model}`, true);
    setStatus(h.warm === "warm" ? `Ready. Using ${h.model} on this computer.`
      : `Warming up ${h.model}… you can start recording now.`);
    if (h.warm !== "warm") setTimeout(checkHealth, 4000);
  } catch {
    setStatus("Can't reach the server. Is run.ps1 still running?", true);
  }
}
function setStatus(text, bad = false) {
  els.status.textContent = text;
  els.status.classList.toggle("bad", bad);
}

/* ---------- Voice (Web Speech API) ---------- */

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
let listening = false;

if (!SR) {
  els.mic.disabled = true;
  els.micHint.textContent = "This browser can't transcribe speech. Use Chrome or Edge, or paste the transcript below.";
}

function startListening() {
  rec = new SR();
  rec.lang = els.lang.value;
  rec.continuous = true;
  rec.interimResults = true;
  rec.onresult = (e) => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const text = e.results[i][0].transcript;
      if (e.results[i].isFinal) {
        const t = els.transcript;
        t.value = (t.value && !/\s$/.test(t.value) ? t.value + " " : t.value) + text.trim();
        t.scrollTop = t.scrollHeight;
      } else {
        interim += text;
      }
    }
    els.interim.textContent = interim;
  };
  rec.onerror = (e) => {
    if (e.error === "not-allowed" || e.error === "service-not-allowed") {
      stopListening();
      els.micHint.textContent = "Microphone permission was refused. Allow it in the address bar, or paste the transcript.";
    } else if (e.error === "network") {
      stopListening();
      els.micHint.textContent = "Speech recognition needs an internet connection in this browser. Paste the transcript instead.";
    }
  };
  // Chrome ends a session after a pause; keep going until the user stops.
  rec.onend = () => { if (listening) { try { rec.start(); } catch { /* already started */ } } };
  rec.start();
  listening = true;
  els.mic.setAttribute("aria-pressed", "true");
  els.micLabel.textContent = "Stop listening";
  els.micHint.textContent = "Listening… speak naturally. Pauses are fine.";
}

function stopListening() {
  listening = false;
  if (rec) { rec.onend = null; try { rec.stop(); } catch { /* not running */ } }
  els.interim.textContent = "";
  els.mic.setAttribute("aria-pressed", "false");
  els.micLabel.textContent = "Start listening";
  els.micHint.textContent = "Stopped. Edit the transcript if anything came out wrong.";
}

els.mic.addEventListener("click", () => (listening ? stopListening() : startListening()));
els.lang.addEventListener("change", () => { if (listening) { stopListening(); startListening(); } });

/* ---------- Samples ---------- */

let samples = [];
fetch("/api/samples").then((r) => r.json()).then((s) => { samples = s; }).catch(() => {});
els.sample.addEventListener("click", () => {
  const s = samples.find((x) => x.name === "gajar_ka_halwa") || samples[0];
  if (!s) return;
  els.transcript.value = s.text;
  els.cook.value = "Dadi";
  els.transcript.focus();
});

/* ---------- Run the agent ---------- */

let timerId = null;

els.go.addEventListener("click", async () => {
  const transcript = els.transcript.value.trim();
  if (transcript.length < 20) {
    els.transcript.focus();
    return setStatus("Record or paste a bit more of the recipe first.", true);
  }
  if (listening) stopListening();
  els.go.disabled = true;

  try {
    const res = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript, cook: els.cook.value.trim() || "Dadi" }),
    });
    if (!res.ok) throw new Error(`Server said ${res.status}`);
    const { id } = await res.json();
    showWorking();
    poll(id);
  } catch (err) {
    els.go.disabled = false;
    setStatus(`Couldn't start: ${err.message}`, true);
  }
});

function showWorking() {
  els.inputPanel.hidden = true;
  els.cardPanel.hidden = true;
  els.workPanel.hidden = false;
  els.liveTrace.innerHTML = `<li class="pending">Reading what she said…</li>`;
  const start = Date.now();
  clearInterval(timerId);
  timerId = setInterval(() => { els.timer.textContent = `${Math.round((Date.now() - start) / 1000)}s`; }, 1000);
  els.workPanel.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function poll(id) {
  let job;
  try {
    job = await (await fetch(`/api/jobs/${id}`)).json();
  } catch {
    return setTimeout(() => poll(id), 2000);
  }
  const done = job.status === "done";
  renderTrace(els.liveTrace, done ? job.recipe.trace : job.trace, !done && job.status !== "error");
  if (done) {
    clearInterval(timerId);
    // The agent's tool calls often land in one burst at the end: let them be seen first.
    const last = els.liveTrace.lastElementChild;
    if (last) last.scrollIntoView({ behavior: "smooth", block: "end" });
    setTimeout(() => showCard(job.recipe), 2500);
    loadSaved();
  } else if (job.status === "error") {
    clearInterval(timerId);
    els.workPanel.hidden = true;
    els.inputPanel.hidden = false;
    els.go.disabled = false;
    setStatus(`The agent hit a problem: ${job.error}. Is Ollama running?`, true);
  } else {
    setTimeout(() => poll(id), 1500);
  }
}

function describe(step) {
  const a = step.args || {};
  switch (step.tool) {
    case "pantry_scan":
      return `Found ${a.count} ingredients in her words, ${a.vague} with vague amounts`;
    case "add_ingredient":
    case "remove_ingredient":
      return esc(step.result);
    case "estimate_vague_quantity": {
      const m = /->\s*(.+?)\s*\((guess|exact)/.exec(step.result || "");
      return `<q>${esc(a.said || "no amount")}</q> ${esc(a.ingredient)} → <b>${esc(m ? m[1] : "?")}</b>`;
    }
    case "record_steps":
      if (a.count == null) return esc(step.result);  // code-check notes carry no counts
      return `Wrote the method for <b>${esc(a.dish_name)}</b> as ${a.count} steps`;
    case "flag_sensory_cue":
      if (a.cue && a.sentence_number != null) return `Cue from her sentence ${a.sentence_number}: ${esc(a.cue)}`;
      if (a.step_number == null) return esc(step.result);
      return `Cue on step ${a.step_number}${a.cue ? `: ${esc(a.cue)}` : ""}`;
    case "nudge":
      return esc(step.result);
    default:
      return esc(step.result);
  }
}

function renderTrace(list, trace, stillWorking) {
  const items = (trace || []).map((s) => {
    const net = s.by !== "agent";
    const who = s.by === "safety-net" ? ` <span class="who">· code check, not the agent</span>`
      : s.by === "code" ? ` <span class="who">· before the agent starts</span>`
      : s.by === "system" ? ` <span class="who">· system</span>` : "";
    return `<li class="${net ? "net" : ""}"><code>${esc(s.tool)}</code> ${describe(s)}${who}</li>`;
  });
  if (stillWorking) items.push(`<li class="pending">${items.length ? "Thinking about the next step…" : "Reading what she said…"}</li>`);
  list.innerHTML = items.join("");
}

/* ---------- Recipe card ---------- */

function showCard(r) {
  const cook = esc(r.cook || "Dadi");
  const ings = r.ingredients.map((i) => {
    const showSaid = i.said && i.said.toLowerCase() !== String(i.amount).toLowerCase();
    return `<li>
      <span class="amt ${i.is_guess ? "guess" : ""}">${esc(i.amount || "—")}${i.is_guess ? `<span class="tag" title="${esc(i.why)}">guess</span>` : ""}</span>
      <span>${esc(i.name)}${showSaid ? `<span class="said">${cook} said: <q>${esc(i.said)}</q>${i.is_guess ? ` · ${esc(i.confidence)} confidence` : ""}</span>` : ""}</span>
    </li>`;
  }).join("");

  const cuesByStep = {};
  for (const c of r.cues) (cuesByStep[c.step] ||= []).push(c);
  const steps = r.steps.map((s, idx) => {
    const cues = (cuesByStep[idx + 1] || []).map((c) => c.cue
      ? `<div class="cue"><b>Look for this</b>${esc(c.cue)}${c.dadi_said ? `<q>${cook} said: ${esc(c.dadi_said)}</q>` : ""}</div>`
      : `<div class="cue"><b>${cook} says to watch for</b><q>${esc(c.dadi_said)}</q></div>`).join("");
    return `<li>${esc(s)}${cues}</li>`;
  }).join("");

  const guesses = r.ingredients.filter((i) => i.is_guess).length;
  els.card.innerHTML = `
    <h2 id="card-title">${esc(r.title)}</h2>
    <p class="byline">As told by ${cook}</p>
    <h3>Ingredients</h3>
    <ul class="ings">${ings}</ul>
    <h3>Method</h3>
    <ol class="steps">${steps}</ol>
    ${guesses ? `<p class="legend">Amounts marked <span class="tag">guess</span> are best guesses for what ${cook} meant. Start there, taste, and adjust.</p>` : ""}
    <details class="how">
      <summary>How the agent worked this out</summary>
      <ol class="trace">${""}</ol>
      <p class="meta">Strands Agents · ${esc(r.model)} via Ollama · ${r.seconds}s on this computer · saved ${esc(r.created.replace("T", " "))}</p>
    </details>`;
  renderTrace(els.card.querySelector("details .trace"), r.trace, false);

  els.workPanel.hidden = true;
  els.inputPanel.hidden = true;
  els.cardPanel.hidden = false;
  els.go.disabled = false;
  els.cardPanel.scrollIntoView({ behavior: "smooth", block: "start" });
}

els.again.addEventListener("click", () => {
  els.cardPanel.hidden = true;
  els.inputPanel.hidden = false;
  els.transcript.value = "";
  els.transcript.focus();
});
els.print.addEventListener("click", () => window.print());

/* ---------- Saved recipes ---------- */

async function loadSaved() {
  try {
    const list = await (await fetch("/api/recipes")).json();
    if (!list.length) return;
    els.saved.innerHTML = list.map((r) =>
      `<li><button type="button" data-id="${esc(r.id)}"><span class="t">${esc(r.title)}</span>
       <span class="d">${esc(r.cook)} · ${esc(new Date(r.created).toLocaleDateString())}</span></button></li>`).join("");
  } catch { /* shelf is optional */ }
}
els.saved.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-id]");
  if (!btn) return;
  const r = await (await fetch(`/api/recipes/${encodeURIComponent(btn.dataset.id)}`)).json();
  showCard(r);
});

checkHealth();
loadSaved();
