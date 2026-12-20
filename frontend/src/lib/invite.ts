"use client";

import { useSyncExternalStore } from "react";

// Which profiles this person has opened from Leadscope to send a request, and has not yet confirmed. Kept in this browser.
const KEY = "leadscope.invite.opened";
const EVENT = "leadscope:invite-opened";
const FRESH_MS = 6 * 60 * 60 * 1000;

function read(): Record<string, number> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}") as Record<string, number>;
  } catch {
    return {};
  }
}

function write(all: Record<string, number>) {
  try {
    localStorage.setItem(KEY, JSON.stringify(all));
  } catch {
    /* storage unavailable */
  }
  window.dispatchEvent(new Event(EVENT));
}

export function markOpened(id: number) {
  write({ ...read(), [String(id)]: Date.now() });
}

export function clearOpened(id: number) {
  const all = read();
  delete all[String(id)];
  write(all);
}

/** Lead ids opened in the last few hours and not yet confirmed as sent. */
export function openedIds(now = Date.now()): number[] {
  return Object.entries(read())
    .filter(([, at]) => now - at < FRESH_MS)
    .map(([id]) => Number(id));
}

let cache = "";
function snapshot(): string {
  const next = JSON.stringify(openedIds().sort());
  if (next !== cache) cache = next;
  return cache;
}

function subscribe(cb: () => void) {
  window.addEventListener(EVENT, cb);
  window.addEventListener("storage", cb);
  return () => {
    window.removeEventListener(EVENT, cb);
    window.removeEventListener("storage", cb);
  };
}

/** True once this person opened the profile from Leadscope and has not confirmed the request yet. */
export function useOpened(id: number): boolean {
  const s = useSyncExternalStore(subscribe, snapshot, () => "[]");
  return (JSON.parse(s) as number[]).includes(id);
}
