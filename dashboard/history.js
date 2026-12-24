// Grafik 48 jam terakhir dan tiga jam ke depan, dipakai halaman prakiraan dan tebakan.
import { canvas, clock, dayMonth, draw, fillTip, fullTime, L, num, placeTip } from "./ui.js";

const HEIGHT = 292;
const LEFT = 34;
const BOTTOM = 26;
const TOP = 10;
const LIMIT = 55;

function niceStep(max) {
  return max > 250 ? 100 : max > 125 ? 50 : 25;
}

// `points`: titik pada jam sasaran, berisi { value, color, name, hollow }.
export function drawHistory(element, readings, { now, target, current, range, points, guide }) {
  const { svg, width, tip } = canvas(
    element,
    HEIGHT,
    L("PM2.5 selama 48 jam terakhir", "PM2.5 over the last 48 hours"),
  );
  const start = now - 47;
  const measured = [];
  for (let hour = start; hour <= now; hour++) {
    if (readings.has(hour)) measured.push([hour, readings.get(hour)]);
  }
  const values = [
    60,
    ...measured.map((m) => m[1]),
    ...points.map((p) => p.value),
    ...(range || []),
  ];
  const max = Math.ceil(Math.max(...values) / 25) * 25;
  const x = (hour) => LEFT + ((hour - start) / (target - start + 1.5)) * (width - LEFT);
  const y = (value) => TOP + (1 - value / max) * (HEIGHT - BOTTOM - TOP);

  for (let value = 0; value <= max; value += niceStep(max)) {
    draw(svg, "line", { x1: LEFT, x2: width, y1: y(value), y2: y(value), class: "grid-line" });
    draw(svg, "text", { x: LEFT - 8, y: y(value) + 4, "text-anchor": "end" }, value);
  }
  draw(svg, "line", { x1: LEFT, x2: width, y1: y(LIMIT), y2: y(LIMIT), class: "limit" });
  const limit = L("batas tidak sehat 55", "unhealthy limit 55");
  draw(svg, "text", { x: LEFT + 4, y: y(LIMIT) - 6, class: "halo" }, limit);
  for (let hour = start; hour < target; hour++) {
    const midnight = (hour + 7) % 24 === 0;
    const labelled = (hour + 7) % (width < 520 ? 24 : 12) === 0;
    if (!labelled || x(hour) > x(now) - 34 || x(hour) < LEFT + 16) continue;
    const text = midnight ? dayMonth(hour) : clock(hour);
    draw(svg, "text", { x: x(hour), y: HEIGHT - 7, "text-anchor": "middle" }, text);
  }
  const nowLabel = { x: x(now), y: HEIGHT - 7, "text-anchor": "middle", class: "strong" };
  draw(svg, "text", nowLabel, clock(now));

  const future = { x: x(now), y: TOP, width: width - x(now), height: HEIGHT - BOTTOM - TOP };
  draw(svg, "rect", { ...future, fill: "var(--model)", opacity: 0.06 });
  draw(svg, "line", { x1: x(now), x2: x(now), y1: TOP, y2: HEIGHT - BOTTOM, class: "marker" });

  // Garis diputus pada jam tanpa pengukuran, bukan disambung.
  const segments = [];
  measured.forEach((point, index) => {
    if (!index || point[0] - measured[index - 1][0] > 1) segments.push([]);
    segments.at(-1).push(point);
  });
  for (const segment of segments) {
    const [first] = segment;
    const line = segment.length > 1 ? segment : [first, [first[0] + 0.1, first[1]]];
    const d = "M" + line.map(([hour, value]) => `${x(hour)},${y(value)}`).join("L");
    draw(svg, "path", { d, class: "series" });
  }
  if (range) {
    const [low, high] = range;
    draw(svg, "line", { x1: x(target), x2: x(target), y1: y(high), y2: y(low), class: "range" });
  }
  if (guide != null) {
    const line = { x1: x(now), x2: x(target), y1: y(current), y2: y(guide.value) };
    draw(svg, "line", { ...line, stroke: guide.color, class: "guide" });
  }
  for (const { value, color, hollow } of points) {
    const style = hollow
      ? { fill: "var(--card)", stroke: color, "stroke-width": 2.5 }
      : { fill: color, stroke: "var(--card)", "stroke-width": 2 };
    draw(svg, "circle", { cx: x(target), cy: y(value), r: 5.5, ...style });
  }

  const cross = draw(svg, "line", { y1: TOP, y2: HEIGHT - BOTTOM, class: "marker" });
  cross.setAttribute("visibility", "hidden");
  svg.addEventListener("pointermove", (event) => {
    const offset = event.clientX - svg.getBoundingClientRect().left - LEFT;
    const hour = start + (offset / (width - LEFT)) * (target - start + 1.5);
    const ahead = hour > now + 1;
    if (ahead ? !points.length : !measured.length) return;
    const nearest = (best, m) => (Math.abs(m[0] - hour) < Math.abs(best[0] - hour) ? m : best);
    const reading = ahead ? null : measured.reduce(nearest);
    const position = x(ahead ? target : reading[0]);
    cross.setAttribute("x1", position);
    cross.setAttribute("x2", position);
    cross.setAttribute("visibility", "visible");
    if (ahead) {
      const rows = points.map((p) => [p.color, num(p.value), p.name]);
      if (range)
        rows.push(["", range.map((v) => num(v)).join(" – "), L("rentang 90%", "90% range")]);
      fillTip(tip, fullTime(target), rows);
    } else {
      const row = ["var(--ink)", num(reading[1]), L("pengukuran", "measured")];
      fillTip(tip, fullTime(reading[0]), [row]);
    }
    placeTip(tip, width, position, 12);
  });
  svg.addEventListener("pointerleave", () => {
    tip.style.display = "none";
    cross.setAttribute("visibility", "hidden");
  });
}
