import Link from "next/link";
import { notFound } from "next/navigation";
import { getCouncilFile } from "@/lib/api";
import { formatDateDisplay } from "@/lib/display";

export default async function CouncilFileDetailPage({
  params
}: {
  params: Promise<{ councilFileNumber: string }>;
}) {
  const { councilFileNumber } = await params;
  const file = await getCouncilFile(councilFileNumber);

  if (!file) {
    notFound();
  }

  return (
    <main className="page-shell">
      <Link href="/" className="action-link" style={{ marginBottom: 16 }}>
        Back to dashboard
      </Link>

      <section className="detail-card">
        <p className="muted">Council file</p>
        <h1>{file.fileNumber}</h1>
        <p>{file.title}</p>

        <div className="detail-grid">
          <div className="panel">
            <span className="meta-label">Received</span>
            <div>{formatDateDisplay(file.receivedAt)}</div>
          </div>
          <div className="panel">
            <span className="meta-label">Last changed</span>
            <div>{formatDateDisplay(file.lastChangedAt)}</div>
          </div>
          <div className="panel">
            <span className="meta-label">Districts</span>
            <div>{file.districts.join(", ") || "Unknown"}</div>
          </div>
          <div className="panel">
            <span className="meta-label">Initiated by</span>
            <div>{file.initiatedBy ?? "Unknown"}</div>
          </div>
          <div className="panel">
            <span className="meta-label">Movers</span>
            <div>{file.movers.join(", ") || "Unknown"}</div>
          </div>
          <div className="panel">
            <span className="meta-label">Seconders</span>
            <div>{file.seconders.join(", ") || "Unknown"}</div>
          </div>
          <div className="panel">
            <span className="meta-label">Flags</span>
            <div className="flag-list">
              {file.isInWatchedDistrict ? <span className="flag">District match</span> : null}
              {file.isMovedByWatchedMember ? <span className="flag">Mover match</span> : null}
              {file.isAlertCandidate ? <span className="flag">Alert candidate</span> : null}
              {file.alertSentAt ? <span className="flag">Alert sent</span> : null}
            </div>
          </div>
          <div className="panel">
            <span className="meta-label">Activity dates</span>
            <div>{file.activityDates.length > 0 ? file.activityDates.map(formatDateDisplay).join(", ") : "Unknown"}</div>
          </div>
        </div>

        <section className="panel" style={{ marginTop: 24 }}>
          <span className="meta-label">File activities</span>
          {file.activities.length === 0 ? (
            <div>None stored</div>
          ) : (
            <div className="detail-grid" style={{ marginTop: 12 }}>
              {file.activities.map((activity) => (
                <div key={activity.id} className="panel">
                  <strong>{formatDateDisplay(activity.activityDate)}</strong>
                  <p style={{ marginTop: 8 }}>{activity.description}</p>
                  {activity.documents.length > 0 ? (
                    <div style={{ marginTop: 12 }}>
                      {activity.documents.map((document) => (
                        <div key={`${activity.id}-${document.url}`}>
                          <a href={document.url} target="_blank" rel="noreferrer" className="action-link">
                            {document.title}
                          </a>
                          {" · "}
                          {formatDateDisplay(document.docDate)}
                        </div>
                      ))}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </section>

        <div className="actions">
          <a href={file.cfmsUrl} target="_blank" rel="noreferrer" className="action-link">
            Open CFMS record
          </a>
        </div>
      </section>
    </main>
  );
}
