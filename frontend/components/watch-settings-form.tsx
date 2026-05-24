"use client";

import { useEffect, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { COUNCIL_MEMBERS } from "@/lib/council";
import { getClientBackendUrl } from "@/lib/backend";

type WatchSettingsFormProps = {
  watchedMember: string;
};

export function WatchSettingsForm({ watchedMember }: WatchSettingsFormProps) {
  const router = useRouter();
  const [selectedMember, setSelectedMember] = useState(watchedMember);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isPending, startTransition] = useTransition();

  useEffect(() => {
    setSelectedMember(watchedMember);
  }, [watchedMember]);

  async function updateWatch(nextMember: string) {
    setSelectedMember(nextMember);
    setStatusMessage(null);
    setIsSaving(true);

    try {
      const response = await fetch(`${getClientBackendUrl()}/api/watch-config`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({ watchedMember: nextMember })
      });

      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as { error?: string } | null;
        throw new Error(payload?.error ?? "Unable to update watch settings.");
      }

      setStatusMessage("Watch settings updated.");
      startTransition(() => {
        router.refresh();
      });
    } catch (error) {
      setSelectedMember(watchedMember);
      setStatusMessage(error instanceof Error ? error.message : "Unable to update watch settings.");
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <div className="settings-form-shell">
      <span className="meta-label">Watch settings</span>
      <div className="settings-form">
        <label className="field-label" htmlFor="watchedMember">Councilmember</label>
        <select
          id="watchedMember"
          name="watchedMember"
          value={selectedMember}
          onChange={(event) => {
            const nextMember = event.target.value;
            void updateWatch(nextMember);
          }}
          disabled={isSaving || isPending}
        >
          {COUNCIL_MEMBERS.map((member) => (
            <option key={member.district} value={member.name}>
              {member.district} - {member.name}
            </option>
          ))}
        </select>
        {statusMessage ? <p className="meta-label">{statusMessage}</p> : null}
      </div>
    </div>
  );
}
