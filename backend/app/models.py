from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from datetime import date
from typing import Literal

from pydantic import BaseModel

DashboardFilter = Literal[
    "all",
    "in-district",
    "out-of-district",
    "mover-match",
    "alerted",
    "last-day",
]
PollRunStatus = Literal["success", "partial", "error"]


class CouncilFile(BaseModel):
    id: str
    fileNumber: str
    title: str
    receivedAt: str | None
    lastChangedAt: str | None
    status: str | None
    movers: list[str]
    seconders: list[str]
    districts: list[str]
    initiatedBy: str | None
    cfmsUrl: str
    sourceRowId: str | None
    isInWatchedDistrict: bool
    isMovedByWatchedMember: bool
    isAlertCandidate: bool
    firstSeenAt: str
    alertSentAt: str | None
    activityDates: list[str] = []
    activityCount: int = 0


class CouncilFileActivityDocument(BaseModel):
    title: str
    url: str
    docDate: str | None


class CouncilFileActivity(BaseModel):
    id: str
    activityDate: str | None
    description: str
    documents: list[CouncilFileActivityDocument]


class CouncilFileDetail(CouncilFile):
    activities: list[CouncilFileActivity]


class DistrictConfig(BaseModel):
    watchedDistrict: str
    watchedMember: str
    alertEmails: list[str]
    pollingEnabled: bool


class WatchConfigResponse(DistrictConfig):
    pollIntervalMinutes: int


class FileListResponse(BaseModel):
    items: list[CouncilFile]
    page: int
    pageSize: int
    total: int


class StatsResponse(BaseModel):
    total: int
    inDistrict: int
    outOfDistrict: int
    moverMatch: int
    alerted: int
    lastSyncAt: str | None
    lastRunStatus: PollRunStatus | None
    lastRunError: str | None


class UploadCalendarDay(BaseModel):
    date: str
    count: int


class UploadCalendarData(BaseModel):
    month: str
    days: list[UploadCalendarDay]


class PollResult(BaseModel):
    runId: str
    filesSeen: int
    filesInserted: int
    alertsSent: int
    status: PollRunStatus


class SearchResultDebugItem(BaseModel):
    fileNumber: str
    title: str
    lastChangedAt: str | None
    cfmsUrl: str
    sourceRowId: str | None


class SearchResultsDebugResponse(BaseModel):
    startDate: str
    endDate: str
    html: str
    results: list[SearchResultDebugItem]


class WatchConfigUpdateRequest(BaseModel):
    watchedMember: str


class CityWiseAttachedFile(BaseModel):
    doc_title: str
    doc_url: str
    doc_date: str | None


class CityWiseFileActivity(BaseModel):
    date: str | None
    activity: str
    attached_files: list[CityWiseAttachedFile]


class CityWiseAttachment(BaseModel):
    text: str
    url: str
    date: str | None


class CityWiseVoteMember(BaseModel):
    member_name: str
    first_name: str
    last_name: str
    cd: str | None
    vote: str | None


class CityWiseProjectMover(BaseModel):
    name: str
    first_name: str
    last_name: str
    district: str | None
    role: str


class CityWiseProjectPayload(BaseModel):
    title: str
    start_date: str | None
    last_changed_date: str | None
    end_date: str | None
    council_district: str | None
    reference_numbers: str | None
    mover_seconder_comment: str | None
    url: str
    file_activities: list[CityWiseFileActivity]
    attachments: list[CityWiseAttachment]
    vote_info: dict[str, str]
    vote_members: list[CityWiseVoteMember]
    project_movers: list[CityWiseProjectMover]


class CityWiseSyncDeltaRequest(BaseModel):
    start_date: str
    end_date: str
    limit: int | None = None
    include_payload: bool = True


class CityWiseSyncChange(BaseModel):
    file_number: str
    change_type: Literal["new", "updated"]
    detected_at: str
    last_changed_date: str | None
    payload_hash: str
    project_payload: CityWiseProjectPayload | None


class CityWiseSyncDeltaResponse(BaseModel):
    run_id: str
    window_start: str
    window_end: str
    files_seen: int
    changes: list[CityWiseSyncChange]


class CityWiseTrialDayReport(BaseModel):
    date: str
    run_id: str
    files_seen: int
    new_count: int
    updated_count: int
    new_files: list[str]
    updated_files: list[str]
    document_changes: dict[str, list[str]]
    failures: list[dict[str, str | None]]


class CityWiseTrialReportResponse(BaseModel):
    generated_at: str
    total_runs: int
    days: list[CityWiseTrialDayReport]
    noise_flags: list[str]


@dataclass(slots=True)
class ParsedSearchResult:
    file_number: str
    title: str
    last_changed_at: str | None
    cfms_url: str
    source_row_id: str | None


@dataclass(slots=True)
class OnlineDocument:
    title: str
    url: str
    doc_date: str | None


@dataclass(slots=True)
class ParsedCouncilFileDetail:
    file_number: str
    title: str
    received_at: str | None
    last_changed_at: str | None
    expiration_date: str | None
    reference_numbers: str | None
    mover_seconder_comment: str | None
    direct_to_council: bool
    districts: list[str]
    movers: list[str]
    seconders: list[str]
    initiated_by: str | None
    activity_count: int
    online_docs: list[OnlineDocument]
    vote_info: dict[str, str]
    vote_members: list[dict[str, Any]]
    project_movers: list[dict[str, Any]]
    activities: list["ParsedFileActivity"]


@dataclass(slots=True)
class ParsedFileActivity:
    activity_date: str | None
    description: str
    documents: list[OnlineDocument]


@dataclass(slots=True)
class FileListQuery:
    filter: DashboardFilter
    page: int
    page_size: int
    search: str | None = None
    uploaded_on: str | None = None
