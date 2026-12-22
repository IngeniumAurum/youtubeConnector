"use strict";
// Titles and search terms come from YouTube, so everything is added as text, never as HTML.
const $ = (id) => document.getElementById(id);
const has = (v) => v !== null && v !== undefined && v !== "";
const whole = new Intl.NumberFormat("en-GB");
const num = (v) => (has(v) ? whole.format(Math.round(Number(v))) : "–");
const hours = (m) => (!has(m) ? "–" : m < 60 ? `${Math.round(m)} min` : (m >= 6000 ? num(m / 60) : (m / 60).toFixed(1)) + " h");
const pct = (v) => (has(v) ? Number(v).toFixed(1) + "%" : "–");
const clock = (s) => {
  if (!has(s)) return "–";
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
};
const day = (text, year) => new Date(text + "T00:00:00Z").toLocaleDateString("en-GB",
  { day: "numeric", month: "short", year: year ? "numeric" : undefined, timeZone: "UTC" });
// A full timestamp, on the viewer's own calendar.
const localDay = (text) => new Date(text).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const moment = (text) => new Date(text).toLocaleString("en-GB",
  { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
const seconds = (iso) => {
  const m = /^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/.exec(iso || "");
  return m ? (m[1] || 0) * 86400 + (m[2] || 0) * 3600 + (m[3] || 0) * 60 + Number(m[4] || 0) : null;
};

const NAMES = {
  SHORTS: "Shorts feed", YT_SEARCH: "YouTube search", RELATED_VIDEO: "Suggested videos", SUBSCRIBER: "Home and subscriptions",
  YT_CHANNEL: "Channel pages", YT_OTHER_PAGE: "Other YouTube pages", EXT_URL: "Other sites and apps", PLAYLIST: "Playlists",
  NO_LINK_OTHER: "Direct or unknown", NO_LINK_EMBEDDED: "Embedded players", END_SCREEN: "End screens", NOTIFICATION: "Notifications",
  MOBILE: "Phone", TV: "TV", DESKTOP: "Computer", TABLET: "Tablet", GAME_CONSOLE: "Game console", UNKNOWN_PLATFORM: "Unknown",
};
const label = (code) => NAMES[code] || String(code).toLowerCase().replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const country = (code) => {
  if (code === "ZZ") return "Unknown";
  try { return new Intl.DisplayNames("en", { type: "region" }).of(code); } catch { return code; }
};
const KINDS = { shorts: ["Shorts", "c1"], videoondemand: ["Long videos", "c2"], livestream: ["Live streams", "c3"], posts: ["Posts", "c4"],
  creatorcontenttypeunspecified: ["Type unknown", "c0"], unspecified: ["Type unknown", "c0"] };
const kindKey = (code) => String(code).toLowerCase().replaceAll("_", "");
const kind = (code) => KINDS[kindKey(code)] || [label(code), "c0"];
const kindOrder = (code) => (Object.keys(KINDS).indexOf(kindKey(code)) + 1 || 99);

function el(tag, attrs = {}, ...children) {
  const svg = ["svg", "path", "line", "circle", "text", "rect"].includes(tag);
  const node = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (has(v)) node.setAttribute(k, v);
  node.append(...children.filter(has));
  return node;
}
const link = (v) => (v.url ? el("a", { href: v.url, target: "_blank", rel: "noreferrer" }, v.title) : v.title);

function table(columns, rows) {
  return el("div", { class: "scroll", tabindex: 0, role: "region", "aria-label": "Table" }, el("table", {},
    el("thead", {}, el("tr", {}, ...columns.map(([name, , text]) => el("th", { scope: "col", class: text ? null : "num" }, name)))),
    el("tbody", {}, ...rows.map((r) => el("tr", {}, ...columns.map(([, get, text]) => el("td", { class: text ? null : "num" }, get(r))))))));
}
const asTable = (columns, rows) => el("details", {}, el("summary", {}, "Show as table"), table(columns, rows));

function card(title, size, part, fill, extra) {
  const box = el("section", { class: "card " + size }, el("div", { class: "head" }, el("h2", {}, title), extra));
  if (part.error) box.append(el("p", { class: "muted" }, part.error));
  else {
    box.append(...[fill(part.data)].flat().filter(has));
    for (const note of part.data.notes || []) box.append(el("p", { class: "note" }, note.replaceAll("engagedViews", "engaged views")));
  }
  return box;
}
const empty = () => el("p", { class: "muted" }, "YouTube has no data here for this period. That does not mean zero.");

function showTip(x, y, title, rows) {
  const tip = $("tip");
  tip.replaceChildren(el("div", { class: "muted" }, title),
    ...rows.map(([value, name]) => el("div", {}, el("b", {}, value), el("span", { class: "muted" }, name))));
  tip.hidden = false;
  const box = tip.getBoundingClientRect();
  tip.style.left = Math.max(8, Math.min(x + 14, innerWidth - box.width - 8)) + "px";
  tip.style.top = Math.max(8, y - box.height - 12) + "px";
}
const hideTip = () => { $("tip").hidden = true; };

function niceStep(top) {
  const rough = Math.max(top, 1e-9) / 4, power = 10 ** Math.floor(Math.log10(rough));
  return [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= rough);
}

// points: [{y or null, x label, tip rows}]. A missing day breaks the line; it is not drawn as zero.
function lineChart({ points, ticks, format, whole: integers, name }) {
  const box = el("div", { tabindex: 0, role: "img", "aria-label": `${name}. Left and right arrow keys read each value; the table below lists them all.` });
  let at = -1, width = 0;
  const known = points.map((p) => p.y).filter(has);
  let step = niceStep(Math.max(...known, 0));
  if (integers) step = Math.max(1, Math.ceil(step));
  const top = Math.max(step, Math.ceil(Math.max(...known, 0) / step) * step);
  const H = 220, L = 52, R = 14, T = 10, B = 26;
  const px = (i) => L + (points.length < 2 ? 0 : (i * (width - L - R)) / (points.length - 1));
  const py = (v) => T + (1 - v / top) * (H - T - B);
  let hair, dot;
  function draw() {
    const svg = el("svg", { height: H, "aria-hidden": "true" });
    for (let v = 0; v <= top + step / 2; v += step) {
      svg.append(el("line", { x1: L, x2: width - R, y1: py(v), y2: py(v), class: v ? "grid" : "axis" }),
        el("text", { x: L - 8, y: py(v) + 4, "text-anchor": "end" }, format(v)));
    }
    ticks(Math.max(2, Math.floor(width / 110))).forEach(([i, text], n) => svg.append(el("text",
      { x: px(i), y: H - 6, "text-anchor": n === 0 ? "start" : i === points.length - 1 ? "end" : "middle" }, text)));
    let run = [];
    const flush = () => {
      if (run.length > 1) {
        const path = run.map((i, n) => `${n ? "L" : "M"}${px(i)} ${py(points[i].y)}`).join("");
        svg.append(el("path", { d: `${path}L${px(run.at(-1))} ${py(0)}L${px(run[0])} ${py(0)}Z`, class: "area" }), el("path", { d: path, class: "line" }));
      } else if (run.length) svg.append(el("circle", { cx: px(run[0]), cy: py(points[run[0]].y), r: 4, class: "dot" }));
      run = [];
    };
    points.forEach((p, i) => (has(p.y) ? run.push(i) : flush()));
    flush();
    hair = el("line", { y1: T, y2: H - B, class: "axis", visibility: "hidden" });
    dot = el("circle", { r: 5, class: "dot", visibility: "hidden" });
    svg.append(hair, dot);
    box.replaceChildren(svg);
  }
  function show(i) {
    at = Math.max(0, Math.min(points.length - 1, i));
    const p = points[at], area = box.getBoundingClientRect();
    hair.setAttribute("x1", px(at)); hair.setAttribute("x2", px(at)); hair.setAttribute("visibility", "visible");
    dot.setAttribute("visibility", has(p.y) ? "visible" : "hidden");
    if (has(p.y)) { dot.setAttribute("cx", px(at)); dot.setAttribute("cy", py(p.y)); }
    showTip(area.left + px(at), area.top + (has(p.y) ? py(p.y) : H / 2), p.x, p.tip);
  }
  const hide = () => { hideTip(); hair?.setAttribute("visibility", "hidden"); dot?.setAttribute("visibility", "hidden"); };
  box.addEventListener("pointermove", (e) => {
    const x = e.clientX - box.getBoundingClientRect().left;
    show(Math.round(((x - L) / (width - L - R)) * (points.length - 1)));
  });
  box.addEventListener("pointerleave", hide);
  box.addEventListener("blur", hide);
  box.addEventListener("focus", () => { if (box.matches(":focus-visible")) show(points.length - 1); });
  box.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); show(at + (e.key === "ArrowLeft" ? -1 : 1)); }
  });
  new ResizeObserver(([entry]) => {
    if (entry.contentRect.width && entry.contentRect.width !== width) { width = entry.contentRect.width; draw(); }
  }).observe(box);
  return box;
}

