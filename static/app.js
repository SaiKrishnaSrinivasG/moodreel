const $ = (sel) => document.querySelector(sel);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const YOUTUBE_KEY = /^[A-Za-z0-9_-]{6,20}$/;
const prefs = load("moodreel.prefs", { services: [], family: false, language: "en" });
const state = {
  mode: "mood", tab: "mood", language: prefs.language, era: "any", length: "any",
  services: prefs.services, family: prefs.family,
  mood: null, direction: "flip", genres: [], ask: "", page: 1,
};
const EXAMPLES = [
  "Light-hearted Adam Sandler comedies",
  "Sci-fi like Inception",
  "90s Tamil romance",
  "Feeling low, want something funny",
  "A heist movie with a twist",
];
const taste = load("moodreel", { liked: [], disliked: [] });
let saved = load("moodreel.saved", []).filter((m) => m && Number.isInteger(m.id) && typeof m.title === "string");
let options;

const PALETTES = {
  default: ["#f2b45a", "#5b6cff", "#c2410c"],
  depressed: ["#3b5bdb", "#7048e8", "#1e3a8a"],
  chill: ["#12b886", "#1c7ed6", "#0b7285"],
  happy: ["#fab005", "#fd7e14", "#f06595"],
  informative: ["#15aabf", "#4c6ef5", "#0ca678"],
  anxious: ["#be4bdb", "#5f3dc4", "#364fc7"],
  bored: ["#f06595", "#845ef7", "#20c997"],
  romantic: ["#e64980", "#fa5252", "#ae3ec9"],
  angry: ["#e03131", "#f76707", "#862e9c"],
  lonely: ["#748ffc", "#3bc9db", "#9775fa"],
  top: ["#fcc419", "#e8590c", "#5c7cfa"],
  foryou: ["#f783ac", "#9775fa", "#ff8787"],
};

const ICONS = {
  heart: "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z",
  cross: "M6 6l12 12M18 6L6 18",
  bookmark: "M7 4h10v16l-5-4-5 4z",
  play: "M8 5v14l11-7z",
};

function load(key, fallback) {
  try {
    const value = JSON.parse(localStorage.getItem(key));
    return value && typeof value === typeof fallback && Array.isArray(value) === Array.isArray(fallback) ? value : fallback;
  } catch {
    return fallback;
  }
}

function persist() {
  localStorage.setItem("moodreel", JSON.stringify(taste));
  localStorage.setItem("moodreel.saved", JSON.stringify(saved));
  localStorage.setItem("moodreel.prefs", JSON.stringify({ services: state.services, family: state.family, language: state.language }));
  const n = taste.liked.length;
  $("#history").textContent = n ? `Based on ${n} film${n > 1 ? "s" : ""} you loved.` : "Like a few films and personal picks will show up here.";
  $("#clear").hidden = !n && !taste.disliked.length;
  $("#watchlist-count").textContent = saved.length || "";
}

function el(tag, props = {}, children = []) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false && c !== ""));
  return node;
}

function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

const safeUrl = (url) => (typeof url === "string" && url.startsWith("https://") ? url : null);
const external = (href, text, className = "") => el("a", { href, textContent: text, className, target: "_blank", rel: "noopener noreferrer" });
const status = (text = "", error = false) => Object.assign($("#status"), { textContent: text, className: error ? "status error" : "status" });
const runtime = (min) => (min ? `${Math.floor(min / 60)}h ${String(min % 60).padStart(2, "0")}m` : null);
const certLabel = (m) => (m.cert ? (m.cert_region === "IN" ? `${m.cert} (India)` : m.cert) : null);
const title = (g) => (g === "scifi" ? "Sci-fi" : g[0].toUpperCase() + g.slice(1));

function chip(label, active, onClick) {
  return el("button", { type: "button", className: active ? "chip active" : "chip", textContent: label, ariaPressed: String(active), onclick: onClick });
}

function chips(target, entries, isActive, onPick) {
  $(target).replaceChildren(...entries.map(([key, label]) => chip(label, isActive(key), () => { onPick(key); render(); })));
}

