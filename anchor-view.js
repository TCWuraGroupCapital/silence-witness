(() => {
  "use strict";
  const A = window.ANCHOR_DATA;
  const block = document.getElementById("anchor-block");
  if (!A || !block) return;
  const cp = window.SILENCE_WITNESS_DATA?.demo_ledger?.checkpoint?.checkpoint_hash;
  const current = cp === A.checkpoint_hash;
  const confirmed = Number.isInteger(A.bitcoin_height);
  const badge = document.getElementById("anchor-badge");
  const set = (id, text) => { document.getElementById(id).textContent = text; };
  set("anchor-hash", A.checkpoint_hash);
  document.getElementById("anchor-hash").classList.toggle("is-diff", !current);
  badge.textContent = !current ? "Anchor is for an older checkpoint" : (confirmed ? `Confirmed, block ${A.bitcoin_height}` : "Pending Bitcoin confirmation");
  badge.className = `badge ${!current ? "badge-bad" : (confirmed ? "badge-ok" : "badge-warn")}`;
  set("anchor-detail", `Calendar: ${A.calendar}. Submitted ${A.submitted_utc} (UTC). Status: ${A.status}.${current ? "" : " The page's checkpoint hash differs from the anchored one."}`);
  block.hidden = false;
})();