// Says how much a list leaves out, so that it does not look complete.
function missing(rows, total, what) {
  const listed = rows.reduce((n, r) => n + r.views, 0), gap = total - listed;
  if (!what || !(gap / total >= 0.005)) return null;
  const share = `${num(gap)} of ${num(total)}`, percent = `(${Math.round((100 * gap) / total)}%)`;
  return el("p", { class: "note" }, rows.length < 25 ? `YouTube gave no ${what[0]} for ${share} ${what[1]} ${percent}.`
    : `The other ${share} ${what[1]} ${percent} came from outside the top 25, or YouTube gave no ${what[0]}.`);
}

function bars(rows, key, name, first, total, what, whole = total) {
  if (!rows.length) return empty();
  const top = Math.max(...rows.map((r) => r.views), 1), shown = rows.slice(0, 8);
  const share = (r) => (total ? pct((100 * r.views) / total) : null);
  const list = shown.map((r) => {
    const fill = el("div", { class: "fill" }), text = name(r[key]);
    fill.style.width = (100 * r.views) / top + "%";
    const row = el("div", { class: "bar" }, el("span", {}, text),
      el("div", { class: "room" }, el("div", { class: "track" }, fill, el("span", { class: "num" }, num(r.views)))));
    row.addEventListener("pointermove", (e) => showTip(e.clientX, e.clientY, text, [[num(r.views), "views"],
      ...(share(r) ? [[share(r), "of all views"]] : []), [hours(r.estimatedMinutesWatched), "watch time"]]));
    row.addEventListener("pointerleave", hideTip);
    return row;
  });
  return [...list, rows.length > shown.length ? el("p", { class: "note" }, `Top ${shown.length} of ${rows.length}. The table has the rest.`) : null, missing(rows, whole, what),
    asTable([[first, (r) => name(r[key]), true], ["Views", (r) => num(r.views)], ...(total ? [["Share", share]] : []),
      ["Engaged views", (r) => num(r.engagedViews)], ["Watch time", (r) => hours(r.estimatedMinutesWatched)],
      ["Average watched", (r) => pct(r.averageViewPercentage)]], rows)];
}

