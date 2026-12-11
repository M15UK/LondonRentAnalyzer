// Light or dark mode: follows the device setting until the user picks one with the header switch.
// Loaded in <head> so the right colours are set before the page draws.
(function () {
  const KEY = "rentAnalyzerTheme";
  const root = document.documentElement;
  let saved = null;
  try {
    saved = localStorage.getItem(KEY);
  } catch {
    // Private mode or blocked storage: just follow the device setting
  }
  const deviceDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = saved === "dark" || saved === "light" ? saved : deviceDark ? "dark" : "light";

  document.addEventListener("DOMContentLoaded", () => {
    const button = document.getElementById("theme-toggle");
    if (!button) return;
    const sync = () => {
      const dark = root.dataset.theme === "dark";
      button.setAttribute("aria-pressed", String(dark));
      button.setAttribute("aria-label", dark ? "Switch to light mode" : "Switch to dark mode");
    };
    sync();
    button.addEventListener("click", () => {
      root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(KEY, root.dataset.theme);
      } catch {
        // The choice still applies to this page, it just is not remembered
      }
      sync();
    });
  });
})();
