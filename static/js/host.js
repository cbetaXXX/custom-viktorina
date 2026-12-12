import { GameSocket } from "./core.js";

const connectionStatus = document.querySelector("#connection-status");
const packSelect = document.querySelector("#pack-select");
const startButton = document.querySelector("#start-game");
const phaseBadge = document.querySelector("#phase-badge");
const packTitle = document.querySelector("#host-pack-title");
const timerEl = document.querySelector("#host-timer");
const questionPreview = document.querySelector("#question-preview");
const questionMeta = document.querySelector("#host-question-meta");
const questionText = document.querySelector("#host-question-text");
const correctAnswer = document.querySelector("#host-correct-answer");
const revealBox = document.querySelector("#host-reveal");
const playersEl = document.querySelector("#host-players");
const toast = document.querySelector("#toast");
const newGameDialog = document.querySelector("#new-game-dialog");

const showButton = document.querySelector("#show-question");
const openButton = document.querySelector("#open-buzzer");
const resetButton = document.querySelector("#reset-buzzers");
const nextButton = document.querySelector("#next-question");
const finishButton = document.querySelector("#finish-game");
const reopenButton = document.querySelector("#reopen-question");
const newGameButton = document.querySelector("#new-game");
const correctButton = document.querySelector("#verdict-correct");
const wrongButton = document.querySelector("#verdict-wrong");

const playerStateLabels = {
  WAITING: "Ожидание",
  BUZZED: "Нажал первым",
  LOCKED: "Заблокирован",
};

const phaseLabels = {
  IDLE: "Лобби",
  QUESTION_SHOWN: "Вопрос показан",
  BUZZER_OPEN: "Приём ответов",
  PLAYER_ANSWERING: "Игрок отвечает",
  ANSWER_REVEALED: "Ответ раскрыт",
  FINISHED: "Игра завершена",
};

const playerRefs = {};
let packs = [];
let current = null;
let connected = false;
let timerInterval = null;
let toastTimer = null;

function defaultPlayers() {
  return [1, 2, 3].map((slot) => ({
    slot,
    name: `Игрок ${slot}`,
    score: 0,
    status: "WAITING",
    buzzed: false,
    locked: false,
  }));
}

function buildPlayers() {
  for (const slot of [1, 2, 3]) {
    const card = document.createElement("article");
    card.className = "player-card";
    card.dataset.slot = String(slot);

    const head = document.createElement("div");
    head.className = "player-card-head";
    const nameInput = document.createElement("input");
    nameInput.className = "player-name-input";
    nameInput.type = "text";
    nameInput.maxLength = 40;
    nameInput.value = `Игрок ${slot}`;
    nameInput.setAttribute("aria-label", `Имя игрока ${slot}`);
    const status = document.createElement("span");
    status.className = "player-status";
    status.textContent = "Ожидание";
    head.append(nameInput, status);

    const scoreLine = document.createElement("div");
    scoreLine.className = "player-score-line";
    const minus = document.createElement("button");
    minus.type = "button";
    minus.textContent = "−";
    minus.setAttribute("aria-label", `Уменьшить счёт игрока ${slot}`);
    const scoreValue = document.createElement("span");
    scoreValue.className = "player-score-value";
    scoreValue.textContent = "0";
    const plus = document.createElement("button");
    plus.type = "button";
    plus.textContent = "+";
    plus.setAttribute("aria-label", `Увеличить счёт игрока ${slot}`);
    const exact = document.createElement("input");
    exact.className = "score-exact";
    exact.type = "number";
    exact.min = "0";
    exact.placeholder = "счёт";
    exact.setAttribute("aria-label", `Точный счёт игрока ${slot}`);
    const setButton = document.createElement("button");
    setButton.type = "button";
    setButton.textContent = "=";
    setButton.setAttribute("aria-label", `Установить счёт игрока ${slot}`);
    scoreLine.append(minus, scoreValue, plus, exact, setButton);

    const buzz = document.createElement("button");
    buzz.className = "buzz-button";
    buzz.type = "button";
    buzz.textContent = "Нажал";
    buzz.setAttribute("aria-label", `Зафиксировать нажатие игрока ${slot}`);

    card.append(head, scoreLine, buzz);
    playersEl.append(card);
    playerRefs[slot] = {
      card,
      nameInput,
      status,
      scoreValue,
      exact,
      minus,
      plus,
      setButton,
      buzz,
    };

    nameInput.addEventListener("change", () => {
      const name = nameInput.value.trim();
      if (name) send("set_player_name", { slot, name });
    });
    minus.addEventListener("click", () => {
      const step = current?.config?.score_step ?? 10;
      send("adjust_score", { slot, mode: "delta", value: -step });
    });
    plus.addEventListener("click", () => {
      const step = current?.config?.score_step ?? 10;
      send("adjust_score", { slot, mode: "delta", value: step });
    });
    setButton.addEventListener("click", () => {
      const value = Number(exact.value);
      if (Number.isFinite(value) && value >= 0) {
        send("adjust_score", { slot, mode: "set", value });
        exact.value = "";
      }
    });
    buzz.addEventListener("click", () => send("buzz", { slot }));
  }
}

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("is-error", isError);
  toast.hidden = false;
  if (toastTimer !== null) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toast.hidden = true;
  }, 4000);
}

