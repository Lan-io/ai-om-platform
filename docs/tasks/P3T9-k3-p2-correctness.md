# P3T9 — K3 残留 P2 正确性（B9 / B10 / 原子写 / ifname）

**状态**：已完成（2026-08-21）  
**前置**：P3T3.1–P3T8 已关闭 A1–A7、B5、B8、登记、清理、阈值外置。  
**目标**：消化 K3 报告中仍影响「假成功 / 半截数据 / 端口归一」的 P2 项，不碰架构 R1–R3、不碰调度。

## 必须先读

- K3-PROJECT_AUDIT_REPORT_P3T3.md §2.1 B9/B10、§2.2 normalize_ifname、落盘非原子写
- `src/aion/collect.py`（单设备采集异常与 meta 写入）
- `src/aion/storage.py`
- `src/aion/ssh/client.py`（若 CLI reject 逻辑在此或 collect）
- `src/aion/analysis/alarm_text.py`（`normalize_ifname`）
- docs/conventions.md
- 本文件

## 必须完成

### 1. B9 — 非 SSH 异常也要留下失败 meta

- 单设备采集主路径：除 SSH 类错误外，对未预期 `Exception`（如磁盘写失败）也应写出 `meta_<profile>.json`（`success=false` + 可诊断 error），并让 CLI 退出语义保持 **1**（采集失败），不要变成无 meta 的静默半成功。
- 已成功的 command 产物尽量保留；不要为了失败而删除整目录（避免丢证据）。
- 单测：mock 写盘或解析抛错 → meta 存在且 success=false。

### 2. B10 — CLI 拒绝识别补全

- 将设备回显中的 `% Invalid input` / `Invalid command`（及项目里已有 reject 口径）纳入「命令失败」判定。
- **单一共享常量/正则**（collect 与 ssh 清洗若两处都有，禁止继续漂移）。
- 注意：分页禁用时设备返回的 harmless `invalid` 类提示不得误杀整次会话（K3 已提示与 More 禁用 token 口径问题；修时回归现有 paging 行为）。
- 单测：含 Invalid input 的 fixture → 该命令 ok=false。

### 3. 原子写 JSON（及建议 raw 文本）

- `storage.write_json`：写同目录 `*.tmp`（或唯一临时名）→ `os.replace` 到目标。
- `write_raw` 建议同样原子，至少 JSON 必须原子。
- 单测：可测最终文件完整；不必真杀进程。

### 4. `normalize_ifname` 去连字符

- 归一前去掉 `-`，使 `Ten-GigabitEthernet1/0/1` 与无连字符形式可对齐，改善 shutdown 匹配与同口合并。
- 回归：既有 Huawei 口名测试仍过；新增 H3C 风格带连字符用例。

## 明确禁止

- 不改 basic/standard **命令表**内容与厂商支持矩阵
- 不改 risk 扣分语义、计划任务时间、SSH TOFU/legacy 策略
- 不做 R1–R3、不做 deploy/bootstrap、不引入新依赖
- 不提交 raw/data/logs/reports/密钥

## 可选（时间够再做，不做不扣）

- meta 中私钥只记 **文件名**，不写绝对路径
- `requirements.txt` 注释里 paramiko 4.0/5.0 SHA-1 表述若仍错，改一句

## 验证

1. 针对 B9/B10/原子写/ifname 的单测新增或扩展
2. `.venv` 下全量 tests 通过
3. 本机任选 1 台 basic 冒烟 exit 0（确认无回归）
4. PROGRESS / CHANGELOG 写明关闭的 K3 编号

## 完成后

K3「正确性类」P0/P1 与高价值 P2 基本收口。
Next 建议：R1 厂商注册表 **或** deploy 安装脚本 — 本任务不顺带做。