function render() {
  chips("#languages", Object.entries(options.languages), (k) => k === state.language, (k) => (state.language = k));
  chips("#eras", Object.entries(options.eras), (k) => k === state.era, (k) => (state.era = k));
  chips("#lengths", Object.entries(options.runtimes), (k) => k === state.length, (k) => (state.length = k));
  chips("#services", Object.entries(options.services), (k) => state.services.includes(k), (k) => {
    state.services = state.services.includes(k) ? state.services.filter((x) => x !== k) : [...state.services, k];
  });
  chips("#moods", Object.entries(options.moods).map(([k, m]) => [k, m.label]), (k) => k === state.mood, (k) => (state.mood = k));
  chips("#genres", options.genres.map((g) => [g, title(g)]), (k) => state.genres.includes(k), (k) => {
    state.genres = state.genres.includes(k) ? state.genres.filter((x) => x !== k) : [...state.genres, k].slice(-3);
  });

  const m = options.moods[state.mood];
  $("#direction-field").hidden = !m;
  if (m) chips("#directions", ["flip", "match"].map((d) => [d, m[d]]), (d) => d === state.direction, (d) => (state.direction = d));

  $("#family").checked = state.family;
  document.querySelectorAll(".segmented button").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === state.tab);
    b.setAttribute("aria-selected", String(b.dataset.mode === state.tab));
  });
  for (const name of ["mood", "genre", "top", "foryou"]) $(`#${name}-panel`).hidden = name !== state.tab;
  persist();
  paint();
}

function paint() {
  const key = state.mode === "mood" ? state.mood || "default" : PALETTES[state.mode] ? state.mode : "default";
  document.querySelectorAll(".orb").forEach((orb, i) => (orb.style.backgroundColor = PALETTES[key][i]));
}

function summary() {
  const parts = [options.languages[state.language]];
  if (state.era !== "any") parts.push(options.eras[state.era]);
  if (state.mode === "mood" && state.mood) parts.push(`${options.moods[state.mood].label}, ${options.moods[state.mood][state.direction]}`);
  if (state.mode === "genre") parts.push(state.genres.map(title).join(" or "));
  if (state.mode === "ask") parts.push(`"${state.ask}"`);
  if (state.mode === "top") parts.push("Top rated");
  if (state.mode === "foryou") parts.push("For you");
  if (state.length !== "any") parts.push(options.runtimes[state.length]);
  if (state.services.length) parts.push(state.services.map((s) => options.services[s]).join(", "));
  if (state.family) parts.push("Family friendly");
  return parts.join(" · ");
}

function collapse(on) {
  $("#controls").hidden = on;
  $("#summary").hidden = !on;
  $("#panel").classList.toggle("collapsed", on);
  if (on) $("#summary-text").textContent = summary();
}

// ---------- cards ----------

function ratings(m) {
  const imdbUrl = m.imdb_id ? `https://www.imdb.com/title/${encodeURIComponent(m.imdb_id)}/` : null;
  return el("div", { className: "ratings" }, [
    m.score && el("span", { className: "pill accent", textContent: `Score ${m.score}`, title: `Average of ${m.sources} rating sources` }),
    m.imdb && imdbUrl && external(imdbUrl, `IMDb ${m.imdb}`, "pill"),
    m.rt && el("span", { className: "pill", textContent: `RT ${m.rt}` }),
    m.metacritic && el("span", { className: "pill", textContent: `MC ${m.metacritic}` }),
    !m.imdb && m.tmdb_rating && el("span", { className: "pill", textContent: `TMDB ${Number(m.tmdb_rating).toFixed(1)}` }),
  ]);
}

function meta(m) {
  const bits = [m.year, runtime(m.runtime), certLabel(m)].filter(Boolean);
  return el("p", { className: "meta", textContent: bits.join(" · ") });
}

function providers(label, list, link, max) {
  if (!list || !list.length) return null;
  const shown = list.slice(0, max);
  const extra = list.length - shown.length;
  return el("div", { className: "providers" }, [
    el("span", { textContent: label }),
    ...shown.map((p) => el("a", { href: safeUrl(p.url) || "#", target: "_blank", rel: "noopener noreferrer", title: p.name, ariaLabel: p.name },
      [safeUrl(p.logo) ? el("img", { src: p.logo, alt: "" }) : el("span", { className: "name", textContent: p.name })])),
    extra > 0 && safeUrl(link) && external(link, `+${extra}`, "more-count"),
  ]);
}

