self.addEventListener("push", (event) => {
  const data = event.data ? event.data.json() : {};
  event.waitUntil(self.registration.showNotification(data.title || "Цифровой улей", {
    body: data.body || "Новое уведомление",
    data: { href: data.href || "/" },
  }));
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const href = event.notification.data?.href || "/";
  event.waitUntil(clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
    const current = windows.find((item) => "focus" in item);
    if (current) { current.focus(); return current.navigate(href); }
    return clients.openWindow(href);
  }));
});
