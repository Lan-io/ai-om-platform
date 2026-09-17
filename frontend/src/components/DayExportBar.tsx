import { useState, type MouseEvent } from "react";
import type { DayExports } from "../api/types";
import {
  EXPORT_LABELS,
  EXPORT_MISSING_COPY,
  downloadArchive,
  exportHref,
  type ExportKind,
} from "../day/export";

const KINDS: ExportKind[] = ["daily_inspection.html", "registration.xlsx"];

type Props = {
  date: string | null;
  exports: DayExports | undefined;
};

function knownMissing(kind: ExportKind, flags: DayExports | undefined): boolean {
  if (!flags) {
    return false;
  }
  if (kind === "daily_inspection.html") {
    return flags.daily_inspection_html === false;
  }
  return flags.registration_xlsx === false;
}

export function DayExportBar({ date, exports }: Props) {
  const [notes, setNotes] = useState<Partial<Record<ExportKind, string>>>({});

  async function onClick(event: MouseEvent<HTMLAnchorElement>, kind: ExportKind) {
    event.preventDefault();
    const result = await downloadArchive(kind, date);
    if (result === "missing") {
      setNotes((prev) => ({ ...prev, [kind]: EXPORT_MISSING_COPY }));
      return;
    }
    if (result === "error") {
      setNotes((prev) => ({ ...prev, [kind]: EXPORT_MISSING_COPY }));
      return;
    }
    setNotes((prev) => ({ ...prev, [kind]: undefined }));
  }

  return (
    <section className="panel">
      <h2>归档导出</h2>
      <p className="muted-copy">只下载已落盘的日报 HTML / 登记表 xlsx，不在页面生成。</p>
      <div className="day-exports">
        {KINDS.map((kind) => {
          const missing = knownMissing(kind, exports) || notes[kind] === EXPORT_MISSING_COPY;
          return (
            <p key={kind} className="day-export-item">
              <a href={exportHref(kind, date)} onClick={(event) => void onClick(event, kind)}>
                {EXPORT_LABELS[kind]}
              </a>
              {missing ? (
                <span className="overview-missing">{EXPORT_MISSING_COPY}</span>
              ) : null}
            </p>
          );
        })}
      </div>
    </section>
  );
}
