import Link from "next/link";
import { DashboardFilter } from "@/lib/types";

const FILTERS: Array<{ label: string; value: DashboardFilter }> = [
  { label: "All files", value: "all" },
  { label: "In district", value: "in-district" },
  { label: "Out of district", value: "out-of-district" },
  { label: "Moved by member", value: "mover-match" },
  { label: "Alerted", value: "alerted" },
  { label: "Last day", value: "last-day" }
];

function filterLabel(value: DashboardFilter): string {
  return FILTERS.find((filter) => filter.value === value)?.label ?? "All files";
}

function buildHref(filter: DashboardFilter, search: string, month: string, uploadedOn?: string): string {
  const params = new URLSearchParams({ filter, month });

  if (search) {
    params.set("search", search);
  }

  if (uploadedOn) {
    params.set("date", uploadedOn);
  }

  return `/?${params.toString()}`;
}

export function DashboardFilterNav({
  activeFilter,
  search,
  month,
  uploadedOn
}: {
  activeFilter: DashboardFilter;
  search: string;
  month: string;
  uploadedOn?: string;
}) {
  return (
    <details className="filter-menu">
      <summary className="filter-button">Filter: {filterLabel(activeFilter)}</summary>
      <div className="filter-menu-list">
        {FILTERS.map((filter) => (
          <Link
            key={filter.value}
            href={buildHref(filter.value, search, month, uploadedOn)}
            className={filter.value === activeFilter ? "filter-menu-item active" : "filter-menu-item"}
          >
            {filter.label}
          </Link>
        ))}
      </div>
    </details>
  );
}
