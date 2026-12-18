"use strict";

// Compact FIPS 180-4 SHA-256 (works offline on file:// without crypto.subtle).
const SHA256_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
]);

function rotr(x, n) { return (x >>> n) | (x << (32 - n)); }

function sha256Bytes(bytes) {
  const bitLen = bytes.length * 8;
  const paddedLen = ((bytes.length + 9 + 63) >> 6) << 6;
  const buf = new Uint8Array(paddedLen);
  buf.set(bytes);
  buf[bytes.length] = 0x80;
  const view = new DataView(buf.buffer);
  view.setUint32(paddedLen - 8, Math.floor(bitLen / 0x100000000), false);
  view.setUint32(paddedLen - 4, bitLen >>> 0, false);

  let h0 = 0x6a09e667, h1 = 0xbb67ae85, h2 = 0x3c6ef372, h3 = 0xa54ff53a;
  let h4 = 0x510e527f, h5 = 0x9b05688c, h6 = 0x1f83d9ab, h7 = 0x5be0cd19;
  const w = new Uint32Array(64);

  for (let off = 0; off < paddedLen; off += 64) {
    for (let i = 0; i < 16; i++) w[i] = view.getUint32(off + i * 4, false);
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }
    let a = h0, b = h1, c = h2, d = h3, e = h4, f = h5, g = h6, h = h7;
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const t1 = (h + S1 + ch + SHA256_K[i] + w[i]) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const t2 = (S0 + maj) >>> 0;
      h = g; g = f; f = e; e = (d + t1) >>> 0;
      d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    h0 = (h0 + a) >>> 0; h1 = (h1 + b) >>> 0; h2 = (h2 + c) >>> 0; h3 = (h3 + d) >>> 0;
    h4 = (h4 + e) >>> 0; h5 = (h5 + f) >>> 0; h6 = (h6 + g) >>> 0; h7 = (h7 + h) >>> 0;
  }
  const out = new Uint8Array(32);
  const ov = new DataView(out.buffer);
  [h0, h1, h2, h3, h4, h5, h6, h7].forEach((val, idx) => ov.setUint32(idx * 4, val, false));
  return out;
}

