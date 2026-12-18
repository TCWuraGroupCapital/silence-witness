"use strict";

// Renders matched-FA curve, 168-hour QuietModel heatmap, extended-hours study,
// local deployment calculator, and Topic 1 / Topic 2 external evidence explorer.
(() => {
  const DRIFT = window.DRIFT_DATA;
  const charts = window.SWCharts;

  // 1. Matched-FA tradeoff curve + Local model (Section 04)
  if (!DRIFT || !DRIFT.budget_sweep || !DRIFT.extended_hours || !DRIFT.circadian) {
    const err = document.getElementById("drift-error");
    const body = document.getElementById("drift-data");
    if (body) body.hidden = true;
    const ke = document.getElementById("kpi-extended");
    if (ke) ke.textContent = "--";
    if (err) {
      err.hidden = false;
      err.textContent = "Could not load drift_data.js. Run: python drift.py --export-js drift_data.js";
    }
    const faHost = document.getElementById("chart-fa-tradeoff");
    if (faHost) faHost.textContent = "Matched-FA sweep requires drift_data.js.";
  } else {
    let sweepMode = "device";
    const sweepBtns = document.querySelectorAll("button[data-sweep]");
    const sweepNote = document.getElementById("fa-sweep-note");

    function renderSweep() {
      sweepBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.sweep === sweepMode)));
      if (!charts) return;
      if (sweepMode === "device") {
        charts.renderFaTradeoff(
          document.getElementById("chart-fa-tradeoff"),
          DRIFT.budget_sweep.device,
          "laptop_pct",
          "laptop detection (device check)"
        );
        if (sweepNote) {
          sweepNote.textContent = "Device check (50% sleep, 30% off-site): sweeping calibration budget 0-6/device. Filled dot = budget 1. On standard hours, role rule edges learned at ~10 FA/wk; learned climbs higher above 17 FA/wk because role rule ignores evenings/weekends.";
        }
      } else {
        charts.renderFaTradeoff(
          document.getElementById("chart-fa-tradeoff"),
          DRIFT.budget_sweep.router,
          "reception_pct",
          "reception detection (router witness)"
        );
        if (sweepNote) {
          sweepNote.textContent = "Router witness (standard Mon-Fri hours): both role rule and learned sit near 88-93% reception detection across budgets 0-6/device. Fixed timeout stays at 0% because overnight silence dominates its peaks.";
        }
      }
    }
    sweepBtns.forEach((b) => b.addEventListener("click", () => { sweepMode = b.dataset.sweep; renderSweep(); }));
    renderSweep();

    // 168-hour heatmap
    let hmSched = "extended";
    let hmRole = "reception";
    const schedBtns = document.querySelectorAll("button[data-hm-sched]");
    const roleBtns = document.querySelectorAll("button[data-hm-role]");
    const hmHost = document.getElementById("chart-heatmap");
    const hmReadout = document.getElementById("heatmap-readout");
    const roleNames = { server: "Server", reception: "Reception PC", laptop: "Laptop" };
    const schedNames = { standard: "Standard clinic", extended: "Extended hours" };

    function renderHm() {
      schedBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.hmSched === hmSched)));
      roleBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.hmRole === hmRole)));
      if (charts) {
        charts.renderHeatmap(
          hmHost,
          hmReadout,
          DRIFT.circadian.days,
          DRIFT.circadian[hmSched][hmRole],
          roleNames[hmRole],
          schedNames[hmSched]
        );
      }
    }
    schedBtns.forEach((b) => b.addEventListener("click", () => { hmSched = b.dataset.hmSched; renderHm(); }));
    roleBtns.forEach((b) => b.addEventListener("click", () => { hmRole = b.dataset.hmRole; renderHm(); }));
    renderHm();

    // Extended-hours summary & KPI
    const ext = DRIFT.extended_hours;
    const pr = ext.paired_reception_learned_vs_role;
    const pf = ext.paired_fa_learned_vs_role;
    if (charts) charts.renderExtendedBars(document.getElementById("chart-extended-bars"), ext);
    const extCallout = document.getElementById("extended-callout");
    const fmtT = (v) => (v === null || v === undefined ? "n/a" : Number(v).toFixed(2));
    if (extCallout) {
      extCallout.innerHTML =
        `<strong>Extended-hours result (${Number(ext.runs)} runs):</strong> On a clinic averaging Mon/Wed/Fri 08:00-18:00, Tue/Thu 08:00-20:30 (+/-30 min) and Sat 08:00-13:00 (+/-15 min), ` +
        `the unchanged Mon-Fri 08:00-18:00 <code>role rule</code> drops to <strong>${ext.detectors["role rule"].reception.caught_mean.toFixed(1)}%</strong> reception detection, ` +
        `while <code>QuietModel</code> reaches <strong>${ext.detectors.learned.reception.caught_mean.toFixed(1)}%</strong> ` +
        `(<strong>${pr.mean_diff >= 0 ? "+" : ""}${pr.mean_diff.toFixed(2)} pts</strong>, t = ${fmtT(pr.t_stat)}, ${Number(pr.positive_runs)}/${Number(pr.total_runs)} runs) with zero manual edits. ` +
        `Trade-off: ${ext.detectors.learned.fa_week_mean.toFixed(1)} vs ${ext.detectors["role rule"].fa_week_mean.toFixed(1)} FA/wk ` +
        `(${pf.mean_diff >= 0 ? "+" : ""}${pf.mean_diff.toFixed(2)}, t = ${fmtT(pf.t_stat)}). A manually updated rule would match the gain.`;
    }
    const kpiExt = document.getElementById("kpi-extended");
    if (kpiExt) {
      kpiExt.textContent = `${pr.mean_diff >= 0 ? "+" : ""}${pr.mean_diff.toFixed(1)} pts`;
    }
  }

  // 2. Local deployment & anchoring calculator
  const slSites = document.getElementById("calc-sites");
  const slDevs = document.getElementById("calc-devs");
  const slInt = document.getElementById("calc-interval");
  const anchorBtns = document.querySelectorAll("button[data-anchor]");
  let anchorCadence = "hourly";

  function updateCalc() {
    if (!slSites || !slDevs || !slInt) return;
    const sites = slSites.valueAsNumber;
    const devsPerSite = slDevs.valueAsNumber;
    const intervalMin = slInt.valueAsNumber;
    const totalDevs = sites * devsPerSite;
    const beatsPerDay = Math.round((totalDevs * 1440) / intervalMin);
    const bytesPerRecord = 269; // measured compact canonical JSON record in results_data.js
    const mbPerYear = (beatsPerDay * 365 * bytesPerRecord) / (1024 * 1024);
    // 168 buckets * 24 B (packed numeric ints/float; CPython boxed objects use more RAM)
    const modelKb = (totalDevs * 168 * 24) / 1024;
    const anchorsPerYear = anchorCadence === "hourly" ? 24 * 365 : 365;
    const anchorKbYear = (anchorsPerYear * 32) / 1024;

    const set = (id, val) => { const n = document.getElementById(id); if (n) n.textContent = val; };
    set("out-sites", String(sites));
    set("out-devs", String(devsPerSite));
    set("out-interval", `${intervalMin} min`);
    set("stat-total-devs", String(totalDevs));
    set("stat-beats-day", beatsPerDay.toLocaleString("en-AU"));
    set("stat-storage-yr", `${mbPerYear < 10 ? mbPerYear.toFixed(1) : Math.round(mbPerYear).toLocaleString("en-AU")} MB/yr`);
    set("stat-model-ram", `${modelKb.toFixed(1)} KB`);
    set("stat-anchors", `${anchorsPerYear.toLocaleString("en-AU")} / yr (${anchorKbYear.toFixed(1)} KB)`);
    anchorBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.anchor === anchorCadence)));
  }
  [slSites, slDevs, slInt].forEach((s) => s && s.addEventListener("input", updateCalc));
  anchorBtns.forEach((b) => b.addEventListener("click", () => { anchorCadence = b.dataset.anchor; updateCalc(); }));
  updateCalc();

  // 3. External evidence charts, topic filter & interactive Pyramid of Pain
  if (charts) {
    charts.renderEvidenceCharts(
      document.getElementById("chart-ev-oaic"),
      document.getElementById("chart-ev-trm"),
      document.getElementById("chart-ev-median")
    );
  }
  const evBtns = document.querySelectorAll("button[data-ev-filter]");
  const evT1 = document.getElementById("ev-topic-1");
  const evT2 = document.getElementById("ev-topic-2");
  evBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const f = btn.dataset.evFilter;
      evBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      if (evT1) evT1.hidden = f === "t2";
      if (evT2) evT2.hidden = f === "t1";
    });
  });

  const pyramidInfo = {
    ttps: "TTPs (Tactics, Techniques & Procedures) - Tough for attackers. Example: disabling EDR telemetry before staging encryption (MITRE T1070 / T1486) [2, 3].",
    tools: "Tools - Challenging for attackers. Example: BYOVD or EDR-killer binaries; ESET reported nearly 90 tools in active use for disabling security agents [20].",
    artefacts: "Network / Host Artefacts - Annoying to change. Example: unexpected loss of agent heartbeat while the clinic network still sees the device online [1, 8, 19].",
    domains: "Domain Names - Simple to change. Example: throwaway C2 or staging domains; useful briefly, decays rapidly [1].",
    ips: "IP Addresses - Easy to change. Example: single exit node or rented VPS; easily rotated, risks blocking shared services [1].",
    hashes: "Hash Values - Trivial to change. Example: SHA-256 of a payload binary; exact and low false positive, but flipping one bit breaks it [1].",
  };
  const pyrReadout = document.getElementById("pyramid-readout");
  document.querySelectorAll("[data-pyr]").forEach((node) => {
    const show = () => {
      const key = node.dataset.pyr;
      if (pyrReadout && Object.hasOwn(pyramidInfo, key)) pyrReadout.textContent = pyramidInfo[key];
      document.querySelectorAll("[data-pyr]").forEach((n) => n.setAttribute("aria-pressed", String(n === node)));
    };
    node.addEventListener("click", show);
    node.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); show(); }
    });
  });
})();
