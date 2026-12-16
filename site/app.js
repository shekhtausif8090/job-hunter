"use strict";

const STATUSES = ["new", "shortlisted", "applied", "interview", "offer", "rejected", "not interested"];
const PREFS = "job-hunter.prefs.v1";
const STORE = "job-hunter.tracker.v1";
const TEXTS = "job-hunter.texts.v1";
const DETAILS = "job-hunter.details.v1";

let db = { jobs: [], runs: [], preps: {}, news: {}, links: [], settings: { follow_up_days: 6 } };
// tracker: { [jobId]: { status, at: status set, applied?, followed?, ts: last change, job: snapshot } }
let tracker = loadObject(STORE);
// texts: { ["<kind>.<jobId>"]: { text, subject?, at } }  kinds: letter, note, referral, follow, prep
let texts = loadTexts();
// details: { [jobId]: { interview, round, ctc, notice, contact, notes, email, ts } }
let details = loadObject(DETAILS);
let prefs = loadObject(PREFS);   // remembered on this device: min score, sort, posted, layout
let tab = "new";
let source = "";               // source chip picked, "" = all
let gap = "";                  // missing skill picked in the skills panel
const $ = (id) => document.getElementById(id);

function loadObject(key) {
  try { return JSON.parse(localStorage.getItem(key)) || {}; } catch { return {}; }
}
function saveTracker() { localStorage.setItem(STORE, JSON.stringify(tracker)); }
function saveTexts() { localStorage.setItem(TEXTS, JSON.stringify(texts)); }
function saveDetails() { localStorage.setItem(DETAILS, JSON.stringify(details)); }

