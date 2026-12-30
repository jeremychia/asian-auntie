// first dashboard visit: pick cooking days and turn on expiry reminders
(function () {
  const overlay = document.getElementById("onboarding-overlay");
  if (!overlay) return;
  const { csrfHeaders, subscribeToPush } = window.Auntie;

  function saveCookingDays(days) {
    return fetch("/settings/cooking-days", {
      method: "POST",
      headers: csrfHeaders(),
      body: JSON.stringify({ cooking_days: days }),
    });
  }

  overlay.querySelectorAll("#onboarding-day-picker .day-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const checkbox = chip.querySelector("input");
      checkbox.checked = !checkbox.checked;
      chip.classList.toggle("day-chip--active", checkbox.checked);
    });
  });

  document.getElementById("onboarding-save").addEventListener("click", async () => {
    const days = [...overlay.querySelectorAll("#onboarding-day-picker input:checked")].map(
      (input) => +input.value,
    );
    await saveCookingDays(days);
    if ("Notification" in window && "serviceWorker" in navigator) {
      const permission = await Notification.requestPermission();
      if (permission === "granted") {
        try {
          await subscribeToPush(await navigator.serviceWorker.ready);
        } catch {}
      }
    }
    overlay.remove();
  });

  // an empty list means skipped: onboarding stays hidden and reminders use the 3-day fallback
  document.getElementById("onboarding-skip").addEventListener("click", async () => {
    await saveCookingDays([]);
    overlay.remove();
  });

  const modal = overlay.querySelector(".onboarding-modal");
  const focusableSelector = 'button, input, [tabindex]:not([tabindex="-1"])';
  const focusable = () => [...modal.querySelectorAll(focusableSelector)];
  modal.addEventListener("keydown", (event) => {
    if (event.key !== "Tab") return;
    const elements = focusable();
    if (!elements.length) return;
    const first = elements[0];
    const last = elements[elements.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
  (modal.querySelector("button") || focusable()[0])?.focus();
})();
