import Link from "next/link";
import { DashboardFilterNav } from "@/components/dashboard-filter-nav";
import { FilesTable } from "@/components/files-table";
import { RunScraperButton } from "@/components/run-scraper-button";
import { UploadCalendar } from "@/components/upload-calendar";
import { WatchSettingsForm } from "@/components/watch-settings-form";
import { formatDateDisplay } from "@/lib/display";
import {
  getCouncilFiles,
  getStats,
  getUploadCalendar,
  getWatchConfig
} from "@/lib/api";
import { DashboardFilter } from "@/lib/types";

function parseFilter(value: string | undefined): DashboardFilter {
  const validFilters: DashboardFilter[] = [
    "all",
    "in-district",
    "out-of-district",
    "mover-match",
    "alerted",
    "last-day"
  ];

  if (value && validFilters.includes(value as DashboardFilter)) {
    return value as DashboardFilter;
  }

  return "all";
}

function parseMonth(value: string | undefined): string {
  const match = value?.match(/^(\d{4})-(\d{2})$/);

  if (match) {
    return `${match[1]}-${match[2]}`;
  }

  const now = new Date();
  return `${now.getUTCFullYear()}-${String(now.getUTCMonth() + 1).padStart(2, "0")}`;
}

function parseDate(value: string | undefined, month: string): string | undefined {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return undefined;
  }

  return value.startsWith(`${month}-`) ? value : undefined;
}

function buildBaseHref({
  filter,
  month,
  search,
  selectedDate,
  showCalendar
}: {
  filter: DashboardFilter;
  month: string;
  search: string;
  selectedDate?: string;
  showCalendar?: boolean;
}): string {
  const params = new URLSearchParams({ filter, month });

  if (search) {
    params.set("search", search);
  }

  if (selectedDate) {
    params.set("date", selectedDate);
  }

  if (showCalendar) {
    params.set("calendar", "1");
  }

  return `/?${params.toString()}`;
}

export default async function Home({
  searchParams
}: {
  searchParams?: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = (await searchParams) ?? {};
  const filter = parseFilter(
    typeof params.filter === "string" ? params.filter : undefined
  );
  const search = typeof params.search === "string" ? params.search : "";
  const page = Number.parseInt(
    typeof params.page === "string" ? params.page : "1",
    10
  );
  const month = parseMonth(typeof params.month === "string" ? params.month : undefined);
  const selectedDate = parseDate(typeof params.date === "string" ? params.date : undefined, month);
  const showCalendar = params.calendar === "1";

  const [config, stats, files, calendar] = await Promise.all([
    getWatchConfig(),
    getStats(),
    getCouncilFiles({
      filter,
      page: Number.isFinite(page) && page > 0 ? page : 1,
      pageSize: 50,
      search,
      uploadedOn: selectedDate
    }),
    getUploadCalendar(month)
  ]);
  const clearDayHref = buildBaseHref({ filter, month, search, showCalendar });
  const openCalendarHref = buildBaseHref({
    filter,
    month,
    search,
    selectedDate,
    showCalendar: true
  });
  const closeCalendarHref = buildBaseHref({
    filter,
    month,
    search,
    selectedDate
  });

  return (
    <main className="page-shell">
      <section className="hero">
        <div>
          <p className="muted">Los Angeles council file monitoring</p>
          <h1>MyCIS</h1>
          <p>
            Tracks new CFMS filings citywide and highlights the ones tied to your watched
            councilmember.
          </p>
        </div>
        <aside className="config-card">
          <span className="meta-label">Watched district</span>
          <div className="stat-value">CD {config.watchedDistrict}</div>
          <span className="meta-label" style={{ marginTop: 14 }}>Watched mover</span>
          <div>{config.watchedMember}</div>
          <span className="meta-label" style={{ marginTop: 14 }}>Polling cadence</span>
          <div>{config.pollIntervalMinutes} minutes</div>
        </aside>
      </section>

      {stats.lastRunStatus === "error" ? (
        <div className="status-banner">
          Last CFMS sync failed. {stats.lastRunError ?? "Unknown error."}
        </div>
      ) : null}

      <section className="stats-grid" style={{ marginTop: 20 }}>
        <div className="stat-card">
          <span className="stat-label">Total tracked</span>
          <span className="stat-value">{stats.total}</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">In district</span>
          <span className="stat-value">{stats.inDistrict}</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">Alerted</span>
          <span className="stat-value">{stats.alerted}</span>
        </div>
      </section>

      <section className="dashboard-grid">
        <aside className="panel">
          <span className="meta-label">Coverage</span>
          <div className="meta-list">
            <div>
              <span className="meta-label">Out of district</span>
              <div>{stats.outOfDistrict}</div>
            </div>
            <div>
              <span className="meta-label">Mover matches</span>
              <div>{stats.moverMatch}</div>
            </div>
            <div>
              <span className="meta-label">Last sync</span>
              <div>{stats.lastSyncAt ?? "No successful sync yet"}</div>
            </div>
          </div>

          <RunScraperButton />
          <WatchSettingsForm watchedMember={config.watchedMember} />
        </aside>

        <section className="panel">
          <div className="results-toolbar">
            <div>
              <span className="meta-label">Showing</span>
              <div>{selectedDate ? `Uploads for ${formatDateDisplay(selectedDate)}` : "All tracked uploads"}</div>
            </div>
            <div className="results-actions">
              <Link href={openCalendarHref} className="action-link">
                Open calendar
              </Link>
              {selectedDate ? (
                <Link href={clearDayHref} className="action-link">
                  Clear day
                </Link>
              ) : null}
            </div>
          </div>

          <DashboardFilterNav
            activeFilter={filter}
            search={search}
            month={month}
            uploadedOn={selectedDate}
          />

          <form action="/" method="get" className="search-form">
            <input type="hidden" name="filter" value={filter} />
            <input type="hidden" name="month" value={month} />
            {showCalendar ? <input type="hidden" name="calendar" value="1" /> : null}
            {selectedDate ? <input type="hidden" name="date" value={selectedDate} /> : null}
            <input
              type="search"
              name="search"
              placeholder="Search by file number, title, or initiated by"
              defaultValue={search}
            />
            <button type="submit">Search</button>
          </form>

          <FilesTable files={files.items} />
        </section>
      </section>

      {showCalendar ? (
        <div className="calendar-modal-backdrop">
          <div className="calendar-modal">
            <div className="calendar-modal-header">
              <div>
                <span className="meta-label">Calendar view</span>
                <h2>Browse uploads by day</h2>
              </div>
              <Link href={closeCalendarHref} className="action-link">
                Close
              </Link>
            </div>
            <UploadCalendar
              calendar={calendar}
              selectedDate={selectedDate}
              search={search}
              filter={filter}
            />
          </div>
        </div>
      ) : null}
    </main>
  );
}
