export interface CompanionNotification {
  title: string;
  body: string;
  tag?: string;
}

export async function ensureNotificationPermission() {
  if (typeof window === "undefined" || !("Notification" in window)) {
    return "denied" as NotificationPermission;
  }
  if (Notification.permission === "granted") {
    return Notification.permission;
  }
  return Notification.requestPermission();
}

export async function pushCompanionNotification(notification: CompanionNotification) {
  if (typeof window === "undefined" || !("Notification" in window)) {
    return false;
  }
  if (document.visibilityState === "visible") {
    return false;
  }
  const permission = await ensureNotificationPermission();
  if (permission !== "granted") {
    return false;
  }
  new Notification(notification.title, {
    body: notification.body,
    tag: notification.tag,
    silent: false,
  });
  return true;
}
