// Halaman keandalan, pemantauan, dan sistem. Semua angka berasal dari data.json atau live-state.
import {
  $,
  bars,
  count,
  html,
  item,
  kpis,
  L,
  num,
  percent,
  pill,
  reportTime,
  table,
} from "./ui.js";

const LIVE =
  "https://raw.githubusercontent.com/AlGibran18/jakarta-pm25-forecasting-mlops/live-state/";
const MIN_IMPROVEMENT = 0.05;

export function renderReliability({ test, spikes, direction, by_forecast, by_outcome }) {
  const { metrics, interval, rows } = test.overall;
  const [low, high] = test.mae_skill_95ci.map((value) => percent(value));
  kpis($("reliability-kpis"), [
    [
      L("Lebih baik dari persistence", "Better than persistence"),
      percent(metrics.model.mae_skill),
      "",
      "good",
      L(`rentang 95%: ${low} – ${high}`, `95% range: ${low} – ${high}`),
    ],
    [
      L("Rata-rata galat (MAE)", "Average error (MAE)"),
      num(metrics.model.mae, 2),
      "µg/m³",
      "",
      `persistence ${num(metrics.persistence.mae, 2)}`,
    ],
    [
      L("Masuk rentang 90%", "Inside the 90% range"),
      percent(interval.coverage),
      "",
      "",
      L("target 90%", "target 90%"),
    ],
    [
      L("Lonjakan baru tertangkap", "New spikes caught"),
      count(spikes.model.new),
      L(`dari ${count(spikes.new)}`, `of ${count(spikes.new)}`),
      "crit",
      L("kelemahan utama", "main weakness"),
    ],
  ]);
  $("reliability-note").textContent = L(
    `${count(rows)} jam dari satu stasiun di Jakarta Pusat, Januari 2022 – April 2025. Tidak ada yang dipakai untuk memilih model.`,
    `${count(rows)} hours from one Central Jakarta station, January 2022 to April 2025. None were used to choose the model.`,
  );

  const caught = L(
    `Dari ${count(spikes.new)} lonjakan baru, ${count(spikes.model.new)} yang terbaca`,
    `Of ${count(spikes.new)} new spikes, it saw ${count(spikes.model.new)}`,
  );
  $("spike-title").textContent = caught;
  $("spike-note").textContent = L(
    `Ada ${count(spikes.high)} jam dengan PM2.5 ≥ ${spikes.limit}. Pada ${count(spikes.new)} di antaranya, tiga jam sebelumnya masih di bawah ${spikes.limit}. Setiap titik di bawah adalah satu jam seperti itu.`,
    `PM2.5 reached ${spikes.limit} or more in ${count(spikes.high)} hours. In ${count(spikes.new)} of them it was still below ${spikes.limit} three hours earlier. Each dot below is one such hour.`,
  );
  $("dots").setAttribute("aria-label", caught);
  $("dots").replaceChildren(
    ...Array.from({ length: spikes.new }, (_, k) => html("i", k < spikes.model.new ? "on" : "")),
  );
  const alarms = [
    [L("prakiraan ≥ 55", "forecast ≥ 55"), spikes.model],
    [L("batas atas ≥ 55", "range top ≥ 55"), spikes.upper],
    [L("sekarang ≥ 55", "now ≥ 55"), spikes.persistence],
  ];
  table(
    $("alarm"),
    [
      L("Alarm bila…", "Alarm when…"),
      L("Tertangkap", "Caught"),
      L("Lonjakan baru", "New spikes"),
      L("Alarm salah", "False alarms"),
    ],
    alarms.map(([label, alarm]) => [
      label,
      `${count(alarm.hit)} (${percent(alarm.hit / spikes.high, 0)})`,
      `${count(alarm.new)} / ${count(spikes.new)}`,
      `${count(alarm.false)} / ${count(alarm.alarms)}`,
    ]),
  );
  $("direction").textContent = L(
    `Membaca arah: benar ${percent(direction.accuracy, 0)} saat perubahan yang diprakirakan lebih dari ${direction.change} µg/m³`,
    `Reading the direction: right ${percent(direction.accuracy, 0)} of the time when the forecast change exceeds ${direction.change} µg/m³`,
  );

  const charts = [
    [$("by-forecast"), by_forecast],
    [$("by-outcome"), by_outcome],
  ];
  const max = Math.max(...[...by_forecast, ...by_outcome].flatMap((l) => [l.model, l.persistence]));
  for (const [element, levels] of charts) {
    bars(
      element,
      levels.map((level) => ({
        label: level.to == null ? `≥ ${level.from}` : `${level.from}–${level.to}`,
        note: count(level.n) + L(" jam", " hours"),
        series: [
          [level.model, "var(--model)", "model"],
          [level.persistence, "var(--pers)", "persistence"],
        ],
        extra: [["", percent(level.coverage, 0), L("masuk rentang 90%", "inside the 90% range")]],
      })),
      max,
    );
  }

  const years = Object.entries(test.by_year);
  table(
    $("years"),
    [
      L("Tahun", "Year"),
      L("Jam", "Hours"),
      L("MAE model", "Model MAE"),
      "MAE persistence",
      L("Perbaikan", "Gain"),
      L("Masuk rentang 90%", "Inside 90% range"),
    ],
    years.map(([year, value]) => [
      year,
      count(value.rows),
      num(value.metrics.model.mae, 2),
      num(value.metrics.persistence.mae, 2),
      percent(value.metrics.model.mae_skill),
      percent(value.interval.coverage),
    ]),
  );
  const [year, latest] = years.at(-1);
  const coverage = percent(latest.interval.coverage);
  $("years-note").textContent = L(
    `Persistence menganggap udara tiga jam lagi sama dengan sekarang. Pada ${year}, rentang 90% mencakup ${coverage} jam.`,
    `Persistence assumes the air in three hours equals the air now. In ${year} the 90% range covered ${coverage} of hours.`,
  );
}