// Edited messages live in one object with timestamps, so Backup can include them and
// Restore can let the newer edit win. Older versions saved each text under its own key.
function loadTexts() {
  const out = loadObject(TEXTS);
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

/* ---------- small helpers ---------- */
function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  for (const k of kids) node.append(k);
  return node;
}
function button(text, onclick, extra = {}) { return el("button", { type: "button", textContent: text, onclick, ...extra }); }
function safeUrl(url) { return /^https?:\/\//i.test(url || "") ? url : "#"; }
function daysSince(iso) { return Math.floor((Date.now() - new Date(iso)) / 864e5); }
function ago(iso) {
  if (!iso) return "date unknown";
  const d = daysSince(iso);
  return d <= 0 ? "today" : d === 1 ? "yesterday" : `${d} days ago`;
}
function day(iso) { return iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : ""; }
function when(local) {
  const d = new Date(local);
  return isNaN(d) ? local : d.toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}
const atCompany = (job) => (job.company ? ` at ${job.company}` : "");

/* ---------- tracker, and jobs that stay after expiry ---------- */
function statusOf(job) { return (tracker[job.id] || {}).status || "new"; }
function snapshot(job) {
  const { title, company, location, url, source, score, posted } = job;
  return { title, company, location, url, source, score, posted };
}
function setStatus(job, status) {
  // "new" is stored too (not deleted), so Restore on another device learns about the reset.
  const now = new Date().toISOString();
  const prev = tracker[job.id] || {};
  const applied = status === "new" ? undefined
    : prev.applied || (["applied", "interview", "offer"].includes(status) ? now : undefined);
  tracker[job.id] = { status, at: now, ts: now, applied, followed: status === "new" ? undefined : prev.followed,
    job: snapshot(job) };
  saveTracker();
  render();
}
// Jobs you tracked that have dropped off the job list (older than keep_days). They are rebuilt
// from the tracker snapshot so Applied / Interview / Offer never lose them.
function trackedJobs() {
  const have = new Set(db.jobs.map((j) => j.id));
  return Object.entries(tracker)
    .filter(([id, t]) => t && t.job && t.status !== "new" && !have.has(id) && safeUrl(t.job.url) !== "#")
    .map(([id, t]) => ({ ...t.job, id, score: Number(t.job.score) || 0, matched: [], missing: [], letter: "",
      first_seen: t.at, summary: "", kept: true }));
}
function allJobs() { return db.jobs.concat(trackedJobs()); }
// Entries saved before snapshots existed get one while the job is still in the list.
function backfillSnapshots() {
  let changed = false;
  for (const job of db.jobs) {
    const t = tracker[job.id];
    if (t && t.status !== "new" && !t.job) { t.job = snapshot(job); changed = true; }
  }
  if (changed) saveTracker();
}
function findJob(id) { return allJobs().find((j) => j.id === id); }

/* ---------- follow-up reminders ---------- */
function followUpDue(job) {
  const t = tracker[job.id];
  if (!t || t.status !== "applied") return false;
  return daysSince(t.followed || t.applied || t.at) >= db.settings.follow_up_days;
}
function upcomingInterviews() {
  const now = Date.now();
  return Object.values(details).filter((d) => d && d.interview && new Date(d.interview) >= now).length;
}

/* ---------- jobs list ---------- */
function visibleJobs() {
  const q = $("q").value.trim().toLowerCase();
  const min = Number($("min").value) || 0;
  const inTab = tab === "all" ? () => true : tab === "followup" ? followUpDue : (j) => statusOf(j) === tab;
  const within = Number($("posted").value) || 0;
  const oldest = within ? Date.now() - within * 864e5 : 0;
  const jobs = allJobs().filter((j) =>
    inTab(j) && j.score >= min && (!source || j.source === source) &&
    (!within || new Date(j.posted || j.first_seen || 0) >= oldest) &&
    (!gap || (j.missing || []).includes(gap)) &&
    (!q || `${j.title} ${j.company} ${(j.matched || []).join(" ")}`.toLowerCase().includes(q)));
  const key = $("sort").value;
  jobs.sort((a, b) => key === "score" ? b.score - a.score
    : (b.posted || b.first_seen || "").localeCompare(a.posted || a.first_seen || ""));
  return jobs;
}

function card(job) {
  const status = el("select", { ariaLabel: "Status" });
  for (const s of STATUSES) status.append(el("option", { value: s, textContent: s, selected: s === statusOf(job) }));
  status.onchange = () => setStatus(job, status.value);

  const tags = el("div", { className: "tags" });
  (job.matched || []).forEach((m) => tags.append(el("span", { textContent: m })));

  const row = el("div", { className: "row" }, status,
    button(job.letter || texts[`letter.${job.id}`] ? "Cover letter" : "Write message", () => openMessage(job, "letter")),
    button("Details", () => openDetails(job)));
  if (db.preps[job.id]) row.append(button("Prep sheet", () => openPrep(job)));
  if (followUpDue(job)) row.append(button("Follow up", () => openMessage(job, "follow"), { className: "warn" }));

  const t = tracker[job.id] || {}, d = details[job.id] || {};
  const info = [
    d.interview && `🗓 ${when(d.interview)}${d.round ? ` · ${d.round}` : ""}`,
    t.applied && `Applied ${day(t.applied)}${t.followed ? ` · followed up ${day(t.followed)}` : ""}`,
    d.ctc && `💰 ${d.ctc}`, d.notice && `⏳ ${d.notice}`, d.contact && `👤 ${d.contact}`,
    d.notes && `📝 ${d.notes.length > 80 ? `${d.notes.slice(0, 80)}…` : d.notes}`,
  ].filter(Boolean);

  return el("article", { className: "card" },
    el("span", { className: "score", textContent: `${job.score}` }),
    el("h3", {}, el("a", { href: safeUrl(job.url), target: "_blank", rel: "noopener noreferrer", textContent: job.title })),
    el("div", { className: "muted", textContent: [job.company, job.location, job.source, ago(job.posted)].filter(Boolean).join(" · ") }),
    ...(job.kept ? [el("div", { className: "muted", textContent: "No longer in the latest job list. Kept from your tracker." })] : []),
    ...(info.length ? [el("div", { className: "info", textContent: info.join(" · ") })] : []),
    tags, row);
}

function renderSkills() {
  const counts = {};
  db.jobs.filter((j) => j.score >= (Number($("min").value) || 0))
    .forEach((j) => (j.missing || []).forEach((m) => { counts[m] = (counts[m] || 0) + 1; }));
  const top = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 12);
  $("skills").hidden = !top.length;
  // Click a skill to list the jobs that ask for it but that you are missing; click again to clear.
  $("skillsList").replaceChildren(...top.map(([name, n]) => button(`${name} (${n})`,
    () => { gap = gap === name ? "" : name; render(); },
    { ariaPressed: String(gap === name), title: `Show the ${n} jobs that list ${name} as missing` })));
}

