import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api, ApiError } from "./api";
import type { Feature, Role } from "./types";

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        return await api.me();
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    staleTime: 5 * 60_000,
  });
}

export const useBid = () => useParams().bid as string;

export function useBusiness() {
  const bid = useBid();
  return useQuery({ queryKey: ["business", bid], queryFn: () => api.business(bid) });
}

/** UI hint only - the server enforces the plan on every request. */
export function useFeature(feature: Feature): boolean {
  return !!useBusiness().data?.features?.includes(feature);
}

const RANK: Record<Role, number> = { viewer: 1, manager: 2, owner: 3 };

/** UI hint only - the server enforces roles on every request. */
export function useCan(min: Role): boolean {
  const { data } = useBusiness();
  return !!data?.role && RANK[data.role] >= RANK[min];
}
