# Windows 漏窗恢复协调器（代码已合并，尚未部署）

本文描述已合入 main 的漏窗串行恢复代码与测试（`78b48d7`，PR #62）。
协调器没有注册到任务计划程序。现场没有指向 `scripts/run_recovery_check.ps1` 的任务。
四个日批的名称、时刻（02:30 / 03:30 / 04:00 / 04:15）、时限和 `StartWhenAvailable` 都没有改。
`config/recovery.yaml` 不存在，也没有被批准。仓库里只有未批准的 `config/recovery.example.yaml`。

2026-10-19 的部署前只读预检结论是 `READY_FOR_OPERATOR_DECISION`。
现有配置和设备清单里没有可安全推荐的办公网探测锚点。
负责人尚未批准 host、port、timeout，以及失败时是否允许备用目标。
该预检不是部署批准。LAN-121 仍未完成最终验收。

`StartWhenAvailable` 开着，不等于四个独立任务会按依赖顺序自动补跑，也不是本协调器。
2026-10-15 的 standard、日报、登记没有被补上。16:46 与 2026-10-16 00:23，
`NumberOfMissedRuns` 仍为 1。任务计划程序操作日志当时关闭，没有事件证明引擎因某一确定原因跳过。
不要把空的 `EndBoundary` 写成已经证实的跳过原因。
2026-09-25、2026-09-26、2026-10-08 有多个日批同一秒启动，日报和索引的顺序是错的。
那几次启动早于 pipeline 锁。现在的包装抢不到锁就退出码 3，不会排队按顺序补跑。
不要为了让补跑生效而给四个日批加 `EndBoundary`。

这不是 `READY_FOR_PRODUCTION`。main 上的阅读器修改不证明现网 dev-05 的分页遗漏已经消失，
也不关闭 LAN-121。不回补 2026-10-15 已经落盘的 basic 产物，也不补造该日缺失的 standard、
日报、登记或索引。修改本文不是授权：不得据此注册恢复任务、修改任务计划程序、手动补采，
或回填 2026-10-15。

## 两把锁

锁在程序根，不在数据根。冲突路径因此不必先启动 Python，也不必先解析数据根。

| 文件 | 谁拿 | 作用 |
| --- | --- | --- |
| `temp/recovery/pipeline.lock` | 四个日批包装，以及协调器真正跑某一段时 | 全链路同一时刻只进一个阶段 |
| `temp/recovery/coordinator.lock` | 协调器整段检查或 `--watch` | 同一时刻只允许一个协调器编排 |

实现是 Windows `CreateFileW` 独占打开（不共享），句柄可继承。不是写着 PID 和时间的普通文件，
也不在持有四小时后抢锁。旁边的 `*.note.json` 只记诊断，获取锁时不读它。遗留句柄、PID 重用、
异常退出都保持 fail-closed：打不开就停，不偷锁。

父 PowerShell 退出后，已经继承该句柄的采集子进程仍持有锁，直到该子进程结束。内核在最后一个
句柄关闭时释放。协调器在进程内跑阶段脚本，不调用四个包装脚本，避免父子再抢同一把锁。它先拿到
pipeline 锁，再重读当天产物：已经完成就跳过，含糊就停止。

周清理和驾驶舱启动脚本不拿这两把锁。

## 退出码

协调器：

| 码 | 含义 |
| --- | --- |
| 0 | 本轮没有要做的事：还没到点，或当天四段都已完成 |
| 1 | 不作为协调器自己的结果。采集批次 exit 1 且计数一致时，协调器把它当成已完成 |
| 2 | 用法错误 |
| 3 | 锁被占用而跳过，或开放 `start` 属于正持锁运行的活跃阶段（`stage_running`）。不是阶段失败，也不是完成。稍后的检查可以再试 |
| 4 | fail-closed：锁错误、跨本地午夜、探测未批准或失败、产物含糊（含阶段日志存在但读不出来的 `log_unreadable`）、跑完仍不完整、检查预算耗尽但当天仍有阶段未完成（`checks_exhausted`）、阶段输出日志无法落盘（`stage_log_open_error`） |

