// Runs before the page is drawn, so the saved theme and sidebar width never flash.
(() => {
  "use strict";
  const root = document.documentElement;
  root.classList.add("js");
  try {
    if (localStorage.getItem("sentinel-theme") === "dark") root.dataset.theme = "dark";
    if (localStorage.getItem("sentinel-nav") === "small") root.dataset.nav = "small";
    if (localStorage.getItem("sentinel-guide") === "hidden") root.dataset.guide = "hidden";
  } catch {
    // Storage can be switched off in the browser. The defaults still work.
  }
})();