function watch(w, max = 4) {
  if (!w || (!w.stream.length && !w.rent.length)) return el("p", { className: "watch muted", textContent: "Not streaming in the US right now" });
  return el("div", { className: "watch" }, [
    providers("Stream", w.stream, w.link, max),
    providers("Rent", w.rent, w.link, max),
    safeUrl(w.link) && external(w.link, "All options via JustWatch", "more"),
  ]);
}

function actions(m, onChange) {
  const btn = (name, label, isOn, toggle) => {
    const b = el("button", { type: "button", title: label, ariaLabel: label, ariaPressed: String(isOn()), className: isOn() ? "active" : "" }, [icon(name)]);
    b.onclick = () => {
      toggle();
      persist();
      b.classList.toggle("active", isOn());
      b.ariaPressed = String(isOn());
      onChange();
    };
    return b;
  };
  const mark = (kind) => () => {
    const other = kind === "liked" ? "disliked" : "liked";
    taste[other] = taste[other].filter((x) => x !== m.id);
    taste[kind] = taste[kind].includes(m.id) ? taste[kind].filter((x) => x !== m.id) : [...taste[kind], m.id].slice(-100);
  };
  const box = el("div", { className: "actions-row" });
  const like = btn("heart", "Loved it", () => taste.liked.includes(m.id), mark("liked"));
  const skip = btn("cross", "Not for me", () => taste.disliked.includes(m.id), mark("disliked"));
  const save = btn("bookmark", "Save to watchlist", () => saved.some((s) => s.id === m.id), () => {
    saved = saved.some((s) => s.id === m.id) ? saved.filter((s) => s.id !== m.id) : [m, ...saved].slice(0, 60);
  });
  like.addEventListener("click", () => skip.classList.toggle("active", taste.disliked.includes(m.id)));
  skip.addEventListener("click", () => like.classList.toggle("active", taste.liked.includes(m.id)));
  box.append(like, skip, save);
  return box;
}

function card(m, i) {
  const article = el("article", { className: taste.disliked.includes(m.id) ? "card dimmed" : "card" });
  article.style.animationDelay = `${i * 60}ms`;
  const open = el("button", { type: "button", className: "poster-btn", ariaLabel: `More about ${m.title}` }, [
    safeUrl(m.poster) ? el("img", { className: "poster", src: m.poster, alt: "", loading: "lazy" }) : el("div", { className: "poster" }),
    m.trailer && el("span", { className: "play-badge" }, [icon("play"), "Trailer"]),
  ]);
  open.onclick = () => openSheet(m);
  article.append(
    open,
    el("div", { className: "body" }, [
      el("div", { className: "title-row" }, [
        el("h3", {}, [el("button", { type: "button", className: "title-btn", textContent: m.title, onclick: () => openSheet(m) })]),
        actions(m, () => article.classList.toggle("dimmed", taste.disliked.includes(m.id))),
      ]),
      meta(m),
      ratings(m),
      el("p", { className: "synopsis", textContent: m.overview }),
      m.why && el("p", { className: "why", textContent: m.why }),
      watch(m.watch),
    ]),
  );
  return article;
}

function skeleton() {
  return el("div", { className: "card skeleton", ariaHidden: "true" }, [
    el("div", { className: "poster shimmer" }),
    el("div", { className: "body" }, [el("div", { className: "line shimmer w70" }), el("div", { className: "line shimmer w40" }),
      el("div", { className: "line shimmer" }), el("div", { className: "line shimmer" }), el("div", { className: "line shimmer w60" })]),
  ]);
}

function mini(m) {
  return el("div", { className: "mini" }, [
    safeUrl(m.poster) ? el("img", { src: m.poster, alt: "", loading: "lazy" }) : el("div", { className: "poster" }),
    el("span", { textContent: m.title }),
  ]);
}

// ---------- detail sheet ----------