四个包装仍回传原来的 0 / 1 / 2。新增的 3 是 pipeline 忙，4 是打不开锁。3 和 4 都写在正常
`start` 行之前，日志里是 `skip=lock`，不会看起来像阶段已经开始。

## 状态机

每次检查都重读采集机本地今天的产物，不复用上一次的快照。业务日在进入时冻结。检查过程中本地
日期变了就停，退出码 4，原因 `date_changed`。协调器在拿到 pipeline 锁之后、写 `start` 行与
执行阶段命令之前，还会再验一次本地日期：探测或锁等待跨过午夜时，不写任何标记，也不启动阶段。

未到原计划时刻的阶段不启动：basic 02:30、standard 03:30、report 04:00、registration 04:15。
顺序仍是 Basic、Standard、日报、登记加索引。

采集（basic / standard）：

- 完整批次可以带单台失败。恰好一对 start 与 exit，summary 的 profile、`mode=all`、日期和计数
  与 exit 一致：exit 0 且 `failed=0`，或 exit 1 且 `failed>0`（例如 21/22），都算完成，不再 SSH。
- 没有包装日志、但 summary 自洽，也算完成。
- 有 start 没有 exit 时先看 pipeline 锁：锁被别的进程持有，说明这个开放 start 属于正由活跃
  日批运行着的阶段，退出码 3（`stage_running`），睡一个间隔后重读，等它写出 exit；锁空闲的
  开放 start 是孤立现场，含糊停止，退出码 4（`start_without_exit`）。有 meta 没有 summary、
  出现第二次 start、summary 与日志矛盾：含糊，停止。不自动再跑会覆盖当天 `raw/` 与 `data/`
  的全量采集。
- 阶段日志文件存在但读不出来（被别的句柄独占或编码损坏）同样含糊（`log_unreadable`），不当作
  「没有日志」处理：即使旧 summary 自洽，也不能据此把该阶段判成完成。采集、日报、登记一律如此。

日报：

- 两段采集都完成之后才看日报。包装 exit 0 不够。
- `analysis.json` 与 `daily_inspection.html` 都要在。两个 profile 的 `present` 为真、
  `incomplete` 为假，`finished_at` 等于对应 summary，生成时间不早于两份 summary。
- 日志里没有未闭合的 start，并且此前已经收尾的 start 少于两次时，允许修一次。修完再分类。
  仍不完整则停，原因 `not_complete_after_run`，不进入登记。
- 已经有两次 start 而产物仍旧，视为含糊（`duplicate_start`），不再修。

登记与索引：

- 日报完成之后才看。不把 exit 0 当成完成。
- `registration.xlsx` 不早于 `analysis.json`。`day_index` 里 analysis、html、xlsx 三列都为有，
  `rebuilt_at` 不早于日报生成时间，八个 profile 计数与两份 summary 一致。
- 读不了索引视为含糊。修复次数与日报相同：最多一次，修完再分类，仍不对就停。

四段都完成之后，后续检查是 no-op，退出码 0，不再采集，也不再改写报告和索引。

`--watch` 默认每 300 秒重读一次，最多 72 次（约 6 小时，覆盖 00:00 启动经过 02:30 / 03:30 /
04:00 / 04:15 四个时刻的全部等待与执行，并留出锁重试余量）。这一整段持有 coordinator 锁。
还没到点就睡到到点或间隔，两者取较短。pipeline 忙则睡一个间隔再读；开放 `start` 属于活跃
阶段（`stage_running`）时同样睡一个间隔再读。

次数用尽时绝不把未完成冒充成功：最后一次仍是 pipeline 锁冲突则退出码 3、原因
`retries_exhausted`（日志带 stage），下次再启动协调器仍可补齐；仍有阶段未完成或未到点则
退出码 4、原因 `checks_exhausted`，日志带 `pending_until`。预算的最后一次检查不睡向目标
再退出，任何睡到点之后必有下一次状态检查。跨本地午夜立即停止（`date_changed`）。
单次检查遇到 pipeline 忙立刻退出码 3。

恢复只处理进入时的本地今天。阶段命令沿用各脚本的当天默认行为，不传历史日期，也不传重建全部
历史索引的开关。不回补 2026-10-15。

