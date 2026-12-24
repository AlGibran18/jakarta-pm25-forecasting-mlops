// Halaman prakiraan: putar ulang data uji jam demi jam.
import { drawHistory } from "./history.js";
import { createScene, mix } from "./scene.js";
import {
  $,
  bar,
  canvas,
  category,
  clock,
  draw,
  fillTip,
  fullTime,
  hoverTip,
  html,
  item,
  L,
  locale,
  num,
  pill,
  placeTip,
  signed,
  wib,
} from "./ui.js";

const RAMP = ["#f6ead8", "#d9a566", "#a4622a", "#4a2309"];
const CELL = 9;
const LEFT = 44;
const reducedMotion = () => matchMedia("(prefers-reduced-motion:reduce)").matches;

export function createForecast(data, readings) {
  const last = data.h.length - 1;
  const filled = new Set(data.filled);
  const forecastHours = new Set(data.h);
  const monthOf = (index) => wib(data.h[index]).toISOString().slice(0, 7);
  const months = Map.groupBy
    ? Map.groupBy(data.h.keys(), monthOf)
    : data.h.reduce((all, _, i) => {
        const key = monthOf(i);
        return all.set(key, [...(all.get(key) || []), i]);
      }, new Map());
  const monthName = (key) =>
    new Date(key + "-15").toLocaleDateString(locale(), { month: "long", year: "numeric" });
  const scene = createScene($("scene"));
  let index = data.events.drop ?? 0;
  let timer = null;

  function stop() {
    clearInterval(timer);
    timer = null;
  }
  function go(target) {
    index = Math.max(0, Math.min(last, target));
    if (index === last) stop();
    update();
  }
  function jump(target) {
    stop();
    go(target);
  }

  function shade(value) {
    const position = Math.min(2.999, (Math.max(0, value) / 100) * 3);
    const step = Math.floor(position);
    return mix(RAMP[step], RAMP[step + 1], position - step);
  }

  function drawMonth() {
    const key = monthOf(index);
    const [year, month] = key.split("-").map(Number);
    const first = Date.UTC(year, month - 1) / 36e5 - 7;
    const days = new Date(Date.UTC(year, month, 0)).getUTCDate();
    const title = L(
      `Pola harian PM2.5, ${monthName(key)}`,
      `Daily PM2.5 pattern, ${monthName(key)}`,
    );
    $("month-title").textContent = title;
    const { svg, width, tip } = canvas($("heat"), 24 * CELL + 24, title);
    const cell = (width - LEFT) / days;
    for (const hour of [0, 6, 12, 18]) {
      const text = String(hour).padStart(2, "0") + L(".00", ":00");
      draw(svg, "text", { x: LEFT - 8, y: hour * CELL + 9, "text-anchor": "end" }, text);
    }
    for (let day = 0; day < days; day += width < 560 ? 7 : 3) {
      const x = LEFT + (day + 0.5) * cell;
      draw(svg, "text", { x, y: 24 * CELL + 18, "text-anchor": "middle" }, day + 1);
    }
    for (let slot = 0; slot < days * 24; slot++) {
      const value = readings.get(first + slot);
      if (value == null) continue;
      draw(svg, "rect", {
        x: LEFT + Math.floor(slot / 24) * cell + 0.75,
        y: (slot % 24) * CELL + 0.75,
        width: cell - 1.5,
        height: CELL - 1.5,
        rx: 1.5,
        fill: shade(value),
      });
    }
    const slot = data.h[index] - first;
    draw(svg, "rect", {
      x: LEFT + Math.floor(slot / 24) * cell - 1,
      y: (slot % 24) * CELL - 1.5,
      width: cell + 2,
      height: CELL + 3,
      rx: 3,
      class: "selected",
    });

    const hourAt = (event) => {
      const box = svg.getBoundingClientRect();
      const day = Math.floor((event.clientX - box.left - LEFT) / cell);
      const hour = Math.floor((event.clientY - box.top) / CELL);
      return day >= 0 && day < days && hour >= 0 && hour < 24 ? first + day * 24 + hour : null;
    };
    svg.onpointermove = (event) => {
      const hour = hourAt(event);
      const value = readings.get(hour);
      svg.style.cursor = forecastHours.has(hour) ? "pointer" : "default";
      if (value == null) {
        tip.style.display = "none";
        return;
      }
      const box = svg.getBoundingClientRect();
      fillTip(tip, fullTime(hour), [["", num(value), "µg/m³"]]);
      placeTip(tip, width, event.clientX - box.left, Math.max(0, event.clientY - box.top - 56));
    };
    svg.onpointerleave = () => (tip.style.display = "none");
    svg.onclick = (event) => {
      const hour = hourAt(event);
      if (hour == null) return;
      const distance = (i) => Math.abs(data.h[i] - hour);
      const nearest = months.get(key).reduce((a, b) => (distance(b) < distance(a) ? b : a));
      if (distance(nearest) <= 3) jump(nearest);
    };
  }

  function drawScene(now, target) {
    const [p, y] = [data.p[index], data.y[index]];
    const range = `${num(data.lo[index], 0)}–${num(data.hi[index], 0)}`;
    scene[0]({
      pm: data.now[index],
      hour: now,
      title: L(`Sekarang, ${clock(now)}`, `Now, ${clock(now)}`),
      detail: filled.has(index)
        ? L("nilai terakhir yang ada", "last available reading")
        : category(data.now[index]),
    });
    scene[1]({
      pm: p,
      hour: target,
      title: L(`Prakiraan, ${clock(target)}`, `Forecast, ${clock(target)}`),
      detail: `${category(p)} · ${L("rentang 90%", "90% range")} ${range}`,
    });
    scene[2]({
      pm: y,
      hour: target,
      title: L(`Yang terjadi, ${clock(target)}`, `What happened, ${clock(target)}`),
      detail: `${category(y)} · ${L("meleset", "missed by")} ${num(Math.abs(p - y))}`,
    });
  }

  function drawReading() {
    const [p, y, low, high] = ["p", "y", "lo", "hi"].map((name) => data[name][index]);
    const change = p - data.now[index];
    const level = data.by_forecast.find((l) => p >= l.from && (l.to == null || p < l.to));
    const inside = y >= low && y <= high;
    const trend =
      change > 3
        ? L("↑ Memburuk", "↑ Worsening")
        : change < -3
          ? L("↓ Membaik", "↓ Improving")
          : L("→ Tetap", "→ Steady");
    $("reading").replaceChildren(
      item(
        "",
        trend,
        L(
          `Diprakirakan berubah ${signed(change)} µg/m³.`,
          `Forecast to change by ${signed(change)} µg/m³.`,
        ),
      ),
      high >= 55
        ? item(
            "warn",
            L("! Waspada", "! Watch"),
            L(
              "Rentangnya melewati 55, jadi lonjakan mungkin terjadi.",
              "The range passes 55, so a spike is possible.",
            ),
          )
        : item(
            "good",
            L("✓ Rendah", "✓ Low"),
            L("Seluruh rentang di bawah 55.", "The whole range stays below 55."),
          ),
      item(
        "",
        L("± Kebiasaan", "± Typical"),
        L(
          `Prakiraan setingkat ini rata-rata meleset ${num(level.model)}.`,
          `Forecasts at this level miss by ${num(level.model)} on average.`,
        ),
      ),
      inside
        ? item(
            "good",
            L("✓ Hasil", "✓ Result"),
            L("Kenyataan masuk rentang 90%.", "The outcome fell inside the 90% range."),
          )
        : item(
            "crit",
            L("✕ Hasil", "✕ Result"),
            L("Kenyataan di luar rentang 90%.", "The outcome fell outside the 90% range."),
          ),
    );
  }

  function drawWhy() {
    const names = {
      now: L("Nilai sekarang", "Current reading"),
      hour: L("Jam dalam sehari", "Time of day"),
      day: L("24 jam terakhir", "Last 24 hours"),
      season: L("Musim dan hari", "Season and weekday"),
      recent: L("1–6 jam terakhir", "Last 1–6 hours"),
    };
    const parts = Object.keys(names)
      .map((key) => [names[key], data.contributions[key][index]])
      .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
    $("why-note").textContent = L(
      `Dimulai dari ${num(data.base)} µg/m³, nilai awal model, lalu bergeser menjadi ${num(data.p[index])}.`,
      `Starts from ${num(data.base)} µg/m³, the model's baseline, and moves to ${num(data.p[index])}.`,
    );
    const row = 36;
    const { svg, width, tip } = canvas($("why"), parts.length * row);
    const max = Math.max(5, ...parts.map(([, value]) => Math.abs(value)));
    const zero = 132 + (width - 132) / 2;
    const reach = (width - 132) / 2 - 44;
    draw(svg, "line", { x1: zero, x2: zero, y1: 0, y2: parts.length * row, class: "marker" });
    parts.forEach(([label, value], k) => {
      const group = draw(svg, "g");
      const color = value > 0 ? "var(--up)" : "var(--model)";
      const size = (value / max) * reach;
      const middle = k * row + row / 2 + 4;
      draw(group, "rect", { x: 0, y: k * row, width, height: row, class: "hit" });
      draw(group, "text", { x: 0, y: middle, class: "strong" }, label);
      if (Math.abs(size) > 0.5) bar(group, zero, k * row + 10, size, 16, color);
      const anchor = value < 0 ? "end" : "start";
      const x = zero + size + (value < 0 ? -7 : 7);
      draw(group, "text", { x, y: middle, class: "strong", "text-anchor": anchor }, signed(value));
      const rows = [[color, signed(value), "µg/m³"]];
      hoverTip(group, $("why"), tip, width, label, rows, k * row);
    });
  }

  function drawEvents() {
    const names = {
      miss: [
        "crit",
        L("Terlewat", "Missed"),
        L("Lonjakan terburuk yang tidak terlihat", "Worst spike the model did not see"),
      ],
      caught: [
        "good",
        L("Tertangkap", "Caught"),
        L("Lonjakan baru yang diprakirakan tepat", "A new spike forecast correctly"),
      ],
      drop: [
        "good",
        L("Tepat", "On target"),
        L("Penurunan tajam yang terbaca", "A sharp drop it saw coming"),
      ],
      false: [
        "warn",
        L("Alarm salah", "False alarm"),
        L("Diprakirakan tinggi, ternyata rendah", "Forecast to be high, but it was low"),
      ],
    };
    const buttons = Object.entries(data.events).map(([name, i]) => {
      const [kind, label, text] = names[name];
      const button = html(
        "button",
        "",
        html("span", "", pill(kind, label)),
        html("span", "", text),
        html("span", "", `${num(data.p[i], 0)} → ${num(data.y[i], 0)}`),
      );
      button.onclick = () => {
        jump(i);
        scrollTo({ top: 0, behavior: reducedMotion() ? "auto" : "smooth" });
      };
      return button;
    });
    const note = L(
      "Angka: prakiraan → yang terjadi (µg/m³).",
      "Figures: forecast → what happened (µg/m³).",
    );
    $("events").replaceChildren(...buttons, html("p", "note", note));
  }

  function update() {
    const now = data.h[index];
    const target = now + data.horizon;
    $("month").value = monthOf(index);
    $("clock").textContent = fullTime(now) + " WIB";
    $("prev").disabled = index === 0;
    $("next").disabled = index === last;
    $("play").textContent = timer ? L("❚❚ Jeda", "❚❚ Pause") : L("▶ Putar", "▶ Play");
    drawScene(now, target);
    drawReading();
    drawMonth();
    drawWhy();
    drawHistory($("replay"), readings, {
      now,
      target,
      current: data.now[index],
      range: [data.lo[index], data.hi[index]],
      guide: { value: data.p[index], color: "var(--model)" },
      points: [
        { value: data.y[index], color: "var(--ink)", hollow: true, name: L("terjadi", "happened") },
        { value: data.p[index], color: "var(--model)", name: L("prakiraan", "forecast") },
      ],
    });
  }

  $("month").onchange = (event) => jump(months.get(event.target.value)[0]);
  $("prev").onclick = () => jump(index - 1);
  $("next").onclick = () => jump(index + 1);
  $("play").onclick = () => {
    if (timer) stop();
    else timer = setInterval(() => go(index + 1), 700);
    update();
  };
  $("heat").onkeydown = (event) => {
    const step = { ArrowDown: 1, ArrowUp: -1, ArrowRight: 24, ArrowLeft: -24 }[event.key];
    if (!step) return;
    event.preventDefault();
    jump(index + step);
  };

  return {
    stop,
    render() {
      $("month").replaceChildren(
        ...[...months.keys()].map((key) => new Option(monthName(key), key)),
      );
      drawEvents();
      update();
    },
  };
}
