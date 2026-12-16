import { mutate } from "swr";
import { api } from "./api";
import type { AuthStatus } from "./types";

/** After logging in or signing up: load the fresh status and drop anything cached for a previous account. */
export async function afterAuth(): Promise<void> {
  const status = await api.get<AuthStatus>("/auth/status");
  await mutate((key) => typeof key === "string" && key !== "/auth/status", undefined, { revalidate: false });
  await mutate("/auth/status", status, { revalidate: false });
}
