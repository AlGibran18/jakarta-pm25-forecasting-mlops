// Bagaimana kalau: pengunjung mengubah angka, lalu model menghitung ulang di browser.
import { loadModel, scenario } from "./model.js";
import { createScene } from "./scene.js";
import { $, canvas, category, count, draw, fullTime, item, L, locale, num, signed } from "./ui.js";

const MAX = 200;
const LIMIT = 55;
const HEIGHT = 292;
const [LEFT, TOP, BOTTOM] = [34, 10, 40];

const pad = (hour) => String(hour).padStart(2, "0") + L(".00", ":00");
const monthName = (month) =>
  new Date(Date.UTC(2024, month - 1)).toLocaleString(locale(), { month: "long", timeZone: "UTC" });

export function createWhatIf(data, readings) {
  const scene = createScene($("what-scene"));
  let model = null;
  let index = data.quiz[Math.floor(data.quiz.length / 2)];
  let original, edit;
  let curve = { key: null, points: [] };

  function reset() {
    const target = new Date((data.h[index] + data.horizon + 7) * 36e5);
    original = {
      now: data.now[index],
      history: 100,
      hour: (data.h[index] + 7) % 24,
      month: target.getUTCMonth() + 1,
    };
    edit = { ...original };
  }

  const forecast = (values) =>
    model.forecast(scenario(readings, data.h[index], data.horizon, values));

  // Garis reaksi hanya berubah bila selain nilai sekarang ada yang berubah.
  function response() {
    const key = [index, edit.history, edit.hour, edit.month].join();
    if (curve.key !== key) {
      const points = [];
      for (let now = 0; now <= MAX; now++) points.push({ now, ...forecast({ ...edit, now }) });
      curve = { key, points };
    }
    return curve.points;
  }

  function drawControls() {
    const texts = {
      now: `${count(edit.now)} µg/m³`,
      history: L(`${count(edit.history)}% dari aslinya`, `${count(edit.history)}% of the original`),
      hour: `${pad(edit.hour)} WIB`,
      month: monthName(edit.month),
    };
    for (const name in texts) {
      const input = $("what-" + name);
      input.value = edit[name];
      input.setAttribute("aria-valuetext", texts[name]);
      input.nextElementSibling.textContent = texts[name];
    }
    $("what-reset").disabled = Object.keys(edit).every((name) => edit[name] === original[name]);
    $("what-base").textContent = L(
      `Berangkat dari ${fullTime(data.h[index])} WIB, saat PM2.5 terukur ${num(original.now)}.`,
      `Starting from ${fullTime(data.h[index])} WIB, when PM2.5 was ${num(original.now)}.`,
    );
  }

  function drawScene(result, before) {
    const utc = (hour) => (hour + 17) % 24;
    const later = (edit.hour + data.horizon) % 24;
    scene[0]({
      pm: edit.now,
      hour: utc(edit.hour),
      title: L(`Sekarang, ${pad(edit.hour)}`, `Now, ${pad(edit.hour)}`),
      detail: category(edit.now),
    });
    scene[1]({
      pm: result.p,
      hour: utc(later),
      title: L(`Prakiraan, ${pad(later)}`, `Forecast, ${pad(later)}`),
      detail: L(
        `Rentang 90%: ${count(result.lo)}–${count(result.hi)}`,
        `90% range: ${count(result.lo)}–${count(result.hi)}`,
      ),
    });
    const usual = (original.hour + data.horizon) % 24;
    scene[2]({
      pm: before.p,
      hour: utc(usual),
      title: L(`Sebelum diubah, ${pad(usual)}`, `Before your changes, ${pad(usual)}`),
      detail: L("Prakiraan dengan angka asli", "Forecast with the real numbers"),
    });
  }

  function drawCurve(points, result) {
    const label = L(
      "Prakiraan untuk setiap nilai PM2.5 sekarang",
      "Forecast for every current PM2.5 value",
    );
    const { svg, width } = canvas($("what-curve"), HEIGHT, label);
    const top = Math.max(100, Math.ceil(Math.max(...points.map((p) => p.hi)) / 25) * 25);
    const x = (value) => LEFT + (value / MAX) * (width - LEFT - 12);
    const y = (value) => TOP + (1 - value / top) * (HEIGHT - TOP - BOTTOM);
    const step = top > 125 ? 50 : 25;
    for (let value = 0; value <= top; value += step) {
      draw(svg, "line", { x1: LEFT, x2: width, y1: y(value), y2: y(value), class: "grid-line" });
      draw(svg, "text", { x: LEFT - 8, y: y(value) + 4, "text-anchor": "end" }, value);
    }
    for (let value = 0; value <= MAX; value += 50) {
      const place = { x: x(value), y: HEIGHT - BOTTOM + 18, "text-anchor": "middle" };
      draw(svg, "text", place, value);
    }
    const axis = { x: x(MAX / 2), y: HEIGHT - 4, "text-anchor": "middle" };
    draw(svg, "text", axis, L("PM2.5 sekarang (µg/m³)", "PM2.5 now (µg/m³)"));
    const line = (values) => "M" + values.map(([a, b]) => `${x(a)},${y(b)}`).join("L");
    const upper = points.map((p) => [p.now, p.hi]);
    const lower = points.map((p) => [p.now, p.lo]).reverse();
    draw(svg, "path", { d: line([...upper, ...lower]) + "Z", class: "band" });
    const equal = Math.min(MAX, top);
    draw(svg, "path", {
      d: line([
        [0, 0],
        [equal, equal],
      ]),
      class: "same",
    });
    draw(svg, "path", { d: line(points.map((p) => [p.now, p.p])), class: "response" });
    draw(svg, "line", {
      x1: x(edit.now),
      x2: x(edit.now),
      y1: TOP,
      y2: HEIGHT - BOTTOM,
      class: "marker",
    });
    const dot = { cx: x(edit.now), cy: y(result.p), r: 6, class: "dot" };
    draw(svg, "circle", dot);
  }

  function drawReading(points, result, before) {
    const highest = Math.max(...points.map((p) => p.p));
    const change = result.p - before.p;
    const lines = [
      Math.abs(change) < 0.05
        ? item(
            "",
            L("Sama", "Same"),
            L("Prakiraan belum berubah.", "The forecast has not changed."),
          )
        : item(
            "",
            signed(change),
            L(
              `µg/m³ dibanding prakiraan dengan angka asli (${num(before.p)}).`,
              `µg/m³ compared with the forecast from the real numbers (${num(before.p)}).`,
            ),
          ),
      item(
        highest < LIMIT ? "crit" : "warn",
        L(`Paling tinggi ${count(highest)}`, `At most ${count(highest)}`),
        highest < LIMIT
          ? L(
              `Dengan riwayat ini, prakiraan tidak pernah mencapai ${LIMIT} walau nilai sekarang ${MAX}. Riwayat yang bersih menahan prakiraannya.`,
              `With this history the forecast never reaches ${LIMIT}, even when the current value is ${MAX}. The cleaner history holds it back.`,
            )
          : L(
              `Itu prakiraan tertinggi untuk nilai sekarang 0–${MAX} dengan riwayat ini.`,
              `That is the highest forecast for a current value of 0–${MAX} with this history.`,
            ),
      ),
    ];
    if (edit.now > model.commonMax) {
      lines.push(
        item(
          "warn",
          L("Jarang terjadi", "Rare"),
          L(
            `Hanya 1% jam latih di atas ${count(model.commonMax)}. Di sana model kurang bisa dipercaya.`,
            `Only 1% of training hours were above ${count(model.commonMax)}. The model is less trustworthy there.`,
          ),
        ),
      );
    }
    $("what-reading").replaceChildren(...lines);
  }

  function update() {
    const result = forecast(edit);
    const before = forecast(original);
    const points = response();
    drawControls();
    drawScene(result, before);
    drawCurve(points, result);
    drawReading(points, result, before);
  }

  async function render() {
    if (!model) {
      $("what-status").textContent = L("Memuat model…", "Loading the model…");
      try {
        model = await loadModel();
      } catch (error) {
        console.error(error);
        $("what-status").textContent = L(
          "Model tidak bisa dimuat. Buka lagi halaman ini untuk mencoba ulang.",
          "The model could not be loaded. Open this page again to retry.",
        );
        return;
      }
      $("what-status").hidden = true;
      $("what-content").hidden = false;
    }
    update();
  }

  for (const name of ["now", "history", "hour", "month"]) {
    $("what-" + name).oninput = (event) => {
      edit[name] = Number(event.target.value);
      update();
    };
  }
  $("what-reset").onclick = () => {
    reset();
    update();
  };
  $("what-random").onclick = () => {
    index = data.quiz[Math.floor(Math.random() * data.quiz.length)];
    reset();
    update();
  };
  reset();
  return { render };
}
