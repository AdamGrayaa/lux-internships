const $ = id => document.getElementById(id);
const KEY = "lux-internships";
const CITY = { luxembourg: "Luxembourg", amsterdam: "Amsterdam" };
const COLOURS = { Amazon: "#b85c00", Accenture: "#8a00d4", ING: "#d64a00", PwC: "#b3400a", Wavestone: "#4b2a8f",
  "Lombard Odier": "#33475b", "Swiss Life": "#c3213a", Philips: "#0b5ed7", Databricks: "#d9341f", Optiver: "#d1390f",
  IMC: "#0a3d62", Mollie: "#111111", Accor: "#1b2a5c", KPMG: "#00338d", HelloFresh: "#3d7a0c", Adyen: "#077a35" };
const SHORT = 3; // weeks
let data = null, firms = [], tab = "it", city = "", shortOnly = false, mine = {};
try { mine = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}

function el(tag, { text, ...props } = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  if (text) node.textContent = text;
  node.append(...children);
  return node;
}

function ago(date) {
  const days = Math.max(0, Math.floor((Date.now() - new Date(date)) / 864e5));
  if (days === 0) return "today";
  if (days === 1) return "yesterday";
  return days < 60 ? `${days} days ago` : `${Math.floor(days / 30)} months ago`;
}

function setStatus(job, status) {
  if (status) mine[job.id] = { status, job }; else delete mine[job.id];
  try { localStorage.setItem(KEY, JSON.stringify(mine)); } catch {}
  render();
}

// A saved internship has closed if its employer was read and no longer lists it.
function closed(job) {
  return !job.about && !data.jobs.some(j => j.id === job.id) &&
    data.sources.some(s => s.name === job.company && s.place === (job.place || "luxembourg") && s.ok);
}

