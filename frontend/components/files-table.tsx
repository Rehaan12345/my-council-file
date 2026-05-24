import Link from "next/link";
import { formatDateDisplay } from "@/lib/display";
import { CouncilFile } from "@/lib/types";

export function FilesTable({ files }: { files: CouncilFile[] }) {
  if (files.length === 0) {
    return (
      <div className="empty-state">
        <h3>No council files found</h3>
        <p>Try another filter or wait for the next CFMS sync.</p>
      </div>
    );
  }

  return (
    <div className="table-shell">
      <table className="files-table">
        <thead>
          <tr>
            <th>File</th>
            <th>Title</th>
            <th>Date received</th>
            <th>Activity dates</th>
            <th>Initiated by</th>
            <th>Districts</th>
            <th>Movers</th>
            <th>Flags</th>
          </tr>
        </thead>
        <tbody>
          {files.map((file) => (
            <tr key={file.id}>
              <td>
                <Link href={`/files/${file.fileNumber}`} className="file-link">
                  {file.fileNumber}
                </Link>
              </td>
              <td>{file.title}</td>
              <td>{formatDateDisplay(file.receivedAt)}</td>
              <td>{file.activityDates.length > 0 ? file.activityDates.map(formatDateDisplay).join(", ") : "Unknown"}</td>
              <td>{file.initiatedBy ?? "Unknown"}</td>
              <td>{file.districts.join(", ") || "Unknown"}</td>
              <td>{file.movers.join(", ") || "Unknown"}</td>
              <td>
                <div className="flag-list">
                  {file.isInWatchedDistrict ? <span className="flag">District</span> : null}
                  {file.isMovedByWatchedMember ? <span className="flag">Mover match</span> : null}
                  {file.alertSentAt ? <span className="flag">Alerted</span> : null}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
