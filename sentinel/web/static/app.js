// Progressive enhancement. Pages work without this file, except live progress and the theme switch.
(() => {
  "use strict";
  const root = document.documentElement;
  const $ = (selector) => document.querySelector(selector);
  const $$ = (selector) => [...document.querySelectorAll(selector)];
  const remember = (key, value) => {
    try {
      localStorage.setItem(key, value);
    } catch {
      // Not saved. The change still applies to this page.
    }
  };

  // --- Navigation, theme and guide ---------------------------------------------------------
  const side = $("#side");
  const menu = $("#menu");
  const setMenu = (open) => {
    side.classList.toggle("open", open);
    menu.setAttribute("aria-expanded", String(open));
    $("#content").inert = open;
    if (open) side.querySelector("a").focus();
    else menu.focus();
  };
  menu?.addEventListener("click", () => setMenu(!side.classList.contains("open")));
  $$("[data-close-menu]").forEach((b) => b.addEventListener("click", () => setMenu(false)));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && side?.classList.contains("open")) setMenu(false);
  });
  // Leaving the phone layout must not keep the page locked.
  window.matchMedia("(min-width: 961px)").addEventListener("change", () => {
    if (side?.classList.contains("open")) setMenu(false);
  });

  const collapse = $("#collapse");
  const labelCollapse = () => {
    const small = root.dataset.nav === "small";
    collapse?.setAttribute("aria-label", small ? "Expand sidebar" : "Collapse sidebar");
    collapse?.setAttribute("aria-expanded", String(!small));
  };
  collapse?.addEventListener("click", () => {
    const small = root.dataset.nav !== "small";
    if (small) root.dataset.nav = "small";
    else delete root.dataset.nav;
    remember("sentinel-nav", small ? "small" : "wide");
    labelCollapse();
  });
  labelCollapse();

  const theme = $("#theme");
  const labelTheme = () =>
    theme?.setAttribute("aria-label", root.dataset.theme === "dark" ? "Use light theme" : "Use dark theme");
  theme?.addEventListener("click", () => {
    const dark = root.dataset.theme !== "dark";
    if (dark) root.dataset.theme = "dark";
    else delete root.dataset.theme;
    remember("sentinel-theme", dark ? "dark" : "light");
    labelTheme();
  });
  labelTheme();

  $$("[data-guide]").forEach((button) =>
    button.addEventListener("click", () => {
      const hide = button.dataset.guide === "hide";
      if (hide) root.dataset.guide = "hidden";
      else delete root.dataset.guide;
      remember("sentinel-guide", hide ? "hidden" : "shown");
    }),
  );

  // --- Forms ---------------------------------------------------------------------------------
  const dialog = $("#confirm");
  let confirmed = false;
  const ask = (form, button, question) => {
    const data = { ...form.dataset, ...button?.dataset };
    $("#confirm-title").textContent = data.confirmTitle ?? "Are you sure?";
    $("#confirm-text").textContent = question;
    const yes = $("#confirm-yes");
    yes.textContent = data.confirmYes ?? "Continue";
    yes.className = `btn ${"confirmDanger" in data ? "danger-fill" : "main-action"}`;
    dialog.returnValue = "";
    dialog.onclose = () => {
      if (dialog.returnValue !== "yes") return;
      confirmed = true;
      form.requestSubmit(button);
      confirmed = false;
    };
    dialog.showModal();
  };

  $$("form").forEach((form) =>
    form.addEventListener("submit", (event) => {
      const button = event.submitter;
      const question = button?.dataset.confirm ?? form.dataset.confirm;
      if (form.method === "dialog") return;
      if (question && !confirmed) {
        event.preventDefault();
        ask(form, button, question);
        return;
      }
      root.classList.add("loading");
      const waiting = form.dataset.skeleton && document.getElementById(form.dataset.skeleton);
      if (waiting) {
        waiting.hidden = false;
        $$("[data-replaced]").forEach((old) => (old.hidden = true));
        waiting.scrollIntoView({ block: "nearest" });
      }
      if (form.method !== "post") return;
      // Wait a tick so the clicked button's own value is still sent with the form.
      setTimeout(() => {
        form.querySelectorAll("button").forEach((b) => (b.disabled = true));
        if (button?.dataset.busy) button.textContent = button.dataset.busy;
      });
    }),
  );
  // Pages restored by the Back button keep their disabled buttons, so load them again.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) window.location.reload();
  });

  // Actions that need a reason, such as rejecting an answer, say so next to the field.
  $$("[data-requires]").forEach((button) =>
    button.addEventListener("click", (event) => {
      const field = button.form.elements[button.dataset.requires];
      if (field.value.trim()) return;
      event.preventDefault();
      const message = document.getElementById(`${field.id}-error`);
      message.hidden = false;
      field.setAttribute("aria-invalid", "true");
      field.focus();
      field.addEventListener(
        "input",
        () => {
          message.hidden = true;
          field.removeAttribute("aria-invalid");
        },
        { once: true },
      );
    }),
  );

  // On a phone the map is wider than the screen. Start at the chosen name, in the middle.
  $$(".brain-map").forEach((map) => (map.scrollLeft = (map.scrollWidth - map.clientWidth) / 2));

  $$("[data-auto]").forEach((field) => field.addEventListener("change", () => field.form.requestSubmit()));

  $$("[data-toggle-all]").forEach((box) =>
    box.addEventListener("change", () =>
      $$(`[data-group="${CSS.escape(box.dataset.toggleAll)}"]`).forEach((b) => (b.checked = box.checked)),
    ),
  );

  $$("[data-copy]").forEach((button) =>
    button.addEventListener("click", async () => {
      const source = document.getElementById(button.dataset.copy);
      try {
        await navigator.clipboard.writeText(source.textContent.trim());
        button.textContent = "Copied";
      } catch {
        window.getSelection().selectAllChildren(source);
        button.textContent = "Press Ctrl+C";
      }
    }),
  );

  $$('input[type="file"][data-name]').forEach((input) =>
    input.addEventListener("change", () => {
      document.getElementById(input.dataset.name).textContent = input.files[0]?.name ?? "No file chosen";
    }),
  );

  // The evaluation lab shows which metrics can run with the fields filled in so far.
  const lab = $("[data-lab]");
  if (lab) {
    const filled = (name) => lab.elements[name]?.value.trim() !== "";
    const update = () => {
      let ready = 0;
      $$("[data-needs]").forEach((row) => {
        const missing = row.dataset.needs
          .split(" ")
          .filter(Boolean)
          .filter((group) => !group.split("|").some(filled));
        const chosen = row.querySelector("input").checked;
        const ok = chosen && missing.length === 0;
        ready += ok;
        const state = row.querySelector("[data-state]");
        state.textContent = !chosen ? "Off" : ok ? "Ready" : row.dataset.missing;
        state.className = `tag ${ok ? "good" : ""}`;
      });
      $("[data-ready]").textContent = ready;
    };
    lab.addEventListener("input", update);
    update();
  }

  // --- Passwords -----------------------------------------------------------------------------
  $$("[data-show-password]").forEach((label) => {
    const form = label.closest("form");
    const fields = [...form.querySelectorAll("input[type=password]")];
    const box = label.querySelector("input");
    const show = (on) => fields.forEach((field) => (field.type = on ? "text" : "password"));
    label.hidden = false;
    box.addEventListener("change", () => show(box.checked));
    // Browsers remember text fields, so a password is never sent from one.
    form.addEventListener("submit", () => show(false));
  });
  $$("[data-length]").forEach((hint) => {
    const least = Number(hint.dataset.length);
    const start = hint.textContent;
    const field = document.querySelector(`[aria-describedby="${hint.id}"]`);
    field.addEventListener("input", () => {
      const long = field.value.length;
      hint.classList.toggle("ok", long >= least);
      hint.textContent = !long ? start : long < least ? `${long} of ${least} characters` : "Long enough";
    });
  });

  // --- Notifications -------------------------------------------------------------------------
  $$(".toast").forEach((toast) => {
    const close = () => toast.remove();
    toast.querySelector("button").addEventListener("click", close);
    if (!toast.classList.contains("bad")) setTimeout(close, 7000);
  });

  // --- Tooltips: pointer, keyboard focus and touch -------------------------------------------
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.id = "tip";
  tip.role = "tooltip";
  tip.hidden = true;
  document.body.append(tip);
  const show = (text, x, y, gap) => {
    tip.hidden = !text;
    if (!text) return;
    tip.textContent = text;
    const box = tip.getBoundingClientRect();
    tip.style.left = `${Math.min(Math.max(x - box.width / 2, 8), window.innerWidth - box.width - 8)}px`;
    tip.style.top = `${y > box.height + gap + 8 ? y - box.height - gap : y + gap + 8}px`;
  };
  document.addEventListener("pointermove", (event) => {
    if (event.pointerType === "touch") return;
    const target = event.target.closest?.("[data-tip]");
    // In the narrow sidebar, the tooltip stands in for the hidden label.
    const nav = root.dataset.nav === "small" && event.target.closest?.("[data-nav-tip]");
    show(target?.dataset.tip || nav?.dataset?.navTip, event.clientX, event.clientY, 14);
    if (nav && !target) {
      const box = nav.getBoundingClientRect();
      tip.style.left = `${box.right + 18}px`;
      tip.style.top = `${box.y + (box.height - tip.offsetHeight) / 2}px`;
    }
  });
  document.addEventListener("focusin", (event) => {
    const target = event.target.closest?.("[data-tip]");
    if (!target || !target.matches(":focus-visible, .help")) return show("");
    const box = target.getBoundingClientRect();
    show(target.dataset.tip, box.x + box.width / 2, box.y, 6);
  });
  document.addEventListener("focusout", () => show(""));
  document.addEventListener("scroll", () => show(""), { passive: true, capture: true });

  // --- Live progress -------------------------------------------------------------------------
  const live = $("[data-poll]");
  if (live) {
    const bar = live.querySelector("progress");
    const count = live.querySelector("[data-done]");
    const poll = async () => {
      try {
        const reply = await fetch(live.dataset.poll, { headers: { Accept: "application/json" } });
        if (!reply.ok) throw new Error(String(reply.status));
        const run = await reply.json();
        if (run.status === "completed" || run.status === "failed") return window.location.reload();
        bar.value = run.done;
        count.textContent = run.done;
        live.querySelector("[data-trouble]").hidden = true;
      } catch {
        live.querySelector("[data-trouble]").hidden = false;
      }
      setTimeout(poll, 1200);
    };
    setTimeout(poll, 600);
  }
})();
