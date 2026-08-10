# Conventions — AI-OM-Platform

## 命名
- id：稳定内部标识（dev-xx 或 kebab-case），尽量不改
- hostname：与设备真实主机名一致
- vendor：Huawei / H3C / DPtech（大小写固定）
- device_type：全小写 → switch / firewall / loadbalancer / wlc
- role：全小写 → core / aggregation / border / access
- site：JYFWZX / LT
- tags：小写英文数组

## 目录结构（强制）
采用「日期优先 + 设备 id」：

```
raw/
  YYYY-MM-DD/
    <device-id>/
      <command>.txt
data/
  YYYY-MM-DD/
    <device-id>/
      <item>.json
    summary.json          # 可选，当天汇总
reports/
  YYYY-MM-DD/
    daily_inspection.md
    registration.xlsx
backups/
  YYYY-MM-DD/
    <device-id>.cfg
logs/
temp/
```

禁止使用管理 IP 或 hostname 作为目录名，禁止自行发明其他组织方式。

## 采集
- 只使用只读账号（nmclaw）
- SSH 私钥统一放在用户 ~/.ssh/ 目录，不同设备可能使用不同密钥，通过配置文件指定，禁止把私钥路径硬编码进代码
- 同时保存原始文本 + 结构化 JSON
- 必须处理分页、超时、重试
- 厂商差异通过 vendor 字段分发到对应解析逻辑
- 脚本必须可独立命令行运行，并返回明确成功/失败状态

## 基础巡检内容（basic profile）
- 设备身份：主机名、型号、软件版本、序列号、uptime
- 资源状态：CPU、内存使用率
- 接口概况：接口总数、up/down 数量、错误计数摘要
- 配置备份：当前运行配置
- 告警/日志摘要（设备支持时）
- 堆叠状态（如适用）
- 环境状态：电源、风扇、温度（如支持）

## 输出
- 结构化结果使用 JSON
- 时间格式：YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS

## 开发顺序
1. 选一台设备打通完整公共框架（连接、采集、落盘、基础解析）
2. 用同厂商第二台设备验证框架通用性
3. 完善该厂商解析插件
4. 再引入下一个厂商

## Git
- 不提交 raw/、data/、logs/、temp/、backups/ 运行时数据
- 重要变更同步更新 PROGRESS.md 与 CHANGELOG.md
