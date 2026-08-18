(() => {
  const DEFAULTS = globalThis.PROFILE_LABELER_DEFAULTS || {
    fullLabel: "Profile 1",
    badgeLabel: "P1",
    prefixTitles: true
  };

  let prefixEnabled = Boolean(DEFAULTS.prefixTitles);
  let badge = String(DEFAULTS.badgeLabel || "P1").slice(0, 4);
  let observer = null;
  let internalChange = false;

  function cleanExistingPrefix(title) {
    return title.replace(/^\[[^\]]{1,8}\]\s*/, "");
  }

  function applyPrefix() {
    if (!document.title) return;

    const clean = cleanExistingPrefix(document.title);
    const desired =
      prefixEnabled && badge
        ? `[${badge}] ${clean}`
        : clean;

    if (document.title !== desired) {
      internalChange = true;
      document.title = desired;

      queueMicrotask(() => {
        internalChange = false;
      });
    }
  }

  function ensureObserver() {
    if (observer) return;

    observer = new MutationObserver(() => {
      if (!internalChange) {
        applyPrefix();
      }
    });

    observer.observe(document.documentElement, {
      subtree: true,
      childList: true,
      characterData: true
    });
  }

  async function refresh() {
    const settings = await chrome.storage.local.get(DEFAULTS);

    badge = String(
      settings.badgeLabel || DEFAULTS.badgeLabel || "P1"
    ).slice(0, 4);

    prefixEnabled = Boolean(settings.prefixTitles);

    applyPrefix();
    ensureObserver();
  }

  chrome.storage.onChanged.addListener((changes, areaName) => {
    if (
      areaName === "local" &&
      (changes.badgeLabel || changes.prefixTitles)
    ) {
      refresh();
    }
  });

  if (document.readyState === "loading") {
    document.addEventListener(
      "DOMContentLoaded",
      refresh,
      { once: true }
    );
  } else {
    refresh();
  }
})();
