import { GameSocket } from "./core.js";
import { applyBackground, applyTheme } from "./theme.js";

const projector = document.querySelector("#projector");
const packTitle = document.querySelector("#pack-title");
const questionMeta = document.querySelector("#question-meta");
const timerEl = document.querySelector("#timer");
const lobby = document.querySelector("#lobby");
const lobbyHint = document.querySelector("#lobby-hint");
const questionStage = document.querySelector("#question-stage");
const questionText = document.querySelector("#question-text");
const questionImageWrap = document.querySelector("#question-image-wrap");
const questionImage = document.querySelector("#question-image");
const buzzerIndicator = document.querySelector("#buzzer-indicator");
const answerStage = document.querySelector("#answer-stage");
const answerText = document.querySelector("#answer-text");
const answerResult = document.querySelector("#answer-result");
const podiumStage = document.querySelector("#podium-stage");
const podium = document.querySelector("#podium");
const playersEl = document.querySelector("#players");
const watermark = document.querySelector("#watermark");
const connectionBanner = document.querySelector("#connection-banner");
const themeBackground = document.querySelector("#theme-background");

const stateLabels = {
  WAITING: "Ожидание",
  BUZZED: "Нажал первым",
  LOCKED: "Заблокирован",
};

let lastState = null;
let timerInterval = null;
let audioContext = null;

function setHidden(element, hidden) {
  element.hidden = hidden;
}

function playerCards() {
  return Array.from(playersEl.querySelectorAll(".player-card"));
}

function ensurePlayerCards(players) {
  if (playerCards().length === players.length) return;
  playersEl.replaceChildren();
  for (const player of players) {
    const card = document.createElement("article");
    card.className = "player-card";
    card.dataset.slot = String(player.slot);
    const main = document.createElement("div");
    main.className = "player-card-main";
    const name = document.createElement("div");
    name.className = "player-name";
    const status = document.createElement("div");
    status.className = "player-status";
    main.append(name, status);
    const score = document.createElement("div");
    score.className = "player-score";
    card.append(main, score);
    playersEl.append(card);
  }
}

function renderPlayers(players) {
  ensurePlayerCards(players);
  for (const card of playerCards()) {
    const slot = Number(card.dataset.slot);
    const player = players.find((item) => item.slot === slot);
    if (!player) continue;
    card.querySelector(".player-name").textContent = player.name;
    card.querySelector(".player-score").textContent = String(player.score);
    card.querySelector(".player-status").textContent = stateLabels[player.status] || player.status;
    card.classList.toggle("is-winner", Boolean(player.buzzed));
    card.classList.toggle("is-locked", Boolean(player.locked));
  }
}

function renderQuestion(snapshot) {
  const question = snapshot.question;
  const visible =
    question &&
    ["QUESTION_SHOWN", "BUZZER_OPEN", "PLAYER_ANSWERING", "ANSWER_REVEALED"].includes(
      snapshot.state
    );
  setHidden(questionStage, !visible);
  if (!visible) {
    questionMeta.textContent = "";
    return;
  }

  questionText.textContent = question.text;
  questionText.classList.toggle("is-long", question.text.length > 180);

  const parts = [`Вопрос ${question.number} из ${question.total}`, `${question.price} баллов`];
  if (question.category) parts.splice(1, 0, question.category);
  questionMeta.textContent = parts.join(" · ");

  if (question.image_url) {
    if (questionImage.dataset.src !== question.image_url) {
      questionImage.dataset.src = question.image_url;
      questionImage.src = question.image_url;
    }
    questionImage.onerror = () => setHidden(questionImageWrap, true);
    setHidden(questionImageWrap, false);
  } else {
    questionImage.removeAttribute("src");
    questionImage.dataset.src = "";
    setHidden(questionImageWrap, true);
  }
}

function renderBuzzer(snapshot) {
  if (snapshot.state === "BUZZER_OPEN") {
    buzzerIndicator.textContent = "Приём ответов открыт";
    buzzerIndicator.classList.remove("is-answering");
    setHidden(buzzerIndicator, false);
    return;
  }
  if (snapshot.state === "PLAYER_ANSWERING" && snapshot.winner) {
    const winner = snapshot.players.find((player) => player.slot === snapshot.winner);
    buzzerIndicator.textContent = `${winner?.name || "Игрок"} нажал первым`;
    buzzerIndicator.classList.add("is-answering");
    setHidden(buzzerIndicator, false);
    return;
  }
  setHidden(buzzerIndicator, true);
}

