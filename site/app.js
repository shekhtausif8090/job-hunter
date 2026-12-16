"use strict";

const STATUSES = ["new", "applied", "interview", "offer", "rejected"];
const STORE = "job-hunter.tracker.v1";

const TEXTS = "job-hunter.texts.v1";

let db = { jobs: [], runs: [], preps: {}, news: {}, links: [], settings: { follow_up_days: 6 } };
let tracker = loadTracker();   // { [jobId]: { status, at: status set, followed?, ts: last change } }
let texts = loadTexts();       // { ["letter.<id>" | "prep.<id>" | "follow.<id>"]: { text, at } }
let tab = "new";
let gap = "";                  // missing skill picked in the skills panel
const $ = (id) => document.getElementById(id);

function loadTracker() {
  try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch { return {}; }
}
function saveTracker() { localStorage.setItem(STORE, JSON.stringify(tracker)); }

// Edited letters live in one object with timestamps, so Backup can include them and
// Restore can let the newer edit win. Older versions saved each text under its own key.
function loadTexts() {
  let out = {};
  try { out = JSON.parse(localStorage.getItem(TEXTS)) || {}; } catch { out = {}; }
  const old = /^job-hunter\.(letter|prep|follow)\.(.+)$/;
  for (const key of Object.keys(localStorage)) {
    const m = old.exec(key);
    if (!m) continue;
    const k = `${m[1]}.${m[2]}`;
    if (!out[k]) out[k] = { text: localStorage.getItem(key), at: new Date(0).toISOString() };
    localStorage.removeItem(key);
  }
  localStorage.setItem(TEXTS, JSON.stringify(out));
  return out;
}
function saveTexts() { localStorage.setItem(TEXTS, JSON.stringify(texts)); }

function statusOf(job) { return (tracker[job.id] || {}).status || "new"; }
function setStatus(job, status) {
  // "new" is stored too (not deleted), so Restore on another device learns about the reset.
  const now = new Date().toISOString();
  tracker[job.id] = { status, at: now, ts: now };
  saveTracker();
  render();
}

function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  for (const k of kids) node.append(k);
  return node;
}
function safeUrl(url) { return /^https?:\/\//i.test(url) ? url : "#"; }
function daysSince(iso) { return Math.floor((Date.now() - new Date(iso)) / 864e5); }
function ago(iso) {
  if (!iso) return "date unknown";
  const d = daysSince(iso);
  return d <= 0 ? "today" : d === 1 ? "yesterday" : `${d} days ago`;
}

/* ---------- follow-up reminders ---------- */
function followUpDue(job) {
  const t = tracker[job.id];
  if (!t || t.status !== "applied") return false;
  return daysSince(t.followed || t.at) >= db.settings.follow_up_days;
}
function followUpText(job) {
  const s = db.settings;
  return `Subject: Following up on ${job.title}\n\nHello ${job.company || "hiring"} team,\n\n` +
    `I applied for the ${job.title} role ${daysSince(tracker[job.id].at)} days ago and wanted to ` +
    `check whether you need anything else from me. I remain very interested and happy to talk.\n\n` +
    `Thank you,\n${s.name || ""}\n${s.email || ""}`;
}

/* ---------- jobs list ---------- */
function visibleJobs() {
  const q = $("q").value.trim().toLowerCase();
  const min = Number($("min").value) || 0;
  const inTab = tab === "followup" ? followUpDue : (j) => statusOf(j) === tab;
  const jobs = db.jobs.filter((j) =>
    inTab(j) && j.score >= min &&
    (!gap || (j.missing || []).includes(gap)) &&
    (!q || `${j.title} ${j.company} ${(j.matched || []).join(" ")}`.toLowerCase().includes(q)));
  const key = $("sort").value;
  jobs.sort((a, b) => key === "score" ? b.score - a.score
    : (b.posted || b.first_seen).localeCompare(a.posted || a.first_seen));
  return jobs;
}

function card(job) {
  const status = el("select", { ariaLabel: "Status" });
  for (const s of STATUSES) status.append(el("option", { value: s, textContent: s, selected: s === statusOf(job) }));
  status.onchange = () => setStatus(job, status.value);

  const tags = el("div", { className: "tags" });
  job.matched.forEach((m) => tags.append(el("span", { textContent: m })));

  const row = el("div", { className: "row" }, status);
  if (job.letter) row.append(el("button", { type: "button", textContent: "Cover letter", onclick: () => openText(job, "letter") }));
  if (db.preps[job.id]) row.append(el("button", { type: "button", textContent: "Prep sheet", onclick: () => openText(job, "prep") }));
  if (followUpDue(job)) row.append(el("button", { type: "button", className: "warn", textContent: "Follow up", onclick: () => openText(job, "follow") }));

  return el("article", { className: "card" },
    el("span", { className: "score", textContent: `${job.score}` }),
    el("h3", {}, el("a", { href: safeUrl(job.url), target: "_blank", rel: "noopener noreferrer", textContent: job.title })),
    el("div", { className: "muted", textContent: [job.company, job.location, job.source, ago(job.posted)].filter(Boolean).join(" · ") }),
    tags, row);
}

function renderSkills() {
  const counts = {};
  db.jobs.filter((j) => j.score >= (Number($("min").value) || 0))
    .forEach((j) => (j.missing || []).forEach((m) => { counts[m] = (counts[m] || 0) + 1; }));
  const top = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 12);
  $("skills").hidden = !top.length;
  // Click a skill to list the jobs that ask for it but that you are missing; click again to clear.
  $("skillsList").replaceChildren(...top.map(([name, n]) => el("button", {
    type: "button", textContent: `${name} (${n})`, ariaPressed: String(gap === name),
    title: `Show the ${n} jobs that list ${name} as missing`,
    onclick: () => { gap = gap === name ? "" : name; render(); } })));
}

