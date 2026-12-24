// Panorama Jakarta: makin tinggi PM2.5, makin kabur kotanya. Ilustrasi, bukan jarak pandang.
import { draw, html, num } from "./ui.js";

const SKIES = {
  night: {
    top: "#0c1c2e",
    bottom: "#27435e",
    haze: "#5b5347",
    layers: ["#2b465f", "#182c3f", "#0a1622"],
    ink: "#ffffff",
    windows: "#f6d58a",
  },
  edge: {
    top: "#a9c6da",
    bottom: "#f6cfa6",
    haze: "#cfa983",
    layers: ["#a08f94", "#6d6877", "#3a4254"],
    ink: "#10242f",
    windows: "#ffe3a3",
  },
  day: {
    top: "#92c9ef",
    bottom: "#e2f2fb",
    haze: "#cdbb9c",
    layers: ["#86a9c1", "#567d98", "#2c5068"],
    ink: "#10242f",
    windows: "#6f93ab",
  },
};
const WIDTH = 480;
const HEIGHT = 400;
const MONAS =
  "M343 400L347.500 236H352.500L357 400ZM335 236H365L360 226H340Z" +
  "M306 372H394L386 384H314ZM296 392H404V402H296Z";
const FLAME = "M350 206c6 7 7 12 5 17-1 3-3 4-5 4s-4-1-5-4c-2-5-1-10 5-17z";
// Lebar dan tinggi gedung per lapisan, dari yang terjauh.
const LAYERS = [
  [26, 46, 70, 150],
  [34, 60, 50, 125],
  [40, 74, 14, 46],
];

const skyAt = (hour) =>
  hour >= 19 || hour < 5 ? SKIES.night : hour < 7 || hour >= 17 ? SKIES.edge : SKIES.day;
const fade = (pm, scale) => 1 - Math.exp(-pm / scale);

export function mix(from, to, amount) {
  const channel = (color, start) => parseInt(color.slice(start, start + 2), 16);
  return (
    "#" +
    [1, 3, 5]
      .map((k) => Math.round(channel(from, k) * (1 - amount) + channel(to, k) * amount))
      .map((value) => value.toString(16).padStart(2, "0"))
      .join("")
  );
}

// Gedung dibuat dari benih tetap, sehingga kotanya selalu sama.
function buildCity() {
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  return LAYERS.map(([minWidth, maxWidth, minHeight, maxHeight], layer) => {
    const buildings = [];
    for (let x = -10; x < WIDTH * 3 + 20; ) {
      const width = minWidth + random() * (maxWidth - minWidth);
      const height = minHeight + random() * (maxHeight - minHeight);
      const behindMonas = layer === 1 && x + width > 778 && x < 882;
      if (!behindMonas) buildings.push({ x, width, height, style: random() });
      x += width + (layer === 2 ? 0 : random() * 18);
    }
    return buildings;
  });
}
const CITY = buildCity();

function drawBuilding(walls, windows, layer, { x, width, height, style }) {
  const top = HEIGHT - height;
  draw(walls, "rect", { x, y: top, width, height: height + 2 });
  if (layer === 2) return;
  if (style > 0.62) {
    draw(walls, "rect", { x: x + width * 0.3, y: top - 10, width: width * 0.4, height: 12 });
  }
  if (style < 0.16)
    draw(walls, "rect", { x: x + width / 2 - 1, y: top - 22, width: 2, height: 24 });
  if (layer !== 1) return;
  for (let row = 0; row < height / 15 - 3; row++) {
    for (let column = 0; column < width / 11 - 1; column++) {
      if ((row * 7 + column * 13 + Math.round(style * 50)) % 5 > 1) continue;
      const position = { x: x + 6 + column * 11, y: top + 9 + row * 15 };
      draw(windows, "rect", { ...position, width: 4, height: 5 });
    }
  }
}

function createPane(container, index) {
  const element = html("div", "pane");
  container.append(element);
  const svg = draw(element, "svg", {
    viewBox: `0 0 ${WIDTH} ${HEIGHT}`,
    preserveAspectRatio: "xMidYMax slice",
    "aria-hidden": "true",
  });
  const id = `${container.id}-sky-${index}`;
  const gradient = draw(draw(svg, "defs"), "linearGradient", { id, x1: 0, x2: 0, y1: 0, y2: 1 });
  const top = draw(gradient, "stop", { offset: 0 });
  const bottom = draw(gradient, "stop", { offset: 0.85 });
  draw(svg, "rect", { width: WIDTH, height: HEIGHT, fill: `url(#${id})` });
  let flame = null;
  const layers = CITY.map((buildings, layer) => {
    const walls = draw(svg, "g");
    const windows = draw(svg, "g", { opacity: 0.75 });
    for (const building of buildings) {
      const x = building.x - index * WIDTH;
      if (x + building.width > -20 && x < WIDTH + 20) {
        drawBuilding(walls, windows, layer, { ...building, x });
      }
    }
    if (layer === 1 && index === 1) {
      draw(walls, "path", { d: MONAS });
      flame = draw(svg, "path", { d: FLAME });
    }
    return { walls, windows };
  });
  const label = html("p", "label");
  const figure = html("p", "figure");
  const note = html("p", "detail");
  const text = html("div", "", label, figure, note);
  element.append(text);

  // `pm` menentukan kabut. `hidden` menutup kota sampai jawabannya boleh dilihat.
  return ({ pm, hour, title, detail, digits = 1, hidden = false }) => {
    const sky = skyAt((hour + 7) % 24);
    const haze = hidden ? 1000 : pm;
    const horizon = mix(sky.bottom, sky.haze, fade(haze, 55));
    top.style.stopColor = mix(sky.top, sky.haze, fade(haze, 130));
    bottom.style.stopColor = horizon;
    layers.forEach(({ walls, windows }, layer) => {
      const amount = fade(haze, [32, 75, 230][layer]);
      walls.style.fill = mix(sky.layers[layer], horizon, amount);
      windows.style.fill = mix(sky.windows, horizon, amount);
    });
    if (flame) flame.style.fill = mix("#f2b632", sky.haze, fade(haze, 110));
    text.style.color = sky.ink;
    label.textContent = title;
    figure.replaceChildren(hidden ? "?" : num(pm, digits));
    if (!hidden) figure.append(html("small", "", "µg/m³"));
    note.textContent = detail;
  };
}

export const createScene = (container) => [0, 1, 2].map((index) => createPane(container, index));
