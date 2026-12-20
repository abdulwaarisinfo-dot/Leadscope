import type { Lead } from "./types";

/** A LinkedIn request that was sent and has not been marked as accepted. */
export function isWaiting(l: Lead): boolean {
  return l.stage === "invite_sent" && !!l.invite_sent_at && !l.accepted_at;
}

const MIN = 60_000;
const KEY = "leadscope.accept.checked";
const PREF = "leadscope.accept.reminders";
const GIVE_UP_DAYS = 21;

/** Minutes between reminders: every 30 minutes on the first day, every 4 hours up to a week, then daily. null = stop reminding. */
export function reminderEvery(l: Lead, now = Date.now()): number | null {
  const sent = Date.parse(l.invite_sent_at ?? "");
  if (Number.isNaN(sent)) return null;
  const age = now - sent;
  if (age > GIVE_UP_DAYS * 24 * 60 * MIN) return null;
  if (age < 24 * 60 * MIN) return 30 * MIN;
  if (age < 7 * 24 * 60 * MIN) return 4 * 60 * MIN;
  return 24 * 60 * MIN;
}

function read(): Record<string, number> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}") as Record<string, number>;
  } catch {
    return {};
  }
}

/** When this lead was last checked or reminded about on this device (falls back to when the request was sent). */
export function lastChecked(l: Lead): number {
  return read()[String(l.id)] ?? Date.parse(l.invite_sent_at ?? "") ?? 0;
}

export function markChecked(ids: number[], at = Date.now()) {
  try {
    const all = read();
    for (const id of ids) all[String(id)] = at;
    localStorage.setItem(KEY, JSON.stringify(all));
  } catch {
    /* storage unavailable: reminders just fall back to the sent time */
  }
}

export function remindersOn(): boolean {
  try {
    return localStorage.getItem(PREF) !== "off";
  } catch {
    return true;
  }
}

export function setRemindersOn(on: boolean) {
  try {
    localStorage.setItem(PREF, on ? "on" : "off");
  } catch {
    /* ignore */
  }
}

/** Waiting requests whose reminder time has come. */
export function dueForReminder(leads: Lead[], now = Date.now()): Lead[] {
  return leads.filter((l) => {
    if (!isWaiting(l)) return false;
    const every = reminderEvery(l, now);
    return every !== null && now - lastChecked(l) >= every;
  });
}