function renderLinks() {
  $("linkedin").hidden = !db.links.length;
  $("linkedinList").replaceChildren(...db.links.map((l) => el("li", {},
    `${l.label}: `,
    el("a", { href: safeUrl(l.jobs), target: "_blank", rel: "noopener noreferrer", textContent: "jobs (24h)" }), " · ",
    el("a", { href: safeUrl(l.posts), target: "_blank", rel: "noopener noreferrer", textContent: "hiring posts (week)" }))));
}

function render() {
  const counts = Object.fromEntries(STATUSES.map((s) => [s, 0]));
  db.jobs.forEach((j) => counts[statusOf(j)]++);
  const due = db.jobs.filter(followUpDue).length;

  $("stats").replaceChildren(...[["Jobs found", db.jobs.length], ["To apply", counts.new],
    ["Applied", counts.applied], ["Follow-ups due", due], ["Interviews", counts.interview], ["Offers", counts.offer]]
    .map(([label, n]) => el("div", { className: "stat" }, el("b", { textContent: n }), label)));

  const tabs = [...STATUSES.map((s) => [s, `${s} (${counts[s]})`]), ["followup", `follow up (${due})`]];
  $("tabs").replaceChildren(...tabs.map(([key, label]) => el("button", {
    type: "button", textContent: label, ariaPressed: String(key === tab),
    onclick: () => { tab = key; render(); } })));

  const jobs = visibleJobs();
  const note = gap ? [el("p", { className: "muted" }, `Showing jobs that list ${gap} as a missing skill. `,
    el("button", { type: "button", textContent: "Show all", onclick: () => { gap = ""; render(); } }))] : [];
  $("list").replaceChildren(...note, ...(jobs.length ? jobs.map(card)
    : [el("p", { className: "muted", textContent: "Nothing here yet." })]));
  $("updated").textContent = db.updated ? `Updated ${ago(db.updated)}` : "";
  renderSkills();
  renderLinks();
}

