"use client";

import useSWR from "swr";
import { fetcher } from "./api";

export interface Notice {
  id: number;
  at: string;
  kind: string;
  tone: "good" | "bad" | "info" | "neutral";
  title: string;
  text: string;
  lead_id: number;
  lead_name: string;
}

export function useNotices() {
  return useSWR<Notice[]>("/notifications", fetcher, { refreshInterval: 30_000, keepPreviousData: true });
}

const SEEN = "leadscope.notices.seen";

export function lastSeen(): number {
  try {
    return Number(localStorage.getItem(SEEN) ?? 0) || 0;
  } catch {
    return 0;
  }
}

export function markSeen(at = Date.now()) {
  try {
    localStorage.setItem(SEEN, String(at));
  } catch {
    /* ignore */
  }
}
