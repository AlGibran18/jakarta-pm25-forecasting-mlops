// Model produksi di browser: fitur dan pohon keputusan yang sama dengan kode Python.
const LAGS = 6;
const MAX_FILL = 2; // jam; pembacaan kosong diisi nilai terakhir, sama dengan saat pelatihan
const MIN_READINGS = 12;

// `values(k)` adalah pengukuran k jam sebelum sekarang, atau undefined bila kosong.
export function buildFeatures(values, { hour, month, weekend }) {
  const filled = (k) => {
    for (let gap = 0; gap <= MAX_FILL; gap++) {
      const value = values(k + gap);
      if (value !== undefined) return value;
    }
    return NaN;
  };
  const day = Array.from({ length: 24 }, (_, k) => values(k)).filter((v) => v !== undefined);
  const enough = day.length >= MIN_READINGS;
  const angle = (2 * Math.PI * (month - 1)) / 12;
  const features = {
    pm2_5: filled(0),
    hour,
    hour_sin: Math.sin((2 * Math.PI * hour) / 24),
    hour_cos: Math.cos((2 * Math.PI * hour) / 24),
    pm2_5_same_hour_yesterday: values(21) ?? NaN,
    pm2_5_lag_24: values(24) ?? NaN,
    pm2_5_mean_24h: enough ? day.reduce((a, b) => a + b, 0) / day.length : NaN,
    pm2_5_max_24h: enough ? Math.max(...day) : NaN,
    month_sin: Math.sin(angle),
    month_cos: Math.cos(angle),
    is_weekend: weekend ? 1 : 0,
  };
  for (let lag = 1; lag <= LAGS; lag++) features[`pm2_5_lag_${lag}`] = filled(lag);
  return features;
}

// XGBoost menghitung dengan float32, sehingga setiap penjumlahan dibulatkan dengan cara yang sama.
function createTrees(trees) {
  const left = Int32Array.from(trees.left);
  const feature = Uint8Array.from(trees.feature);
  const value = Float32Array.from(trees.value);
  const missingLeft = Uint8Array.from(trees.missing_left);
  return (row) => {
    const sums = Float32Array.from(trees.base);
    let root = 0;
    trees.sizes.forEach((size, tree) => {
      let node = root;
      while (left[node] >= 0) {
        const input = row[feature[node]];
        const goLeft = Number.isNaN(input) ? missingLeft[node] : input < value[node];
        node = root + left[node] + (goLeft ? 0 : 1);
      }
      sums[trees.output[tree]] += value[node];
      root += size;
    });
    return sums;
  };
}

export function createModel({ features, margin, point, interval }) {
  const [pointTrees, intervalTrees] = [createTrees(point), createTrees(interval)];
  return (named) => {
    const row = Float32Array.from(features, (name) => {
      if (!(name in named)) throw new Error(`Fitur tidak dikenal: ${name}`);
      return named[name];
    });
    const [low, high] = intervalTrees(row).sort();
    return {
      p: Math.max(0, pointTrees(row)[0]),
      lo: Math.max(0, low - margin),
      hi: high + margin,
    };
  };
}

const local = (hour) => new Date((hour + 7) * 36e5);

// Keadaan pada satu jam data uji; `edit` berisi angka yang diubah pengunjung.
export function scenario(readings, now, horizon, edit = {}) {
  const target = local(now + horizon);
  const factor = (edit.history ?? 100) / 100;
  const values = (k) => {
    if (k === 0 && edit.now !== undefined) return edit.now;
    const value = readings.get(now - k);
    return value === undefined ? undefined : value * factor;
  };
  return buildFeatures(values, {
    hour: edit.hour ?? local(now).getUTCHours(),
    month: edit.month ?? target.getUTCMonth() + 1,
    weekend: [0, 6].includes(target.getUTCDay()),
  });
}

let loading = null;
export function loadModel() {
  loading ??= fetch("model.json")
    .then((response) => {
      if (!response.ok) throw new Error(`model.json: ${response.status}`);
      return response.json();
    })
    .then((data) => ({ forecast: createModel(data), commonMax: data.common_max }))
    .catch((error) => {
      loading = null;
      throw error;
    });
  return loading;
}
