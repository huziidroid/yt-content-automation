import { useInfiniteQuery, useQuery, QueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { create } from "zustand";
import { activeNiche, scopeQuery } from "@studio/utils";
import { http } from "@studio/api";
import type { Status, Project, Job, Library, Video } from "@studio/types";

export const client = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 2500 } },
});
export function useData<T>(path: string, interval?: number) {
  return useQuery<T>({
    queryKey: [path, activeNiche],
    queryFn: async ({ signal }) => (await http.get<T>(path, { signal })).data,
    enabled: Boolean(path),
    refetchInterval: interval,
    ...(path.startsWith("/analytics") ? { gcTime: 0, staleTime: 0 } : {}),
  });
}
type ExplorePage = {
  items: Video[];
  nextCursor?: string | null;
  stale: boolean;
  updated: string;
};

export function restartExplore(path: string) {
  return client.resetQueries({
    queryKey: [path, activeNiche, "pages"],
    exact: true,
  });
}

export function useExplore(path: string) {
  return useInfiniteQuery({
    queryKey: [path, activeNiche, "pages"],
    enabled: Boolean(path),
    initialPageParam: "",
    queryFn: async ({ pageParam, signal }) =>
      (
        await http.get<ExplorePage>(path, {
          signal,
          params: pageParam ? { cursor: pageParam } : undefined,
        })
      ).data,
    getNextPageParam: ({ nextCursor }, _pages, _last, previous) =>
      nextCursor && !previous.includes(nextCursor) ? nextCursor : undefined,
    // Reopening a preview or focusing the tab should not replay every search page.
    staleTime: 3600000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

export const useStatus = () => useData<Status>("/status", 10000);
export const useProjects = () => useData<Project[]>("/projects");
export const useJobs = () => useData<Job[]>("/jobs", 8000);
export const useLibrary = () => useData<Library>("/explore/library");
export const useNotice = create<{ text: string }>(() => ({ text: "" }));
export function notify(text: string) {
  useNotice.setState({ text });
}
export function refresh() {
  void client.invalidateQueries({
    predicate: (q) => !String(q.queryKey[0]).startsWith("/explore?"),
  });
}
export function useEvents() {
  useEffect(() => {
    const events = new EventSource("/api/v1/jobs/events" + scopeQuery);
    events.onmessage = () => {
      void client.invalidateQueries({
        predicate: (q) =>
          /^\/(jobs|projects)(\/[^/]+)?$/.test(String(q.queryKey[0])),
      });
    };
    return () => events.close();
  }, []);
}
export async function send<T = unknown>(
  path: string,
  data?: unknown,
  method = "post",
  progress?: (n: number) => void,
) {
  const res = await http.request<T>({
    url: path,
    data,
    method,
    timeout:
      data instanceof FormData
        ? 30 * 60_000
        : path.endsWith("/instagram/connect")
          ? 240_000
          : 120_000,
    onUploadProgress: (e) => progress?.(Math.round((e.progress || 0) * 100)),
  });
  refresh();
  return res.data;
}
export function act(fn: () => Promise<unknown>) {
  void fn().catch((err) => notify(err.message));
}
