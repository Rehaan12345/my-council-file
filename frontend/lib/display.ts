const DATE_FORMATTER = new Intl.DateTimeFormat("en-US", {
  month: "long",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC"
});

const MONTH_FORMATTER = new Intl.DateTimeFormat("en-US", {
  month: "long",
  year: "numeric",
  timeZone: "UTC"
});

export function formatDateDisplay(value: string | null): string {
  if (!value) {
    return "Unknown";
  }

  const datePortion = value.slice(0, 10);
  const match = datePortion.match(/^(\d{4})-(\d{2})-(\d{2})$/);

  if (!match) {
    return value;
  }

  const [, year, month, day] = match;
  return DATE_FORMATTER.format(
    new Date(Date.UTC(Number(year), Number(month) - 1, Number(day)))
  );
}

export function formatMonthDisplay(value: string): string {
  const match = value.match(/^(\d{4})-(\d{2})$/);

  if (!match) {
    return value;
  }

  const [, year, month] = match;
  return MONTH_FORMATTER.format(new Date(Date.UTC(Number(year), Number(month) - 1, 1)));
}