function toHex(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}
function fromHex(hex) {
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
}
function concat(prefix, a, b) {
  const out = new Uint8Array(1 + a.length + (b ? b.length : 0));
  out[0] = prefix;
  out.set(a, 1);
  if (b) out.set(b, 1 + a.length);
  return out;
}
function canonicalJson(val) {
  if (val === undefined) throw new TypeError("canonicalJson rejects undefined");
  if (typeof val === "number" && !Number.isFinite(val)) {
    throw new TypeError("canonicalJson rejects NaN and Infinity");
  }
  if (Array.isArray(val)) return `[${val.map(canonicalJson).join(",")}]`;
  if (val !== null && typeof val === "object") {
    const keys = Object.keys(val).sort();
    return `{${keys.map((k) => `${JSON.stringify(k)}:${canonicalJson(val[k])}`).join(",")}}`;
  }
  return JSON.stringify(val);
}
function digestObject(obj) {
  return toHex(sha256Bytes(new TextEncoder().encode(canonicalJson(obj))));
}
function digestRecord(rec) {
  return digestObject({ device: rec.device, prev: rec.prev, seq: rec.seq, slot: rec.slot });
}
function merkleNodeHashes5(leaves) {
  const lh = leaves.map((h) => sha256Bytes(concat(0x00, fromHex(h))));
  const n01 = sha256Bytes(concat(0x01, lh[0], lh[1]));
  const n23 = sha256Bytes(concat(0x01, lh[2], lh[3]));
  const n03 = sha256Bytes(concat(0x01, n01, n23));
  return { n01: toHex(n01), n23: toHex(n23), n03: toHex(n03) };
}
function merkleRoot(leaves) {
  if (!leaves || leaves.length === 0) throw new Error("cannot seal an empty ledger");
  let level = leaves.map((h) => sha256Bytes(concat(0x00, fromHex(h))));
  while (level.length > 1) {
    const next = [];
    for (let i = 0; i < level.length - 1; i += 2) {
      next.push(sha256Bytes(concat(0x01, level[i], level[i + 1])));
    }
    if (level.length % 2) next.push(level[level.length - 1]);
    level = next;
  }
  return toHex(level[0]);
}
function inclusionProof(leaves, index) {
  let level = leaves.map((h) => sha256Bytes(concat(0x00, fromHex(h))));
  let idx = index;
  const proof = [];
  while (level.length > 1) {
    if (idx % 2 === 1) proof.push(toHex(level[idx - 1]));
    else if (idx + 1 < level.length) proof.push(toHex(level[idx + 1]));
    const next = [];
    for (let i = 0; i < level.length - 1; i += 2) {
      next.push(sha256Bytes(concat(0x01, level[i], level[i + 1])));
    }
    if (level.length % 2) next.push(level[level.length - 1]);
    level = next;
    idx = idx >> 1;
  }
  return proof;
}
function verifyProof(leaf, index, total, proof, root) {
  if (!Array.isArray(proof) || total < 1 || index < 0 || index >= total) return false;
  let node = sha256Bytes(concat(0x00, fromHex(leaf)));
  let idx = index, size = total, pos = 0;
  while (size > 1) {
    if (idx % 2 === 1) {
      if (pos >= proof.length) return false;
      node = sha256Bytes(concat(0x01, fromHex(proof[pos++]), node));
    } else if (idx + 1 < size) {
      if (pos >= proof.length) return false;
      node = sha256Bytes(concat(0x01, node, fromHex(proof[pos++])));
    }
    idx = idx >> 1;
    size = (size + 1) >> 1;
  }
  return pos === proof.length && toHex(node) === root;
}
function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[ch]
  ));
}
function pctCell(mean, sd) {
  const m = Number(mean);
  const s = Number(sd);
  const zeroClass = m === 0 ? " is-zero" : "";
  return `<div class="bar-cell"><span>${m.toFixed(1)}% <span class="muted">(${s.toFixed(1)})</span></span>` +
    `<span class="bar-track" aria-hidden="true"><span class="bar-fill${zeroClass}" style="width:${Math.max(0, Math.min(100, m))}%"></span></span></div>`;
}

