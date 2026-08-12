# Task: 设备级 SSH 密钥映射（inventory 为唯一来源）

## 目标

取消“全局私钥路径”作为主机制，改为每台设备在清单中显式声明密钥文件名。  
现有已验证设备一并补全；后续新增设备必须填写该字段。

## 约定

1. 在 `docs/device-inventory.json` 为每台设备增加字段：
   - `"ssh_key": "nmclaw_rsa"` 或 `"ssh_key": "nmclaw_ecdsa"`
   - 只写文件名，不写绝对路径
2. 密钥文件统一放在用户目录 `~/.ssh/` 下
3. 解析规则（固定）：
   - 使用 `~/.ssh/<ssh_key>`
   - 若设备缺少 `ssh_key`，采集直接失败并返回明确错误（退出码 2）
   - 不再把 `config/settings.yaml` 的 `private_key_path` 作为默认密钥来源
4. `config/settings.yaml` / `settings.example.yaml` 保留，但仅用于超时、重试、算法等会话参数；示例中的全局私钥说明改为“已弃用，改用 inventory.ssh_key”

## 必须完成

1. 修改 inventory 读取与密钥解析逻辑，按上述约定实现
2. 为已验证设备补全 `ssh_key`：
   - dev-02 → nmclaw_ecdsa
   - dev-08 → nmclaw_rsa
   - dev-01 → nmclaw_rsa
   - dev-14 → nmclaw_rsa
3. 更新 `docs/conventions.md`：明确新增设备必须填写 `ssh_key`
4. 更新 `config/settings.example.yaml` 注释，去掉“全局私钥为主”的表述
5. 用至少两台不同密钥的设备实机验证（如 dev-02 与 dev-01 或 dev-14）
6. 更新 PROGRESS.md 与 CHANGELOG.md

## 禁止

- 在代码中硬编码任何私钥路径
- 自动轮询多把密钥
- 改变现有采集命令、目录结构、退出码语义
- 引入新厂商或批量逻辑

## 验证标准

- 不设置 AION_SSH_KEY 时，仅靠 inventory 中的 ssh_key 即可成功采集
- 缺少 ssh_key 的设备应明确失败
- 原有 basic profile 采集结果与落盘行为保持不变