function renderAnswer(snapshot) {
  const visible = snapshot.state === "ANSWER_REVEALED";
  setHidden(answerStage, !visible);
  if (!visible) return;

  answerText.textContent =
    snapshot.question?.has_answer === false
      ? "Ответ не предусмотрен"
      : snapshot.question?.correct_answer || "—";
  const reveal = snapshot.reveal;
  if (!reveal) {
    answerResult.textContent = "Ответ раскрыт";
    return;
  }
  const winner = snapshot.players.find((player) => player.slot === reveal.slot);
  if (reveal.outcome === "CORRECT") {
    answerResult.textContent = `${winner?.name || "Игрок"} — верно, +${reveal.awarded}`;
  } else if (reveal.outcome === "WRONG_ALL_LOCKED") {
    answerResult.textContent = "Никто не ответил правильно";
  } else if (reveal.outcome === "TIMEOUT") {
    answerResult.textContent = "Время вышло";
  } else {
    answerResult.textContent = "";
  }
}

function renderPodium(snapshot) {
  const visible = snapshot.state === "FINISHED";
  setHidden(podiumStage, !visible);
  if (!visible) return;

  const sorted = [...snapshot.players].sort(
    (a, b) => b.score - a.score || a.name.localeCompare(b.name, "ru")
  );
  podium.replaceChildren();
  for (const player of sorted) {
    const place = 1 + sorted.filter((other) => other.score > player.score).length;
    const row = document.createElement("div");
    row.className = `podium-row place-${place}`;
    const placeEl = document.createElement("span");
    placeEl.className = "podium-place";
    placeEl.textContent = String(place);
    const nameEl = document.createElement("span");
    nameEl.className = "podium-name";
    nameEl.textContent = player.name;
    const scoreEl = document.createElement("span");
    scoreEl.className = "podium-score";
    scoreEl.textContent = `${player.score} баллов`;
    row.append(placeEl, nameEl, scoreEl);
    podium.append(row);
  }
}

function formatTimer(ms) {
  return String(Math.max(0, Math.ceil(ms / 1000)));
}

function renderTimer(timer, state) {
  if (timerInterval !== null) {
    clearInterval(timerInterval);
    timerInterval = null;
  }
  const visible =
    timer &&
    timer.total_ms > 0 &&
    ["QUESTION_SHOWN", "BUZZER_OPEN", "PLAYER_ANSWERING"].includes(state);
  setHidden(timerEl, !visible);
  if (!visible) return;

  const deadline = performance.now() + timer.remaining_ms;
  const tick = () => {
    const remaining = timer.running
      ? Math.max(0, deadline - performance.now())
      : timer.remaining_ms;
    timerEl.textContent = formatTimer(remaining);
    timerEl.classList.toggle("is-low", remaining <= 5000);
  };
  tick();
  if (timer.running) timerInterval = setInterval(tick, 100);
}

function renderSections(snapshot) {
  const state = snapshot.state;
  setHidden(lobby, state !== "IDLE");
  setHidden(answerStage, state !== "ANSWER_REVEALED");
  setHidden(podiumStage, state !== "FINISHED");
  playersEl.hidden = state === "FINISHED";
  if (state === "IDLE") {
    lobbyHint.textContent = snapshot.pack
      ? `Пак «${snapshot.pack.title}» готов. Ведущий покажет первый вопрос.`
      : "Ожидание выбора пака ведущим.";
  }
}

function render(snapshot) {
  const previousState = lastState;
  lastState = snapshot.state;
  projector.dataset.state = snapshot.state;
  packTitle.textContent = snapshot.pack?.title || "Custom Viktorina";
  watermark.textContent = snapshot.config?.watermark || "created by cbetaXXX";
  applyTheme(document.documentElement, snapshot.theme);
  if (snapshot.theme) {
    applyBackground(themeBackground, snapshot.theme);
  } else {
    themeBackground.hidden = true;
  }

  renderSections(snapshot);
  renderPlayers(snapshot.players || []);
  renderQuestion(snapshot);
  renderBuzzer(snapshot);
  renderAnswer(snapshot);
  renderPodium(snapshot);
  renderTimer(snapshot.timer, snapshot.state);

  if (previousState !== "PLAYER_ANSWERING" && snapshot.state === "PLAYER_ANSWERING") {
    playBuzz(snapshot.config?.sound_enabled !== false);
  }
}

function ensureAudio() {
  if (!audioContext) {
    const AudioCtor = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtor) return;
    audioContext = new AudioCtor();
  }
  if (audioContext.state === "suspended") audioContext.resume();
}

function playBuzz(enabled) {
  if (!enabled || !audioContext) return;
  const oscillator = audioContext.createOscillator();
  const gain = audioContext.createGain();
  oscillator.type = "sine";
  oscillator.frequency.value = 880;
  gain.gain.setValueAtTime(0.12, audioContext.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, audioContext.currentTime + 0.15);
  oscillator.connect(gain);
  gain.connect(audioContext.destination);
  oscillator.start();
  oscillator.stop(audioContext.currentTime + 0.15);
}

function setConnection(connected) {
  setHidden(connectionBanner, connected);
}

document.addEventListener(
  "click",
  () => {
    ensureAudio();
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    }
  },
  { passive: true }
);

const socket = new GameSocket("projector", null, {
  onSnapshot: render,
  onStatus: setConnection,
});
socket.connect();
