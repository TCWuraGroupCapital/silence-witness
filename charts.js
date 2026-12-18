"use strict";

// Zero-CDN inline SVG chart builders for Silence Witness (strict CSP safe, no inline scripts).
window.SWCharts = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const COLORS = {
    timeout: "var(--slate-series)",
    "opening hours": "var(--warn)",
    "role rule": "var(--network)",
    learned: "var(--accent)",
  };
  const DASHES = {
    timeout: "5 4",
    "opening hours": "2 3",
    "role rule": "",
    learned: "",
  };

  function el(tag, attrs = {}, text = null) {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
    if (text !== null) node.textContent = String(text);
    return node;
  }

  function svgRoot(w, h, label, cls = "chart-svg", role = "img") {
    return el("svg", { viewBox: `0 0 ${w} ${h}`, class: cls, role, "aria-label": label });
  }

  function renderBenchmarkBars(host, detectors, witnessLabel) {
    if (!host) return;
    const W = 640, H = 290, padL = 46, padR = 16, padT = 22, padB = 42;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const svg = svgRoot(W, H, `Grouped detection rate chart across device roles for ${witnessLabel} witness.`);
    const cats = [
      { key: "server", label: "Server", get: (d) => [d.roles.server.caught_mean, d.roles.server.caught_sd] },
      { key: "reception", label: "Reception PC", get: (d) => [d.roles.reception.caught_mean, d.roles.reception.caught_sd] },
      { key: "laptop", label: "Laptop", get: (d) => [d.roles.laptop.caught_mean, d.roles.laptop.caught_sd] },
      { key: "site", label: "Site-wide kill", get: (d) => [d.site_wide_mean, d.site_wide_sd] },
    ];
    const order = ["timeout", "opening hours", "role rule", "learned"];
    const y = (v) => padT + plotH * (1 - Math.max(0, Math.min(100, v)) / 100);

    for (const tick of [0, 25, 50, 75, 100]) {
      const yy = y(tick);
      svg.append(el("line", { x1: padL, x2: W - padR, y1: yy, y2: yy, stroke: "var(--rule)", "stroke-width": 1 }));
      svg.append(el("text", { x: padL - 8, y: yy + 4, "text-anchor": "end", "font-size": 11, class: "svg-mono" }, `${tick}%`));
    }

    const groupW = plotW / cats.length;
    const barW = Math.min(26, (groupW - 28) / order.length);
    const gap = 5;
    const clusterW = order.length * barW + (order.length - 1) * gap;

    cats.forEach((cat, ci) => {
      const cx = padL + ci * groupW + (groupW - clusterW) / 2;
      order.forEach((name, di) => {
        const [mean, sd] = cat.get(detectors[name]);
        const bx = cx + di * (barW + gap);
        const by = y(mean);
        const bh = Math.max(mean > 0 ? 2 : 0, y(0) - by);
        const fill = mean === 0 ? "var(--danger)" : COLORS[name];
        const rect = el("rect", {
          x: bx, y: mean === 0 ? y(0) - 2 : by, width: barW, height: mean === 0 ? 2 : bh,
          rx: 2, fill, opacity: name === "learned" || name === "role rule" ? 1 : 0.85,
        });
        rect.append(el("title", {}, `${cat.label} - ${name}: ${mean.toFixed(1)}% (SD ${sd.toFixed(1)})`));
        svg.append(rect);

        if (sd > 0.5) {
          const mx = bx + barW / 2;
          const yHi = y(Math.min(100, mean + sd));
          const yLo = y(Math.max(0, mean - sd));
          svg.append(el("line", { x1: mx, x2: mx, y1: yHi, y2: yLo, stroke: "var(--ink-primary)", "stroke-width": 1.4 }));
          svg.append(el("line", { x1: mx - 4, x2: mx + 4, y1: yHi, y2: yHi, stroke: "var(--ink-primary)", "stroke-width": 1.4 }));
          svg.append(el("line", { x1: mx - 4, x2: mx + 4, y1: yLo, y2: yLo, stroke: "var(--ink-primary)", "stroke-width": 1.4 }));
        }
        if (mean >= 35 || mean === 0) {
          const lblY = mean === 0 ? y(0) - 6 : Math.max(padT + 10, y(Math.min(100, mean + sd)) - 5);
          svg.append(el("text", {
            x: bx + barW / 2, y: lblY, "text-anchor": "middle", "font-size": 9.5,
            class: "svg-mono", fill: mean === 0 ? "var(--danger)" : "var(--ink-secondary)",
          }, mean === 0 ? "0" : `${Math.round(mean)}`));
        }
      });
      svg.append(el("text", {
        x: padL + ci * groupW + groupW / 2, y: H - 14, "text-anchor": "middle", "font-size": 12, class: "svg-title",
      }, cat.label));
    });
    host.replaceChildren(svg);
  }

  function renderFaTradeoff(host, sweepMode, metricKey, yLabel) {
    if (!host || !sweepMode) return;
    const W = 460, H = 290, padL = 48, padR = 20, padT = 20, padB = 44;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const svg = svgRoot(W, H, `Detection rate versus fleet false alarms per week for ${yLabel}.`);
    const names = ["timeout", "role rule", "learned"];
    const allPts = names.flatMap((n) => sweepMode[n] || []);
    const maxX = Math.max(20, Math.ceil(Math.max(...allPts.map((p) => p.fa_week), 10) / 5) * 5);
    const x = (v) => padL + (v / maxX) * plotW;
    const y = (v) => padT + plotH * (1 - v / 100);

    for (const ty of [0, 25, 50, 75, 100]) {
      const yy = y(ty);
      svg.append(el("line", { x1: padL, x2: W - padR, y1: yy, y2: yy, stroke: "var(--rule)" }));
      svg.append(el("text", { x: padL - 8, y: yy + 4, "text-anchor": "end", "font-size": 10.5, class: "svg-mono" }, `${ty}%`));
    }
    for (let tx = 0; tx <= maxX; tx += 5) {
      const xx = x(tx);
      svg.append(el("line", { x1: xx, x2: xx, y1: padT, y2: padT + plotH, stroke: "var(--rule)", "stroke-dasharray": "2 3" }));
      svg.append(el("text", { x: xx, y: padT + plotH + 16, "text-anchor": "middle", "font-size": 10.5, class: "svg-mono" }, `${tx}`));
    }
    svg.append(el("text", { x: padL + plotW / 2, y: H - 6, "text-anchor": "middle", "font-size": 11 }, "Observed test false alarms / week (fleet of 15)"));

    // Nominal 3.75 FA/wk reference line.
    const nomX = x(3.75);
    svg.append(el("line", { x1: nomX, x2: nomX, y1: padT, y2: padT + plotH, stroke: "var(--warn)", "stroke-dasharray": "4 3", "stroke-width": 1.3 }));
    svg.append(el("text", { x: nomX + 4, y: padT + 11, "font-size": 9.5, class: "svg-mono", fill: "var(--warn)" }, "nominal 3.75"));

    for (const name of names) {
      const pts = (sweepMode[name] || []).filter((p) => p[metricKey] !== null && p[metricKey] !== undefined);
      if (!pts.length) continue;
      const dStr = pts.map((p, i) => `${i === 0 ? "M" : "L"}${x(p.fa_week).toFixed(1)},${y(p[metricKey]).toFixed(1)}`).join(" ");
      svg.append(el("path", {
        d: dStr, fill: "none", stroke: COLORS[name], "stroke-width": name === "timeout" ? 2 : 2.6,
        "stroke-dasharray": name === "role rule" ? "7 3" : DASHES[name],
      }));
      pts.forEach((p) => {
        const c = el("circle", {
          cx: x(p.fa_week), cy: y(p[metricKey]), r: p.budget === 1 ? 5 : 3.4,
          fill: p.budget === 1 ? COLORS[name] : "var(--bg-surface)",
          stroke: COLORS[name], "stroke-width": 2,
        });
        c.append(el("title", {}, `${name} (budget=${p.budget}): ${p.fa_week.toFixed(1)} FA/wk, ${p[metricKey].toFixed(1)}% caught`));
        svg.append(c);
      });
    }
    host.replaceChildren(svg);
  }

  function renderPresenceSweep(host, settings, activeOffsite, activeStandby) {
    if (!host || !settings) return;
    const rows = settings.filter((s) => s.offsite === activeOffsite).sort((a, b) => a.standby - b.standby);
    const W = 760, H = 260, padL = 48, padR = 24, padT = 20, padB = 42;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const svg = svgRoot(W, H, `Laptop detection across connected-sleep rates with ${Math.round(activeOffsite * 100)}% off-site days.`);
    const x = (s) => padL + (s / 0.75) * plotW;
    const y = (v) => padT + plotH * (1 - v / 100);

    for (const ty of [0, 25, 50, 75, 100]) {
      const yy = y(ty);
      svg.append(el("line", { x1: padL, x2: W - padR, y1: yy, y2: yy, stroke: "var(--rule)" }));
      svg.append(el("text", { x: padL - 8, y: yy + 4, "text-anchor": "end", "font-size": 11, class: "svg-mono" }, `${ty}%`));
    }
    const standbys = [0, 0.25, 0.5, 0.75];
    standbys.forEach((s) => {
      const xx = x(s);
      const isAct = s === activeStandby;
      svg.append(el("line", {
        x1: xx, x2: xx, y1: padT, y2: padT + plotH,
        stroke: isAct ? "var(--ink-primary)" : "var(--rule)",
        "stroke-width": isAct ? 1.8 : 1, "stroke-dasharray": isAct ? "4 3" : "",
      }));
      svg.append(el("text", {
        x: xx, y: padT + plotH + 18, "text-anchor": "middle", "font-size": 11,
        class: isAct ? "svg-mono svg-title" : "svg-mono",
      }, `${Math.round(s * 100)}%`));
    });
    svg.append(el("text", { x: padL + plotW / 2, y: H - 5, "text-anchor": "middle", "font-size": 11 }, "Assumed probability laptop stays connected while asleep"));

    const series = [
      { key: "device + learned", label: "Device + learned", color: "var(--accent)", dash: "" },
      { key: "device + role rule", label: "Device + role rule", color: "var(--network)", dash: "7 3" },
      { key: "device + timeout", label: "Device + timeout", color: "var(--warn)", dash: "3 3" },
      { key: "site + learned", label: "Site only + learned", color: "var(--danger)", dash: "2 4" },
    ];
    series.forEach((s) => {
      const d = rows.map((r, i) => `${i === 0 ? "M" : "L"}${x(r.standby).toFixed(1)},${y(r.methods[s.key].laptop.caught_mean).toFixed(1)}`).join(" ");
      svg.append(el("path", { d, fill: "none", stroke: s.color, "stroke-width": 2.6, "stroke-dasharray": s.dash }));
      rows.forEach((r) => {
        const val = r.methods[s.key].laptop.caught_mean;
        const isAct = r.standby === activeStandby;
        const c = el("circle", {
          cx: x(r.standby), cy: y(val), r: isAct ? 5.5 : 3.5,
          fill: isAct ? s.color : "var(--bg-surface)", stroke: s.color, "stroke-width": 2,
        });
        c.append(el("title", {}, `${s.label} at ${Math.round(r.standby * 100)}% sleep: ${val.toFixed(1)}%`));
        svg.append(c);
        if (isAct && s.key !== "device + role rule") {
          const dy = s.key === "site + learned" ? -5 : (s.key === "device + timeout" && r.standby >= 0.5 ? -10 : -8);
          const dx = s.key === "site + learned" && r.standby === 0.5 ? -10 : (r.standby === 0.75 ? -8 : 8);
          const anchor = (r.standby === 0.75 || (s.key === "site + learned" && r.standby === 0.5)) ? "end" : "start";
          svg.append(el("text", {
            x: x(r.standby) + dx,
            y: y(val) + dy,
            "text-anchor": anchor,
            "font-size": 10.2, class: "svg-mono svg-title",
          }, `${val.toFixed(1)}%`));
        }
      });
    });
    host.replaceChildren(svg);
  }

  function renderHeatmap(host, readout, days, profile, roleLabel, schedLabel) {
    if (!host || !profile) return;
    const cellW = 24, cellH = 24, gap = 2, padL = 42, padT = 24;
    const W = padL + 24 * (cellW + gap) + 8;
    const H = padT + 7 * (cellH + gap) + 12;
    const svg = svgRoot(W, H, `168-hour QuietModel surprise heatmap for ${roleLabel} under ${schedLabel} schedule.`, "chart-svg", "group");
    const maxS = Math.max(0.5, profile.max_surprise);

    for (let h = 0; h < 24; h += 3) {
      svg.append(el("text", {
        x: padL + h * (cellW + gap) + cellW / 2, y: 15, "text-anchor": "middle", "font-size": 10, class: "svg-mono",
      }, `${String(h).padStart(2, "0")}`));
    }
    days.forEach((day, d) => {
      svg.append(el("text", {
        x: padL - 7, y: padT + d * (cellH + gap) + 16, "text-anchor": "end", "font-size": 10.5, class: "svg-mono",
      }, day));
      for (let h = 0; h < 24; h++) {
        const s = profile.surprise[d][h];
        const p = profile.p_beat[d][h];
        const ratio = Math.min(1, s / maxS);
        const fill = ratio < 0.06
          ? "var(--bg-muted)"
          : `color-mix(in oklch, var(--accent) ${Math.round(14 + ratio * 84)}%, var(--bg-muted))`;
        const rect = el("rect", {
          x: padL + h * (cellW + gap), y: padT + d * (cellH + gap),
          width: cellW, height: cellH, rx: 3, fill, class: "hm-cell", tabindex: 0,
          role: "button",
          "aria-label": `${day} ${String(h).padStart(2, "0")}:00, heartbeat probability ${(p * 100).toFixed(1)}%, surprise ${s.toFixed(2)}`,
        });
        const update = () => {
          if (readout) {
            readout.textContent = `${schedLabel} / ${roleLabel} - ${day} ${String(h).padStart(2, "0")}:00 | P(heartbeat) ${(p * 100).toFixed(1)}% | Surprise weight ${s.toFixed(2)} nats (max ${maxS.toFixed(2)})`;
          }
        };
        rect.addEventListener("mouseenter", update);
        rect.addEventListener("focus", update);
        rect.addEventListener("click", update);
        svg.append(rect);
      }
    });
    host.replaceChildren(svg);
    if (readout) {
      readout.textContent = `${schedLabel} / ${roleLabel}: hover or focus any of the 168 hourly cells. Darker teal = heartbeat normally expected (max ${maxS.toFixed(2)} nats).`;
    }
  }

  function renderExtendedBars(host, ext) {
    if (!host || !ext) return;
    const W = 440, H = 220, padL = 104, padR = 52, padT = 16, padB = 28;
    const plotW = W - padL - padR, rowH = 38;
    const svg = svgRoot(W, H, "Reception PC detection rate on extended-hours clinic across four detectors.");
    const order = ["timeout", "opening hours", "role rule", "learned"];
    const x = (v) => padL + (v / 100) * plotW;

    for (const tx of [0, 25, 50, 75, 100]) {
      const xx = x(tx);
      svg.append(el("line", { x1: xx, x2: xx, y1: padT, y2: padT + order.length * rowH, stroke: "var(--rule)" }));
      svg.append(el("text", { x: xx, y: H - 8, "text-anchor": "middle", "font-size": 10.5, class: "svg-mono" }, `${tx}%`));
    }
    order.forEach((name, i) => {
      const d = ext.detectors[name];
      const val = d.reception.caught_mean;
      const yy = padT + i * rowH + 8;
      svg.append(el("text", { x: padL - 8, y: yy + 15, "text-anchor": "end", "font-size": 11.5, class: "svg-title" }, name));
      svg.append(el("rect", { x: padL, y: yy, width: Math.max(2, x(val) - padL), height: 22, rx: 3, fill: val === 0 ? "var(--danger)" : COLORS[name] }));
      svg.append(el("text", { x: x(val) + 6, y: yy + 15, "font-size": 11, class: "svg-mono" }, `${val.toFixed(1)}%`));
    });
    host.replaceChildren(svg);
  }

  function renderMerkleTree(host, state) {
    if (!host || !state) return;
    // state: { devices, selectedIdx, leafOk[], rootOk, proofTampered, modelOk, cpOk, leaves[], root, modelHash, cpHash, proofSiblingKeys }
    const W = 940, H = 250;
    const svg = svgRoot(W, H, "Live interactive five-leaf RFC 9162 Merkle tree bound to the model-digest checkpoint.", "chart-svg merkle-svg");
    const lx = [78, 224, 370, 516, 662];
    const leafY = 196, midY = 128, topY = 66;
    const sel = state.selectedIdx;

    function nodeBox(cx, cy, w, h, topTxt, botTxt, tone, active = false) {
      const stroke = tone === "bad" ? "var(--danger)" : (tone === "sib" ? "var(--warn)" : (tone === "ok" ? "var(--accent)" : "var(--rule-strong)"));
      const fill = tone === "bad" ? "var(--danger-soft)" : (tone === "sib" ? "var(--warn-soft)" : (tone === "ok" ? "var(--accent-soft)" : "var(--bg-canvas)"));
      const g = el("g");
      g.append(el("rect", { x: cx - w / 2, y: cy - h / 2, width: w, height: h, rx: 6, fill, stroke, "stroke-width": active ? 2.4 : 1.5 }));
      g.append(el("text", { x: cx, y: cy - 3, "text-anchor": "middle", "font-size": 9.5, class: "svg-mono", fill: stroke === "var(--rule-strong)" ? "var(--ink-secondary)" : stroke }, topTxt));
      g.append(el("text", { x: cx, y: cy + 12, "text-anchor": "middle", "font-size": 9.5, class: "svg-mono svg-title" }, botTxt));
      svg.append(g);
    }
    function edge(x1, y1, x2, y2, bad = false, dash = "") {
      svg.append(el("line", {
        x1, y1, x2, y2, stroke: bad ? "var(--danger)" : "var(--rule-strong)",
        "stroke-width": bad ? 2.2 : 1.5, "stroke-dasharray": dash,
      }));
    }

    const n01Bad = !state.leafOk[0] || !state.leafOk[1];
    const n23Bad = !state.leafOk[2] || !state.leafOk[3];
    const n03Bad = n01Bad || n23Bad;
    const l4Bad = !state.leafOk[4];
    const rootBad = !state.rootOk;

    // Edges
    edge(lx[0], leafY - 20, (lx[0] + lx[1]) / 2, midY + 20, !state.leafOk[0]);
    edge(lx[1], leafY - 20, (lx[0] + lx[1]) / 2, midY + 20, !state.leafOk[1]);
    edge(lx[2], leafY - 20, (lx[2] + lx[3]) / 2, midY + 20, !state.leafOk[2]);
    edge(lx[3], leafY - 20, (lx[2] + lx[3]) / 2, midY + 20, !state.leafOk[3]);
    edge((lx[0] + lx[1]) / 2, midY - 20, (lx[1] + lx[2]) / 2, topY + 20, n01Bad);
    edge((lx[2] + lx[3]) / 2, midY - 20, (lx[1] + lx[2]) / 2, topY + 20, n23Bad);
    edge((lx[1] + lx[2]) / 2, topY - 20, 488, 28 + 16, n03Bad);
    // Promoted odd leaf 4
    edge(lx[4], leafY - 20, 488 + 38, 28 + 16, l4Bad, "5 3");
    // Root + Model -> Checkpoint
    edge(488 + 86, 28, 760, 108, rootBad);
    edge(835, 196 - 20, 835, 118 + 22, !state.modelOk);

    // Sibling path tones for selected leaf (5-leaf tree topology)
    const sibs = new Set();
    if (sel === 0) ["L1", "N23", "L4"].forEach((k) => sibs.add(k));
    else if (sel === 1) ["L0", "N23", "L4"].forEach((k) => sibs.add(k));
    else if (sel === 2) ["L3", "N01", "L4"].forEach((k) => sibs.add(k));
    else if (sel === 3) ["L2", "N01", "L4"].forEach((k) => sibs.add(k));
    else ["N03"].forEach((k) => sibs.add(k));
    const firstSib = sel === 0 ? "L1" : (sel === 1 ? "L0" : (sel === 2 ? "L3" : (sel === 3 ? "L2" : "N03")));

    const toneFor = (key, isBad, isSel = false) => {
      if (isBad || (state.proofTampered && key === firstSib)) return "bad";
      if (isSel) return "ok";
      if (sibs.has(key)) return "sib";
      return "base";
    };

    state.devices.forEach((dev, i) => {
      const short = dev.replace("clinic-a-", "");
      nodeBox(lx[i], leafY, 126, 40, `0x00 [${i}] ${short}`, `${state.leafHashes[i].slice(0, 10)}...`, toneFor(`L${i}`, !state.leafOk[i], i === sel), i === sel);
    });
    nodeBox((lx[0] + lx[1]) / 2, midY, 134, 38, "0x01 N(0,1)", state.nodeHashes.n01.slice(0, 12) + "...", toneFor("N01", n01Bad));
    nodeBox((lx[2] + lx[3]) / 2, midY, 134, 38, "0x01 N(2,3)", state.nodeHashes.n23.slice(0, 12) + "...", toneFor("N23", n23Bad));
    nodeBox((lx[1] + lx[2]) / 2, topY, 138, 38, "0x01 N(0..3)", state.nodeHashes.n03.slice(0, 12) + "...", toneFor("N03", n03Bad));
    nodeBox(488, 28, 172, 38, `MERKLE ROOT (n=${state.devices.length})`, `${state.root.slice(0, 16)}...`, rootBad ? "bad" : "ok", true);

    // Privacy boundary divider before checkpoint
    svg.append(el("line", { x1: 738, x2: 738, y1: 12, y2: 236, stroke: "var(--accent)", "stroke-dasharray": "4 4", "stroke-width": 1.3 }));
    svg.append(el("text", { x: 744, y: 24, "font-size": 8.5, class: "svg-mono", fill: "var(--accent)" }, "32-BYTE ANCHOR"));

    const cpLabel = state.cpHash ? `${state.cpHash.slice(0, 16)}...` : "pending input";
    nodeBox(835, 118, 172, 46, `CHECKPOINT (EP ${state.epoch})`, cpLabel, state.cpOk ? "ok" : "bad", true);
    nodeBox(835, leafY, 172, 40, "MODEL DIGEST", `${state.modelHash.slice(0, 14)}...`, state.modelOk ? "ok" : "bad", !state.modelOk);

    svg.append(el("text", { x: 14, y: 240, "font-size": 9.5, class: "svg-mono", fill: "var(--ink-muted)" }, "Dashed edge = promoted odd leaf (RFC 9162). Amber = audit path sibling. Crimson = mismatch or tampered node."));
    host.replaceChildren(svg);
  }

  function renderEvidenceCharts(oaicHost, trmHost, medianHost) {
    if (oaicHost) {
      const W = 380, H = 130, svg = svgRoot(W, H, "OAIC January to June 2026 Australian breach notifications: 149 health out of 667 total.");
      const total = 667, health = 149, human = 62, barX = 12, barY = 38, barW = W - 24, barH = 34;
      const wHealth = (health / total) * barW;
      const wHuman = (human / total) * barW;
      svg.append(el("text", { x: barX, y: 22, "font-size": 11.5, class: "svg-title" }, "OAIC notifications (Jan-Jun 2026, n = 667) [4]"));
      svg.append(el("rect", { x: barX, y: barY, width: barW, height: barH, rx: 5, fill: "var(--bg-muted)", stroke: "var(--rule)" }));
      svg.append(el("rect", { x: barX, y: barY, width: wHealth, height: barH, rx: 5, fill: "var(--accent)" }));
      svg.append(el("rect", { x: barX, y: barY, width: wHuman, height: barH, rx: 5, fill: "var(--network)" }));
      svg.append(el("text", { x: barX, y: 94, "font-size": 10, class: "svg-mono" }, "Health total: 149 (22.3%)  |  Other: 518 (77.7%)"));
      svg.append(el("text", { x: barX, y: 112, "font-size": 9.8, fill: "var(--network)" }, "Includes 62 health human-error notices (not ransomware)."));
      oaicHost.replaceChildren(svg);
    }
    if (trmHost) {
      const W = 380, H = 150, svg = svgRoot(W, H, "TRM Labs ransomware channel shift: cross-chain bridges plus 66 percent, mixers minus 37 percent.");
      const midX = 190, scale = 1.9;
      svg.append(el("text", { x: 12, y: 20, "font-size": 11.5, class: "svg-title" }, "Channel shift within crypto (TRM Labs) [23]"));
      svg.append(el("line", { x1: midX, x2: midX, y1: 34, y2: 122, stroke: "var(--rule-strong)", "stroke-width": 1.4 }));
      // Bridges +66%
      svg.append(el("text", { x: midX - 8, y: 58, "text-anchor": "end", "font-size": 10.5 }, "Cross-chain bridges"));
      svg.append(el("rect", { x: midX, y: 42, width: 66 * scale, height: 24, rx: 3, fill: "var(--warn)" }));
      svg.append(el("text", { x: midX + 66 * scale + 6, y: 58, "font-size": 10.5, class: "svg-mono svg-title" }, "+66%"));
      // Mixers -37%
      svg.append(el("text", { x: midX + 8, y: 98, "font-size": 10.5 }, "Mixers / tumblers"));
      svg.append(el("rect", { x: midX - 37 * scale, y: 82, width: 37 * scale, height: 24, rx: 3, fill: "var(--accent)" }));
      svg.append(el("text", { x: midX - 37 * scale - 6, y: 98, "text-anchor": "end", "font-size": 10.5, class: "svg-mono svg-title" }, "-37%"));
      svg.append(el("text", { x: 12, y: 140, "font-size": 9.5, fill: "var(--ink-muted)" }, "Shows switching within crypto, not away from it (vendor source)."));
      trmHost.replaceChildren(svg);
    }
    if (medianHost) {
      const W = 380, H = 150, svg = svgRoot(W, H, "Chainalysis median ransom payment rose from US$12,738 to US$59,556 while paid share fell to 28 percent.");
      svg.append(el("text", { x: 12, y: 20, "font-size": 11.5, class: "svg-title" }, "Median ransom payment (Chainalysis) [6]"));
      const maxV = 65000, padL = 62, barW = W - padL - 78;
      const items = [
        { lbl: "2024", val: 12738, color: "var(--slate-series)", txt: "US$12,738" },
        { lbl: "2025", val: 59556, color: "var(--danger)", txt: "US$59,556" },
      ];
      items.forEach((it, i) => {
        const y = 42 + i * 40;
        svg.append(el("text", { x: padL - 8, y: y + 16, "text-anchor": "end", "font-size": 11, class: "svg-mono" }, it.lbl));
        svg.append(el("rect", { x: padL, y, width: (it.val / maxV) * barW, height: 24, rx: 3, fill: it.color }));
        svg.append(el("text", { x: padL + (it.val / maxV) * barW + 6, y: y + 16, "font-size": 10.5, class: "svg-mono svg-title" }, it.txt));
      });
      svg.append(el("text", { x: 12, y: 140, "font-size": 9.5, fill: "var(--ink-muted)" }, "Claimed victims +50%; paid share ~28%; total >US$820M (-8% YoY)."));
      medianHost.replaceChildren(svg);
    }
  }

  return {
    renderBenchmarkBars,
    renderFaTradeoff,
    renderPresenceSweep,
    renderHeatmap,
    renderExtendedBars,
    renderMerkleTree,
    renderEvidenceCharts,
  };
})();
