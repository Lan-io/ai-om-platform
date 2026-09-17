import {
  BACKUP_BUCKET_LABELS,
  countBackupBuckets,
  type BackupBucket,
} from "../dashboard/backup";
import type { DayPayload } from "../api/types";

const BUCKET_ORDER: BackupBucket[] = ["ok", "missing", "changed", "absent"];

type Props = {
  day: DayPayload | null;
};

export function BackupSummary({ day }: Props) {
  const counts = day?.has_analysis ? countBackupBuckets(day.devices) : null;

  return (
    <section className="panel">
      <h2>备份摘要</h2>
      {counts === null ? (
        <p className="muted-copy">无备份摘要</p>
      ) : (
        <p className="backup-counts">
          {BUCKET_ORDER.map((bucket, index) => (
            <span key={bucket}>
              {index > 0 ? " / " : null}
              {BACKUP_BUCKET_LABELS[bucket]} {counts[bucket]}
            </span>
          ))}
        </p>
      )}
    </section>
  );
}