function change(now, before, format) {
  if (!has(now) || !has(before)) return el("p", { class: "small muted" }, "No earlier figure");
  const diff = now - before, size = format(Math.abs(diff));
  if (diff === 0) return el("p", { class: "small muted" }, "No change");
  // A percentage of a percentage is confusing, so those change in points.
  const share = format === pct ? " points" : before > 0 ? ` (${Math.round((100 * Math.abs(diff)) / before)}%)` : "";
  if (size === format(0)) return el("p", { class: "small " + (diff > 0 ? "up" : "down") }, diff > 0 ? "▲ slightly" : "▼ slightly");
  return el("p", { class: "small " + (diff > 0 ? "up" : "down") }, `${diff > 0 ? "▲" : "▼"} ${format === pct ? size.replace("%", "") : size}${share}`);
}

// A period of nothing but zeros is from before the channel had viewers, so growth from it means nothing.
const earlier = (row) => (row && Object.values(row).some((v) => typeof v === "number" && v > 0) ? row : {});

const TILES = [["Views", "views", num], ["Engaged views", "engagedViews", num], ["Watch time", "estimatedMinutesWatched", hours],
  ["Subscribers gained", "subscribersGained", num], ["Average time watched", "averageViewDuration", clock],
  ["Average share watched", "averageViewPercentage", pct], ["Likes", "likes", num], ["Comments", "comments", num]];

