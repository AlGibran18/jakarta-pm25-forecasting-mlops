// Pembantu bersama: bahasa, format angka dan waktu, elemen, serta grafik batang.
const NS = "http://www.w3.org/2000/svg";
export const lang = { en: false };
export const $ = (id) => document.getElementById(id);
export const L = (id, en) => (lang.en ? en : id);
export const locale = () => (lang.en ? "en-GB" : "id-ID");

export const num = (value, digits = 1) =>
  Number(value).toLocaleString(locale(), {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
export const count = (value) => num(value, 0);
export const percent = (value, digits = 1) => num(value * 100, digits) + "%";
export const signed = (value) => (value >= 0 ? "+" : "−") + num(Math.abs(value));

// Waktu data berupa jam sejak 1970 (UTC). Digeser ke WIB lalu diformat sebagai UTC.
export const wib = (hour) => new Date((hour + 7) * 36e5);
const when = (hour, options) => wib(hour).toLocaleString(locale(), { timeZone: "UTC", ...options });
export const clock = (hour) => when(hour, { hour: "2-digit", minute: "2-digit" });
export const dayMonth = (hour) => when(hour, { day: "numeric", month: "short" });
export const fullTime = (hour) =>
  when(hour, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
export const reportTime = (iso) =>
  new Date(iso).toLocaleString(locale(), {
    timeZone: "Asia/Jakarta",
    day: "numeric",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }) + " WIB";

export function html(tag, className, ...children) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children);
  return element;
}

export function draw(parent, name, attributes = {}, text) {
  const element = document.createElementNS(NS, name);
  for (const key in attributes) element.setAttribute(key, attributes[key]);
  if (text != null) element.textContent = text;
  parent.append(element);
  return element;
}

export const pill = (kind, text) => html("span", "pill " + kind, text);
export const item = (kind, label, text) => html("li", "", pill(kind, label), " " + text);

export const category = (value) =>
  value <= 15.5
    ? L("Baik", "Good")
    : value <= 55.4
      ? L("Sedang", "Moderate")
      : value <= 150.4
        ? L("Tidak sehat", "Unhealthy")
        : L("Sangat tidak sehat", "Very unhealthy");

export function canvas(element, height, label) {
  element.replaceChildren();
  const width = Math.max(260, element.clientWidth);
  const svg = draw(element, "svg", { viewBox: `0 0 ${width} ${height}`, height, role: "img" });
  if (label) svg.setAttribute("aria-label", label);
  const tip = html("div", "tip");
  element.append(tip);
  return { svg, width, tip };
}

export function fillTip(tip, heading, rows) {
  const title = html("div", "sub", heading);
  const lines = rows.map(([color, value, label]) => {
    const line = html("div");
    if (color) {
      const key = html("i");
      key.style.background = color;
      line.append(key);
    }
    line.append(html("b", "", value), " " + label);
    return line;
  });
  tip.replaceChildren(title, ...lines);
  tip.style.display = "block";
}

export function placeTip(tip, width, x, y) {
  const left = x + tip.offsetWidth + 14 > width ? x - tip.offsetWidth - 12 : x + 12;
  tip.style.left = Math.max(0, left) + "px";
  tip.style.top = y + "px";
}

export function hoverTip(group, plot, tip, width, heading, rows, y) {
  const show = (event) => {
    fillTip(tip, heading, rows);
    const x = event.clientX ? event.clientX - plot.getBoundingClientRect().left : width / 3;
    placeTip(tip, width, x, y);
  };
  const hide = () => (tip.style.display = "none");
  group.setAttribute("tabindex", 0);
  group.addEventListener("pointermove", show);
  group.addEventListener("focus", show);
  group.addEventListener("pointerleave", hide);
  group.addEventListener("blur", hide);
}

// Batang mendatar: ujung data membulat, pangkalnya rata pada garis nol.
export function bar(svg, x, y, width, height, color) {
  const radius = Math.min(4, Math.abs(width));
  const sign = width < 0 ? -1 : 1;
  const flat = Math.abs(width) - radius;
  const r = sign * radius;
  const d =
    `M${x},${y}h${sign * flat}q${r},0 ${r},${radius}v${height - 2 * radius}` +
    `q0,${radius} ${-r},${radius}h${-sign * flat}z`;
  return draw(svg, "path", { d, fill: color });
}

export function table(element, head, rows, className = "") {
  const result = html("table", className);
  if (head) {
    const row = result.createTHead().insertRow();
    head.forEach((text) => {
      const cell = html("th", "", text);
      cell.scope = "col";
      row.append(cell);
    });
  }
  const body = result.createTBody();
  rows.forEach((cells) => {
    const row = body.insertRow();
    cells.forEach((cell) => row.insertCell().append(cell));
  });
  element.replaceChildren(result);
}

export function kpis(element, items) {
  element.replaceChildren(
    ...items.map(([label, value, unit, kind, note]) => {
      const figure = html("b", "", value);
      if (unit) figure.append(" ", html("small", "", unit));
      return html("div", "card kpi", html("span", "", label), figure, pill(kind, note));
    }),
  );
}

export function bars(element, items, max, options = {}) {
  const labelWidth = 82;
  const rowHeight = options.row || 50;
  const digits = options.digits ?? 2;
  const bottom = items.length * rowHeight;
  const { svg, width, tip } = canvas(element, bottom + (options.limits ? 22 : 0));
  const scale = (value) => (value / max) * (width - labelWidth - 54);
  draw(svg, "line", { x1: labelWidth, x2: labelWidth, y1: 0, y2: bottom, class: "axis" });
  (options.limits || []).forEach(([value, text], index) => {
    const x = labelWidth + scale(value);
    draw(svg, "line", { x1: x, x2: x, y1: 0, y2: bottom, class: "limit" });
    const anchor = index ? "start" : "end";
    draw(svg, "text", { x: x + (index ? -10 : 10), y: bottom + 17, "text-anchor": anchor }, text);
  });
  items.forEach(({ label, note, series, extra = [] }, index) => {
    const group = draw(svg, "g");
    const middle = index * rowHeight + rowHeight / 2;
    const height = series.length > 1 ? 14 : 16;
    const top = middle - (series.length * (height + 2) - 2) / 2;
    draw(group, "rect", { x: 0, y: index * rowHeight, width, height: rowHeight, class: "hit" });
    draw(group, "text", { x: 0, y: middle - 3, class: "strong" }, label);
    draw(group, "text", { x: 0, y: middle + 13 }, note);
    series.forEach(([value, color], k) => {
      const y = top + k * (height + 2);
      bar(group, labelWidth, y, scale(value), height, color);
      const x = labelWidth + scale(value) + 7;
      draw(group, "text", { x, y: y + height / 2 + 4, class: "strong halo" }, num(value, digits));
    });
    const rows = series.map(([value, color, name]) => [color, num(value, digits), name]);
    hoverTip(group, element, tip, width, label, rows.concat(extra), index * rowHeight + 4);
  });
}
