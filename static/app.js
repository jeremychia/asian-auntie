// shared by every page: csrf headers, push subscription, service worker, password toggle
window.Auntie = (() => {
  const meta = (name) => document.querySelector(`meta[name="${name}"]`);

  function csrfToken() {
    return meta("csrf-token")?.content || "";
  }

  function csrfHeaders() {
    return { "Content-Type": "application/json", "X-CSRFToken": csrfToken() };
  }

  function urlBase64ToUint8Array(base64String) {
    const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
    return Uint8Array.from([...atob(base64)].map((c) => c.charCodeAt(0)));
  }

  async function subscribeToPush(registration) {
    let subscription = await registration.pushManager.getSubscription();
    if (!subscription) {
      subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(meta("vapid-public-key").content),
      });
    }
    const response = await fetch("/notifications/subscribe", {
      method: "POST",
      headers: csrfHeaders(),
      body: JSON.stringify({ subscription: subscription.toJSON() }),
    });
    if (!response.ok) throw new Error("the server did not save the subscription");
    return subscription;
  }

  // the server counts expiry days in this zone; the tag is only on pages for a logged-in user
  const savedTimeZone = meta("time-zone");
  const browserTimeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (savedTimeZone && browserTimeZone && savedTimeZone.content !== browserTimeZone) {
    fetch("/settings/time-zone", {
      method: "POST",
      headers: csrfHeaders(),
      body: JSON.stringify({ time_zone: browserTimeZone }),
    }).catch(() => {});
  }

  // the key is only on pages for a logged-in user
  if (meta("vapid-public-key") && "serviceWorker" in navigator) {
    navigator.serviceWorker
      .register("/static/sw.js", { scope: "/" })
      .then(async () => {
        if (!("PushManager" in window)) return;
        const registration = await navigator.serviceWorker.ready;
        // onboarding and settings ask for permission; here we only renew an existing grant
        if (Notification.permission !== "granted") return;
        // off: the user turned reminders off. saved: the server holds a subscription.
        // missing: reminders are on, but the push service dropped the saved subscription.
        const pushState = meta("push-state")?.content;
        if (pushState === "off") return;
        if (pushState === "saved" && (await registration.pushManager.getSubscription())) return;
        await subscribeToPush(registration);
      })
      .catch(() => {});
  }

  document.addEventListener("DOMContentLoaded", () => {
    const toggleButton = document.querySelector(".toggle-password");
    if (!toggleButton) return;
    toggleButton.addEventListener("click", (event) => {
      event.preventDefault();
      const input = document.querySelector(".password-field input");
      const icon = toggleButton.querySelector(".toggle-icon");
      const isPassword = input.type === "password";
      input.type = isPassword ? "text" : "password";
      icon.textContent = isPassword ? "🙈" : "👁️";
    });
  });

  // dialogs: data-open-dialog="<id>", data-close-dialog (its own dialog, or the id given), dialog[data-close-on-backdrop]
  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-open-dialog]");
    if (opener) {
      document.getElementById(opener.dataset.openDialog)?.showModal();
      return;
    }
    const closer = event.target.closest("[data-close-dialog]");
    if (closer) {
      const id = closer.dataset.closeDialog;
      (id ? document.getElementById(id) : closer.closest("dialog"))?.close();
      return;
    }
    if (event.target.matches("dialog[data-close-on-backdrop]")) event.target.close();
  });

  return { csrfToken, csrfHeaders, subscribeToPush };
})();