function periodCard(d) {
  return card("This period", "wide", d.overview, (o) => {
    const now = o.period.rows[0], before = earlier(o.previous.rows[0]);
    if (!now) return empty();
    return [el("div", { class: "tiles" }, ...TILES.map(([name, key, format]) => el("div", {},
      el("p", { class: "small muted" }, name), el("p", { class: "value" }, format(now[key])), change(now[key], before[key], format)))),
    el("p", { class: "note" }, (Object.keys(before).length ? "Arrows compare with" : "There is nothing to compare with: YouTube has no views for") +
      ` ${day(o.previous.start)} to ${day(o.previous.end, true)}.`)];
  });
}

function recentCard(d) {
  return card("Last 24 and 48 hours", "wide", d.recent, ({ windows, videos }) => [
    el("div", { class: "tiles" }, ...windows.map((w) => el("div", {}, el("p", { class: "small muted" }, `Views, last ${w.hours} hours`),
      el("p", { class: "value" }, num(w.views)),
      el("p", { class: "small muted" }, w.complete ? `Measured over ${w.covers_hours} hours`
        : `${has(w.views) ? `Only ${w.covers_hours} hours so far` : "Counting has just started"}. Full figure from ${moment(w.ready_at)}`)))),
    videos.length ? el("div", { class: "gap" }, table([["Video", link, true], ["24 hours", (v) => num(v.h24)], ["48 hours", (v) => num(v.h48)]], videos.slice(0, 5))) : null,
    el("p", { class: "note" }, "Worked out from YouTube's public view totals, which the dashboard notes once an hour while it runs. The figures below come from YouTube Analytics, which runs 2 to 3 days behind."),
  ]);
}

const TRENDS = { engagedViews: ["Engaged views", num], views: ["Views", num], estimatedMinutesWatched: ["Watch time", hours],
  subscribersGained: ["Subscribers gained", num] };
let trend = "engagedViews";

function dailyCard(d) {
  const pick = el("select", { "aria-label": "Daily figure" }, ...Object.entries(TRENDS).map(([k, [name]]) => el("option", { value: k }, name)));
  pick.value = trend;
  const body = el("div");
  const box = card("Day by day", "wide", d.daily, (data) => {
    if (!data.period.rows.length) return empty();
    const byDay = new Map(data.period.rows.map((r) => [r.day, r])), days = [];
    for (let t = Date.parse(d.start); t <= Date.parse(d.end); t += 86400000) days.push(new Date(t).toISOString().slice(0, 10));
    const draw = () => {
      const [name] = TRENDS[trend];
      const missing = data.period.rows.every((r) => !has(r[trend]));
      // Watch time is in minutes on small days and in hours on big ones.
      const time = trend === "estimatedMinutesWatched", inHours = time && data.period.rows.some((r) => r[trend] >= 60);
      const scale = inHours ? 1 / 60 : 1;
      body.replaceChildren(missing ? el("p", { class: "muted" }, "YouTube did not return this figure.") : lineChart({
        name: `${name} by day`, whole: !inHours, format: (v) => (inHours ? `${Number(v.toFixed(2))} h` : num(v) + (time ? " min" : "")),
        points: days.map((x) => {
          const r = byDay.get(x);
          return { x: day(x, true), y: has(r?.[trend]) ? r[trend] * scale : null,
            tip: r ? Object.entries(TRENDS).map(([k, [n, f]]) => [f(r[k]), n.toLowerCase()]) : [["No data", ""]] };
        }),
        ticks: (n) => {
          const every = Math.ceil(days.length / Math.min(n, 8));
          return days.map((x, i) => [i, day(x)]).filter(([i]) => i % every === 0);
        },
      }));
    };
    pick.onchange = () => { trend = pick.value; draw(); };
    draw();
    return [body, asTable([["Day", (r) => day(r.day, true), true], ...Object.entries(TRENDS).map(([k, [n, f]]) => [n, (r) => f(r[k])])], data.period.rows)];
  }, pick);
  return box;
}

