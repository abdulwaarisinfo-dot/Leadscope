"use client";

import useSWR, { mutate as globalMutate } from "swr";
import { fetcher } from "./api";
import { tzOffsetMinutes } from "./format";
import type { Lead, LeadDetail, Profile, Queue, Settings } from "./types";

export function useLeads() {
  return useSWR<Lead[]>("/leads", fetcher, {
    refreshInterval: (data) => (data?.some((l) => l.analysis_status === "running") ? 2000 : 0),
    keepPreviousData: true,
  });
}

export function useLead(id: number | null) {
  return useSWR<LeadDetail>(id ? `/leads/${id}` : null, fetcher, {
    refreshInterval: (data) => (data?.analysis_status === "running" ? 1500 : 0),
    keepPreviousData: true,
  });
}

export function useQueue() {
  return useSWR<Queue>(`/queue?tz=${tzOffsetMinutes()}`, fetcher, { refreshInterval: 60_000, keepPreviousData: true });
}

export function useProfile() {
  return useSWR<Profile>("/profile", fetcher);
}

export function useSettings() {
  return useSWR<Settings>("/settings", fetcher);
}

/** Refresh every lead-related view after a change. */
export function refreshLeadViews() {
  return globalMutate((key) => typeof key === "string" && (key.startsWith("/leads") || key.startsWith("/queue")));
}