function renderLinks() {
  $("linkedin").hidden = !db.links.length;
  $("linkedinList").replaceChildren(...db.links.map((l) => el("li", {},
    `${l.label}: `,
    el("a", { href: safeUrl(l.jobs), target: "_blank", rel: "noopener noreferrer", textContent: "jobs (24h)" }), " · ",
    el("a", { href: safeUrl(l.posts), target: "_blank", rel: "noopener noreferrer", textContent: "hiring posts (week)" }))));
}

function render() {
  const jobs = allJobs();
  const counts = Object.fromEntries(STATUSES.map((s) => [s, 0]));
  jobs.forEach((j) => counts[statusOf(j)]++);
  const due = jobs.filter(followUpDue).length;

  $("stats").replaceChildren(...[["Jobs found", db.jobs.length], ["To apply", counts.new],
    ["Applied", counts.applied], ["Follow-ups due", due], ["Upcoming interviews", upcomingInterviews()],
    ["Interviews", counts.interview], ["Offers", counts.offer]]
    .map(([label, n]) => el("div", { className: "stat" }, el("b", { textContent: n }), label)));

  const tabs = [["all", `all (${jobs.length})`], ...STATUSES.map((s) => [s, `${s} (${counts[s]})`]), ["followup", `follow up (${due})`]];
  $("tabs").replaceChildren(...tabs.map(([key, label]) => button(label,
    () => { tab = key; render(); }, { ariaPressed: String(key === tab) })));

  const shown = visibleJobs();
  const note = gap ? [el("p", { className: "muted" }, `Showing jobs that list ${gap} as a missing skill. `,
    button("Show all", () => { gap = ""; render(); }))] : [];
  const body = !shown.length ? [el("p", { className: "muted", textContent: "Nothing here yet." })]
    : $("layout").value === "table" ? [table(shown)] : shown.map(card);
  $("list").replaceChildren(...note, ...body);
  $("updated").textContent = db.updated ? `Updated ${ago(db.updated)}` : "";
  renderSources();
  renderChart();
  renderSkills();
  renderLinks();
}

function table(jobs) {
  const head = ["Score", "Title", "Company", "Location", "Source", "Posted", "Status"];
  const rows = jobs.map((j) => {
    const status = el("select", { ariaLabel: "Status" });
    for (const s of STATUSES) status.append(el("option", { value: s, textContent: s, selected: s === statusOf(j) }));
    status.onchange = () => setStatus(j, status.value);
    return el("tr", {}, el("td", { textContent: j.score }),
      el("td", {}, el("a", { href: safeUrl(j.url), target: "_blank", rel: "noopener noreferrer", textContent: j.title })),
      el("td", { textContent: j.company || "" }), el("td", { textContent: j.location || "" }),
      el("td", { textContent: j.source || "" }), el("td", { textContent: ago(j.posted) }), el("td", {}, status));
  });
  return el("div", { className: "tablewrap" }, el("table", { className: "jobs" },
    el("thead", {}, el("tr", {}, ...head.map((h) => el("th", { textContent: h })))), el("tbody", {}, ...rows)));
}

function renderSources() {
  const counts = {};
  allJobs().forEach((j) => { if (j.source) counts[j.source] = (counts[j.source] || 0) + 1; });
  const names = Object.keys(counts).sort();
  $("sources").hidden = names.length < 2;
  $("sources").replaceChildren(...names.map((n) => button(`${n} (${counts[n]})`,
    () => { source = source === n ? "" : n; render(); }, { ariaPressed: String(source === n) })));
}