function typesCard(d) {
  return card("Shorts against long videos", "wide", d.shorts_vs_long, (data) => {
    const rows = [...data.period.rows].sort((a, b) => kindOrder(a.creatorContentType) - kindOrder(b.creatorContentType));
    if (!rows.length) return empty();
    const total = rows.reduce((n, r) => n + r.estimatedMinutesWatched, 0);
    const before = (r) => earlier(data.previous.rows.find((p) => p.creatorContentType === r.creatorContentType));
    const split = el("div", { class: "split", role: "img", "aria-label": "Share of watch time: " +
      rows.map((r) => `${kind(r.creatorContentType)[0]} ${total ? pct((100 * r.estimatedMinutesWatched) / total) : "–"}`).join(", ") });
    for (const r of rows) {
      const share = total ? r.estimatedMinutesWatched / total : 0;
      if (!share) continue;
      const part = el("div", { class: kind(r.creatorContentType)[1] }, share > 0.12 ? Math.round(share * 100) + "%" : "");
      part.style.flex = String(share);
      if (share <= 0.12) part.style.padding = "0";
      part.addEventListener("pointermove", (e) => showTip(e.clientX, e.clientY, kind(r.creatorContentType)[0],
        [[pct(share * 100), "of watch time"], [hours(r.estimatedMinutesWatched), "watch time"]]));
      part.addEventListener("pointerleave", hideTip);
      split.append(part);
    }
    const versus = (key, format) => (r) => el("div", {}, format(r[key]), change(r[key], before(r)[key], format));
    return [el("p", { class: "small muted" }, "Share of watch time"), split, table([
      ["Type", (r) => el("span", {}, el("span", { class: "swatch " + kind(r.creatorContentType)[1] }), kind(r.creatorContentType)[0]), true],
      ["Engaged views", versus("engagedViews", num)], ["Watch time", versus("estimatedMinutesWatched", hours)],
      ["Average watched", versus("averageViewPercentage", pct)], ["Subscribers", versus("subscribersGained", num)]], rows),
    el("p", { class: "note" }, "A Short's view and a long video's view mean different things, so compare each type with its own past.")];
  });
}

const watched = {}; // the video chosen for each data source

