"use client";

import useSWR from "swr";
import { api, type KpiSummary } from "./api";

/** Live call feed — near real-time */
export const LIVE_POLL_MS = 2000;

/** KPI, history, top bar */
export const KPI_POLL_MS = 5000;

export function useKpi() {
  return useSWR<KpiSummary>("kpi", () => api.kpi(), {
    refreshInterval: KPI_POLL_MS,
    revalidateOnFocus: true,
  });
}

export function useLiveCalls() {
  return useSWR("live", () => api.live(), {
    refreshInterval: LIVE_POLL_MS,
    revalidateOnFocus: true,
    dedupingInterval: 500,
  });
}

export function useCalls(limit = 50) {
  return useSWR(["calls", limit], () => api.calls(limit), {
    refreshInterval: KPI_POLL_MS,
  });
}

export function useClinic() {
  return useSWR("clinic", () => api.clinic(), { refreshInterval: 30000 });
}
