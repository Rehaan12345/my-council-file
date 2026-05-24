function trimTrailingSlash(value: string): string {
  return value.replace(/\/$/, "");
}

export function getServerBackendUrl(): string {
  return trimTrailingSlash(
    process.env.MYCIS_BACKEND_URL ??
      process.env.NEXT_PUBLIC_MYCIS_BACKEND_URL ??
      "http://127.0.0.1:8000"
  );
}

export function getClientBackendUrl(): string {
  return trimTrailingSlash(
    process.env.NEXT_PUBLIC_MYCIS_BACKEND_URL ?? "http://127.0.0.1:8000"
  );
}