if (typeof window !== "undefined") {
  const THEME_KEY = "silence_witness:theme";
  const btnTheme = document.getElementById("btn-theme");
  const applyTheme = (theme) => {
    const dark = theme === "dark";
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    if (btnTheme) {
      btnTheme.setAttribute("aria-pressed", String(dark));
      btnTheme.textContent = dark ? "Light mode" : "Dark mode";
    }
  };
  const savedTheme = (() => { try { return localStorage.getItem(THEME_KEY); } catch { return null; } })();
  applyTheme(savedTheme === "dark" ? "dark" : "light");
  if (btnTheme) {
    btnTheme.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
      try { localStorage.setItem(THEME_KEY, next); } catch {}
    });
  }
  const btnPrint = document.getElementById("btn-print");
  if (btnPrint) btnPrint.addEventListener("click", () => window.print());

  const STORAGE_KEY = "silence_witness:selected_witness";
  const DATA = window.SILENCE_WITNESS_DATA;

  if (!DATA || !DATA.meta || !DATA.witnesses || !DATA.demo_ledger) {
    document.getElementById("load-status").textContent = "Missing data";
    const ks = document.getElementById("kpi-server");
    if (ks) ks.textContent = "--";
    const host = document.getElementById("error-host");
    host.hidden = false;
    host.innerHTML = `<div class="error-state" role="alert">
      <h2>Could not load simulated results</h2>
      <p><strong>What happened:</strong> <code>results_data.js</code> was not found next to this file.</p>
      <p><strong>How to fix:</strong> Run the command below inside the <code>prototype</code> folder, then reload this page.</p>
      <pre>python experiment.py --export-js results_data.js</pre>
    </div>`;
  } else {
    document.getElementById("app-content").hidden = false;
    const m = DATA.meta;
    const devCount = DATA.demo_ledger.devices.length;
    document.getElementById("meta-dl").innerHTML = [
      ["Seeded runs", Number(m.runs)],
      ["Fleet size", `${Number(m.fleet_size)} (${Number(m.sites)} sites)`],
      ["Roles per site", `${Number(m.roles_per_site.server)} srv / ${Number(m.roles_per_site.reception)} rec / ${Number(m.roles_per_site.laptop)} lap`],
      ["Slot length", `${Number(m.slot_minutes)} min`],
      ["Splits (train/cal/test)", `${Number(m.train_weeks)}w / ${Number(m.calibrate_weeks)}w / ${Number(m.test_weeks)}w`],
      ["Detection window", `${Number(m.response_window_hours)} h`],
      ["Single-host attacks", `${Number(m.attacks_per_device)} / device`],
      ["Site-wide attacks", `${Number(m.site_wide_attacks_per_site)} / site`],
      ["Nominal fleet budget", `${Number(m.nominal_fleet_fa_per_week).toFixed(2)} FA/wk`]
    ].map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd>`).join("");

    document.getElementById("bench-caption").textContent =
      `Simulated data: mean (SD) over ${Number(m.runs)} seeded runs, ${Number(m.fleet_size)} devices across ${Number(m.sites)} sites. ` +
      `FA/wk is fleet-wide (nominal budget ${Number(m.nominal_fleet_fa_per_week).toFixed(2)}/wk = ${Number(m.nominal_budget_per_device)} alarm per device per ${Number(m.calibrate_weeks)}-week calibration). ` +
      "Zero% is the share of device-runs with 0 calibration alerts (from score ties tightening strict > cutoffs, or empty calibration windows on seeds such as 26).";
    document.getElementById("paired-heading").textContent =
      `Paired false-alarm differences (same ${Number(m.runs)} fleets)`;
    document.getElementById("delay-note").textContent =
      `Caught attacks only (right-censored at ${Number(m.response_window_hours)} hours; '-' = none caught). ` +
      "Shown per role because pooling makes a timeout look faster simply by missing all reception PCs.";
    document.getElementById("proof-intro").textContent =
      `Proves one device's chain head belonged to the sealed ${devCount}-device root without exposing the other ${devCount - 1} chains' raw records.`;

    const kpiServer = document.getElementById("kpi-server");
    if (kpiServer) {
      const pSrv = DATA.witnesses.peers.detectors.learned.roles.server.caught_mean.toFixed(1);
      const rSrv = DATA.witnesses.router.detectors.learned.roles.server.caught_mean.toFixed(1);
      kpiServer.textContent = `${pSrv}% -> ${rSrv}%`;
    }

    const saved = (() => { try { return localStorage.getItem(STORAGE_KEY); } catch { return null; } })();
    let witness = saved === "peers" ? "peers" : "router";
    const btnRouter = document.getElementById("btn-router");
    const btnPeers = document.getElementById("btn-peers");

    function renderBenchmark() {
      btnRouter.setAttribute("aria-pressed", String(witness === "router"));
      btnPeers.setAttribute("aria-pressed", String(witness === "peers"));
      const block = DATA.witnesses[witness];
      const dets = block.detectors;
      const rDets = DATA.witnesses.router.detectors;
      const callout = document.getElementById("bench-callout");
      document.getElementById("paired-df").textContent = `t (df=${Number(m.runs) - 1})`;

      if (witness === "router") {
        const diff = dets.learned.fa_week_mean - dets["role rule"].fa_week_mean;
        const dir = diff >= 0 ? "fewer" : "more";
        const srvR = dets["role rule"].roles.server.median_delay_min;
        const srvL = dets.learned.roles.server.median_delay_min;
        const recR = dets["role rule"].roles.reception.median_delay_min;
        const recL = dets.learned.roles.reception.median_delay_min;
        const srvGap = (srvR !== null && srvL !== null) ? srvR - srvL : 0;
        const recGap = (recR !== null && recL !== null) ? recR - recL : 0;
        const speedNote = (srvGap > 0 && recGap > 0)
          ? ` and catches servers/reception ${srvGap}/${recGap} min faster.`
          : ".";
        callout.className = "callout";
        callout.innerHTML =
          `<strong>Router witness takeaway:</strong> <code>role rule</code> matches <code>learned</code> on servers ` +
          `(${dets["role rule"].roles.server.caught_mean.toFixed(1)}%) and site-wide kills ` +
          `(${dets["role rule"].site_wide_mean.toFixed(1)}%), compared with ${dets.learned.roles.reception.caught_mean.toFixed(1)}% ` +
          `vs ${dets["role rule"].roles.reception.caught_mean.toFixed(1)}% on reception, and produces ` +
          `${Math.abs(diff).toFixed(2)} ${dir} FA/wk. <code>learned</code> removes manual role labels${speedNote}`;
      } else {
        const allZero = ["timeout", "opening hours", "role rule", "learned"]
          .every((n) => dets[n].site_wide_mean === 0);
        const swText = allZero
          ? "<strong>0.0% across all four detectors</strong>"
          : `<strong>${dets.learned.site_wide_mean.toFixed(1)}% (learned)</strong>`;
        callout.className = "callout is-warn";
        callout.innerHTML =
          `<strong>Peer witness takeaway:</strong> Overnight servers have no awake peers to confirm the site is up, ` +
          `so server detection drops from ${rDets.timeout.roles.server.caught_mean.toFixed(1)}% to ` +
          `${dets.timeout.roles.server.caught_mean.toFixed(1)}% (timeout) and from ` +
          `${rDets.learned.roles.server.caught_mean.toFixed(1)}% to ${dets.learned.roles.server.caught_mean.toFixed(1)}% (learned). ` +
          `Simultaneous site-wide endpoint kills drop to ${swText}.`;
      }

      const order = ["timeout", "opening hours", "role rule", "learned"];
      document.getElementById("bench-tbody").innerHTML = order.map((name) => {
        const d = dets[name];
        const hl = name === "role rule" || name === "learned" ? ' class="is-highlight"' : "";
        return `<tr${hl}>
          <th scope="row" class="row-label">${escapeHtml(name)}</th>
          <td>${Number(d.fa_week_mean).toFixed(1)} <span class="muted">(${Number(d.fa_week_sd).toFixed(1)})</span></td>
          <td>${Number(d.cal_fa_per_device_mean).toFixed(2)}</td>
          <td>${Number(d.cal_zero_pct).toFixed(1)}%</td>
          <td>${pctCell(d.roles.server.caught_mean, d.roles.server.caught_sd)}</td>
          <td>${pctCell(d.roles.reception.caught_mean, d.roles.reception.caught_sd)}</td>
          <td>${pctCell(d.roles.laptop.caught_mean, d.roles.laptop.caught_sd)}</td>
          <td>${pctCell(d.site_wide_mean, d.site_wide_sd)}</td>
        </tr>`;
      }).join("");

      document.getElementById("paired-tbody").innerHTML = block.paired_fa.map((p) => `<tr>
        <td>${escapeHtml(p.left)} - ${escapeHtml(p.right)}</td>
        <td>${Number(p.mean_diff) >= 0 ? "+" : ""}${Number(p.mean_diff).toFixed(2)}</td>
        <td>${Number(p.sd_diff).toFixed(2)}</td>
        <td>${p.t_stat === null ? "n/a" : Number(p.t_stat).toFixed(2)}</td>
        <td>${Number(p.positive_runs)}/${Number(p.total_runs)}</td>
      </tr>`).join("");

      document.getElementById("delay-tbody").innerHTML = order.map((name) => {
        const r = dets[name].roles;
        const fmt = (v) => v === null ? "-" : `${Math.round(Number(v))}`;
        return `<tr>
          <td>${escapeHtml(name)}</td>
          <td>${fmt(r.server.median_delay_min)}</td>
          <td>${fmt(r.reception.median_delay_min)}</td>
          <td>${fmt(r.laptop.median_delay_min)}</td>
        </tr>`;
      }).join("");

      if (window.SWCharts) {
        window.SWCharts.renderBenchmarkBars(
          document.getElementById("chart-benchmark-bars"),
          dets,
          witness === "router" ? "always-on router" : "same-site peers"
        );
      }
    }

    btnRouter.addEventListener("click", () => {
      witness = "router";
      try { localStorage.setItem(STORAGE_KEY, witness); } catch {}
      renderBenchmark();
    });
    btnPeers.addEventListener("click", () => {
      witness = "peers";
      try { localStorage.setItem(STORAGE_KEY, witness); } catch {}
      renderBenchmark();
    });

    const origLedger = DATA.demo_ledger;
    let chains = JSON.parse(JSON.stringify(origLedger.chains));
    let invalidDrafts = {};
    let selectedDevice = origLedger.devices[0];
    let tamperProof = false;
    let tamperModel = false;

    function draftKey(dev, idx) { return `${dev}:${idx}`; }

    function initialiseTabs() {
      document.getElementById("device-tabs").innerHTML = origLedger.devices.map((dev) =>
        `<button type="button" data-dev="${escapeHtml(dev)}" aria-pressed="${dev === selectedDevice}">${escapeHtml(dev.replace("clinic-a-", ""))}</button>`
      ).join("");
      document.querySelectorAll("#device-tabs button").forEach((btn) => {
        btn.addEventListener("click", () => {
          selectedDevice = btn.dataset.dev;
          tamperProof = false;
          document.querySelectorAll("#device-tabs button").forEach((tab) => {
            tab.setAttribute("aria-pressed", String(tab === btn));
          });
          renderLedger();
        });
      });
    }

    function updateVerification() {
      const chain = chains[selectedDevice];
      let chainOk = true;
      let invalidHere = false;


      chain.forEach((rec, i) => {
        const key = draftKey(selectedDevice, i);
        const badDraft = Object.prototype.hasOwnProperty.call(invalidDrafts, key);
        invalidHere ||= badDraft;
        const recomputed = digestRecord(rec);
        const prevOk = i === 0 ? rec.prev === "0".repeat(64) : rec.prev === chain[i - 1].hash;
        const hashOk = recomputed === rec.hash;
        const monoOk = i === 0 || rec.slot > chain[i - 1].slot;
        const ok = !badDraft && prevOk && hashOk && monoOk;

        if (!ok) chainOk = false;

        const digestCell = document.getElementById(`digest-${i}`);
        const statusCell = document.getElementById(`status-${i}`);
        if (digestCell) digestCell.textContent = badDraft ? "invalid input" : `${recomputed.slice(0, 16)}...`;
        if (statusCell) {
          const label = badDraft ? "Invalid slot" : (ok ? "Intact" : (!hashOk ? "Hash mismatch" : (!monoOk ? "Slot order" : "Link broken")));
          const cls = ok ? "badge-ok" : "badge-bad";
          statusCell.innerHTML = `<span class="badge ${cls}">${label}</span>`;
        }
      });

      const anyInvalid = Object.keys(invalidDrafts).length > 0;
      const cBadge = document.getElementById("chain-badge");
      cBadge.textContent = invalidHere ? "Invalid slot input" : (chainOk ? "Chain intact" : "Tamper detected");
      cBadge.className = `badge ${chainOk ? "badge-ok" : "badge-bad"}`;

      const propagatedLeaves = origLedger.devices.map((dev) => {
        let prev = "0".repeat(64);
        for (const rec of chains[dev]) prev = digestRecord({ ...rec, prev });
        return prev;
      });
      const liveRoot = merkleRoot(propagatedLeaves);
      const idx = origLedger.devices.indexOf(selectedDevice);
      const proof = inclusionProof(propagatedLeaves, idx);
      if (tamperProof && proof.length > 0) {
        proof[0] = (proof[0][0] === "f" ? "0" : "f") + proof[0].slice(1);
      }
      const proofOk = !anyInvalid && verifyProof(propagatedLeaves[idx], idx, propagatedLeaves.length, proof, origLedger.root)
        && liveRoot === origLedger.root && chainOk;

      const anchoredRootEl = document.getElementById("anchored-root");
      const liveRootEl = document.getElementById("live-root");
      anchoredRootEl.textContent = origLedger.root;
      liveRootEl.textContent = anyInvalid ? "pending valid non-negative integer slot" : liveRoot;
      liveRootEl.classList.toggle("is-diff", anyInvalid || liveRoot !== origLedger.root);
      document.getElementById("proof-path-label").textContent =
        `Audit path siblings (leaf ${idx} of ${propagatedLeaves.length})`;
      document.getElementById("proof-list").innerHTML = proof.map((sib, sIdx) =>
        `<li>[${sIdx}] ${escapeHtml(sib)}</li>`
      ).join("");

      const pBadge = document.getElementById("proof-badge");
      if (proofOk) {
        pBadge.textContent = "Proof verified";
        pBadge.className = "badge badge-ok";
      } else if (anyInvalid) {
        pBadge.textContent = "Invalid input";
        pBadge.className = "badge badge-bad";
      } else if (liveRoot !== origLedger.root) {
        pBadge.textContent = "Root diverged";
        pBadge.className = "badge badge-bad";
      } else {
        pBadge.textContent = "Proof rejected";
        pBadge.className = "badge badge-bad";
      }
      document.getElementById("btn-tamper-proof").textContent =
        tamperProof ? "Restore sibling nibble" : "Flip first sibling nibble";

      // Model-bound checkpoint verification (epoch, tree_size, root, model_hash, prev_checkpoint).
      const cp = origLedger.checkpoint;
      const origParams = origLedger.model_params;
      if (cp && origParams) {
        const curParams = JSON.parse(JSON.stringify(origParams));
        const srvKey = "clinic-a-server-1";
        if (tamperModel && Object.hasOwn(curParams.thresholds_milli, srvKey)) {
          curParams.thresholds_milli[srvKey] += 1000;
        }
        const liveModelHash = digestObject(curParams);
        const liveCpHash = anyInvalid
          ? "pending valid non-negative integer slot"
          : digestObject({
            epoch: cp.epoch,
            model_hash: liveModelHash,
            prev_checkpoint: cp.prev_checkpoint,
            root: liveRoot,
            tree_size: propagatedLeaves.length,
          });
        const modelOk = liveModelHash === cp.model_hash;
        const cpOk = !anyInvalid && liveCpHash === cp.checkpoint_hash && modelOk && liveRoot === origLedger.root;

        const amEl = document.getElementById("anchored-model-hash");
        const lmEl = document.getElementById("live-model-hash");
        const acEl = document.getElementById("anchored-cp-hash");
        const lcEl = document.getElementById("live-cp-hash");
        const mBadge = document.getElementById("model-badge");
        const thNote = document.getElementById("model-threshold-note");
        const btnModel = document.getElementById("btn-tamper-model");
        if (amEl) amEl.textContent = cp.model_hash;
        if (lmEl) { lmEl.textContent = liveModelHash; lmEl.classList.toggle("is-diff", !modelOk); }
        if (acEl) acEl.textContent = cp.checkpoint_hash;
        if (lcEl) { lcEl.textContent = liveCpHash; lcEl.classList.toggle("is-diff", !cpOk); }
        if (mBadge) {
          mBadge.textContent = anyInvalid
            ? "Invalid input"
            : (cpOk ? "Checkpoint intact" : (!modelOk ? "Model tampered" : "Checkpoint diverged"));
          mBadge.className = `badge ${cpOk ? "badge-ok" : "badge-bad"}`;
        }
        if (thNote && Object.hasOwn(origParams.thresholds_milli, srvKey)) {
          const origTh = (origParams.thresholds_milli[srvKey] / 1000).toFixed(2);
          const curTh = (curParams.thresholds_milli[srvKey] / 1000).toFixed(2);
          thNote.textContent = `Server threshold: ${curTh} nats (anchored ${origTh}). Epoch ${cp.epoch}, tree_size ${cp.tree_size}.`;
        }
        if (btnModel) {
          btnModel.textContent = tamperModel ? "Restore server threshold" : "Raise server threshold (+1.0)";
        }

        const leafOk = origLedger.devices.map((dev, dIdx) => {
          const ch = chains[dev];
          const noBad = ch.every((_, rIdx) => !Object.hasOwn(invalidDrafts, draftKey(dev, rIdx)));
          return noBad && propagatedLeaves[dIdx] === origLedger.chains[dev][origLedger.chains[dev].length - 1].hash;
        });
        if (window.SWCharts && propagatedLeaves.length === 5) {
          const leafHashes = propagatedLeaves.map((h) => toHex(sha256Bytes(concat(0x00, fromHex(h)))));
          window.SWCharts.renderMerkleTree(document.getElementById("merkle-tree-svg"), {
            devices: origLedger.devices,
            selectedIdx: idx,
            epoch: cp.epoch,
            leafOk,
            rootOk: !anyInvalid && liveRoot === origLedger.root,
            proofTampered: tamperProof,
            modelOk,
            cpOk,
            leafHashes,
            nodeHashes: merkleNodeHashes5(propagatedLeaves),
            root: liveRoot,
            modelHash: liveModelHash,
            cpHash: anyInvalid ? null : liveCpHash,
          });
        }
      }
    }

    function renderLedger() {
      const chain = chains[selectedDevice];
      document.getElementById("selected-device-title").textContent = selectedDevice;
      const tamperTarget = chain.length > 1 ? 1 : 0;
      document.getElementById("btn-tamper-slot").textContent = `Change record ${tamperTarget} slot`;

      document.getElementById("chain-tbody").innerHTML = chain.map((rec, i) => {
        const key = draftKey(selectedDevice, i);
        const val = Object.prototype.hasOwnProperty.call(invalidDrafts, key) ? invalidDrafts[key] : String(rec.slot);
        return `<tr>
          <td class="mono">${Number(rec.seq)}</td>
          <td><input class="slot-input" type="text" inputmode="numeric" aria-label="Slot for record ${Number(rec.seq)}" data-idx="${i}" aria-invalid="${Object.hasOwn(invalidDrafts, key)}" value="${escapeHtml(val)}"></td>
          <td class="mono" id="digest-${i}"></td>
          <td id="status-${i}"></td>
        </tr>`;
      }).join("");

      document.querySelectorAll(".slot-input").forEach((inp) => {
        inp.addEventListener("input", () => {
          const i = Number(inp.dataset.idx);
          const key = draftKey(selectedDevice, i);
          const raw = inp.value.trim();
          if (/^\d+$/.test(raw)) {
            const parsed = Number(raw);
            if (Number.isSafeInteger(parsed)) {
              delete invalidDrafts[key];
              chains[selectedDevice][i].slot = parsed;
              inp.removeAttribute("aria-invalid");
              updateVerification();
              return;
            }
          }
          invalidDrafts[key] = inp.value;
          inp.setAttribute("aria-invalid", "true");
          updateVerification();
        });
      });
      updateVerification();
    }

    document.getElementById("btn-tamper-slot").addEventListener("click", () => {
      const chain = chains[selectedDevice];
      const target = chain.length > 1 ? 1 : 0;
      delete invalidDrafts[draftKey(selectedDevice, target)];
      chain[target].slot = chain[target].slot === Number.MAX_SAFE_INTEGER ? 0 : chain[target].slot + 1;
      renderLedger();
    });
    document.getElementById("btn-restore-chain").addEventListener("click", () => {
      chains = JSON.parse(JSON.stringify(origLedger.chains));
      invalidDrafts = {};
      tamperProof = false;
      tamperModel = false;
      renderLedger();
    });
    document.getElementById("btn-tamper-proof").addEventListener("click", () => {
      tamperProof = !tamperProof;
      updateVerification();
    });
    const btnTamperModel = document.getElementById("btn-tamper-model");
    if (btnTamperModel) {
      btnTamperModel.addEventListener("click", () => {
        tamperModel = !tamperModel;
        updateVerification();
      });
    }

    renderBenchmark();
    initialiseTabs();
    renderLedger();
  }
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { sha256Bytes, canonicalJson, digestObject, digestRecord, merkleRoot, inclusionProof, verifyProof };
}