## 恢复阶段输出日志

四个包装把阶段 Python 的 stdout/stderr（`python -u ... 2>&1`）追加进日批日志，而日批日志同时
是状态机解析 `start` / `exit` 标记的日志。恢复路径不把未经规范化的原始阶段输出混进这份标记日志：
协调器在进程内跑阶段脚本时，把 `sys.stdout` 与 `sys.stderr` 指到独立的
`logs/recovery-{stage}-{day}.log`，内容是 `recovery begin stage=... day=...` 行、该段的
stdout 与 stderr、`recovery end stage=... exit=N` 行；协调日志里的 `stage_output` 行把阶段输出
与协调器执行记录关联。跨 fd 的裸输出（`os.write(1, ...)`）不采集；退出码与异常原样传递。

输出日志打不开时（`stage_log_open_error`，退出码 4）不跑该阶段、也不写 `start` 行，阶段保持
not_started，稍后可重试。收尾写失败只记 `stage_log_error`，不吞异常、不改退出码；完成与否始终
由产物分类判定，日志问题不会把未完成阶段判成完成。

## 为什么采集不能自动重跑，日报和登记可以修一次

采集全量会重写当天 `raw/` 与 `data/`。日志里出现第二次采集 start 时，看不出第一次是否写到一半，
所以一律含糊，不自动重跑。

日报和登记只写报告与派生索引。前一次 start 已经有 exit，并且还没有第二次 start 时，产物仍旧
可以再生成一次。跑完仍不对就停，不把下一段当成可以开始。

## 探测

模板是 `config/recovery.example.yaml`：`approved: false`，`targets` 为空。
`config/recovery.yaml` 在 `.gitignore` 里。该文件当前不存在，本文也不创建它。
在负责人另行批准目标，并且操作者写成该文件、把 `approved` 设为 true 之前，
协调器拒绝启动任何阶段，原因 `probe_unconfigured`，并且不调用探测函数。未到点的等待和已经完成
的 no-op 不探测。非法 YAML 或端口是 `probe_config_invalid`，退出码 4。

`allow_fallback` 默认 false，只探列表里的第一个目标。仓库里不写猜测的办公网地址、网关或设备。
测试用注入的探测函数，不打生产网络。

## 部署（尚未执行；本文不授权）

下列步骤是以后若负责人另行批准时要核对的记录，不是现在要做的事。
本文不注册任务，不创建 `config/recovery.yaml`，不改四个日批，不回填 2026-10-15。
2026-10-19 的预检没有可安全推荐的探测候选。不要从设备管理地址猜测主机或端口。

1. 负责人先书面批准稳定的办公网主机、端口、超时，以及第一个目标失败时是否允许备用
   （`allow_fallback`）。批准之后才写入 `config/recovery.yaml`，并把 `approved` 设为 true。
   不要提交该文件。
2. 为同一采集账户注册一条交互式登录任务，`MultipleInstances=IgnoreNew`。动作只跑
   `scripts/run_recovery_check.ps1`。有界轮询在脚本里。不要再加第二个重复触发，不要加 `EndBoundary`。
3. 不要给四个日批打开补跑。不要改它们的名称、时刻、时限或 `StartWhenAvailable`。
4. 这条登录任务不是第五个日批。周清理和驾驶舱仍不在这条链上。

本文不注册、不启动、不修改任何生产任务。

## 回滚

- 若曾经注册过恢复任务，注销该任务。不要删四个日批，也不要改它们的时刻或 `StartWhenAvailable`。
- 从四个包装脚本去掉对 pipeline 锁的调用，使它们回到加锁之前的行为。
- 不要删除 2026-10-15 的 basic 产物。

## 尚需现场确认

- 探测用哪一台稳定主机、哪一个端口、超时多少，以及失败时是否允许备用目标。
  2026-10-19 的只读预检没有可安全推荐的候选。这些值都还没有批准。
- 登录任务的注册窗口。本文不注册、不触发。
- 若上线后要回滚，从四个包装撤锁的维护窗口。
- 上述任何一项都不是本文已经授予的权限。
