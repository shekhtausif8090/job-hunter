"use strict";
/* AI News view. Relies on helpers from app.js (el, safeUrl, ago, db, $). */

const NEWS_PREF = "job-hunter.newsfilters.v1";

function loadPrefs() {
  try { return JSON.parse(localStorage.getItem(NEWS_PREF)) || {}; } catch { return {}; }
}

function fillSelect(select, label, values, chosen) {
  select.replaceChildren(el("option", { value: "", textContent: `All ${label}` }),
    ...values.map((v) => el("option", { value: v, textContent: v, selected: v === chosen })));
}

function setFilter(id, value) {
  $(id).value = value;
  savePrefs();
  window.renderNews();
}

function savePrefs() {
  localStorage.setItem(NEWS_PREF, JSON.stringify({
    c: $("nCompany").value, k: $("nCountry").value, t: $("nType").value, d: $("nDays").value }));
}

function chip(text, id) {
  return el("span", { textContent: text, role: "button", tabIndex: 0,
    onclick: () => setFilter(id, text), onkeydown: (e) => { if (e.key === "Enter") setFilter(id, text); } });
}

window.renderNews = function renderNews() {
  const stories = (db.news && db.news.stories) || [];
  const prefs = loadPrefs();
  const uniq = (key) => [...new Set(stories.flatMap((s) => [].concat(s[key])))].sort();

  if (!$("nCompany").dataset.ready) {          // fill filters once per load
    fillSelect($("nCompany"), "companies", uniq("companies"), prefs.c);
    fillSelect($("nCountry"), "countries", uniq("countries"), prefs.k);
    fillSelect($("nType"), "types", uniq("type"), prefs.t);
    if (prefs.d) $("nDays").value = prefs.d;
    $("nCompany").dataset.ready = "1";
    ["nq", "nCompany", "nCountry", "nType", "nDays"].forEach((id) =>
      $(id).addEventListener("input", () => { savePrefs(); window.renderNews(); }));
  }

  const q = $("nq").value.trim().toLowerCase();
  const days = Number($("nDays").value);
  const shown = stories.filter((s) =>
    (!$("nCompany").value || s.companies.includes($("nCompany").value)) &&
    (!$("nCountry").value || s.countries.includes($("nCountry").value)) &&
    (!$("nType").value || s.type === $("nType").value) &&
    (!s.published || (Date.now() - new Date(s.published)) / 864e5 <= days) &&
    (!q || s.title.toLowerCase().includes(q)));

  const brief = db.news && db.news.briefing;
  $("briefing").replaceChildren(el("h2", { textContent: "AI briefing" }),
    el("pre", { className: "wrap", textContent: brief || "No news yet. Enable `news` in profile.json and run the hunter." }));

  $("newsList").replaceChildren(...(shown.length ? shown.map((s) => {
    const tags = el("div", { className: "tags" });
    [...s.companies.map((c) => chip(c, "nCompany")), ...s.countries.map((c) => chip(c, "nCountry")), chip(s.type, "nType")]
      .forEach((c) => tags.append(c));
    return el("article", { className: "card" },
      el("h3", {}, el("a", { href: safeUrl(s.url), target: "_blank", rel: "noopener noreferrer", textContent: s.title })),
      el("div", { className: "muted", textContent: [s.source, ago(s.published)].filter(Boolean).join(" · ") }),
      tags);
  }) : [el("p", { className: "muted", textContent: "No stories match these filters." })]));
};
