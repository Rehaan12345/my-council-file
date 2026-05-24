export type AlertChannel = "email";

export type DashboardFilter =
  | "all"
  | "in-district"
  | "out-of-district"
  | "mover-match"
  | "alerted"
  | "last-day";

export type CouncilFile = {
  id: string;
  fileNumber: string;
  title: string;
  receivedAt: string | null;
  lastChangedAt: string | null;
  status: string | null;
  movers: string[];
  seconders: string[];
  districts: string[];
  initiatedBy: string | null;
  cfmsUrl: string;
  sourceRowId: string | null;
  isInWatchedDistrict: boolean;
  isMovedByWatchedMember: boolean;
  isAlertCandidate: boolean;
  firstSeenAt: string;
  alertSentAt: string | null;
  activityDates: string[];
  activityCount: number;
};

export type CouncilFileActivityDocument = {
  title: string;
  url: string;
  docDate: string | null;
};

export type CouncilFileActivity = {
  id: string;
  activityDate: string | null;
  description: string;
  documents: CouncilFileActivityDocument[];
};

export type CouncilFileDetail = CouncilFile & {
  activities: CouncilFileActivity[];
};

export type DistrictConfig = {
  watchedDistrict: string;
  watchedMember: string;
  alertEmails: string[];
  pollingEnabled: boolean;
};

export type WatchConfig = DistrictConfig & {
  pollIntervalMinutes: number;
};

export type FileListQuery = {
  filter: DashboardFilter;
  page: number;
  pageSize: number;
  search?: string;
  uploadedOn?: string;
};

export type FileListResponse = {
  items: CouncilFile[];
  page: number;
  pageSize: number;
  total: number;
};

export type StatsResponse = {
  total: number;
  inDistrict: number;
  outOfDistrict: number;
  moverMatch: number;
  alerted: number;
  lastSyncAt: string | null;
  lastRunStatus: "success" | "partial" | "error" | null;
  lastRunError: string | null;
};

export type UploadCalendarDay = {
  date: string;
  count: number;
};

export type UploadCalendarData = {
  month: string;
  days: UploadCalendarDay[];
};

export type PollResult = {
  runId: string;
  filesSeen: number;
  filesInserted: number;
  alertsSent: number;
  status: "success" | "partial" | "error";
};
