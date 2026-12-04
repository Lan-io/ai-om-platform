// Shapes returned by /api/* (src/aion/cockpit/deck.py). Every field may be absent
// on a partial day, so consumers treat values as optional.

export type DisplayStatus =
  | "healthy"
  | "info"
  | "warning"
  | "critical"
  | "collect_failed"
  | "not_run"
  | "no_data"
  | "parse_warning";

export interface DayRow {
  date: string;
  data_present: boolean;
  reports_present: boolean;
  device_count: number;
  has_analysis: boolean;
  has_daily_inspection_html: boolean;
  has_registration_xlsx: boolean;
  /** Exports the field had for this day but a demo deployment does not publish. */
  withheld_exports?: string[];
}

export interface Dataset {
  mode: "local" | "demo";
  sanitized: boolean;
  generated_at?: string | null;
  first_day?: string | null;
  last_day?: string | null;
  device_count?: number | null;
}

export interface DaysPayload {
  days: DayRow[];
  latest: string | null;
  dataset?: Dataset;
}

export interface RiskRow {
  device_id: string;
  hostname?: string;
  management_ip?: string;
  vendor?: string;
  role?: string;
  severity?: string;
  code?: string;
  problem?: string;
  impact?: string;
  recommendation?: string;
  deduction?: number;
  trend?: string;
  trend_label?: string;
  consecutive_days?: number;
  age_label?: string;
  port?: string | null;
  ports?: string[];
  alarm_kind?: string;
  native_level?: string;
  sample?: string;
  sample_full?: string;
  sample_count?: number;
  repeat_count?: number;
  clock_unreliable?: boolean;
  device_recorded_time?: string;
  status?: string;
  status_label?: string;
}

export interface ParseWarning {
  device_id: string;
  hostname?: string;
  management_ip?: string;
  vendor?: string;
  code?: string;
  file?: string;
  message?: string;
}

export interface ChartItem {
  key: string;
  label: string;
  value: number;
}

export interface ProfileRun {
  eligible?: number;
  succeeded?: number;
  failed?: number;
  skipped?: number;
  started_at?: string;
  finished_at?: string;
  present?: boolean;
  incomplete?: boolean;
  source?: string;
}

export interface TopItem {
  device_id: string;
  hostname?: string;
  management_ip?: string;
  vendor?: string;
  role?: string;
  value?: number;
}

export interface ResourceTrend {
  device_id: string;
  hostname?: string;
  management_ip?: string;
  cpu?: number | null;
  cpu_previous?: number | null;
  cpu_delta?: number | null;
  memory?: number | null;
  memory_previous?: number | null;
  memory_delta?: number | null;
}

export interface AnalysisView {
  date?: string;
  generated_at?: string;
  inventory_total?: number;
  inspected_count?: number;
  profiles?: Record<string, ProfileRun>;
  /** Inspected devices with no P0–P2 risk (LAN-159). */
  healthy_devices?: number | null;
  /** healthy_devices / inspected_count, floored percent; null when nothing was inspected. */
  healthy_rate?: number | null;
  risk_level?: string;
  counts?: Record<string, number>;
  charts?: { outcome?: ChartItem[]; severity?: ChartItem[] };
  backup_summary?: string;
  recommendations?: string[];
  top_cpu?: TopItem[];
  top_memory?: TopItem[];
  trend?: {
    available?: boolean;
    previous_date?: string;
    new?: RiskRow[];
    continuing?: RiskRow[];
    resolved?: RiskRow[];
    counts?: Record<string, number>;
    resources?: ResourceTrend[];
  };
  clock_unreliable_note?: string;
  parse_warnings?: ParseWarning[];
  risks?: RiskRow[];
  alarm_lines?: RiskRow[];
}

export interface CommandStats {
  success?: boolean | null;
  error?: string | null;
  started_at?: string;
  finished_at?: string;
  duration_s?: number | null;
  commands_ok: number;
  commands_total: number;
  bytes: number;
}

export interface TempSummary {
  count?: number | null;
  abnormal?: number | null;
  max_c?: number | null;
  headroom_ratio?: number | null;
  hottest?: {
    chassis?: number | null;
    slot?: number | string | null;
    sensor?: string;
    current_c?: number;
    upper_c?: number;
  } | null;
}

