# P2T6 — DPtech standard 命令点名（仅探测 + fixtures + 文档）

## 必读

AGENTS.md → PROJECT.md → PROGRESS.md → docs/profiles.md → docs/conventions.md  
→ docs/device-inventory.json  
→ 资料库/迪普LSW6600交换机/（命令手册优先）  
→ tests/fixtures/h3c_s10506_standard/PROBE_RESULTS.md（对照表格式）  
→ src/aion/profiles/standard.py（本轮**禁止**把 DPtech 加入 supports_standard_profile）

## 目标设备（写死）

- **dev-05**（DPtech LSW6600-24XGS2CQ / switch / 172.16.102.3）
- 禁止改选 ADX 或其它设备；禁止按 hostname/IP 写死逻辑

## 本轮目标

在 dev-05 上点名 DPtech standard **候选命令**，落 fixtures 与对照表，回写 `docs/profiles.md` DPtech 段为「已点名 draft」。  
**不实现** `parsers/dptech_standard.py`，**不**让 `collect.py --profile standard` 对 DPtech 变为成功。

## 候选命令（全部按 optional 记录；以手册 + 实机为准）

覆盖目标与 Huawei/H3C 对齐：板卡/堆叠或 VSM、电源、风扇、温度/环境、告警、限量日志、时钟、NTP。

建议起点（实机可改名，须记入对照表）：

1. `show device`（或手册等价）
2. 堆叠/VSM 相关（手册检索后点名；无则记 reject）
3. `show power` / `show fan`
4. `show environment` 或温度等价命令
5. `show alarm` 或告警等价（禁止超大体量字典）
6. 日志：限量（size/tail 若存在）；无则记清真实命令与体量
7. `show clock` / NTP 等价

原则：

- 只读；处理 More 分页（现有 SSH 客户端）
- 不做全量 logfile / FTP 日志包
- 空告警或无告警文案记为成功候选
- 全部 optional

## 落盘

- `tests/fixtures/dptech_lsw6600_standard/PROBE_RESULTS.md`
- 成功 raw → 同目录逻辑名 `.txt`
- 可新增 `scripts/probe_dptech_standard.py`；不得改 basic；不得扩展 standard 对 DPtech 的可采集路径

## 文档

- 更新 `docs/profiles.md` DPtech standard 段（最终命令/回退/禁止项）
- PROGRESS.md / CHANGELOG.md

## 明确不做

- 不实现 DPtech standard 采集/解析
- 不实现 ADX standard（本轮只 LSW）
- 不引入 Netmiko / Nornir / ntc
- 不改 basic；不改 required=True
- 不破坏 meta_basic / meta_standard 机制

## 硬约束

- 只读 nmclaw；密钥仅 inventory `ssh_key`
- paramiko 内部属性：cast / type: ignore

## 验收

- [ ] PROBE_RESULTS + 必要 fixtures
- [ ] profiles.md DPtech 段与实机一致
- [ ] `collect.py --profile standard --device-id dev-05` 仍为未实现（exit 2）
- [ ] 推荐回归：`collect.py --profile standard --device-id dev-01` 与 `dev-02` exit 0
- [ ] PROGRESS / CHANGELOG 已更新

## 完成后给用户

- 可用/reject/回退对照摘要
- 建议进入首版实现的命令清单（仍全部 optional）
- 与 Huawei/H3C 差异要点（尤其 show 语法与日志格式）