// Jobs you marked applied, per day, for the last 14 days.
function renderChart() {
  const days = [];
  for (let i = 13; i >= 0; i--) {
    const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - i);
    days.push(d);
  }
  const key = (d) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
  const counts = Object.fromEntries(days.map((d) => [key(d), 0]));
  for (const t of Object.values(tracker)) {
    if (t && t.applied && key(new Date(t.applied)) in counts) counts[key(new Date(t.applied))]++;
  }
  const max = Math.max(1, ...Object.values(counts));
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  $("chart").hidden = !total;
  $("chartBars").replaceChildren(...days.map((d) => {
    const n = counts[key(d)];
    return el("div", { title: `${d.toLocaleDateString()}: ${n}` }, n ? String(n) : "",
      el("i", { style: `height:${Math.round((n / max) * 80)}%` }), String(d.getDate()));
  }));
}

/* ---------- messages: cover letter, LinkedIn note, referral, follow-up ---------- */
const NOTE_MAX = 300;   // LinkedIn connection notes are cut off at 300 characters
const KINDS = { letter: "Cover letter / application email", note: "LinkedIn note to the recruiter",
  referral: "Referral request", follow: "Follow-up email" };

function defaultMessage(job, kind) {
  const s = db.settings, name = s.name || "", email = s.email || "";
  const pitch = s.pitch || "a software developer";
  const sign = `${name}\n${email}`.trim();
  const t = tracker[job.id] || {};
  if (kind === "note") {
    const text = job.linkedin_note ||
      `Hi, I came across the ${job.title} role${atCompany(job)} and would love to be considered. ` +
      `I'm ${pitch}. Happy to share my resume. Thank you! ${name}`;
    return { subject: "", text: text.slice(0, NOTE_MAX) };
  }
  if (kind === "referral") {
    return { subject: `Referral request: ${job.title}${atCompany(job)}`, text:
      `Hi,\n\nI hope you're doing well. I noticed ${job.company || "your company"} is hiring for ${job.title}:\n` +
      `${job.url}\n\nI'm ${pitch}, and I think I'd be a strong fit. Would you be open to referring me? ` +
      `I can send my resume and a short note you can forward.\n\nThank you so much!\n${sign}` };
  }
  if (kind === "follow") {
    const since = t.applied ? ` on ${day(t.applied)}` : "";
    return { subject: `Following up on ${job.title}`, text:
      `Hello ${job.company || "hiring"} team,\n\nI applied for the ${job.title} role${since} and wanted to ` +
      `check whether you need anything else from me. I remain very interested and happy to talk.\n\n` +
      `Thank you,\n${sign}` };
  }
  return { subject: `Application: ${job.title}`, text: job.letter ||
    `Hello ${job.company || "hiring"} team,\n\nI'm writing about the ${job.title} role. I'm ${pitch}, ` +
    `and I'd welcome a short conversation about how I can contribute.\n\nRegards,\n${sign}` };
}
function savedMessage(job, kind) {
  const saved = texts[`${kind}.${job.id}`];
  if (!saved) return null;
  if (saved.subject === undefined) {          // older follow-ups kept the subject in the text
    const m = /^Subject: (.*)\n\n/.exec(saved.text || "");
    if (m) return { subject: m[1], text: saved.text.slice(m[0].length) };
  }
  return { subject: saved.subject ?? defaultMessage(job, kind).subject, text: saved.text || "" };
}

