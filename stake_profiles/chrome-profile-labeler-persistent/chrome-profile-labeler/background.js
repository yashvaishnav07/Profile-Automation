importScripts("profile_config.js");

const DEFAULTS = globalThis.PROFILE_LABELER_DEFAULTS || {
  fullLabel: "Profile 1",
  badgeLabel: "P1",
  prefixTitles: true
};

async function getSettings() {
  return await chrome.storage.local.get(DEFAULTS);
}

async function ensureDefaults() {
  const existing = await chrome.storage.local.get([
    "fullLabel",
    "badgeLabel",
    "prefixTitles"
  ]);

  const updates = {};

  if (existing.fullLabel === undefined) {
    updates.fullLabel = DEFAULTS.fullLabel;
  }

  if (existing.badgeLabel === undefined) {
    updates.badgeLabel = DEFAULTS.badgeLabel;
  }

  if (existing.prefixTitles === undefined) {
    updates.prefixTitles = DEFAULTS.prefixTitles;
  }

  if (Object.keys(updates).length) {
    await chrome.storage.local.set(updates);
  }
}

async function applyBadge() {
  await ensureDefaults();

  const settings = await getSettings();
  const badge = String(
    settings.badgeLabel || DEFAULTS.badgeLabel || "P1"
  ).slice(0, 4);

  const full = String(
    settings.fullLabel || DEFAULTS.fullLabel || "Profile 1"
  );

  await chrome.action.setBadgeText({ text: badge });
  await chrome.action.setTitle({ title: full });
}

chrome.runtime.onInstalled.addListener(applyBadge);
chrome.runtime.onStartup.addListener(applyBadge);

chrome.storage.onChanged.addListener((changes, areaName) => {
  if (
    areaName === "local" &&
    (changes.fullLabel || changes.badgeLabel)
  ) {
    applyBadge();
  }
});

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type === "refreshBadge") {
    applyBadge()
      .then(() => sendResponse({ ok: true }))
      .catch((error) => sendResponse({
        ok: false,
        error: String(error)
      }));

    return true;
  }
});

applyBadge();