function openSheet(m) {
  const sheet = $("#sheet");
  const hero = el("div", { className: "sheet-hero" });
  if (safeUrl(m.backdrop)) hero.style.backgroundImage = `url("${m.backdrop}")`;

  const trailerBox = el("div", { className: "trailer" });
  const key = YOUTUBE_KEY.test(m.trailer || "") ? m.trailer : null;
  const play = key && el("button", { type: "button", className: "primary play" }, [icon("play"), "Play trailer"]);
  if (play) {
    play.onclick = () => {
      const frame = el("iframe", {
        src: `https://www.youtube-nocookie.com/embed/${key}?autoplay=1&rel=0`,
        title: `${m.title} trailer`, allowFullscreen: true, referrerPolicy: "strict-origin-when-cross-origin",
      });
      frame.setAttribute("allow", "autoplay; encrypted-media; picture-in-picture");
      trailerBox.replaceChildren(frame);
      play.remove();
    };
  }

  const people = [
    m.director && el("p", {}, [el("span", { className: "soft", textContent: "Director " }), m.director]),
    m.cast && m.cast.length && el("p", {}, [el("span", { className: "soft", textContent: "Starring " }), m.cast.join(", ")]),
  ];

  sheet.replaceChildren(
    el("button", { type: "button", className: "close", ariaLabel: "Close", onclick: () => sheet.close() }, [icon("cross")]),
    hero,
    el("div", { className: "sheet-body" }, [
      el("div", { className: "sheet-head" }, [
        safeUrl(m.poster) && el("img", { className: "sheet-poster", src: m.poster, alt: "" }),
        el("div", {}, [
          el("h2", { id: "sheet-title", textContent: m.title }),
          meta(m),
          m.genres && m.genres.length && el("p", { className: "genres", textContent: m.genres.join(" · ") }),
          ratings(m),
          el("div", { className: "sheet-actions" }, [play, actions(m, () => {})]),
        ]),
      ]),
      trailerBox,
      m.why && el("p", { className: "why", textContent: m.why }),
      el("p", { className: "overview", textContent: m.overview }),
      ...people,
      watch(m.watch, 8),
    ]),
  );
  sheet.showModal();
}

// ---------- requests ----------

function baseParams() {
  const params = new URLSearchParams({ language: state.language, era: state.era, length: state.length, page: state.page });
  if (state.services.length) params.set("services", state.services.join(","));
  if (state.family) params.set("family", "true");
  params.set("skip", [...taste.liked, ...taste.disliked].slice(-100).join(","));
  return params;
}

function requestUrl() {
  const params = baseParams();
  if (state.mode === "mood") {
    if (!state.mood) return null;
    params.set("mood", state.mood);
    params.set("direction", state.direction);
    return `/api/recommend?${params}`;
  }
  if (state.mode === "genre") {
    if (!state.genres.length) return null;
    params.set("genre", state.genres.join(","));
    return `/api/recommend?${params}`;
  }
  if (state.mode === "ask") {
    if (state.ask.length < 3) return null;
    params.set("text", state.ask);
    return `/api/ask?${params}`;
  }
  if (state.mode === "top") return `/api/top?${params}`;
  if (!taste.liked.length) return null;
  params.set("liked", taste.liked.slice(-5).join(","));
  return `/api/for-you?${params}`;
}

function showSupport(support) {
  const box = $("#support");
  box.hidden = !support;
  if (support && safeUrl(support.url)) box.replaceChildren(`${support.text} `, external(support.url, "findahelpline.com"));
}

function emptyMessage() {
  const narrowed = state.length !== "any" || state.services.length || state.family || state.era !== "any";
  return narrowed
    ? "No films match all your filters. Try a longer length, more services or any era."
    : "Nothing found. Try another language or mood.";
}

async function recommend() {
  const url = requestUrl();
  if (!url) {
    const need = { mood: "Pick a mood first.", ask: "Type at least a few words.", genre: "Pick at least one genre.", foryou: "Like a few films first." };
    return status(need[state.mode], true);
  }

  $("#go").disabled = true;
  shareUrl();
  status();
  collapse(true);
  $("#results-title").hidden = true;
  $("#also").hidden = true;
  $("#results").replaceChildren(...Array.from({ length: 5 }, skeleton));
  $("#results").scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  try {
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Something went wrong.");

    $("#results").replaceChildren(...data.picks.map(card));
    $("#also-list").replaceChildren(...data.also_try.map(mini));
    $("#also").hidden = !data.picks.length;
    $("#also-list").hidden = !data.also_try.length;
    $("#also").querySelector("h2").hidden = !data.also_try.length;
    $("#shuffle").hidden = state.mode === "foryou";
    if (data.understood) status(`Searched for: ${data.understood}`);
    if (!data.picks.length && !data.support) status(emptyMessage(), true);
    showSupport(data.support);
  } catch (err) {
    $("#results").replaceChildren();
    status(err.message, true);
  } finally {
    $("#go").disabled = false;
  }
}

