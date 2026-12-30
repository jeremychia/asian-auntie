// shared by every page: csrf headers, push subscription, service worker, password toggle
window.Auntie = (() => {
  const meta = (name) => document.querySelector(`meta[name="${name}"]`);

  function csrfHeaders() {
    return {
      "Content-Type": "application/json",
      "X-CSRFToken": meta("csrf-token")?.content || "",
    };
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
    await fetch("/notifications/subscribe", {
      method: "POST",
      headers: csrfHeaders(),
      body: JSON.stringify({ subscription: subscription.toJSON() }),
    });
    return subscription;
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
        if (await registration.pushManager.getSubscription()) return;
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

  return { csrfHeaders, subscribeToPush };
})();