let current = null, kind = "letter";
function fillMessage() {
  const m = savedMessage(current, kind) || defaultMessage(current, kind);
  $("msgType").value = kind;
  $("msgSubject").value = m.subject;
  $("msgText").value = m.text;
  const note = kind === "note";
  $("msgSubjectRow").hidden = note;
  $("mail").hidden = note;
  $("followDone").hidden = kind !== "follow";
  $("msgReset").hidden = !texts[`${kind}.${current.id}`];
  countNote();
}
function countNote() {
  const n = $("msgText").value.length;
  $("msgCount").textContent = kind === "note" ? `${n} / ${NOTE_MAX} characters` : "";
  $("msgCount").classList.toggle("over", kind === "note" && n > NOTE_MAX);
}
function openMessage(job, k) {
  current = job; kind = k;
  $("msgTitle").textContent = job.title;
  $("msgWho").textContent = [job.company, job.location, job.source].filter(Boolean).join(" · ");
  $("msgTo").value = (details[job.id] || {}).email || job.recruiter_email || "";
  $("apply").href = safeUrl(job.url);
  fillMessage();
  $("message").showModal();
}
function saveMessage() {
  texts[`${kind}.${current.id}`] = { text: $("msgText").value, subject: $("msgSubject").value, at: new Date().toISOString() };
  saveTexts();
  $("msgReset").hidden = false;
}
$("msgType").onchange = () => { kind = $("msgType").value; fillMessage(); };
$("msgText").oninput = () => { saveMessage(); countNote(); };
$("msgSubject").oninput = saveMessage;
$("msgTo").oninput = () => setDetail(current, "email", $("msgTo").value.trim());
$("msgReset").onclick = () => { delete texts[`${kind}.${current.id}`]; saveTexts(); fillMessage(); };
$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText($("msgText").value); toast("Copied"); }
  catch { $("msgText").select(); toast("Select the text and copy it"); }
};
$("close").onclick = () => $("message").close();
$("message").addEventListener("close", render);
$("followDone").onclick = () => {
  const t = tracker[current.id];
  if (!t) return;
  const now = new Date().toISOString();
  tracker[current.id] = { ...t, followed: now, ts: now };
  delete texts[`follow.${current.id}`];
  saveTracker();
  saveTexts();
  $("message").close();
  toast(`Follow-up recorded. Next reminder in ${db.settings.follow_up_days} days.`);
};
$("mail").onclick = () => {
  const to = $("msgTo").value.trim();
  const subject = encodeURIComponent($("msgSubject").value);
  const body = encodeURIComponent($("msgText").value);
  location.href = `mailto:${encodeURIComponent(to)}?subject=${subject}&body=${body}`;
};

/* ---------- interview prep sheet ---------- */
let prepJob = null;
function openPrep(job) {
  prepJob = job;
  const saved = texts[`prep.${job.id}`];
  $("prepTitle").textContent = `Interview prep: ${job.title}`;
  $("prepText").value = saved ? saved.text : db.preps[job.id].text;
  $("prep").showModal();
}
$("prepText").oninput = () => {
  texts[`prep.${prepJob.id}`] = { text: $("prepText").value, at: new Date().toISOString() };
  saveTexts();
};
$("prepCopy").onclick = () => navigator.clipboard.writeText($("prepText").value).then(() => toast("Copied"), () => {});
$("prepClose").onclick = () => $("prep").close();

/* ---------- details: interview, salary, notice, contact, notes ---------- */
const FIELDS = { dInterview: "interview", dRound: "round", dCtc: "ctc", dNotice: "notice", dContact: "contact", dNotes: "notes" };
let detailJob = null;
function setDetail(job, key, value) {
  details[job.id] = { ...(details[job.id] || {}), [key]: value, ts: new Date().toISOString() };
  saveDetails();
}
function openDetails(job) {
  detailJob = job;
  const d = details[job.id] || {};
  $("dTitle").textContent = job.title;
  $("dWho").textContent = [job.company, job.location, statusOf(job)].filter(Boolean).join(" · ");
  for (const [id, key] of Object.entries(FIELDS)) $(id).value = d[key] || "";
  $("dPrep").hidden = !db.preps[job.id];
  $("details").showModal();
}
for (const [id, key] of Object.entries(FIELDS)) $(id).addEventListener("input", () => setDetail(detailJob, key, $(id).value));
$("dPrep").onclick = () => { $("details").close(); openPrep(detailJob); };
$("dDone").onclick = () => $("details").close();
$("details").addEventListener("close", render);

