import type { DisplayStatus } from "../api/types";

// Display status comes from the backend read model (read_model.assemble_day). Labels name
// the P level directly so nothing re-maps report severity (see PROGRESS §5 F-9).
export const STATUS_ORDER: DisplayStatus[] = [
  "critical",
  "collect_failed",
  "warning",
  "parse_warning",
  "info",
  "healthy",
  "not_run",
  "no_data",
];

export const STATUS_LABEL: Record<DisplayStatus, string> = {
  critical: "严重 · P0",
  collect_failed: "采集失败",
  warning: "风险 · P1/P2",
  parse_warning: "解析待确认",
  info: "提示 · P3",
  healthy: "正常",
  not_run: "未运行",
  no_data: "无数据",
};

export const STATUS_SHORT: Record<DisplayStatus, string> = {
  critical: "严重",
  collect_failed: "失败",
  warning: "风险",
  parse_warning: "待确认",
  info: "提示",
  healthy: "正常",
  not_run: "未运行",
  no_data: "无数据",
};

export function asStatus(value: string | null | undefined): DisplayStatus {
  return (STATUS_ORDER as string[]).includes(value ?? "") ? (value as DisplayStatus) : "no_data";
}

export function statusRank(value: string | null | undefined): number {
  return STATUS_ORDER.indexOf(asStatus(value));
}

export const SEVERITY_ORDER = ["P0", "P1", "P2", "P3"] as const;

export const SEVERITY_LABEL: Record<string, string> = {
  P0: "P0 严重",
  P1: "P1 高",
  P2: "P2 中",
  P3: "P3 提示",
};

export function severityRank(value: string | null | undefined): number {
  const i = (SEVERITY_ORDER as readonly string[]).indexOf(String(value ?? "").toUpperCase());
  return i < 0 ? 9 : i;
}

// analysis.json risk_level (docs/reporting.md): CRITICAL / HIGH / MEDIUM / LOW.
export const DAY_RISK_LABEL: Record<string, string> = {
  CRITICAL: "严重",
  HIGH: "高",
  MEDIUM: "中",
  LOW: "低",
};

export function dayRiskTone(level: string | null | undefined): string {
  switch (level) {
    case "CRITICAL":
      return "critical";
    case "HIGH":
      return "high";
    case "MEDIUM":
      return "medium";
    case "LOW":
      return "low";
    default:
      return "none";
  }
}

export const ROLE_LABEL: Record<string, string> = {
  core: "核心",
  aggregation: "汇聚",
  access: "接入",
  border: "边界",
  management: "管理",
};

export const TYPE_LABEL: Record<string, string> = {
  switch: "交换机",
  firewall: "防火墙",
  loadbalancer: "负载均衡",
  wlc: "无线控制器",
};

export function typeLabel(value: string | null | undefined): string {
  if (!value) return "—";
  return TYPE_LABEL[value] ?? value;
}

export function roleLabel(role: string | null | undefined): string {
  if (!role) return "—";
  return ROLE_LABEL[role] ?? role;
}

export const TREND_LABEL: Record<string, string> = {
  new: "新增",
  continuing: "持续",
  resolved: "今日消失",
};

// Readable names for analysis risk codes. Unknown codes fall back to the raw code.
export const CODE_LABEL: Record<string, string> = {
  env_fan_fault: "风扇故障",
  env_power_fault: "电源故障",
  alarm_power_fault: "电源告警",
  alarm_chassis_fail: "机框故障",
  alarm_optical_invalid: "光模块失效",
  alarm_optical_rx_low: "收光偏低",
  alarm_port_down: "端口 Down",
  alarm_half_duplex: "半双工",
  alarm_power_absent: "电源槽空置",
  alarm_optical_remove: "光模块拔出",
  alarm_ospf_if_change: "OSPF 接口变化",
  alarm_active: "活跃告警",
  alarm_other: "其他告警",
  collect_fail: "采集失败",
  environment_unparsed: "环境表未解析",
  cpu_critical: "CPU 严重过高",
  cpu_high: "CPU 高",
  mem_critical: "内存严重过高",
  mem_high: "内存高",
  memory_high: "内存高",
  temperature_abnormal: "温度异常",
  temp_abnormal: "温度异常",
  ntp_unsync: "NTP 未同步",
  backup_missing: "备份缺失",
  json_invalid: "JSON 损坏",
  json_unexpected_type: "JSON 类型异常",
  missing_file: "关键文件缺失",
  command_failed: "命令失败",
  capability_unsupported: "已确认不支持",
  log_timestamps_unparsed: "日志时间戳未解析",
};

export function codeLabel(code: string | null | undefined): string {
  if (!code) return "—";
  return CODE_LABEL[code] ?? code;
}