let live = null;
async function loadLive() {
  const read = async (name) => {
    const response = await fetch(LIVE + name);
    if (!response.ok) throw new Error(`${name}: ${response.status}`);
    return response.text();
  };
  const [report, history, source] = await Promise.all(
    ["report.json", "history.jsonl", "source_comparison.json"].map(read),
  );
  return {
    report: JSON.parse(report),
    history: history.trim().split("\n").map(JSON.parse),
    source: JSON.parse(source).overall,
  };
}

function describeRun({ decision, champion, challenger }) {
  if (decision.promoted) {
    const text = champion
      ? L(
          `Versi ${decision.version} menggantikan model lama.`,
          `Version ${decision.version} replaced the old model.`,
        )
      : L(
          `Versi ${decision.version} menjadi model pertama.`,
          `Version ${decision.version} became the first model.`,
        );
    return ["good", L("Diaktifkan", "Activated"), text];
  }
  if (!challenger) {
    const text = L("Model aktif dipertahankan.", "The active model was kept.");
    return ["", L("Tanpa latih ulang", "No retraining"), text];
  }
  const [current, candidate] = [champion.metrics.mae, challenger.metrics.mae];
  const gain = percent((current - candidate) / current).replace("-", "−");
  const text = L(
    `Model baru ${num(candidate, 2)} dibanding ${num(current, 2)}: perbaikan ${gain}.`,
    `New model ${num(candidate, 2)} against ${num(current, 2)}: a ${gain} gain.`,
  );
  return ["warn", L("Ditolak", "Rejected"), text];
}

