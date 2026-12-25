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
      L(`Lonjakan baru pada ambang ${spikes.limit}`, `New spikes at threshold ${spikes.limit}`),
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

// Percobaan lonjakan: hasil 2019–2021 berdampingan dengan data uji yang dinilai sekali.
export function renderStudy({ study: { alarm, weather } }) {
  const chosen = alarm.validation[1];
  $("study-alarm-note").textContent = L(
    `Ambang ${num(chosen.threshold)} dipilih agar menangkap separuh lonjakan pada 2019–2021, lalu diuji pada 2022–2025.`,
    `The threshold of ${num(chosen.threshold)} was chosen to catch half of the spikes in 2019–2021, then tested on 2022–2025.`,
  );
  const share = (value) => percent(value, 0);
  table(
    $("study-alarm"),
    [L("Alarm bila prakiraan", "Alarm when forecast"), "2019–2021", "2022–2025"],
    alarm.validation.flatMap((past, i) => [
      [
        L(
          `≥ ${num(past.threshold)}: lonjakan tertangkap`,
          `≥ ${num(past.threshold)}: spikes caught`,
        ),
        share(past.recall),
        share(alarm.test[i].recall),
      ],
      [
        L(`≥ ${num(past.threshold)}: alarm yang benar`, `≥ ${num(past.threshold)}: correct alarms`),
        share(past.precision),
        share(alarm.test[i].precision),
      ],
    ]),
  );

  $("study-weather-title").textContent = weather.holds
    ? L("Data cuaca membantu", "Weather data helps")
    : L("Data cuaca: keunggulan yang tidak bertahan", "Weather data: a gain that did not hold");
  $("study-weather-note").textContent = L(
    "Skor ketepatan alarm lonjakan (average precision), dengan dan tanpa angin, hujan, suhu, dan lapisan batas. Makin besar makin baik.",
    "Spike alarm score (average precision), with and without wind, rain, temperature and boundary layer. Higher is better.",
  );
  const signed = (value) => (value < 0 ? "−" : "+") + num(Math.abs(value), 3);
  const periods = [weather.validation, weather.test];
  table(
    $("study-weather"),
    [L("Skor", "Score"), "2019–2021", "2022–2025"],
    [
      [L("Tanpa cuaca", "Without weather"), ...periods.map((p) => num(p.without, 3))],
      [L("Dengan cuaca", "With weather"), ...periods.map((p) => num(p.with, 3))],
      [L("Selisih", "Change"), ...periods.map((p) => signed(p.gain))],
      [L("Batas bawah 95%", "95% range, low"), ...periods.map((p) => signed(p.low))],
      [L("Batas atas 95%", "95% range, high"), ...periods.map((p) => signed(p.high))],
    ],
  );
  const error = percent(Math.abs(weather.mae_improvement));
  $("study-weather-result").textContent = L(
    `Rata-rata galat prakiraan umum turun ${error} pada data uji. Model yang dipakai tetap tanpa cuaca, karena data cuaca ini baru tersedia sekitar 5 hari kemudian.`,
    `The average forecast error fell ${error} on the test data. The model in use still has no weather, because this weather data arrives about 5 days late.`,
  );
}

// Model yang sama di stasiun kedua, tanpa dan dengan pelatihan ulang.
export function renderStations({ stations }) {
  const { home, south, unseen, retrained } = stations;
  $("stations-title").textContent = stations.transfers
    ? L("Model juga berlaku di Jakarta Selatan", "The model also works in South Jakarta")
    : L("Model tidak berlaku di Jakarta Selatan", "The model does not work in South Jakarta");
  const range = ([low, high], digits = 1) =>
    `${percent(low, digits)} – ${percent(high, digits)}`.replaceAll("-", "−");
  const row = (label, period, value) => [
    html("span", "", label, html("br"), html("small", "", period)),
    num(value.mae, 2),
    num(value.persistence, 2),
    html("span", "", percent(value.skill), html("br"), html("small", "", range(value.range))),
  ];
  table(
    $("stations"),
    [
      L("Stasiun", "Station"),
      L("MAE model", "Model MAE"),
      "Persistence",
      L("Perbaikan (95%)", "Gain (95%)"),
    ],
    [
      row(L("Jakarta Pusat", "Central Jakarta"), "2022 – Apr 2025", home),
      row(L("Jakarta Selatan", "South Jakarta"), "2022 – Nov 2025", south),
      row(
        L("Jakarta Selatan", "South Jakarta"),
        L("setelah 9 Apr 2025", "after 9 Apr 2025"),
        unseen,
      ),
    ],
  );

  const covered = [home, south, unseen].map((value) => percent(value.coverage)).join(", ");
  $("stations-note").textContent = L(
    `Rentang 90% mencakup ${covered} jam, berurutan dari atas. Data setelah 9 April 2025 belum pernah dipakai di proyek ini. Pengelola kedua stasiun sama, jadi hasilnya belum tentu berlaku di kota lain.`,
    `The 90% range covered ${covered} of hours, from top to bottom. Data after 9 April 2025 had never been used in this project. Both stations had the same operator, so this may not hold in other cities.`,
  );

  table(
    $("retrained"),
    [L("Data latih", "Training data"), "MAE", L("Perbaikan (95%)", "Gain (95%)")],
    [
      [L("Jakarta Pusat (dipakai)", "Central Jakarta (in use)"), num(south.mae, 2), "–"],
      [
        L("Jakarta Selatan", "South Jakarta"),
        num(retrained.south.mae, 2),
        range(retrained.south.range),
      ],
      [L("Keduanya", "Both"), num(retrained.both.mae, 2), range(retrained.both.range)],
    ],
  );
  const gain = percent(1 - retrained.both.mae / south.mae);
  $("retrained-note").textContent = L(
    `Melatih dengan kedua stasiun hanya menurunkan galat ${gain}, jauh di bawah syarat 5% untuk mengganti model.`,
    `Training on both stations lowers the error by only ${gain}, far below the 5% needed to replace the model.`,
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
