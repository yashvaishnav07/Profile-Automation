const defaults = globalThis.PROFILE_LABELER_DEFAULTS || {
  fullLabel: "Profile 1",
  badgeLabel: "P1",
  prefixTitles: true
};

const params = new URLSearchParams(location.search);

const fullLabel =
  params.get("label") ||
  defaults.fullLabel ||
  "Profile 1";

const badgeLabel = (
  params.get("badge") ||
  defaults.badgeLabel ||
  "P1"
).slice(0, 4);

document.getElementById("label").textContent = fullLabel;
document.getElementById("badge").textContent = badgeLabel;

(async () => {
  try {
    await chrome.storage.local.set({
      fullLabel,
      badgeLabel,
      prefixTitles: true
    });

    await chrome.runtime.sendMessage({
      type: "refreshBadge"
    });

    document.getElementById("status").textContent =
      "Configured successfully. This window can be closed.";
  } catch (error) {
    document.getElementById("status").textContent =
      `Configuration failed: ${String(error)}`;
  }
})();