// Calendar invite (.ics): one hour from the interview time, with a reminder an hour before.
function icsText(v) { return String(v || "").replace(/[\\;,]/g, (c) => `\\${c}`).replace(/\r?\n/g, "\\n"); }
function icsTime(d) { return d.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, ""); }
function icsFold(line) {        // the format wants lines of at most 75 characters
  const parts = [];
  for (let i = 0; i < line.length; i += 73) parts.push((i ? " " : "") + line.slice(i, i + 73));
  return parts.join("\r\n");
}
function calendarInvite(job, d) {
  const start = new Date(d.interview), end = new Date(start.getTime() + 36e5);
  const summary = `Interview${d.round ? ` (${d.round})` : ""}: ${job.title}${atCompany(job)}`;
  const description = [job.url, d.contact, d.notes].filter(Boolean).join("\n");
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//job-hunter//EN", "BEGIN:VEVENT",
    `UID:${job.id}-${icsTime(start)}@job-hunter`, `DTSTAMP:${icsTime(new Date())}`,
    `DTSTART:${icsTime(start)}`, `DTEND:${icsTime(end)}`,
    `SUMMARY:${icsText(summary)}`, `DESCRIPTION:${icsText(description)}`,
    "BEGIN:VALARM", "TRIGGER:-PT1H", "ACTION:DISPLAY", "DESCRIPTION:Interview in 1 hour", "END:VALARM",
    "END:VEVENT", "END:VCALENDAR"].map(icsFold).join("\r\n");
}
$("dCal").onclick = () => {
  const d = details[detailJob.id] || {};
  if (!d.interview || isNaN(new Date(d.interview))) { toast("Set the interview date and time first"); return; }
  const slug = (detailJob.company || "job").replace(/[^a-z0-9]+/gi, "-").toLowerCase();
  download(`interview-${slug}.ics`, calendarInvite(detailJob, d), "text/calendar");
};

/* ---------- toast ---------- */
let toastTimer = null;
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 2500);
}

/* ---------- export / backup ---------- */
function download(name, text, type) {
  const a = el("a", { href: URL.createObjectURL(new Blob([text], { type })), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
// Job titles and company names come from third parties. A cell starting with = + - @ (or a
// tab / carriage return) would run as a formula in Excel or Sheets, so prefix it with '.
const csvCell = (v) => {
  let s = String(v ?? "");
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return `"${s.replace(/"/g, '""')}"`;
};
$("csv").onclick = () => {
  const head = ["status", "score", "title", "company", "location", "source", "posted", "applied on",
    "followed up", "follow-up due", "interview", "round", "salary / ctc", "notice period", "contact",
    "recruiter email", "notes", "url"];
  const rows = allJobs().map((j) => {
    const t = tracker[j.id] || {}, d = details[j.id] || {};
    return [statusOf(j), j.score, j.title, j.company, j.location, j.source, j.posted, t.applied, t.followed,
      followUpDue(j) ? "yes" : "", (d.interview || "").replace("T", " "), d.round, d.ctc, d.notice, d.contact,
      d.email || j.recruiter_email, d.notes, j.url];
  });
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
  JSON.stringify({ version: 2, exported: new Date().toISOString(), tracker, texts, details }), "application/json");
$("restore").onchange = async (e) => {
  try {
    const incoming = JSON.parse(await e.target.files[0].text());
    if (!incoming || typeof incoming !== "object") throw new Error("not a backup");
    if (incoming.version === 2) {
      mergeNewer(tracker, incoming.tracker);
      mergeNewer(texts, incoming.texts);
      mergeNewer(details, incoming.details);
    } else {
      mergeNewer(tracker, incoming);           // older backups held only the tracker
    }
    saveTracker();
    saveTexts();
    saveDetails();
    render();
    toast("Backup restored");
  } catch { alert("That file is not a valid backup."); }
  e.target.value = "";                         // lets you pick the same file again
};

// Remember min score, sort, posted and layout between visits.
for (const id of ["min", "sort", "posted", "layout"]) if (prefs[id] != null) $(id).value = prefs[id];
["q", "min", "sort", "posted", "layout"].forEach((id) => $(id).addEventListener("input", () => {
  if (id !== "q") { prefs[id] = $(id).value; localStorage.setItem(PREFS, JSON.stringify(prefs)); }
  render();
}));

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

$("msgType").replaceChildren(...Object.entries(KINDS).map(([value, label]) => el("option", { value, textContent: label })));

fetch("jobs.json", { cache: "no-cache" })
  .then((r) => r.json())
  .then((d) => {
    db = { ...db, ...d, settings: { ...db.settings, ...(d.settings || {}) } };
    backfillSnapshots();
    render();
    showView(location.hash === "#news" ? "news" : "jobs");
  })
  .catch(() => { $("list").textContent = "No jobs.json yet. Run the hunter first."; render(); });
