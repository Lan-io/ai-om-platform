import { Link } from "react-router-dom";
import {
  DISPLAY_STATUSES,
  cellStatusClass,
  deviceHref,
  statusLabel,
} from "../dashboard/status";
import type { HistoryCell, HistoryPayload } from "../api/types";

type Props = {
  history: HistoryPayload;
};

function cellByDate(cells: HistoryCell[], date: string): HistoryCell | undefined {
  return cells.find((cell) => cell.date === date);
}

function cellTitle(date: string, cell: HistoryCell | undefined): string {
  const status = cell?.status ?? "no_data";
  const parts = [date, status, statusLabel(status)];
  if (cell?.risk_level) {
    parts.push(cell.risk_level);
  }
  if (cell?.parse_warning) {
    parts.push("parse_warning");
  }
  return parts.join(" · ");
}

function shortDate(iso: string): string {
  const parts = iso.split("-");
  if (parts.length === 3) {
    return `${parts[1]}-${parts[2]}`;
  }
  return iso;
}

export function HistoryMatrix({ history }: Props) {
  return (
    <section className="panel matrix-panel">
      <h2>近 14 日</h2>
      {history.devices.length === 0 ? (
        <p className="muted-copy">无设备行</p>
      ) : (
        <div className="matrix-body">
          <div className="matrix-scroll">
            <table className="history-matrix">
              <thead>
                <tr>
                  <th scope="col">设备</th>
                  {history.days.map((day) => (
                    <th key={day} scope="col" title={day}>
                      {shortDate(day)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {history.devices.map((device) => (
                  <tr key={device.device_id}>
                    <th scope="row">
                      <Link to={deviceHref(device.device_id, history.end)}>
                        {device.hostname || device.device_id}
                      </Link>
                    </th>
                    {history.days.map((day) => {
                      const cell = cellByDate(device.cells, day);
                      const status = cell?.status ?? "no_data";
                      const parseDot = cell?.parse_warning ? " cell-parse-dot" : "";
                      return (
                        <td key={day}>
                          <Link
                            className={`matrix-cell ${cellStatusClass(status)}${parseDot}`}
                            to={deviceHref(device.device_id, day)}
                            title={cellTitle(day, cell)}
                            aria-label={cellTitle(day, cell)}
                          />
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="matrix-legend" aria-label="状态图例">
            {DISPLAY_STATUSES.map((status) => (
              <li key={status}>
                <span className={`legend-swatch ${cellStatusClass(status)}`} />
                {statusLabel(status)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
