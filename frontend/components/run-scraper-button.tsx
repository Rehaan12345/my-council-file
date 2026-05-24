"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import type { PollResult } from "@/lib/types";

export function RunScraperButton() {
  const router = useRouter();
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [isPending, startTransition] = useTransition();

  async function runScraper() {
    setIsRunning(true);
    setStatusMessage(null);

    try {
      const response = await fetch("/api/run-scraper", { method: "POST" });
      const payload = (await response.json().catch(() => null)) as
        | PollResult
        | { error?: string }
        | null;

      if (!response.ok) {
        throw new Error(
          payload && "error" in payload ? payload.error ?? "Unable to run scraper." : "Unable to run scraper."
        );
      }

      const result = payload as PollResult | null;
      setStatusMessage(
        `Sync complete. ${result?.filesInserted ?? 0} new files added from ${result?.filesSeen ?? 0} recent results.`
      );
      startTransition(() => {
        router.refresh();
      });
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Unable to run scraper.");
    } finally {
      setIsRunning(false);
    }
  }

  return (
    <div className="scraper-control">
      <button type="button" onClick={() => void runScraper()} disabled={isRunning || isPending}>
        {isRunning ? "Running scraper..." : "Pull latest council files"}
      </button>
      <p className="meta-label">
        Pulls the most recent citywide CFMS files and refreshes the dashboard.
      </p>
      {statusMessage ? (
        <div
          className={statusMessage.startsWith("Sync complete") ? "status-banner-success" : "status-banner"}
        >
          {statusMessage}
        </div>
      ) : null}
    </div>
  );
}
