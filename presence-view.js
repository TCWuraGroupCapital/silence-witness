"use strict";

// Renders the "asleep or killed?" section from presence_data.js.
(() => {
  const section = document.getElementById("presence");
  const DATA = window.PRESENCE_DATA;
  if (!DATA) {
    document.getElementById("presence-data").hidden = true;
    const kl = document.getElementById("kpi-laptop");
    if (kl) kl.textContent = "--";
    const error = document.getElementById("presence-error");
    error.hidden = false;
    error.textContent =
      "Could not load presence_data.js. Run: python presence.py --export-js presence_data.js";
    return;
  }

  const LABELS = {
    "site + role rule": "Site check, role rule",
    "site + learned": "Site check, learned model",
    "device + timeout": "Device check, fixed timeout",
    "device + role rule": "Device check, role rule",
    "device + learned": "Device check, learned model"
  };
  const state = { ...DATA.headline };

  const cell = (tag, text) => {
    const el = document.createElement(tag);
    el.textContent = text;
    return el;
  };

  function render() {
    section.querySelectorAll("button[data-key]").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(state[btn.dataset.key] === Number(btn.dataset.value)));
    });
    const setting = DATA.settings.find(
      (s) => s.standby === state.standby && s.offsite === state.offsite
    );
    const m = setting.methods;
    const laptop = (name) => `${m[name].laptop.caught_mean.toFixed(1)}%`;

    document.getElementById("presence-result").textContent =
      `Killed laptop agents caught within 4 hours: ${laptop("site + learned")} when only the site is checked, ` +
      `${laptop("device + learned")} when the network is asked about that device. ` +
      `The simple role rule reaches ${laptop("device + role rule")}, with ` +
      `${m["device + role rule"].fa_week.toFixed(1)} false alarms a week against ` +
      `${m["device + learned"].fa_week.toFixed(1)} for the learned model.`;

    document.getElementById("presence-tbody").replaceChildren(
      ...Object.entries(LABELS).map(([name, label]) => {
        const row = document.createElement("tr");
        const head = cell("th", label);
        head.scope = "row";
        head.className = "row-label";
        const bar = document.createElement("td");
        bar.innerHTML = pctCell(m[name].laptop.caught_mean, m[name].laptop.caught_sd);
        row.append(
          head,
          bar,
          cell("td", `${m[name].reception.caught_mean.toFixed(1)}%`),
          cell("td", `${m[name].server.caught_mean.toFixed(1)}%`),
          cell("td", m[name].fa_week.toFixed(1))
        );
        return row;
      })
    );

    if (window.SWCharts) {
      window.SWCharts.renderPresenceSweep(
        document.getElementById("chart-presence-sweep"),
        DATA.settings,
        state.offsite,
        state.standby
      );
    }
  }

  const headSetting = DATA.settings.find(
    (s) => s.standby === DATA.headline.standby && s.offsite === DATA.headline.offsite
  );
  const kpiLap = document.getElementById("kpi-laptop");
  if (kpiLap && headSetting) {
    kpiLap.textContent = `${headSetting.methods["site + learned"].laptop.caught_mean.toFixed(1)}% -> ${headSetting.methods["device + learned"].laptop.caught_mean.toFixed(1)}%`;
  }

  section.addEventListener("click", (event) => {
    const btn = event.target.closest("button[data-key]");
    if (!btn) return;
    state[btn.dataset.key] = Number(btn.dataset.value);
    render();
  });
  render();
})();
