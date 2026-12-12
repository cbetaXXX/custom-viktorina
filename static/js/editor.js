import { applyBackground, applyTheme, resolvePreviewTheme, themeIssues } from "./theme.js";

const $ = (selector) => document.querySelector(selector);

const statusEl = $("#editor-status");
const packList = $("#pack-list");
const emptyState = $("#empty-state");
const packEditor = $("#pack-editor");
const saveButton = $("#save-pack");
const exportButton = $("#export-pack");
const deleteButton = $("#delete-pack");
const duplicateButton = $("#duplicate-pack");
const importInput = $("#import-file");
const toast = $("#toast");

const packTitle = $("#pack-title");
const packDescription = $("#pack-description");
const packDefaultPrice = $("#pack-default-price");
const packPenalty = $("#pack-penalty");
const packTimer = $("#pack-timer");

const questionList = $("#question-list");
const questionForm = $("#question-form");
const questionNumber = $("#question-number");
const qText = $("#q-text");
const qPrice = $("#q-price");
const qCategory = $("#q-category");
const qAnswer = $("#q-answer");
const qHasAnswer = $("#q-has-answer");
const qAnswerLabel = $("#q-answer-label");
const qImage = $("#q-image");
const qImageStatus = $("#q-image-status");
const qImageRemove = $("#q-image-remove");
const qBgImage = $("#q-bg-image");
const qBgStatus = $("#q-bg-status");
const qBgRemove = $("#q-bg-remove");
const qAlign = $("#q-align");

const presetGrid = $("#preset-grid");
const bgType = $("#bg-type");
const bgColor = $("#bg-color");
const bgImage = $("#bg-image");
const bgRemove = $("#bg-remove");
const bgOverlay = $("#bg-overlay");
const colorText = $("#color-text");
const colorAccent = $("#color-accent");
const colorCardBg = $("#color-card-bg");
const colorCardText = $("#color-card-text");
const colorTimer = $("#color-timer");
const fontFamily = $("#font-family");
const fontScale = $("#font-scale");
const themeAlign = $("#theme-align");
const imagePosition = $("#image-position");
const themeErrors = $("#theme-errors");

const preview = $("#preview");
const previewBg = $("#preview-bg");
const previewPack = $("#preview-pack");
const previewTimer = $("#preview-timer");
const previewMeta = $("#preview-meta");
const previewQuestion = $("#preview-question");
const previewWatermark = $("#preview-watermark");

const FALLBACK_THEME = {
  preset: "classic-dark",
  background: { type: "color", value: "#0B1020", image: null, overlay: 0.0 },
  colors: {
    text: "#FFFFFF",
    accent: "#FFD400",
    card_bg: "#151B2E",
    card_text: "#FFFFFF",
    timer: "#FFD400",
  },
  typography: { font: "sans", scale: 1.0 },
  question: { align: "center", image_position: "right" },
};

let packs = [];
let presets = [];
let current = null;
let selectedQuestion = 0;
let dirty = false;
let toastTimer = null;

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("is-error", isError);
  toast.hidden = false;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toast.hidden = true;
  }, 5000);
}

function markDirty() {
  dirty = true;
  statusEl.textContent = "Есть несохранённые изменения";
}

