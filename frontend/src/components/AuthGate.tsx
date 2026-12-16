"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { AuthStatus } from "@/lib/types";

export function useAuthStatus() {
  return useSWR<AuthStatus>("/auth/status", fetcher, { revalidateOnFocus: false });
}

/** True once we know the visitor may see the app. Redirects to /login otherwise. */
export function useAuthGate(): boolean {
  const router = useRouter();
  const { data } = useAuthStatus();
  useEffect(() => {
    if (data && !data.authenticated) router.replace("/login");
  }, [data, router]);
  return !!data && data.authenticated;
}