function card(job) {
  const status = mine[job.id]?.status, place = CITY[job.place] || "Luxembourg";
  const logo = el("div", { className: "logo", text: job.company[0], ariaHidden: "true" });
  logo.style.background = COLOURS[job.company] || "#3b4470";
  const link = el("a", { text: job.title, target: "_blank", rel: "noopener" });
  if (job.url.startsWith("https://")) link.href = job.url;
  const posted = job.posted ? `. Posted ${ago(job.posted)}` : "";
  const info = el("div", { className: "info" }, link, el("p", { text: job.about ? `${job.city}. ${job.about}` : `${job.company}, ${place}${posted}` }));

  const tags = el("div", { className: "tags" });
  if (closed(job)) tags.append(el("span", { text: "No longer listed" }));
  if (job.answer) tags.append(el("span", { className: /intern/.test(job.answer) ? "new" : "", text: job.answer }));
  if (job.length) tags.append(el("span", { text: job.length }));
  if (job.cloud && tab !== "it") tags.append(el("span", { className: "cloud", text: "Mentions cloud" }));
  if (job.posted && Date.now() - new Date(job.posted) < 7 * 864e5) tags.append(el("span", { className: "new", text: "New this week" }));
  if (tags.children.length) info.append(tags);
  if (status) {
    const applied = el("button", { className: "applied", text: job.about ? (status === "applied" ? "Contacted" : "Mark as contacted") : status === "applied" ? "Applied" : "Mark as applied" });
    applied.setAttribute("aria-pressed", status === "applied");
    applied.onclick = () => setStatus(job, status === "applied" ? "saved" : "applied");
    info.append(applied);
  }

  const save = el("button", { className: "save", innerHTML: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h12v18l-6-5-6 5z"/></svg>' });
  save.setAttribute("aria-label", job.about ? `Save ${job.title}` : `Save ${job.title} at ${job.company}`);
  save.setAttribute("aria-pressed", Boolean(status));
  save.onclick = () => setStatus(job, status ? "" : "saved");
  return el("li", {}, logo, info, save);
}

function render() {
  if (!data) return;
  const words = $("search").value.trim().toLowerCase();
  const here = jobs => jobs.filter(j => !city || (j.place || "luxembourg") === city);
  const lists = {
    it: here(data.jobs.filter(j => j.it)),
    all: here(data.jobs),
    firms: here(firms),
    mine: here(Object.values(mine).map(m => data.jobs.find(j => j.id === m.job.id) || m.job)),
  };
  const unknown = lists[tab].filter(j => !j.weeks).length;
  if (shortOnly) for (const name of ["it", "all", "mine"]) lists[name] = lists[name].filter(j => j.weeks && j.weeks <= SHORT);
  $("short").hidden = tab === "firms";
  $("intro").hidden = tab !== "firms";
  $("short").setAttribute("aria-pressed", shortOnly);
  for (const button of $("tabs").children) {
    button.setAttribute("aria-pressed", button.dataset.tab === tab);
    button.querySelector("span").textContent = lists[button.dataset.tab].length;
  }
  for (const button of $("cities").children) button.setAttribute("aria-pressed", button.dataset.city === city);

  const jobs = lists[tab].filter(j => `${j.title} ${j.company} ${j.city}`.toLowerCase().includes(words));
  const parts = tab === "it"
    ? [["Cloud in the advert", jobs.filter(j => j.cloud)], ["Other IT roles", jobs.filter(j => !j.cloud)]]
    : [["", jobs]];
  $("jobs").replaceChildren(...parts.filter(([, found]) => found.length).flatMap(([heading, found]) =>
    [...(heading ? [el("h2", { text: heading })] : []), el("ul", {}, ...found.map(card))]));

  $("message").textContent = jobs.length ? "" :
    shortOnly && !words && (tab === "it" || tab === "all") ? `No advert here says 3 weeks or less right now. ${unknown} give no length, so those employers are worth asking. The Small firms tab has more to contact.` :
    words ? "Nothing here matches that search. Try a shorter word, or look under All." :
    tab === "mine" ? "Nothing saved yet. Tap the bookmark on an internship to keep it here." :
    "Nothing open here right now. Try the other city, or look under All.";
}

$("tabs").onclick = event => { const b = event.target.closest("button"); if (b) { tab = b.dataset.tab; render(); } };
$("cities").onclick = event => { const b = event.target.closest("button"); if (b) { city = b.dataset.city; render(); } };
$("short").onclick = () => { shortOnly = !shortOnly; render(); };
$("search").oninput = render;

// Companies to write to. The list is kept by hand in companies.json.
fetch("/companies.json").then(r => r.json()).then(list => {
  firms = list.map(f => ({ ...f, id: `firm-${f.name}`, title: f.name, company: f.name }));
  render();
}).catch(() => {});

fetch("/api/jobs").then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(result => {
  data = result;
  $("jobs").removeAttribute("aria-busy");
  const names = place => [...new Set(data.sources.filter(s => s.ok && s.place === place).map(s => s.name))].sort().join(", ");
  const failed = data.sources.filter(s => !s.ok).map(s => `${s.name} in ${CITY[s.place]}`);
  const employers = new Set(data.sources.filter(s => s.ok).map(s => s.name)).size;
  const minutes = Math.floor((Date.now() - new Date(data.checked_at)) / 6e4);
  const when = minutes < 2 ? "just now" : minutes < 60 ? `${minutes} minutes ago` : minutes < 120 ? "an hour ago" : `${Math.floor(minutes / 60)} hours ago`;
  $("summary").textContent = `${data.jobs.filter(j => j.it).length} cloud and IT roles open now. We checked ${employers} employers ${when}.`;
  $("sources").textContent = `Luxembourg: ${names("luxembourg")}. Amsterdam: ${names("amsterdam")}.` +
    (failed.length ? ` Couldn't be read this time: ${failed.join(", ")}.` : "");
  render();
}).catch(() => {
  $("jobs").replaceChildren();
  $("summary").textContent = "";
  $("message").textContent = "The job feeds couldn't be loaded. Reload the page in a minute.";
});
