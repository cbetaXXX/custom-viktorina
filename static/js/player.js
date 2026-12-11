import { GameSocket } from "./core.js";

const slot = Number(location.pathname.split("/").filter(Boolean).pop());
const slotLabel = document.querySelector("#slot-label");
const playerName = document.querySelector("#player-name");
const playerStatus = document.querySelector("#player-status");
const connectionStatus = document.querySelector("#connection-status");
const buzzer = document.querySelector("#buzzer");
const buzzerLabel = document.querySelector("#buzzer-label");
const feedback = document.querySelector("#feedback");
const scoreboardRows = document.querySelector("#scoreboard-rows");
const readonlyBanner = document.querySelector("#readonly-banner");

const stateLabels = {
  WAITING: "Ожидание",
  BUZZED: "Нажал первым",
  LOCKED: "Заблокирован",
};

let current = null;
let connected = false;
let pressed = false;
let lastState = null;

function myPlayer(snapshot) {
  return snapshot?.players?.find((player) => player.slot === slot) || null;
}

function renderScoreboard(players) {
  scoreboardRows.replaceChildren();
  for (const player of players) {
    const row = document.createElement("div");
    row.className = "score-row";
    if (player.slot === slot) row.classList.add("is-me");
    const name = document.createElement("span");
    name.className = "score-row-name";
    name.textContent = player.name;
    const value = document.createElement("span");
    value.className = "score-row-value";
    value.textContent = String(player.score);
    row.append(name, value);
    scoreboardRows.append(row);
  }
}

function render(snapshot) {
  const previousState = lastState;
  lastState = snapshot.state;
  current = snapshot;

  const you = snapshot.you || {};
  const active = you.active !== false;
  const player = myPlayer(snapshot);
  const playerNameValue = player?.name || `Игрок ${slot}`;
  const canBuzz = connected && active && you.can_buzz === true;
  const winner = snapshot.winner;

  slotLabel.textContent = `Игрок ${slot}`;
  playerName.textContent = playerNameValue;

  if (!active) {
    playerStatus.textContent = "Слот занят другим устройством";
  } else if (snapshot.state === "BUZZER_OPEN") {
    playerStatus.textContent = player?.locked
      ? "Вы заблокированы на этот вопрос"
      : "Приём открыт — жмите";
  } else if (snapshot.state === "PLAYER_ANSWERING") {
    playerStatus.textContent =
      winner === slot
        ? "Вы нажали первым"
        : player?.locked
          ? "Вы заблокированы"
          : "Вы не успели";
  } else if (snapshot.state === "QUESTION_SHOWN") {
    playerStatus.textContent = "Ведущий ещё не открыл приём";
  } else if (snapshot.state === "ANSWER_REVEALED") {
    playerStatus.textContent = "Ответ раскрыт";
  } else if (snapshot.state === "FINISHED") {
    playerStatus.textContent = "Игра завершена";
  } else {
    playerStatus.textContent = "Ожидание";
  }

  buzzer.classList.toggle("can-buzz", canBuzz);
  buzzer.classList.toggle("is-pressed", snapshot.state === "PLAYER_ANSWERING" && winner === slot);
  buzzer.disabled = !canBuzz;

  if (!active) {
    buzzerLabel.textContent = "Слот занят";
  } else if (canBuzz) {
    buzzerLabel.textContent = "ЖМИ!";
  } else if (snapshot.state === "PLAYER_ANSWERING") {
    buzzerLabel.textContent = winner === slot ? "Вы первый" : "Вы не успели";
  } else if (player?.locked) {
    buzzerLabel.textContent = "Заблокирован";
  } else if (snapshot.state === "ANSWER_REVEALED" || snapshot.state === "FINISHED") {
    buzzerLabel.textContent = "Вопрос закрыт";
  } else {
    buzzerLabel.textContent = "Ждите сигнал";
  }

  feedback.classList.toggle("is-error", !active || (!canBuzz && player?.locked));
  if (!active) {
    feedback.textContent = "Этот слот открыт на другом устройстве. Перезагрузите страницу, чтобы забрать его обратно.";
    readonlyBanner.hidden = false;
  } else {
    readonlyBanner.hidden = true;
    if (snapshot.state === "PLAYER_ANSWERING" && winner === slot) {
      feedback.textContent = "Вы нажали первым!";
    } else if (snapshot.state === "PLAYER_ANSWERING" && winner !== null) {
      feedback.textContent = "Вы не успели — отвечает другой игрок.";
    } else if (player?.locked) {
      feedback.textContent = "Неверно — до конца вопроса вы заблокированы.";
    } else if (pressed && snapshot.state === "BUZZER_OPEN") {
      feedback.textContent = "Нажато! Ждём ответ сервера…";
    } else if (!connected) {
      feedback.textContent = "Нет связи с сервером.";
    } else {
      feedback.textContent = "";
    }
  }

  if (previousState !== "BUZZER_OPEN") pressed = false;
  renderScoreboard(snapshot.players || []);
}

function setConnection(value) {
  connected = value;
  connectionStatus.textContent = value ? "Связь есть" : "Нет связи";
  connectionStatus.classList.toggle("is-online", value);
  connectionStatus.classList.toggle("is-offline", !value);
  if (!value) {
    buzzer.disabled = true;
    feedback.textContent = "Нет связи с сервером.";
  } else if (current) {
    render(current);
  }
}

buzzer.addEventListener("click", () => {
  if (!current?.you?.can_buzz || !connected) return;
  pressed = true;
  buzzer.disabled = true;
  buzzerLabel.textContent = "Нажато…";
  feedback.classList.remove("is-error");
  feedback.textContent = "Нажато! Ждём ответ сервера…";
  const id = socket.sendCommand("buzz", {});
  if (!id) {
    feedback.textContent = "Нет связи с сервером.";
    feedback.classList.add("is-error");
  }
});

const socket = new GameSocket("player", slot, {
  onSnapshot: render,
  onStatus: setConnection,
  onError: (message) => {
    if (message.code === "SLOT_NOT_ACTIVE") {
      readonlyBanner.hidden = false;
      feedback.textContent = "Слот занят другим устройством.";
      feedback.classList.add("is-error");
      buzzer.disabled = true;
      return;
    }
    feedback.textContent = message.message || "Ошибка";
    feedback.classList.add("is-error");
  },
});

socket.connect();
