// Titik masuk: muat data, pilih halaman dari alamat (#/...), dan ganti bahasa.
import { createAlarm } from "./alarm.js";
import { createForecast } from "./forecast.js";
import { createQuiz } from "./quiz.js";
import {
  renderMonitoring,
  renderReliability,
  renderStations,
  renderStudy,
  renderSystem,
} from "./reports.js";
import { $, lang } from "./ui.js";
import { createWhatIf } from "./whatif.js";

const translated = [...document.querySelectorAll("[data-en]")];
for (const element of translated) element.dataset.id = element.textContent;

async function start() {
  const response = await fetch("data.json");
  if (!response.ok) throw new Error(`data.json: ${response.status}`);
  const data = await response.json();
  const readings = new Map(data.readings.h.map((hour, i) => [hour, data.readings.v[i]]));
  const forecast = createForecast(data, readings);
  const quiz = createQuiz(data, readings);
  const whatIf = createWhatIf(data, readings);
  const alarm = createAlarm(data);
  const pages = {
    prakiraan: forecast.render,
    tebak: quiz.render,
    coba: whatIf.render,
    keandalan: () => {
      renderReliability(data);
      renderStudy(data);
      renderStations(data);
      alarm.render();
    },
    pemantauan: renderMonitoring,
    sistem: () => renderSystem(data),
  };
  const current = () => {
    const name = location.hash.slice(2);
    return pages[name] ? name : "prakiraan";
  };

  function show() {
    const page = current();
    forecast.stop();
    for (const name in pages) $(name).hidden = name !== page;
    for (const link of document.querySelectorAll("#nav a")) {
      if (link.hash === "#/" + page) {
        link.setAttribute("aria-current", "page");
        link.scrollIntoView({ block: "nearest", inline: "nearest" });
      } else link.removeAttribute("aria-current");
    }
    pages[page]();
  }

  $("lang").onclick = () => {
    lang.en = !lang.en;
    document.documentElement.lang = lang.en ? "en" : "id";
    for (const element of translated) {
      element.textContent = lang.en ? element.dataset.en : element.dataset.id;
    }
    $("lang").textContent = lang.en ? "Bahasa Indonesia" : "English";
    show();
  };
  addEventListener("hashchange", () => {
    show();
    scrollTo(0, 0);
  });
  let width = innerWidth;
  addEventListener("resize", () => {
    if (innerWidth === width) return;
    width = innerWidth;
    pages[current()]();
  });
  $("loading").hidden = true;
  show();
}

start().catch((error) => {
  console.error(error);
  $("loading").textContent = "Data tidak bisa dimuat. / The data could not be loaded.";
});
