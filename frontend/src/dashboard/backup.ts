export type BackupBucket = "ok" | "missing" | "changed" | "absent";

export const BACKUP_BUCKET_LABELS: Record<BackupBucket, string> = {
  ok: "正常",
  missing: "缺失",
  changed: "有变化",
  absent: "无字段",
};

/** Group LAN-48 backup_status into summary buckets. Does not redefine the four states. */
export function backupBucket(status: string | null | undefined): BackupBucket {
  if (status === "present" || status === "unchanged") {
    return "ok";
  }
  if (status === "missing_today") {
    return "missing";
  }
  if (status === "changed") {
    return "changed";
  }
  return "absent";
}

export function countBackupBuckets(
  devices: Array<{ backup_status?: string | null }>,
): Record<BackupBucket, number> {
  const counts: Record<BackupBucket, number> = {
    ok: 0,
    missing: 0,
    changed: 0,
    absent: 0,
  };
  for (const device of devices) {
    counts[backupBucket(device.backup_status)] += 1;
  }
  return counts;
}