function retentionCard(d) {
  const titles = new Map();
  for (const r of d.top_videos.data?.period.rows || []) titles.set(r.video, r.title);
  for (const v of d.uploads.data?.videos || []) if (v.privacy !== "private" && !titles.has(v.id)) titles.set(v.id, v.title);
  const pick = el("select", { "aria-label": "Video" }, ...[...titles].map(([id, title]) => el("option", { value: id }, title)));
  if (titles.has(watched[d.source])) pick.value = watched[d.source];
  const body = el("div", { "aria-live": "polite" });
  let asked = 0;
  async function load() {
    const mine = ++asked;
    body.replaceChildren(el("p", { class: "muted" }, "Loading…"));
    const part = await get(`/api/retention?source=${d.source}&video=${encodeURIComponent(pick.value)}`);
    if (mine !== asked) return;
    if (part.error) return body.replaceChildren(el("p", { class: "muted" }, part.error));
    const { curve, duration, biggest_drops: drops } = part.data, length = seconds(duration);
    if (!curve.length) return body.replaceChildren(el("p", { class: "muted" }, "YouTube has no retention data for this video yet."));
    const when = (ratio) => (length === null ? pct(ratio * 100) : clock(ratio * length));
    const watch = (r) => pct(r.audienceWatchRatio * 100);
    // 0.5 is the middle of YouTube videos of a similar length.
    const rank = (r) => (has(r.relativeRetentionPerformance) ? Number(r.relativeRetentionPerformance).toFixed(2) : "–");
    body.replaceChildren(lineChart({
      name: "Share of viewers still watching", format: (v) => Math.round(v * 100) + "%",
      points: curve.map((r) => ({ x: `At ${when(r.elapsedVideoTimeRatio)}`, y: r.audienceWatchRatio,
        tip: [[watch(r), "still watching"], [rank(r), "against similar videos"]] })),
      ticks: (n) => {
        const count = Math.min(n, 5, curve.length);
        return Array.from({ length: count }, (_, i) => Math.round((i * (curve.length - 1)) / Math.max(1, count - 1)))
          .map((i) => [i, when(curve[i].elapsedVideoTimeRatio)]);
      },
    }), drops.length ? el("p", { class: "note" }, "Biggest drops: " + drops.slice(0, 3).map((x) =>
      `${when(x.at)} (${(x.lost * 100).toFixed(1)} points)`).join(", ") + ".") : "",
    el("p", { class: "note" }, "Covers the video's whole life. Replays can lift the line above 100%. Against similar videos: 0 is the worst, 0.5 the middle, 1 the best."),
    asTable([["Time", (r) => when(r.elapsedVideoTimeRatio), true], ["Still watching", watch], ["Against similar videos", rank]], curve));
  }
  pick.onchange = () => { watched[d.source] = pick.value; load(); };
  if (titles.size) load(); else body.append(empty());
  return card("Where viewers leave", "wide", { data: {} }, () => body, titles.size ? pick : null);
}

function videosCard(d) {
  const status = (v) => (v.scheduled_for && v.privacy === "private" && new Date(v.scheduled_for) > new Date() ? "Scheduled" : label(v.privacy || "unknown"));
  const columns = [["Video", link, true], ["Status", status, true], ["Uploaded", (v) => (v.published_at ? localDay(v.published_at) : "–")],
    ["Length", (v) => clock(seconds(v.duration))], ["Views", (v) => num(v.views)], ["Likes", (v) => num(v.likes)], ["Comments", (v) => num(v.comments)]];
  return card("All uploads, lifetime figures", "wide", d.uploads, (u) => {
    if (!u.videos.length) return el("p", { class: "muted" }, "No uploads yet.");
    const rest = u.videos.slice(10);
    return [table(columns, u.videos.slice(0, 10)), el("p", { class: "note" }, "A dash means hidden, turned off or not reported, not zero."),
      rest.length ? el("details", {}, el("summary", {}, `Show ${rest.length} more`), table(columns, rest)) : null,
      u.more ? el("p", { class: "note" }, `Only the newest ${u.videos.length} uploads are read.`) : null,
      u.short ? el("p", { class: "note" }, `YouTube counts ${u.short.total} public videos but listed only ${u.short.listed}.`) : null];
  });
}

