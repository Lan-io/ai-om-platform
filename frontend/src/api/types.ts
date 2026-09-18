export type OverviewCounts = {
  inventory_total: number;
  attempted: number | null;
  inspected: number | null;
  failed: number | null;
  not_run: number | null;
  high_risk: number | null;
  info: number | null;
  risk_total: number | null;
};

export type AttentionItem = {
  device_id: string;
  date: string;
  status: string;
  parse_warning: boolean;
  hostname?: string | null;
  risk_level?: string | null;
};

export type OverviewPayload = {
  date: string;
  day_status: string;
  data_present: boolean;
  reports_present: boolean;
  has_analysis: boolean;
  counts: OverviewCounts;
  status_counts: Record<string, number>;
  attention: AttentionItem[];
};

export type HistoryCell = {
  date: string;
  status: string;
  parse_warning: boolean;
  risk_level?: string | null;
};

export type HistoryDevice = {
  device_id: string;
  hostname?: string | null;
  vendor?: string | null;
  role?: string | null;
  site?: string | null;
  cells: HistoryCell[];
};

export type HistoryPayload = {
  end: string;
  days: string[];
  devices: HistoryDevice[];
};

export type RiskEventPayload = {
  device_id: string;
  severity?: string | null;
  code?: string | null;
  problem?: string | null;
  consecutive_days?: number | null;
  clock_unreliable?: boolean | null;
  device_recorded_time?: string | null;
};

export type ParseWarningPayload = {
  device_id?: string | null;
  code?: string | null;
  file?: string | null;
  message?: string | null;
};

export type DayDevice = {
  device_id: string;
  hostname?: string | null;
  backup_status?: string | null;
  backup_status_label?: string | null;
  date?: string;
  status?: string;
  parse_warning?: boolean;
  management_ip?: string | null;
  risk_level?: string | null;
  cpu_percent?: number | null;
  memory_percent?: number | null;
  clock_unreliable?: boolean | null;
  device_recorded_time?: string | null;
  basic_status?: string | null;
  standard_status?: string | null;
  risks?: RiskEventPayload[];
  parse_warnings?: ParseWarningPayload[];
};

export type DayExports = {
  daily_inspection_html?: boolean;
  registration_xlsx?: boolean;
};

export type DayPayload = {
  date: string;
  has_analysis: boolean;
  day_status?: string;
  data_present?: boolean;
  reports_present?: boolean;
  exports?: DayExports;
  counts?: OverviewCounts;
  devices: DayDevice[];
};

export type DeviceDayPayload = {
  device_id: string;
  date: string;
  status: string;
  parse_warning: boolean;
  hostname?: string | null;
  management_ip?: string | null;
  vendor?: string | null;
  role?: string | null;
  site?: string | null;
  basic_status?: string | null;
  standard_status?: string | null;
  risk_level?: string | null;
  backup_status?: string | null;
  backup_status_label?: string | null;
  cpu_percent?: number | null;
  memory_percent?: number | null;
  risks?: RiskEventPayload[];
  parse_warnings?: ParseWarningPayload[];
  clock_unreliable?: boolean | null;
  device_recorded_time?: string | null;
  clock_note?: string | null;
  ntp_status?: string | null;
  clock_status?: string | null;
  ntp_synchronized?: boolean | null;
  clock_trusted?: boolean | null;
  ntp_ok?: boolean | null;
};

export type DeviceHistoryPayload = {
  device_id: string;
  hostname?: string | null;
  end: string;
  days: string[];
  history: DeviceDayPayload[];
};
