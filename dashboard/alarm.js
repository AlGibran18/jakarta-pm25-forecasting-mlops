// Pengatur alarm: akibat setiap ambang, lalu ambang termurah menurut kerugian pilihan pengunjung.
import { $, bars, count, html, L, percent, pill, table } from "./ui.js";

const START_COST = 5;

export function createAlarm({ alarm, savings, spikes }) {
  const { thresholds, model, persistence, matched } = alarm;
  let index = thresholds.indexOf(spikes.limit);
  let cost = START_COST;

  const change = (value) => (value < 0 ? "−" : "") + percent(Math.abs(value), 0);
  const falseAlarms = (source, i) => source.alarms[i] - source.hit[i];
  // Satu jam tinggi yang terlewat dihitung setara `cost` alarm palsu.
  const loss = (source, i) => falseAlarms(source, i) + cost * (spikes.high - source.hit[i]);
  const cheapest = (source) =>
    thresholds.reduce((best, _, i) => (loss(source, i) < loss(source, best) ? i : best), 0);

  function drawThreshold() {
    const threshold = thresholds[index];
    const alarms = model.alarms[index];
    const lit = model.new[index];
    $("threshold").value = threshold;
    $("threshold").setAttribute("aria-valuetext", `${threshold} µg/m³`);
    $("threshold-value").textContent = `≥ ${threshold} µg/m³`;
    const summary = L(
      `${count(lit)} dari ${count(spikes.new)} lonjakan baru tertangkap`,
      `${count(lit)} of ${count(spikes.new)} new spikes caught`,
    );
    $("spike-title").textContent = summary;
    $("dots").setAttribute("aria-label", summary);
    [...$("dots").children].forEach((dot, k) => dot.classList.toggle("on", k < lit));

    const share = (value) => (alarms ? percent(value / alarms, 0) : "–");
    const caught = (value, total) => `${count(value)} (${percent(value / total, 0)})`;
    const sameCount = matched.hit[index];
    table(
      $("alarm"),
      [
        L(`Dari ${count(alarms)} alarm`, `Out of ${count(alarms)} alarms`),
        "Model",
        L("Nilai sekarang", "Current value"),
      ],
      [
        [
          L("Jam tinggi tertangkap", "High hours caught"),
          caught(model.hit[index], spikes.high),
          caught(sameCount, spikes.high),
        ],
        [
          L("Lonjakan baru tertangkap", "New spikes caught"),
          caught(lit, spikes.new),
          caught(matched.new[index], spikes.new),
        ],
        [
          L("Alarm yang salah", "False alarms"),
          share(falseAlarms(model, index)),
          share(alarms - sameCount),
        ],
      ],
    );
  }

  function drawCost() {
    const [best, rival] = [cheapest(model), cheapest(persistence)];
    const [ours, theirs] = [loss(model, best), loss(persistence, rival)];
    $("cost").value = cost;
    const ratio = L(`${cost} alarm palsu`, `${cost} false ${cost === 1 ? "alarm" : "alarms"}`);
    $("cost").setAttribute("aria-valuetext", ratio);
    $("cost-value").textContent = ratio;
    $("cost-title").textContent = L(
      `Ambang termurah: ${thresholds[best]} µg/m³`,
      `Cheapest threshold: ${thresholds[best]} µg/m³`,
    );
    const { saving, low, high } = savings.find((entry) => entry.cost === cost);
    const range = `${change(low)} ${L("sampai", "to")} ${change(high)}`;
    const [kind, label, text] =
      low > 0
        ? [
            "good",
            L("✓ Model membantu", "✓ Model helps"),
            L(
              `Alarm dari model ${percent(saving, 0)} lebih murah daripada alarm dari nilai sekarang.`,
              `Alarms from the model cost ${percent(saving, 0)} less than alarms from the current value.`,
            ),
          ]
        : high < 0
          ? [
              "crit",
              L("✕ Model kalah", "✕ Model loses"),
              L(
                `Alarm dari model ${percent(-saving, 0)} lebih mahal daripada alarm dari nilai sekarang.`,
                `Alarms from the model cost ${percent(-saving, 0)} more than alarms from the current value.`,
              ),
            ]
          : [
              "warn",
              L("? Belum pasti", "? Not certain"),
              L(
                "Selisihnya dengan alarm dari nilai sekarang bisa saja kebetulan.",
                "The gap to alarms from the current value could be chance.",
              ),
            ];
    const interval = L(
      `Penghematan ${change(saving)} (rentang 95%: ${range}).`,
      `Saving ${change(saving)} (95% range: ${range}).`,
    );
    $("cost-result").replaceChildren(pill(kind, label), ` ${text} ${interval}`);
    const bar = (label, i, value, color) => ({
      label,
      note: `≥ ${thresholds[i]}`,
      series: [[value, color, L("kerugian", "cost")]],
    });
    bars(
      $("cost-chart"),
      [
        bar("Model", best, ours, "var(--model)"),
        bar(L("Sekarang", "Current"), rival, theirs, "var(--pers)"),
      ],
      Math.max(ours, theirs),
      { digits: 0 },
    );
    $("use-threshold").disabled = index === best;
    $("use-threshold").textContent = L(
      `Pakai ambang ${thresholds[best]}`,
      `Use threshold ${thresholds[best]}`,
    );
  }

  function render() {
    $("spike-note").textContent = L(
      `PM2.5 mencapai ${spikes.limit} atau lebih pada ${count(spikes.high)} jam uji. Pada ${count(spikes.new)} di antaranya, tiga jam sebelumnya masih di bawah ${spikes.limit}. Setiap titik adalah satu jam seperti itu.`,
      `PM2.5 reached ${spikes.limit} or more in ${count(spikes.high)} test hours. In ${count(spikes.new)} of them it was still below ${spikes.limit} three hours earlier. Each dot is one such hour.`,
    );
    drawThreshold();
    drawCost();
  }

  function setThreshold(next) {
    index = next;
    render();
  }

  $("dots").replaceChildren(...Array.from({ length: spikes.new }, () => html("i")));
  $("threshold").min = thresholds[0];
  $("threshold").max = thresholds.at(-1);
  $("threshold").oninput = (event) => setThreshold(thresholds.indexOf(Number(event.target.value)));
  $("cost").oninput = (event) => {
    cost = Number(event.target.value);
    drawCost();
  };
  $("use-threshold").onclick = () => setThreshold(cheapest(model));
  return { render };
}
