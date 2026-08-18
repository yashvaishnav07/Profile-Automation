const DEFAULTS = globalThis.PROFILE_LABELER_DEFAULTS || {
  fullLabel: "Profile 1",
  badgeLabel: "P1",
  prefixTitles: true
};

const fullLabel = document.getElementById("fullLabel");
const badgeLabel = document.getElementById("badgeLabel");
const prefixTitles = document.getElementById("prefixTitles");
const save = document.getElementById("save");
const status = document.getElementById("status");

async function load() {
  const settings = await chrome.storage.local.get(DEFAULTS);

  fullLabel.value =
    settings.fullLabel || DEFAULTS.fullLabel;

  badgeLabel.value =
    settings.badgeLabel || DEFAULTS.badgeLabel;

  prefixTitles.checked =
    Boolean(settings.prefixTitles);
}

save.addEventListener("click", async () => {
  const full =
    fullLabel.value.trim() ||
    DEFAULTS.fullLabel ||
    "Profile 1";

  const badge = (
    badgeLabel.value.trim() ||
    DEFAULTS.badgeLabel ||
    "P1"
  ).slice(0, 4);

  await chrome.storage.local.set({
    fullLabel: full,
    badgeLabel: badge,
    prefixTitles: prefixTitles.checked
  });

  const response = await chrome.runtime.sendMessage({
    type: "refreshBadge"
  });

  status.textContent =
    response?.ok === false
      ? `Could not refresh badge: ${response.error}`
      : "Saved for this Chrome profile.";

  setTimeout(() => {
    status.textContent = "";
  }, 1800);
});

load();