function send(name, args = {}) {
  const id = socket.sendCommand(name, args);
  if (!id) showToast("Нет соединения с сервером", true);
  return id;
}

function renderPlayers(players) {
  for (const player of players) {
    const refs = playerRefs[player.slot];
    if (!refs) continue;
    if (document.activeElement !== refs.nameInput) {
      refs.nameInput.value = player.name;
    }
    refs.scoreValue.textContent = String(player.score);
    refs.status.textContent = playerStateLabels[player.status] || player.status;
    refs.card.classList.toggle("is-winner", Boolean(player.buzzed));
    refs.card.classList.toggle("is-locked", Boolean(player.locked));
    const canBuzz =
      connected &&
      current?.state === "BUZZER_OPEN" &&
      !player.locked &&
      !player.buzzed;
    refs.buzz.disabled = !canBuzz;
    const canEdit = connected && current !== null;
    refs.minus.disabled = !canEdit;
    refs.plus.disabled = !canEdit;
    refs.setButton.disabled = !canEdit;
    refs.exact.disabled = !canEdit;
  }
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
  timerEl.hidden = !visible;
  if (!visible) return;

  const deadline = performance.now() + timer.remaining_ms;
  const tick = () => {
    const remaining = timer.running
      ? Math.max(0, deadline - performance.now())
      : timer.remaining_ms;
    timerEl.textContent = `⏱ ${Math.ceil(remaining / 1000)} с`;
  };
  tick();
  if (timer.running) timerInterval = setInterval(tick, 100);
}

function renderQuestion(snapshot) {
  const visible = Boolean(snapshot.question) && snapshot.state !== "FINISHED";
  questionPreview.hidden = !visible;
  if (!visible) {
    questionText.textContent = "";
    questionMeta.textContent = "";
    correctAnswer.textContent = "";
    return;
  }

  const question = snapshot.question;
  const parts = [`Вопрос ${question.number} из ${question.total}`, `${question.price} баллов`];
  if (question.category) parts.splice(1, 0, question.category);
  questionMeta.textContent = parts.join(" · ");
  questionText.textContent = question.text;
  correctAnswer.textContent =
    question.has_answer === false
      ? "Ответ: не задан — ведущий судит вручную"
      : `Ответ: ${question.correct_answer || "—"}`;
}

function renderReveal(snapshot) {
  const visible = snapshot.state === "ANSWER_REVEALED" && Boolean(snapshot.reveal);
  revealBox.hidden = !visible;
  if (!visible) return;
  const reveal = snapshot.reveal;
  const winner = snapshot.players.find((player) => player.slot === reveal.slot);
  revealBox.classList.toggle(
    "is-wrong",
    reveal.outcome === "WRONG_ALL_LOCKED" || reveal.outcome === "TIMEOUT"
  );
  if (reveal.outcome === "CORRECT") {
    revealBox.textContent = `Верно: ${winner?.name || "Игрок"}, +${reveal.awarded}`;
  } else if (reveal.outcome === "WRONG_ALL_LOCKED") {
    revealBox.textContent = "Все ответили неверно";
  } else if (reveal.outcome === "TIMEOUT") {
    revealBox.textContent = "Время вышло";
  } else {
    revealBox.textContent = "Ответ раскрыт";
  }
}