export interface DeviceCard {
  device_id: string;
  hostname?: string;
  management_ip?: string;
  vendor?: string;
  model?: string;
  model_full?: string;
  device_type?: string;
  role?: string;
  site?: string;
  tags: string[];
  enabled?: boolean;
  data_present: boolean;
  status: DisplayStatus;
  risk_level?: string | null;
  /** 100 − this device's deductions (floor 0); null when the day has no analysis. */
  device_score?: number | null;
  basic_status?: string | null;
  standard_status?: string | null;
  parse_warning: boolean;
  risk_count: number;
  risk_codes: string[];
  software_version?: string;
  uptime?: string;
  uptime_minutes?: number | null;
  cpu?: number | null;
  memory?: number | null;
  cpu_delta?: number | null;
  memory_delta?: number | null;
  temperature?: TempSummary | null;
  power?: { count?: number | null; present?: number | null; supplying?: number | null; states: Record<string, number> } | null;
  fans?: { count?: number | null; present?: number | null; states: Record<string, number> } | null;
  interfaces?: {
    total?: number;
    up?: number;
    down?: number;
    admin_down?: number;
    other?: number;
    error_in_sum?: number | null;
    error_out_sum?: number | null;
  } | null;
  alarms?: {
    active_count?: number | null;
    max_severity?: string | null;
    trap_count?: number | null;
    log_count?: number | null;
    log_24h?: number | null;
    outcome?: string | null;
  } | null;
  ntp_synchronized?: boolean | null;
  ntp_status?: string | null;
  clock_unreliable?: boolean | null;
  backup: {
    collected?: boolean | null;
    bytes?: number | null;
    status?: string | null;
    label?: string | null;
    change_summary?: string | null;
    previous_date?: string | null;
  };
  stack?: { type?: string | null; members: number } | null;
  collect: { basic: CommandStats | null; standard: CommandStats | null };
}

export interface DaySummary {
  date: string;
  day_status: DisplayStatus;
  data_present: boolean;
  reports_present: boolean;
  has_analysis: boolean;
  exports: { daily_inspection_html: boolean; registration_xlsx: boolean };
  counts: Record<string, number | null>;
  status_counts: Record<string, number>;
  healthy_devices?: number;
  healthy_rate?: number;
  analysis_risk_level?: string;
}

export interface RunSummary {
  profile?: string;
  mode?: string;
  order?: string;
  collection_date?: string;
  started_at?: string;
  finished_at?: string;
  fail_fast?: boolean;
  eligible_count?: number;
  attempted_count?: number;
  succeeded_count?: number;
  failed_count?: number;
  skipped_count?: number;
  not_attempted_count?: number;
  success?: boolean;
  duration_s?: number | null;
  devices: { device_id: string; hostname?: string; vendor?: string; management_ip?: string; status?: string; message?: string }[];
}

export interface FleetPayload {
  date: string;
  day: DaySummary;
  analysis: AnalysisView | null;
  runs: { basic: RunSummary | null; standard: RunSummary | null };
  devices: DeviceCard[];
}

export interface CommandRow {
  name?: string;
  command?: string;
  ok?: boolean;
  required?: boolean;
  bytes?: number;
  nonblank?: boolean;
  error?: string | null;
}

export interface MetaDetail {
  profile?: string;
  collection_date?: string;
  started_at?: string;
  finished_at?: string;
  success?: boolean;
  error?: string | null;
  duration_s?: number | null;
  commands: CommandRow[];
}

export interface PowerItem {
  chassis?: number | null;
  id?: string;
  online?: string | null;
  mode?: string | null;
  state?: string | null;
  role?: string | null;
}

export interface FanItem {
  chassis?: number | null;
  id?: string;
  online?: string | null;
  speed?: string | number | null;
  mode?: string | null;
  state?: string | null;
}

export interface TempItem {
  chassis?: number | null;
  slot?: number | string | null;
  sensor?: string;
  status?: string;
  current_c?: number | null;
  lower_c?: number | null;
  upper_c?: number | null;
}

export interface MemorySlot {
  total_kb?: number;
  used_kb?: number;
  free_kb?: number;
  free_ratio_percent?: number;
  using_percent?: number;
  raw?: string;
}