/* ---------- letter / prep / follow-up dialog ---------- */
let current = null, mode = "letter";
function openText(job, kind) {
  current = job; mode = kind;
  const saved = texts[`${kind}.${job.id}`];
  const base = kind === "letter" ? job.letter : kind === "prep" ? db.preps[job.id].text : followUpText(job);
  $("letterTitle").textContent = `${{ letter: "Cover letter", prep: "Interview prep", follow: "Follow-up" }[kind]}: ${job.title}`;
  $("letterText").value = saved ? saved.text : base;
  $("followDone").hidden = kind !== "follow";
  $("mail").hidden = kind === "prep";
  $("letter").showModal();
}
$("letterText").oninput = () => {
  texts[`${mode}.${current.id}`] = { text: $("letterText").value, at: new Date().toISOString() };
  saveTexts();
};
$("copy").onclick = () => navigator.clipboard.writeText($("letterText").value);
$("close").onclick = () => $("letter").close();
$("followDone").onclick = () => {
  const now = new Date().toISOString();
  tracker[current.id] = { ...tracker[current.id], followed: now, ts: now };
  delete texts[`follow.${current.id}`];
  saveTracker();
  saveTexts();
  $("letter").close();
  render();
};
$("mail").onclick = () => {
  const text = $("letterText").value;
  const m = /^Subject: (.*)\n\n/.exec(text);
  const subject = encodeURIComponent(m ? m[1] : `Application: ${current.title}`);
  const body = encodeURIComponent(m ? text.slice(m[0].length) : text);
  location.href = `mailto:?subject=${subject}&body=${body}`;
};

/* ---------- export / backup ---------- */
function download(name, text, type) {
  const a = el("a", { href: URL.createObjectURL(new Blob([text], { type })), download: name });
  a.click();
  URL.revokeObjectURL(a.href);
}
// Job titles and company names come from third parties. A cell starting with = + - @ (or a
// tab / carriage return) would run as a formula in Excel or Sheets, so prefix it with '.
const csvCell = (v) => {
  let s = String(v ?? "");
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return `"${s.replace(/"/g, '""')}"`;
};
$("csv").onclick = () => {
  const head = ["status", "score", "title", "company", "location", "source", "posted", "url"];
  const rows = db.jobs.map((j) => [statusOf(j), j.score, j.title, j.company, j.location, j.source, j.posted, j.url]);
  // The BOM makes Excel read the file as UTF-8 (accents, ₹ and so on).
  download("jobs.csv", "﻿" + [head, ...rows].map((r) => r.map(csvCell).join(",")).join("\r\n"), "text/csv;charset=utf-8");
};

const changed = (v) => (v && (v.ts || v.at)) || "";
function mergeNewer(mine, incoming) {          // for each key the newer change wins
  for (const [k, v] of Object.entries(incoming || {})) {
    if (v && typeof v === "object" && (!mine[k] || changed(v) > changed(mine[k]))) mine[k] = v;
  }
}
$("backup").onclick = () => download("job-hunter-backup.json",
  JSON.stringify({ version: 2, exported: new Date().toISOString(), tracker, texts }), "application/json");
$("restore").onchange = async (e) => {
  try {
    const incoming = JSON.parse(await e.target.files[0].text());
    if (!incoming || typeof incoming !== "object") throw new Error("not a backup");
    if (incoming.version === 2) {
      mergeNewer(tracker, incoming.tracker);
      mergeNewer(texts, incoming.texts);
    } else {
      mergeNewer(tracker, incoming);           // older backups held only the tracker
    }
    saveTracker();
    saveTexts();
    render();
  } catch { alert("That file is not a valid backup."); }
  e.target.value = "";                         // lets you pick the same file again
};

["q", "min", "sort"].forEach((id) => $(id).addEventListener("input", render));

/* ---------- views ---------- */
function showView(name) {
  $("jobsView").hidden = name !== "jobs";
  $("newsView").hidden = name !== "news";
  document.querySelectorAll("#views button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === name)));
  if (location.hash !== `#${name}`) history.replaceState(null, "", `#${name}`);
  if (name === "news" && window.renderNews) window.renderNews();
}
document.querySelectorAll("#views button").forEach((b) => { b.onclick = () => showView(b.dataset.view); });

/* ---------- PWA ---------- */
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
let installEvent = null;
addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvent = e; $("install").hidden = false; });
$("install").onclick = async () => { if (installEvent) { installEvent.prompt(); installEvent = null; $("install").hidden = true; } };

fetch("jobs.json", { cache: "no-cache" })
  .then((r) => r.json())
  .then((d) => { db = { ...db, ...d }; render(); showView(location.hash === "#news" ? "news" : "jobs"); })
  .catch(() => { $("list").textContent = "No jobs.json yet. Run the hunter first."; });