function drawMonitoring({ report, history, source }) {
  const features = Object.entries(report.drift.features);
  const large = features.filter(([, value]) => value.level === "alert").length;
  const { champion, decision } = report;
  $("live-note").textContent = L(
    `Dicek setiap minggu. Laporan terakhir: ${reportTime(report.generated_at)}.`,
    `Checked every week. Latest report: ${reportTime(report.generated_at)}.`,
  );
  kpis($("live-kpis"), [
    [
      L("Polutan bergeser besar", "Pollutants with large drift"),
      count(large),
      L(`dari ${features.length}`, `of ${features.length}`),
      large ? "crit" : "good",
      large
        ? L("memicu pelatihan ulang", "triggers retraining")
        : L("tidak memicu pelatihan", "no retraining needed"),
    ],
    [
      L("Galat model aktif", "Active model error"),
      champion ? num(champion.metrics.mae, 2) : "–",
      "µg/m³",
      "",
      L("terhadap estimasi", "against estimates"),
    ],
    [
      L("Lebih baik dari persistence", "Better than persistence"),
      champion ? percent(champion.metrics.mae_skill) : "–",
      "",
      "",
      L("30 hari terakhir", "last 30 days"),
    ],
    [
      L("Model aktif", "Active model"),
      L("Versi ", "Version ") + (decision.promoted ? decision.version : champion.version),
      "",
      "",
      L(
        `syarat ganti: ${percent(MIN_IMPROVEMENT, 0)} lebih baik`,
        `replaced if ${percent(MIN_IMPROVEMENT, 0)} better`,
      ),
    ],
  ]);

  const names = { pm2_5: "PM2.5", pm10: "PM10", no2: "NO₂", so2: "SO₂", co: "CO" };
  const levels = {
    alert: [L("▲ besar", "▲ large"), "var(--crit)"],
    warning: [L("● sedang", "● medium"), "var(--warn)"],
  };
  const stable = [L("✓ stabil", "✓ stable"), "var(--good)"];
  bars(
    $("psi"),
    features.map(([key, value]) => {
      const [note, color] = levels[value.level] || stable;
      return {
        label: names[key],
        note,
        series: [[value.psi, color, "PSI"]],
        extra: [["", num(value.ks, 2), "KS"]],
      };
    }),
    Math.max(0.5, ...features.map(([, value]) => value.psi)),
    {
      row: 46,
      limits: [
        [0.1, L("sedang 0,10", "medium 0.10")],
        [0.25, L("besar 0,25", "large 0.25")],
      ],
    },
  );
  $("runs").replaceChildren(
    ...history
      .slice(-6)
      .reverse()
      .map((run) => {
        const entry = item(...describeRun(run));
        entry.append(html("div", "sub", reportTime(run.generated_at)));
        return entry;
      }),
  );
  $("source-note").textContent = L(
    `Pemantauan ini punya model sendiri yang dilatih dari estimasi Open-Meteo. Pada ${count(source.hours)} jam yang sama, estimasinya rata-rata ${num(source.bias)} µg/m³ lebih tinggi daripada stasiun, dengan korelasi ${num(source.correlation, 2)}. Karena itu, galat di halaman ini tidak bisa dibandingkan dengan halaman Keandalan.`,
    `This monitoring uses its own model, trained on Open-Meteo estimates. Over the same ${count(source.hours)} hours the estimates run ${num(source.bias)} µg/m³ above the station on average, with a correlation of ${num(source.correlation, 2)}. The error here cannot be compared with the Reliability page.`,
  );
}

export async function renderMonitoring() {
  try {
    if (!live)
      $("live-note").textContent = L("Memuat laporan terbaru…", "Loading the latest report…");
    live ??= await loadLive();
    $("live").hidden = false;
    drawMonitoring(live);
  } catch (error) {
    console.error(error);
    $("live").hidden = true;
    $("live-note").textContent = L(
      "Laporan terbaru tidak bisa dimuat dari GitHub. Coba muat ulang halaman ini.",
      "The latest report could not be loaded from GitHub. Try reloading this page.",
    );
  }
}

export function renderSystem({ model }) {
  table(
    $("model-facts"),
    null,
    [
      ["Model", "XGBoost"],
      [L("Nama di Registry", "Registry name"), html("code", "", model.name)],
      [
        L("Data latih", "Training data"),
        L(
          `${count(model.development_rows)} baris, sebelum 2022`,
          `${count(model.development_rows)} rows, before 2022`,
        ),
      ],
      [L("Versi data", "Data version"), html("code", "", model.features_md5.slice(0, 8))],
      [L("Protokol evaluasi", "Evaluation protocol"), html("code", "", model.protocol)],
      [L("Gerbang kualitas", "Quality gate"), pill("good", L("✓ Lolos", "✓ Passed"))],
    ],
    "facts",
  );
}
