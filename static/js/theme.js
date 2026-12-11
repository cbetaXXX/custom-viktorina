const HEX_RE = /^#[0-9A-Fa-f]{6}$/;

const FONT_STACKS = {
  sans: 'system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif',
  serif: 'Georgia, "Times New Roman", serif',
  mono: 'ui-monospace, "Cascadia Mono", Consolas, monospace',
};

export function hexToRgb(color) {
  if (!HEX_RE.test(color || "")) return null;
  const value = color.slice(1);
  return [0, 2, 4].map((index) => parseInt(value.slice(index, index + 2), 16));
}

export function relativeLuminance(color) {
  const rgb = hexToRgb(color);
  if (!rgb) return null;
  const channels = rgb.map((channel) => {
    const value = channel / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
}

export function contrastRatio(first, second) {
  const a = relativeLuminance(first);
  const b = relativeLuminance(second);
  if (a === null || b === null) return 0;
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

export function themeIssues(theme) {
  const errors = [];
  if (!theme) return errors;
  const colors = theme.colors || {};
  const background = theme.background || {};
  const fields = [
    ["Цвет текста", colors.text],
    ["Цвет акцента", colors.accent],
    ["Цвет карточек", colors.card_bg],
    ["Цвет текста карточек", colors.card_text],
    ["Цвет таймера", colors.timer],
  ];
  for (const [label, value] of fields) {
    if (!HEX_RE.test(value || "")) errors.push(`${label}: нужен формат #RRGGBB`);
  }

  let bgColor = background.value;
  if (background.type === "image") {
    if (!background.image_url && !background.image) errors.push("Выберите фоновое изображение");
    if (Number(background.overlay || 0) < 0.55) {
      errors.push("Затемнение фона должно быть не меньше 0.55");
    }
    bgColor = "#000000";
  } else if (!HEX_RE.test(bgColor || "")) {
    errors.push("Цвет фона: нужен формат #RRGGBB");
    bgColor = "#000000";
  }

  if (!errors.length) {
    if (contrastRatio(colors.text, bgColor) < 4.5) {
      errors.push("Контраст текста и фона ниже WCAG AA (4.5:1)");
    }
    if (contrastRatio(colors.card_text, colors.card_bg) < 4.5) {
      errors.push("Контраст текста карточек ниже WCAG AA (4.5:1)");
    }
    if (contrastRatio(colors.accent, bgColor) < 3) {
      errors.push("Контраст акцента и фона ниже 3:1");
    }
    if (contrastRatio(colors.timer, bgColor) < 3) {
      errors.push("Контраст таймера и фона ниже 3:1");
    }
  }
  return errors;
}

export function applyTheme(root, theme) {
  if (!root || !theme) return;
  const colors = theme.colors || {};
  const background = theme.background || {};
  const typography = theme.typography || {};
  const bgColor = background.type === "color" ? background.value : "#0B1020";

  root.style.setProperty("--bg", bgColor || "#0B1020");
  root.style.setProperty("--text", colors.text || "#FFFFFF");
  const textRgb = hexToRgb(colors.text || "#FFFFFF");
  root.style.setProperty(
    "--muted",
    textRgb ? `rgba(${textRgb[0]}, ${textRgb[1]}, ${textRgb[2]}, 0.72)` : "#AAB4C8"
  );
  root.style.setProperty("--accent", colors.accent || "#FFD400");
  root.style.setProperty("--timer", colors.timer || colors.accent || "#FFD400");
  root.style.setProperty("--surface", colors.card_bg || "#151B2E");
  root.style.setProperty("--surface-2", colors.card_bg || "#1E2740");
  root.style.setProperty("--card-text", colors.card_text || colors.text || "#FFFFFF");
  const backgroundLuminance = relativeLuminance(bgColor) ?? 0;
  root.style.setProperty(
    "--watermark-color",
    backgroundLuminance > 0.45 ? "rgba(0, 0, 0, 0.45)" : "rgba(255, 255, 255, 0.45)"
  );
  root.style.fontFamily = FONT_STACKS[typography.font] || FONT_STACKS.sans;
  root.style.fontSize = `${16 * (typography.scale || 1)}px`;
  root.dataset.themePreset = theme.preset || "";
}

export function applyBackground(element, theme) {
  if (!element || !theme) return;
  const background = theme.background || {};
  if (background.type === "image" && background.image_url) {
    element.style.backgroundImage = `url("${background.image_url}")`;
    element.style.setProperty("--theme-overlay", String(background.overlay ?? 0.55));
    element.hidden = false;
  } else {
    element.style.backgroundImage = "";
    element.hidden = true;
  }
}

export function resolvePreviewTheme(theme, question) {
  const resolved = structuredClone(theme);
  if (!question) return resolved;
  if (question.background_image_url) {
    resolved.background = {
      type: "image",
      image_url: question.background_image_url,
      image: question.background_image,
      overlay: Math.max(0.55, resolved.background?.overlay || 0.55),
    };
  }
  if (question.text_align) {
    resolved.question = { ...(resolved.question || {}), align: question.text_align };
  }
  return resolved;
}

export { HEX_RE, FONT_STACKS };
