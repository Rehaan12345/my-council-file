import Link from "next/link";
import { formatMonthDisplay } from "@/lib/display";
import { UploadCalendarData } from "@/lib/types";

const WEEKDAY_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function formatFileCount(count: number): string {
  return `${count} file${count === 1 ? "" : "s"}`;
}

function parseMonth(month: string) {
  const match = month.match(/^(\d{4})-(\d{2})$/);

  if (!match) {
    return new Date();
  }

  return new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, 1));
}

function shiftMonth(month: string, delta: number): string {
  const date = parseMonth(month);
  date.setUTCMonth(date.getUTCMonth() + delta);
  return `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, "0")}`;
}

function buildHref(
  month: string,
  search: string,
  filter: string,
  selectedDate?: string,
  keepOpen = true
): string {
  const params = new URLSearchParams({ month, filter });

  if (search) {
    params.set("search", search);
  }

  if (selectedDate) {
    params.set("date", selectedDate);
  }

  if (keepOpen) {
    params.set("calendar", "1");
  }

  return `/?${params.toString()}`;
}

export function UploadCalendar({
  calendar,
  selectedDate,
  search,
  filter
}: {
  calendar: UploadCalendarData;
  selectedDate?: string;
  search: string;
  filter: string;
}) {
  const firstOfMonth = parseMonth(calendar.month);
  const startOffset = firstOfMonth.getUTCDay();
  const daysInMonth = new Date(
    Date.UTC(firstOfMonth.getUTCFullYear(), firstOfMonth.getUTCMonth() + 1, 0)
  ).getUTCDate();
  const counts = new Map(calendar.days.map((day) => [day.date, day.count]));
  const cells: Array<{ date?: string; dayNumber?: number; count?: number }> = [];

  for (let index = 0; index < startOffset; index += 1) {
    cells.push({});
  }

  for (let dayNumber = 1; dayNumber <= daysInMonth; dayNumber += 1) {
    const date = `${calendar.month}-${String(dayNumber).padStart(2, "0")}`;
    cells.push({ date, dayNumber, count: counts.get(date) ?? 0 });
  }

  while (cells.length % 7 !== 0) {
    cells.push({});
  }

  return (
    <div className="calendar-shell">
      <div className="calendar-header">
        <span className="meta-label">Uploads by day</span>
        <div className="calendar-toolbar">
          <Link href={buildHref(shiftMonth(calendar.month, -1), search, filter, selectedDate)} className="calendar-nav">
            Prev
          </Link>
          <strong>{formatMonthDisplay(calendar.month)}</strong>
          <Link href={buildHref(shiftMonth(calendar.month, 1), search, filter, selectedDate)} className="calendar-nav">
            Next
          </Link>
        </div>
      </div>

      <div className="calendar-grid calendar-grid-head">
        {WEEKDAY_LABELS.map((label) => (
          <div key={label} className="calendar-weekday">{label}</div>
        ))}
      </div>

      <div className="calendar-grid">
        {cells.map((cell, index) => {
          if (!cell.date || !cell.dayNumber) {
            return <div key={`empty-${index}`} className="calendar-cell calendar-cell-empty" />;
          }

          const isSelected = cell.date === selectedDate;
          const hasFiles = Boolean(cell.count);

          return (
            <Link
              key={cell.date}
              href={buildHref(calendar.month, search, filter, cell.date)}
              className={[
                "calendar-cell",
                hasFiles ? "calendar-cell-active" : "calendar-cell-muted",
                isSelected ? "calendar-cell-selected" : ""
              ].filter(Boolean).join(" ")}
            >
              <span className="calendar-day-number">{cell.dayNumber}</span>
              <span className="calendar-day-count">{formatFileCount(cell.count ?? 0)}</span>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