function showWatchlist() {
  collapse(false);
  showSupport(null);
  status();
  $("#also").hidden = true;
  $("#results-title").hidden = false;
  $("#results-title").textContent = saved.length ? "Your watchlist" : "Your watchlist is empty. Tap the bookmark on any film to save it.";
  $("#results").replaceChildren(...saved.map(card));
  $("#results-title").scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
}

function surprise() {
  const keys = Object.keys(options.moods);
  Object.assign(state, {
    mode: "mood",
    tab: "mood",
    mood: keys[Math.floor(Math.random() * keys.length)],
    direction: Math.random() < 0.5 ? "match" : "flip",
    page: 1 + Math.floor(Math.random() * 3),
  });
  render();
  recommend();
}

function fromUrl() {
  const q = new URLSearchParams(location.search);
  if (options.languages[q.get("lang")]) state.language = q.get("lang");
  if (options.eras[q.get("era")]) state.era = q.get("era");
  if (options.runtimes[q.get("len")]) state.length = q.get("len");
  if (!options.moods[q.get("mood")]) return false;
  state.mood = q.get("mood");
  if (["match", "flip"].includes(q.get("dir"))) state.direction = q.get("dir");
  return true;
}

function shareUrl() {
  if (state.mode !== "mood" || !state.mood) return history.replaceState(null, "", location.pathname);
  const q = new URLSearchParams({ lang: state.language, era: state.era, len: state.length, mood: state.mood, dir: state.direction });
  history.replaceState(null, "", `?${q}`);
}

// ---------- background ----------

async function loadWall() {
  const res = await fetch("/api/wall");
  const posters = res.ok ? (await res.json()).posters.filter((p) => safeUrl(p.poster)) : [];
  if (!posters.length) return;
  posters.sort(() => Math.random() - 0.5);
  const tracks = Array.from({ length: 5 }, (_, r) => {
    const row = Array.from({ length: 14 }, (_, i) => posters[(i * 5 + r) % posters.length]);
    return el("div", { className: "track" }, [...row, ...row].map((p) => el("img", { src: p.poster, alt: "" })));
  });
  $("#wall").replaceChildren(...tracks);
  setTimeout(() => $("#wall").classList.add("on"), 150);
}

function parallax() {
  if (calm) return;
  let ticking = false;
  addEventListener("scroll", () => {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(() => {
      $("#wall").style.translate = `0 ${Math.min(scrollY, innerHeight) * 0.3}px`;
      ticking = false;
    });
  }, { passive: true });
}

async function init() {
  options = await (await fetch("/api/options")).json();
  if (!options.languages[state.language]) state.language = "en";
  state.services = state.services.filter((s) => options.services[s]);
  render();
  loadWall();
  parallax();

  document.querySelectorAll(".segmented button").forEach((b) => (b.onclick = () => { state.tab = state.mode = b.dataset.mode; status(); render(); }));
  $("#family").onchange = (e) => { state.family = e.target.checked; render(); };
  $("#go").onclick = () => { state.mode = state.tab; state.page = 1; recommend(); };
  $("#surprise").onclick = surprise;
  $("#shuffle").onclick = () => { state.page = (state.page % 5) + 1; recommend(); };
  $("#clear").onclick = () => { taste.liked = []; taste.disliked = []; persist(); };
  $("#edit").onclick = () => { collapse(false); $("#panel").scrollIntoView({ behavior: calm ? "auto" : "smooth" }); };
  $("#ask").onsubmit = (e) => {
    e.preventDefault();
    Object.assign(state, { mode: "ask", ask: $("#ask-text").value.trim(), page: 1 });
    render();
    recommend();
  };
  $("#examples").replaceChildren(...EXAMPLES.map((text) => chip(text, false, () => {
    $("#ask-text").value = text;
    Object.assign(state, { mode: "ask", ask: text, page: 1 });
    render();
    recommend();
  })));
  $("#watchlist-open").onclick = showWatchlist;
  $("#about-open").onclick = () => $("#about").showModal();
  $("#sheet").addEventListener("close", () => $("#sheet").replaceChildren());
  for (const d of [$("#sheet"), $("#about")]) d.addEventListener("click", (e) => { if (e.target === d) d.close(); });

  if (fromUrl()) { render(); recommend(); }
}

init();
