"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";

interface AuthStatus {
  required: boolean;
  authenticated: boolean;
}

/** True once we know the visitor may see the app. Redirects to /login otherwise. */
export function useAuthGate(): boolean {
  const router = useRouter();
  const { data } = useSWR<AuthStatus>("/auth/status", fetcher, { revalidateOnFocus: false });
  useEffect(() => {
    if (data && data.required && !data.authenticated) router.replace("/login");
  }, [data, router]);
  return !!data && (!data.required || data.authenticated);
}
