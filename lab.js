"use strict";

// Hand-authored examples. Each interval includes its first slot and excludes its last.
(() => {
  const days = {
    stopped: { network: [48, 102], agent: [48, 66], cursor: 72 },
    asleep: { network: [48, 138], agent: [48, 102], cursor: 108 },
    shutdown: { network: [48, 102], agent: [48, 102], cursor: 108 },
    away: { network: [0, 0], agent: [48, 102], cursor: 72 }
  };
  const panel = document.getElementById("scenario");
  const buttons = panel.querySelectorAll("button");
  const clock = document.getElementById("clock");
  const percent = slot => (slot / 144 * 100) + "%";
  let day;

  function assess() {
    const slot = clock.valueAsNumber;
    const active = ([start, end]) => slot >= start && slot < end;
    const online = active(day.network);
    const reporting = active(day.agent);
    const time = new Date(slot * 600000).toISOString().slice(11, 16);
    panel.style.setProperty("--cursor", percent(slot));
    clock.setAttribute("aria-valuetext", time);
    document.getElementById("time").value = time;
    const unexpected = online && !reporting && slot < 102;
    panel.querySelector("aside").classList.toggle("alert", unexpected);
    document.getElementById("evidence").textContent =
      (online ? "On the clinic network. " : "Unseen by the clinic network. ") +
      (reporting ? "Heartbeat received." : "No heartbeat received.");
    let title, action;
    if (reporting) {
      title = online ? "Both signals present" : "Agent reporting remotely";
      action = "The agent is responding. Its heartbeat alone cannot rule out compromise.";
    } else if (!online) {
      title = "Insufficient evidence";
      action = "A shutdown and a lost connection can look identical. Check the last known activity.";
    } else if (unexpected) {
      title = "Investigate the gap";
      action = "The signal stopped during the 08:00-17:00 shift. Check service logs and planned maintenance before escalating.";
    } else {
      title = "Sleep is plausible";
      action = "After this shift ends at 17:00, the laptop may stay connected while asleep. Compare this gap with its usual schedule.";
    }
    document.getElementById("decision").textContent = title;
    document.getElementById("action").textContent = action;
  }

  function select(selected) {
    day = days[selected.dataset.scenario];
    buttons.forEach(button => button.setAttribute("aria-pressed", String(button === selected)));
    for (const [id, [start, end]] of [["network", day.network], ["heartbeat", day.agent]]) {
      const strip = document.getElementById(id);
      strip.style.setProperty("--start", percent(start));
      strip.style.setProperty("--end", percent(end));
    }
    clock.value = day.cursor;
    assess();
  }

  buttons.forEach(button => button.addEventListener("click", () => select(button)));
  clock.addEventListener("input", assess);
  select(panel.querySelector('[aria-pressed="true"]'));
})();