export interface DevicePayload {
  date: string;
  card: DeviceCard;
  inventory: Record<string, unknown> | null;
  day_item: Record<string, unknown>;
  identity: Record<string, unknown> | null;
  clock: { device_time?: string; timezone?: string; ntp_synchronized?: boolean | null; ntp_detail?: string; inputs?: Record<string, string[]> } | null;
  resources: {
    cpu?: { system_cpu_usage_percent?: number; details?: unknown[]; raw_summary?: string };
    memory?: { memory_using_percent?: number; total?: string; used?: string; free?: string; raw_summary?: string; slots?: MemorySlot[] };
  } | null;
  stack: { stack_type?: string | null; members?: Record<string, unknown>[]; raw_source?: string | null } | null;
  environment: {
    power?: { present?: number; supplying?: number; count?: number; items?: PowerItem[]; source?: string };
    fans?: { present?: number; count?: number; items?: FanItem[]; source?: string };
    temperature?: { source?: string; count?: number; abnormal?: number; max_c?: number; items?: TempItem[] };
    inputs?: Record<string, string[]>;
  } | null;
  interfaces: { totals: DeviceCard["interfaces"]; sample: { name?: string; state?: string; line?: string }[] } | null;
  alarms: {
    active_count?: number | null;
    max_severity?: string | null;
    active_sample: string[];
    trap_count?: number | null;
    log_count?: number | null;
    recent_log_count?: number | null;
    recent_log_last_24h_count?: number | null;
    time_filter?: string | null;
    outcome?: string | null;
    events: string[];
    inputs?: Record<string, string[]>;
  } | null;
  config_backup: { collected?: boolean | null; bytes?: number | null } | null;
  commands: { basic: MetaDetail | null; standard: MetaDetail | null };
  analysis: {
    present: boolean;
    generated_at?: string;
    inspected?: Record<string, unknown> | null;
    risks?: RiskRow[];
    alarm_lines?: RiskRow[];
    parse_warnings?: ParseWarning[];
    trend?: {
      available?: boolean;
      previous_date?: string;
      new: RiskRow[];
      continuing: RiskRow[];
      resolved: RiskRow[];
      resources?: ResourceTrend | null;
    };
    recommendations?: string[];
    cpu_rank?: number | null;
    memory_rank?: number | null;
  };
}

export interface TrendPoint {
  date: string;
  present: boolean;
  cpu: number | null;
  memory: number | null;
  temp_max: number | null;
  if_up: number | null;
  if_down: number | null;
  if_total: number | null;
  alarms_active: number | null;
  logs_24h: number | null;
  backup_bytes: number | null;
  status?: string | null;
  risk_level?: string | null;
  device_score?: number | null;
}

export interface DeviceTrendPayload {
  device_id: string;
  end: string;
  points: TrendPoint[];
}

export interface TimelinePoint {
  date: string;
  data_present: boolean;
  reports_present: boolean;
  has_analysis: boolean;
  healthy_devices?: number | null;
  healthy_rate?: number | null;
  risk_level?: string;
  inspected?: number | null;
  counts?: Record<string, number>;
  severity?: Record<string, number | null>;
  risk_rows?: number;
  alarm_lines?: number;
  trend_counts?: Record<string, number>;
  runs?: Record<string, { succeeded?: number | null; failed?: number | null; duration_s?: number | null }>;
}

export interface MatrixCell {
  date: string;
  status: string;
  parse_warning: boolean;
  risk_level?: string;
  device_score?: number;
}

export interface TimelinePayload {
  end: string;
  series: TimelinePoint[];
  matrix: {
    end: string;
    days: string[];
    devices: { device_id: string; hostname?: string; vendor?: string; role?: string; site?: string; cells: MatrixCell[] }[];
  };
}

// GET /api/backups?month=YYYY-MM (LAN-170)
export type BackupStatus = "changed" | "unchanged" | "first" | "missing" | "none";

export interface BackupCell {
  date: string;
  present: boolean;
  bytes: number | null;
  status: BackupStatus;
  basis: "analysis" | "bytes" | null;
  previous_date: string | null;
  delta_bytes: number | null;
  change_summary: string | null;
  downloadable: boolean;
}

export interface BackupDevice {
  device_id: string;
  hostname: string | null;
  management_ip: string | null;
  vendor: string | null;
  model: string | null;
  device_type: string | null;
  role: string | null;
  site: string | null;
  enabled: boolean;
  month_changes: number;
  last_change: string | null;
  days: BackupCell[];
}

export interface BackupsPayload {
  month: string;
  today: string;
  days_in_month: number;
  dates: string[];
  dataset: Dataset;
  summary: {
    device_total: number;
    changed_devices: number;
    changed_events: number;
    missing_events: number;
  };
  devices: BackupDevice[];
}