function renderControls() {
  const state = current?.state;
  startButton.disabled =
    !connected || !current || state !== "IDLE" || !packSelect.value;
  packSelect.disabled =
    !connected || !packs.length || (current !== null && state !== "IDLE");
  showButton.disabled =
    !connected || state !== "IDLE" || !current?.pack;
  openButton.disabled = !connected || state !== "QUESTION_SHOWN";
  resetButton.disabled =
    !connected || !["BUZZER_OPEN", "PLAYER_ANSWERING"].includes(state);
  nextButton.disabled =
    !connected ||
    state !== "ANSWER_REVEALED" ||
    !current?.question ||
    current.question.number >= current.question.total;
  finishButton.disabled =
    !connected ||
    !["QUESTION_SHOWN", "BUZZER_OPEN", "PLAYER_ANSWERING", "ANSWER_REVEALED"].includes(
      state
    );
  reopenButton.disabled = !connected || state !== "ANSWER_REVEALED";
  newGameButton.disabled = !connected || state !== "FINISHED";
  correctButton.disabled = !connected || state !== "PLAYER_ANSWERING";
  wrongButton.disabled = !connected || state !== "PLAYER_ANSWERING";
}

function render(snapshot) {
  current = snapshot;
  phaseBadge.textContent = phaseLabels[snapshot.state] || snapshot.state;
  packTitle.textContent = snapshot.pack?.title || "Пак не выбран";
  renderQuestion(snapshot);
  renderReveal(snapshot);
  renderPlayers(snapshot.players || defaultPlayers());
  renderTimer(snapshot.timer, snapshot.state);
  renderControls();
}

function setConnection(value) {
  connected = value;
  connectionStatus.textContent = value ? "Связь есть" : "Нет связи";
  connectionStatus.classList.toggle("is-online", value);
  connectionStatus.classList.toggle("is-offline", !value);
  renderControls();
  if (current) renderPlayers(current.players || defaultPlayers());
}

async function loadPacks() {
  try {
    const response = await fetch("/api/quizzes");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    packs = await response.json();
    const previous = packSelect.value;
    packSelect.replaceChildren();
    if (!packs.length) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "Нет паков";
      packSelect.append(option);
    } else {
      for (const pack of packs) {
        const option = document.createElement("option");
        option.value = pack.id;
        option.textContent = `${pack.title} · ${pack.question_count} вопр.`;
        packSelect.append(option);
      }
      if (previous && packs.some((pack) => pack.id === previous)) {
        packSelect.value = previous;
      }
    }
    renderControls();
  } catch (error) {
    showToast(`Не удалось загрузить паки: ${error.message}`, true);
  }
}

startButton.addEventListener("click", () => {
  if (packSelect.value) send("start_game", { pack_id: packSelect.value });
});
showButton.addEventListener("click", () => send("show_question"));
openButton.addEventListener("click", () => send("open_buzzer"));
resetButton.addEventListener("click", () => send("reset_buzzers"));
nextButton.addEventListener("click", () => send("next_question"));
finishButton.addEventListener("click", () => send("finish_game"));
correctButton.addEventListener("click", () => send("verdict", { correct: true }));
wrongButton.addEventListener("click", () => send("verdict", { correct: false }));

reopenButton.addEventListener("click", () => {
  if (
    confirm(
      "Вернуть вопрос? Правильный ответ снова будет скрыт, баллы за вопрос отменятся, таймер запустится заново."
    )
  ) {
    send("reopen_question");
  }
});

newGameButton.addEventListener("click", () => {
  if (current?.state === "FINISHED" && !newGameDialog.open) {
    newGameDialog.showModal();
  }
});

for (const button of newGameDialog.querySelectorAll("[data-keep]")) {
  button.addEventListener("click", () => {
    send("new_game", { keep_names: button.dataset.keep === "true" });
    newGameDialog.close();
  });
}

document.querySelector("#cancel-new-game").addEventListener("click", () => {
  newGameDialog.close();
});

packSelect.addEventListener("change", () => renderControls());

const socket = new GameSocket("host", null, {
  onSnapshot: render,
  onStatus: setConnection,
  onError: (message) => showToast(message.message || "Ошибка команды", true),
});

buildPlayers();
loadPacks();
socket.connect();
