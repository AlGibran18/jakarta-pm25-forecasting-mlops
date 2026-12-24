// Tebak dulu: pengunjung menebak PM2.5 tiga jam lagi, lalu dibandingkan dengan model.
import { drawHistory } from "./history.js";
import { createScene } from "./scene.js";
import { $, category, clock, fullTime, L, num, table } from "./ui.js";

const ROUNDS = 5;
const mean = (values) => values.reduce((a, b) => a + b, 0) / values.length;

// Soal diambil acak tanpa memilih kasus, agar hasilnya tidak memihak model atau pengunjung.
function pickQuestions(pool) {
  const left = [...pool];
  return Array.from({ length: ROUNDS }, () => {
    const at = Math.floor(Math.random() * left.length);
    return left.splice(at, 1)[0];
  });
}

export function createQuiz(data, readings) {
  const scene = createScene($("quiz-scene"));
  let questions, round, guess, locked, results;

  const finished = () => locked && round === ROUNDS - 1;

  function restart() {
    questions = pickQuestions(data.quiz);
    results = [];
    open(0);
  }
  function open(next) {
    round = next;
    locked = false;
    guess = Math.round(data.now[questions[round]]);
  }

  function lock() {
    const i = questions[round];
    const miss = (value) => Math.abs(value - data.y[i]);
    results.push({ you: miss(guess), model: miss(data.p[i]), persistence: miss(data.now[i]) });
    locked = true;
  }

  function drawScene(i, now, target) {
    scene[0]({
      pm: data.now[i],
      hour: now,
      title: L(`Sekarang, ${clock(now)}`, `Now, ${clock(now)}`),
      detail: category(data.now[i]),
    });
    scene[1]({
      pm: guess,
      digits: 0,
      hour: target,
      title: L(`Tebakan Anda, ${clock(target)}`, `Your guess, ${clock(target)}`),
      detail: category(guess),
    });
    scene[2]({
      pm: data.y[i],
      hour: target,
      hidden: !locked,
      title: L(`Yang terjadi, ${clock(target)}`, `What happened, ${clock(target)}`),
      detail: locked
        ? category(data.y[i])
        : L("Kunci tebakan untuk melihat", "Lock your guess to see"),
    });
  }

  function drawChart(i, now, target) {
    const you = { value: guess, color: "var(--you)", name: L("tebakan Anda", "your guess") };
    const answers = [
      { value: data.y[i], color: "var(--ink)", hollow: true, name: L("terjadi", "happened") },
      { value: data.p[i], color: "var(--model)", name: "model" },
    ];
    drawHistory($("quiz-chart"), readings, {
      now,
      target,
      current: data.now[i],
      guide: you,
      points: locked ? [...answers, you] : [you],
    });
  }

  function drawVerdict(average) {
    const [you, model] = [average("you"), average("model")];
    const { model: usual, persistence } = data.test.overall.metrics;
    const [hours, modelError, sameError] = [
      num(data.h.length, 0),
      num(usual.mae, 2),
      num(persistence.mae, 2),
    ];
    $("quiz-verdict").textContent =
      you < model
        ? L("Anda mengalahkan model!", "You beat the model!")
        : you === model
          ? L("Seri dengan model.", "A tie with the model.")
          : L("Kali ini model lebih tepat.", "The model was closer this time.");
    $("quiz-note").textContent = L(
      `Lima tebakan masih banyak dipengaruhi keberuntungan. Pada seluruh ${hours} jam uji, model rata-rata meleset ${modelError} dan “tidak berubah” ${sameError} µg/m³.`,
      `Five guesses still depend a lot on luck. Over all ${hours} test hours the model misses by ${modelError} on average and “no change” by ${sameError} µg/m³.`,
    );
  }

  function drawScore() {
    const names = {
      you: L("Anda", "You"),
      model: "Model",
      persistence: L("Tidak berubah", "No change"),
    };
    const order = Object.keys(names);
    const average = (name) => mean(results.map((result) => result[name]));
    if (finished()) {
      order.sort((a, b) => average(a) - average(b));
      drawVerdict(average);
    } else {
      $("quiz-verdict").textContent = L("Papan skor", "Scoreboard");
      $("quiz-note").textContent = L(
        "Selisih dari kenyataan dalam µg/m³; makin kecil makin baik. “Tidak berubah” menebak nilai yang sama dengan sekarang.",
        "Distance from the outcome in µg/m³; smaller is better. “No change” guesses the current value.",
      );
    }
    table(
      $("quiz-score"),
      ["", L("Jam ini", "This hour"), L("Rata-rata", "Average")],
      order.map((name) => [
        names[name],
        locked ? num(results.at(-1)[name]) : "–",
        results.length ? num(average(name)) : "–",
      ]),
    );
  }

  function render() {
    const i = questions[round];
    const now = data.h[i];
    const target = now + data.horizon;
    $("quiz-round").textContent = L(
      `Soal ${round + 1} dari ${ROUNDS} · ${fullTime(now)} WIB`,
      `Question ${round + 1} of ${ROUNDS} · ${fullTime(now)} WIB`,
    );
    $("guess").value = guess;
    $("guess").disabled = locked;
    $("guess").setAttribute("aria-valuetext", `${guess} µg/m³, ${category(guess)}`);
    $("guess-value").textContent = `${guess} µg/m³`;
    $("lock").textContent = finished()
      ? L("Main lagi", "Play again")
      : locked
        ? L("Soal berikutnya", "Next question")
        : L("Kunci tebakan", "Lock guess");
    $("quiz-result").textContent = locked
      ? L(
          `Terjadi ${num(data.y[i])}. Anda meleset ${num(results.at(-1).you)}, model ${num(results.at(-1).model)}.`,
          `It was ${num(data.y[i])}. You missed by ${num(results.at(-1).you)}, the model by ${num(results.at(-1).model)}.`,
        )
      : "";
    drawScene(i, now, target);
    drawChart(i, now, target);
    drawScore();
  }

  $("guess").oninput = (event) => {
    guess = Number(event.target.value);
    render();
  };
  $("lock").onclick = () => {
    if (!locked) lock();
    else if (round < ROUNDS - 1) open(round + 1);
    else restart();
    render();
  };
  restart();
  return { render };
}
