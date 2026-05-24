import { getServerBackendUrl } from "@/lib/backend";
import {
  CouncilFile,
  CouncilFileDetail,
  DashboardFilter,
  FileListResponse,
  StatsResponse,
  UploadCalendarData,
  WatchConfig
} from "@/lib/types";

async function fetchBackend<T>(
  path: string,
  searchParams?: Record<string, string | undefined>
): Promise<T> {
  const url = new URL(path, `${getServerBackendUrl()}/`);

  if (searchParams) {
    for (const [key, value] of Object.entries(searchParams)) {
      if (value) {
        url.searchParams.set(key, value);
      }
    }
  }

  const response = await fetch(url.toString(), { cache: "no-store" });

  if (!response.ok) {
    throw new Error(`Backend request failed with ${response.status}`);
  }

  return response.json() as Promise<T>;
}

export async function getWatchConfig(): Promise<WatchConfig> {
  return fetchBackend<WatchConfig>("api/watch-config");
}

export async function getStats(): Promise<StatsResponse> {
  return fetchBackend<StatsResponse>("api/stats");
}

export async function getCouncilFiles(input: {
  filter: DashboardFilter;
  page: number;
  pageSize: number;
  search?: string;
  uploadedOn?: string;
}): Promise<FileListResponse> {
  return fetchBackend<FileListResponse>("api/files", {
    filter: input.filter,
    page: String(input.page),
    pageSize: String(input.pageSize),
    search: input.search,
    date: input.uploadedOn
  });
}

export async function getUploadCalendar(month: string): Promise<UploadCalendarData> {
  return fetchBackend<UploadCalendarData>("api/calendar", { month });
}

export async function getCouncilFile(fileNumber: string): Promise<CouncilFileDetail | null> {
  const url = new URL(`api/files/${encodeURIComponent(fileNumber)}`, `${getServerBackendUrl()}/`);
  const response = await fetch(url.toString(), { cache: "no-store" });

  if (response.status === 404) {
    return null;
  }

  if (!response.ok) {
    throw new Error(`Backend request failed with ${response.status}`);
  }

  return response.json() as Promise<CouncilFileDetail>;
}