function render(d) {
  const c = d.channel.data, total = d.overview.data?.period.rows[0]?.views;
  $("title").textContent = c.title;
  document.title = c.title + " dashboard";
  const split = (title, report, key, name, first, all, what, whole) =>
    card(title, "", d[report], (x) => bars(x.period.rows, key, name, first, all, what, whole));
  const searches = d.traffic_sources.data?.period.rows.find((r) => r.insightTrafficSourceType === "YT_SEARCH")?.views;
  const release = (v) => el("li", {}, el("div", {}, link(v)), el("div", { class: "small muted" }, moment(v.scheduled_for)));
  const watchLink = (r) => link({ title: r.title, url: d.source === "live" ? `https://youtu.be/${encodeURIComponent(r.video)}` : null });
  $("main").replaceChildren(
    card("Channel totals", "two", d.channel, () => el("div", { class: "totals" },
      ...[["Subscribers", c.subscribers], ["Lifetime views", c.views], ["Public videos", c.videos]].map(([name, v]) =>
        el("div", {}, el("p", { class: "small muted" }, name), el("p", { class: "value" }, num(v)))))),
    card("Next releases", "one", d.uploads, (u) => (!u.scheduled.length ? el("p", { class: "muted" }, "Nothing is scheduled.") : [
      el("ul", {}, ...u.scheduled.slice(0, 5).map(release)),
      u.scheduled.length > 5 ? el("details", {}, el("summary", {}, `Show ${u.scheduled.length - 5} more`), el("ul", {}, ...u.scheduled.slice(5).map(release))) : null])),
    recentCard(d), periodCard(d), dailyCard(d),
    card("Top videos this period", "wide", d.top_videos, (x) => (x.period.rows.length ? table([["Video", watchLink, true],
      ["Views", (r) => num(r.views)], ["Engaged views", (r) => num(r.engagedViews)], ["Watch time", (r) => hours(r.estimatedMinutesWatched)],
      ["Average watched", (r) => pct(r.averageViewPercentage)], ["Subscribers", (r) => num(r.subscribersGained)], ["Likes", (r) => num(r.likes)]],
    x.period.rows.slice(0, 10)) : empty())),
    retentionCard(d), typesCard(d),
    split("How viewers find the channel", "traffic_sources", "insightTrafficSourceType", label, "Source", total, ["source", "views"]),
    split("YouTube search terms", "search_terms", "insightTrafficSourceDetail", String, "Search term", null, ["search term", "views from YouTube search"], searches),
    split("Countries", "countries", "country", country, "Country", total, ["country", "views"]),
    split("Devices", "devices", "deviceType", label, "Device", total, ["device", "views"]), videosCard(d));
}

async function get(path) {
  try {
    return await (await fetch(path)).json();
  } catch {
    return { error: "The dashboard program has stopped. Start it again in Terminal, then refresh." };
  }
}

const chosen = (name) => document.querySelector(`input[name=${name}]:checked`).value;
let asked = 0;
async function load(clear) {
  const mine = ++asked, source = chosen("source"), status = $("status");
  $("banner").hidden = source !== "sample";
  status.className = "muted";
  status.textContent = source === "live" ? "Reading YouTube…" : "Loading…";
  hideTip();
  // Never leave one source's numbers on screen under the other's name.
  if (clear) { $("main").replaceChildren(); $("title").textContent = "Channel dashboard"; }
  $("period").textContent = `Loading the last ${chosen("days")} days…`;
  $("main").classList.add("busy");
  const d = await get(`/api/overview?source=${source}&days=${chosen("days")}`);
  if (mine !== asked) return;
  $("main").classList.remove("busy");
  if (d.error) {
    $("main").replaceChildren();
    $("period").textContent = "Read-only";
    status.className = "error";
    status.textContent = d.error;
    return;
  }
  $("period").textContent = `${day(d.start)} to ${day(d.end, true)}. The newest days are left out because YouTube is still counting them.`;
  status.textContent = `${source === "live" ? "Live data from YouTube" : "Sample data"}, read at ${new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}. Read-only.`;
  render(d);
}
document.querySelector(`input[name=source][value=${document.body.dataset.source}]`).checked = true;
$("source").addEventListener("change", () => load(true));
$("days").addEventListener("change", () => load(false));
$("refresh").addEventListener("click", () => load(false));
load(true);