async function api(path, options = {}) {
  const headers = options.body instanceof FormData ? {} : { "Content-Type": "application/json" };
  const response = await fetch(path, { ...options, headers: { ...headers, ...(options.headers || {}) } });
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const detail = payload?.detail || `HTTP ${response.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return payload;
}

function currentQuestion() {
  return current?.questions?.[selectedQuestion] || null;
}

function draftIssues() {
  if (!current) return ["Пак не выбран"];
  const issues = [];
  if (!current.title.trim()) issues.push("Введите название пака");
  if (!current.questions.length) issues.push("Добавьте хотя бы один вопрос");
  current.questions.forEach((question, index) => {
    if (!question.text.trim()) issues.push(`Вопрос ${index + 1}: пустой текст`);
    if (question.answer !== null && !question.answer.trim()) {
      issues.push(
        `Вопрос ${index + 1}: заполните ответ или выключите «У вопроса есть готовый ответ»`
      );
    }
    if (!(Number(question.price) > 0)) {
      issues.push(`Вопрос ${index + 1}: цена должна быть больше нуля`);
    }
  });
  return issues;
}

function mediaUrl(filename) {
  if (!filename || !current) return null;
  return `/media/${current.id}/${encodeURIComponent(filename)}`;
}

function themeForPreview(question) {
  const previewTheme = structuredClone(current.theme || FALLBACK_THEME);
  if (previewTheme.background?.type === "image" && previewTheme.background.image) {
    previewTheme.background.image_url = mediaUrl(previewTheme.background.image);
  }
  return resolvePreviewTheme(previewTheme, {
    background_image: question?.background_image || null,
    background_image_url: mediaUrl(question?.background_image),
    text_align: question?.text_align || null,
  });
}

function renderPreview() {
  if (!current) return;
  const question = currentQuestion();
  const previewTheme = themeForPreview(question);
  applyTheme(preview, previewTheme);
  applyBackground(previewBg, previewTheme);
  previewPack.textContent = current.title || "Пак";
  previewTimer.textContent = String(current.timer_seconds || 30);
  previewMeta.textContent = question
    ? `Вопрос ${selectedQuestion + 1} из ${current.questions.length} · ${question.price} баллов${question.category ? ` · ${question.category}` : ""}`
    : "Добавьте вопрос";
  previewQuestion.textContent = question?.text || "Текст вопроса";
  previewWatermark.textContent = "created by cbetaXXX";
}

function renderThemeErrors() {
  const issues = themeIssues(current?.theme);
  themeErrors.hidden = issues.length === 0;
  themeErrors.replaceChildren();
  if (issues.length) {
    const title = document.createElement("strong");
    title.textContent = "Исправьте оформление:";
    const list = document.createElement("ul");
    for (const issue of issues) {
      const item = document.createElement("li");
      item.textContent = issue;
      list.append(item);
    }
    themeErrors.append(title, list);
  }
  saveButton.disabled = !current || issues.length > 0;
  return issues;
}

function setInputValue(input, value) {
  if (document.activeElement !== input) input.value = value ?? "";
}

function renderPackList() {
  packList.replaceChildren();
  for (const pack of packs) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pack-item";
    if (current?.id === pack.id) button.classList.add("is-active");
    const title = document.createElement("span");
    title.textContent = pack.title;
    const meta = document.createElement("small");
    meta.textContent = `${pack.question_count} вопр. · ${new Date(pack.updated_at).toLocaleDateString("ru")}`;
    button.append(title, meta);
    button.addEventListener("click", () => openPack(pack.id));
    packList.append(button);
  }
}

function renderPresetGrid() {
  presetGrid.replaceChildren();
  for (const preset of presets) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "preset-card";
    if (current?.theme?.preset === preset.id) button.classList.add("is-active");
    const swatch = document.createElement("span");
    swatch.className = "preset-swatch";
    swatch.style.background = preset.theme.background.value || "#0B1020";
    swatch.style.borderColor = preset.theme.colors.accent;
    const name = document.createElement("span");
    name.className = "preset-name";
    name.textContent = preset.label;
    button.append(swatch, name);
    button.addEventListener("click", () => {
      current.theme = structuredClone(preset.theme);
      markDirty();
      renderThemeControls();
      renderPresetGrid();
      renderThemeErrors();
      renderPreview();
    });
    presetGrid.append(button);
  }
}

function renderThemeControls() {
  const theme = current?.theme || FALLBACK_THEME;
  bgType.value = theme.background.type;
  setInputValue(bgColor, theme.background.value || "#0B1020");
  bgOverlay.value = String(theme.background.overlay || 0.55);
  setInputValue(colorText, theme.colors.text);
  setInputValue(colorAccent, theme.colors.accent);
  setInputValue(colorCardBg, theme.colors.card_bg);
  setInputValue(colorCardText, theme.colors.card_text);
  setInputValue(colorTimer, theme.colors.timer);
  fontFamily.value = theme.typography.font;
  fontScale.value = String(theme.typography.scale);
  themeAlign.value = theme.question.align;
  imagePosition.value = theme.question.image_position;
}

function renderQuestionList() {
  questionList.replaceChildren();
  if (!current) return;
  current.questions.forEach((question, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "question-item";
    if (index === selectedQuestion) button.classList.add("is-active");
    const number = document.createElement("span");
    number.className = "question-item-index";
    number.textContent = String(index + 1);
    const text = document.createElement("span");
    text.className = "question-item-text";
    text.textContent = question.text;
    const price = document.createElement("span");
    price.className = "question-item-price";
    price.textContent = String(question.price);
    button.append(number, text, price);
    button.addEventListener("click", () => {
      selectedQuestion = index;
      renderQuestionList();
      renderQuestionForm();
      renderPreview();
    });
    questionList.append(button);
  });
}

function renderQuestionForm() {
  const question = currentQuestion();
  questionForm.hidden = !question;
  if (!question) return;
  questionNumber.textContent = String(selectedQuestion + 1);
  setInputValue(qText, question.text);
  setInputValue(qPrice, question.price);
  setInputValue(qCategory, question.category || "");
  const hasAnswer = question.answer !== null;
  qHasAnswer.checked = hasAnswer;
  qAnswer.disabled = !hasAnswer;
  qAnswerLabel.classList.toggle("is-disabled", !hasAnswer);
  setInputValue(qAnswer, question.answer || "");
  qImageStatus.textContent = question.image ? "загружена" : "не загружена";
  qBgStatus.textContent = question.background_image ? "загружен" : "наследуется от темы";
  qAlign.value = question.text_align || "";
}

function renderMeta() {
  if (!current) return;
  setInputValue(packTitle, current.title);
  setInputValue(packDescription, current.description || "");
  setInputValue(packDefaultPrice, current.default_price);
  setInputValue(packPenalty, current.penalty);
  setInputValue(packTimer, current.timer_seconds);
}

function renderAll() {
  const hasPack = Boolean(current);
  emptyState.hidden = hasPack;
  packEditor.hidden = !hasPack;
  deleteButton.disabled = !hasPack;
  duplicateButton.disabled = !hasPack;
  exportButton.disabled = !hasPack;
  if (!hasPack) {
    saveButton.disabled = true;
    statusEl.textContent = "Пак не выбран";
    return;
  }
  renderMeta();
  renderQuestionList();
  renderQuestionForm();
  renderPresetGrid();
  renderThemeControls();
  renderThemeErrors();
  renderPreview();
  statusEl.textContent = dirty ? "Есть несохранённые изменения" : "Сохранено";
}

async function loadPresets() {
  presets = await api("/api/themes");
}

async function loadPacks(selectId = current?.id) {
  packs = await api("/api/quizzes");
  renderPackList();
  if (!packs.length) {
    current = null;
    renderAll();
    return;
  }
  const target = packs.find((pack) => pack.id === selectId) || packs[0];
  await openPack(target.id);
}

async function openPack(packId) {
  current = await api(`/api/quizzes/${encodeURIComponent(packId)}`);
  selectedQuestion = 0;
  dirty = false;
  renderAll();
}

async function newPack() {
  const stamp = Date.now();
  const theme = presets[0]?.theme || structuredClone(FALLBACK_THEME);
  const pack = {
    schema_version: 1,
    id: `pack-${stamp}`,
    title: "Новый пак",
    description: null,
    default_price: 100,
    penalty: 0,
    timer_seconds: 30,
    theme: structuredClone(theme),
    questions: [
      {
        id: `q-${stamp}`,
        order: 1,
        text: "Новый вопрос",
        price: 100,
        answer: "Ответ",
        category: null,
        image: null,
        background_image: null,
        text_align: null,
      },
    ],
  };
  try {
    const saved = await api("/api/quizzes", { method: "POST", body: JSON.stringify(pack) });
    await loadPacks(saved.id);
    showToast("Пак создан");
  } catch (error) {
    showToast(`Не удалось создать пак: ${error.message}`, true);
  }
}

async function savePack() {
  if (!current) return;
  const issues = draftIssues();
  if (issues.length) {
    showToast(issues[0], true);
    return;
  }
  try {
    current.questions.forEach((question, index) => {
      question.order = index + 1;
    });
    const saved = await api(`/api/quizzes/${encodeURIComponent(current.id)}`, {
      method: "PUT",
      body: JSON.stringify(current),
    });
    dirty = false;
    current = saved;
    await loadPacks(saved.id);
    showToast("Пак сохранён");
  } catch (error) {
    showToast(`Не удалось сохранить: ${error.message}`, true);
    renderThemeErrors();
  }
}

async function deletePack() {
  if (!current) return;
  if (!confirm(`Удалить пак «${current.title}»?`)) return;
  try {
    await api(`/api/quizzes/${encodeURIComponent(current.id)}`, { method: "DELETE" });
    current = null;
    dirty = false;
    await loadPacks(null);
    showToast("Пак удалён");
  } catch (error) {
    showToast(`Не удалось удалить: ${error.message}`, true);
  }
}

async function duplicatePack() {
  if (!current) return;
  try {
    const copy = await api(`/api/quizzes/${encodeURIComponent(current.id)}/duplicate`, {
      method: "POST",
    });
    await loadPacks(copy.id);
    showToast("Создана копия пака");
  } catch (error) {
    showToast(`Не удалось дублировать: ${error.message}`, true);
  }
}

async function uploadImage(file) {
  if (!current) throw new Error("Сначала сохраните пак");
  if (file.size > 5 * 1024 * 1024) throw new Error("Файл больше 5 МБ");
  const form = new FormData();
  form.append("file", file);
  return api(`/api/quizzes/${encodeURIComponent(current.id)}/images`, {
    method: "POST",
    body: form,
  });
}

function bindMetaInput(input, field, transform = (value) => value) {
  input.addEventListener("input", () => {
    if (!current) return;
    current[field] = transform(input.value);
    markDirty();
    if (field === "title") renderPreview();
    if (field === "timer_seconds") renderPreview();
  });
}

bindMetaInput(packTitle, "title");
bindMetaInput(packDescription, "description", (value) => value || null);
bindMetaInput(packDefaultPrice, "default_price", (value) => Math.max(1, Number(value) || 1));
bindMetaInput(packPenalty, "penalty", (value) => Math.max(0, Number(value) || 0));
bindMetaInput(packTimer, "timer_seconds", (value) => Math.max(1, Number(value) || 1));

qText.addEventListener("input", () => {
  const question = currentQuestion();
  if (!question) return;
  question.text = qText.value;
  markDirty();
  renderQuestionList();
  renderPreview();
});
qPrice.addEventListener("input", () => {
  const question = currentQuestion();
  if (!question) return;
  question.price = Math.max(1, Number(qPrice.value) || 1);
  markDirty();
  renderQuestionList();
  renderPreview();
});
qCategory.addEventListener("input", () => {
  const question = currentQuestion();
  if (!question) return;
  question.category = qCategory.value.trim() || null;
  markDirty();
  renderPreview();
});
qAnswer.addEventListener("input", () => {
  const question = currentQuestion();
  if (!question || question.answer === null) return;
  question.answer = qAnswer.value;
  markDirty();
});
qHasAnswer.addEventListener("change", () => {
  const question = currentQuestion();
  if (!question) return;
  if (qHasAnswer.checked) {
    question.answer = qAnswer.value || "";
    qAnswer.disabled = false;
    qAnswerLabel.classList.remove("is-disabled");
    qAnswer.focus();
  } else {
    question.answer = null;
    qAnswer.value = "";
    qAnswer.disabled = true;
    qAnswerLabel.classList.add("is-disabled");
  }
  markDirty();
});
qAlign.addEventListener("change", () => {
  const question = currentQuestion();
  if (!question) return;
  question.text_align = qAlign.value || null;
  markDirty();
  renderPreview();
});

qImage.addEventListener("change", async () => {
  const file = qImage.files?.[0];
  if (!file) return;
  try {
    const result = await uploadImage(file);
    currentQuestion().image = result.filename;
    qImageStatus.textContent = "загружена";
    markDirty();
    renderPreview();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    qImage.value = "";
  }
});

qImageRemove.addEventListener("click", () => {
  const question = currentQuestion();
  if (!question) return;
  question.image = null;
  qImageStatus.textContent = "не загружена";
  markDirty();
  renderPreview();
});

qBgImage.addEventListener("change", async () => {
  const file = qBgImage.files?.[0];
  if (!file) return;
  try {
    const result = await uploadImage(file);
    const question = currentQuestion();
    question.background_image = result.filename;
    qBgStatus.textContent = "загружен";
    markDirty();
    renderPreview();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    qBgImage.value = "";
  }
});

qBgRemove.addEventListener("click", () => {
  const question = currentQuestion();
  if (!question) return;
  question.background_image = null;
  qBgStatus.textContent = "наследуется от темы";
  markDirty();
  renderPreview();
});

bgType.addEventListener("change", () => {
  current.theme.background.type = bgType.value;
  if (bgType.value === "image" && !current.theme.background.image) {
    current.theme.background.overlay = Math.max(0.55, Number(bgOverlay.value) || 0.55);
  }
  markDirty();
  renderThemeErrors();
  renderPreview();
});
bgColor.addEventListener("input", () => {
  current.theme.background.value = bgColor.value;
  markDirty();
  renderThemeErrors();
  renderPreview();
});
bgOverlay.addEventListener("input", () => {
  current.theme.background.overlay = Number(bgOverlay.value);
  markDirty();
  renderThemeErrors();
  renderPreview();
});
bgImage.addEventListener("change", async () => {
  const file = bgImage.files?.[0];
  if (!file) return;
  try {
    const result = await uploadImage(file);
    current.theme.background.type = "image";
    current.theme.background.image = result.filename;
    current.theme.background.overlay = Math.max(0.55, Number(bgOverlay.value) || 0.55);
    markDirty();
    renderThemeControls();
    renderThemeErrors();
    renderPreview();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    bgImage.value = "";
  }
});
bgRemove.addEventListener("click", () => {
  current.theme.background = {
    ...current.theme.background,
    type: "color",
    image: null,
    value: bgColor.value || "#0B1020",
  };
  markDirty();
  renderThemeControls();
  renderThemeErrors();
  renderPreview();
});

const colorBindings = [
  [colorText, "text"],
  [colorAccent, "accent"],
  [colorCardBg, "card_bg"],
  [colorCardText, "card_text"],
  [colorTimer, "timer"],
];
for (const [input, field] of colorBindings) {
  input.addEventListener("input", () => {
    current.theme.colors[field] = input.value;
    markDirty();
    renderThemeErrors();
    renderPreview();
  });
}

fontFamily.addEventListener("change", () => {
  current.theme.typography.font = fontFamily.value;
  markDirty();
  renderPreview();
});
fontScale.addEventListener("input", () => {
  current.theme.typography.scale = Number(fontScale.value);
  markDirty();
  renderPreview();
});
themeAlign.addEventListener("change", () => {
  current.theme.question.align = themeAlign.value;
  markDirty();
  renderPreview();
});
imagePosition.addEventListener("change", () => {
  current.theme.question.image_position = imagePosition.value;
  markDirty();
  renderPreview();
});

$("#add-question").addEventListener("click", () => {
  if (!current) return;
  const stamp = Date.now();
  current.questions.push({
    id: `q-${stamp}`,
    order: current.questions.length + 1,
    text: "Новый вопрос",
    price: current.default_price || 100,
    answer: "Ответ",
    category: null,
    image: null,
    background_image: null,
    text_align: null,
  });
  selectedQuestion = current.questions.length - 1;
  markDirty();
  renderQuestionList();
  renderQuestionForm();
  renderPreview();
});

$("#delete-question").addEventListener("click", () => {
  if (!current || current.questions.length <= 1) {
    showToast("В паке должен остаться хотя бы один вопрос", true);
    return;
  }
  current.questions.splice(selectedQuestion, 1);
  selectedQuestion = Math.max(0, selectedQuestion - 1);
  markDirty();
  renderQuestionList();
  renderQuestionForm();
  renderPreview();
});

$("#move-up").addEventListener("click", () => {
  if (!current || selectedQuestion <= 0) return;
  [current.questions[selectedQuestion - 1], current.questions[selectedQuestion]] = [
    current.questions[selectedQuestion],
    current.questions[selectedQuestion - 1],
  ];
  selectedQuestion -= 1;
  markDirty();
  renderQuestionList();
  renderQuestionForm();
  renderPreview();
});

$("#move-down").addEventListener("click", () => {
  if (!current || selectedQuestion >= current.questions.length - 1) return;
  [current.questions[selectedQuestion + 1], current.questions[selectedQuestion]] = [
    current.questions[selectedQuestion],
    current.questions[selectedQuestion + 1],
  ];
  selectedQuestion += 1;
  markDirty();
  renderQuestionList();
  renderQuestionForm();
  renderPreview();
});

saveButton.addEventListener("click", savePack);
$("#new-pack").addEventListener("click", newPack);
deleteButton.addEventListener("click", deletePack);
duplicateButton.addEventListener("click", duplicatePack);
exportButton.addEventListener("click", async () => {
  if (!current) return;
  try {
    const payload = await api(`/api/quizzes/${encodeURIComponent(current.id)}/export`);
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `${current.id}.json`;
    link.click();
    URL.revokeObjectURL(link.href);
    showToast("JSON скачан. Для картинок скопируйте папку media вместе с паком.");
  } catch (error) {
    showToast(`Не удалось экспортировать: ${error.message}`, true);
  }
});

importInput.addEventListener("change", async () => {
  const file = importInput.files?.[0];
  if (!file) return;
  try {
    const payload = JSON.parse(await file.text());
    const imported = await api("/api/quizzes/import", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    await loadPacks(imported.id);
    showToast("Пак импортирован");
  } catch (error) {
    showToast(`Импорт отклонён: ${error.message}`, true);
  } finally {
    importInput.value = "";
  }
});

window.addEventListener("beforeunload", (event) => {
  if (!dirty) return;
  event.preventDefault();
  event.returnValue = "";
});

async function init() {
  try {
    await loadPresets();
    await loadPacks();
  } catch (error) {
    showToast(`Ошибка загрузки: ${error.message}`, true);
    statusEl.textContent = "Ошибка загрузки";
  }
}

init();
