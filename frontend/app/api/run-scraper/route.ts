import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { NextResponse } from "next/server";
import { getServerBackendUrl } from "@/lib/backend";
import type { PollResult } from "@/lib/types";

const MOST_RECENT_LOOKBACK_MINUTES = 60 * 24 * 7;

function readEnvFileValue(name: string): string | null {
  const envPaths = [
    path.join(process.cwd(), ".env.local"),
    path.join(process.cwd(), ".env"),
    path.join(process.cwd(), "../backend/.env"),
    path.join(process.cwd(), "../.env")
  ];

  for (const envPath of envPaths) {
    if (!existsSync(envPath)) {
      continue;
    }

    const contents = readFileSync(envPath, "utf8");
    for (const line of contents.split(/\r?\n/)) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#")) {
        continue;
      }
      const separatorIndex = trimmed.indexOf("=");
      if (separatorIndex < 0) {
        continue;
      }
      const key = trimmed.slice(0, separatorIndex).trim();
      if (key !== name) {
        continue;
      }
      return trimmed.slice(separatorIndex + 1).trim();
    }
  }

  return null;
}

export async function POST() {
  const secret =
    process.env.MYCIS_POLL_SECRET ?? readEnvFileValue("MYCIS_POLL_SECRET") ?? "dev-secret";
  const url = new URL("api/poll-cfms", `${getServerBackendUrl()}/`);
  url.searchParams.set("lookbackMinutes", String(MOST_RECENT_LOOKBACK_MINUTES));

  const response = await fetch(url.toString(), {
    method: "POST",
    headers: {
      Authorization: `Bearer ${secret}`
    },
    cache: "no-store"
  });

  const payload = (await response.json().catch(() => null)) as
    | PollResult
    | { detail?: string }
    | null;

  if (!response.ok) {
    return NextResponse.json(
      { error: payload && "detail" in payload ? payload.detail : "Unable to run scraper." },
      { status: response.status }
    );
  }

  return NextResponse.json(payload as PollResult);
}
