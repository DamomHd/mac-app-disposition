# mac-app-disposition

**为避免 macOS 应用被某些系统软件监控识别后强制 kill，提供应用身份调整、测试与签名修复能力。**

A Codex skill for adapting macOS app identities to help avoid rule-based forced termination by system or management software.

[English](README.en.md) · [Skill](skills/mac-app-disposition/SKILL.md) · [Tauri 适配](skills/mac-app-disposition/references/tauri.md) · [发布说明](CHANGELOG.md)

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-macOS-black.svg)](#支持范围)
[![Status](https://img.shields.io/badge/status-experimental-orange.svg)](#验证状态)

## 为什么做这个项目

起因很具体：应用正在正常使用，却被某些系统软件反复强制结束。

这类软件会监控正在运行的应用，匹配相应规则，再拿到 PID 结束进程。日志可能只留下一行：

```text
kill pid:12345,name:Example.app
```

这个项目的目标，就是**通过调整应用身份，避免应用持续被这类规则识别后强制 kill，让正常使用不再被反复打断**。

最初的尝试是修改外层 `.app` 名称，但这并不总是有效。应用运行时还有主可执行文件名、实际路径、Bundle ID、Helper 等身份信息；具体哪一项被用于匹配，需要根据证据判断。

继续调整内部身份，又会遇到另一串问题：Helper 名称对不上、签名失效、动态库因 Team ID 校验而无法加载；Tauri 还有 sidecar、资源路径和编译内置配置要处理。

于是，把这套从“避免被强制结束”出发、一路处理到“修改后的应用仍能运行”的流程，沉淀成了这个 Skill。它会保留原应用，在独立副本中完成身份调整、依赖保护、重新签名和验证，方便反复测试与回滚。

## 它怎样处理

1. **先确认事实**：检查应用身份、主/子进程路径、签名、权限和日志。
2. **按框架适配**：区分 Electron、Tauri 和其他打包结构。
3. **在副本中操作**：同步调整名称、可执行文件和 Bundle ID，保留原应用。
4. **处理签名故障**：按组件关系签名，校验最终权限与动态库加载配置。
5. **分层验证**：分别记录结构、签名、实际运行和管控观察结果。

实际能否避开识别，取决于对方的匹配机制。这个工具调整的是规则可能匹配的应用身份；应用自身无法拦截已经送达的 SIGKILL，也没有一种改名方式能保证适用于所有监控或管控软件。

## 支持范围

| 类型 | 已提供的适配 |
|---|---|
| Electron | 主包和已识别 Helper 的名称、可执行文件及 Bundle ID 同步调整 |
| Tauri v1 / v2 | 专用适配器；保护 sidecar 名称、执行权限和资源路径；源码配置覆盖文件生成 |
| 原生、Qt、Java、Python、Flutter、.NET | 统一检查和主包适配；保留运行时与未知组件路径 |
| App Store、受限身份权限、注册服务、系统扩展等 | 检出依赖与限制，转入源码重建、厂商支持或规则调整路线 |

“通用”指统一诊断与选择处置路线。复杂组件不会被静默套用通用改包模板。详见 [框架适配表](skills/mac-app-disposition/references/frameworks.md)。

## 安装为 Codex Skill

要求：Git、Python 3.9+。执行应用修改和签名需要 macOS 自带的 `codesign`、`ditto`、`file`；TOML 配置审计需要 Python 3.11+。

```bash
git clone https://github.com/DamomHd/mac-app-disposition.git
cd mac-app-disposition
python3 scripts/install_skill.py
```

默认安装到 `${CODEX_HOME:-~/.codex}/skills/mac-app-disposition`。已有目录时拒绝覆盖；更新需显式执行 `python3 scripts/install_skill.py --update`，安装器会先保留旧版备份。

随后向支持该技能目录的 Codex 环境提出：

> `/Applications/Example.app` 被某些系统软件反复 kill。用 `$mac-app-disposition` 检查它的运行身份，生成适用的身份调整副本，修复签名并验证是否仍被结束。

其他兼容 Agent 可直接读取 [SKILL.md](skills/mac-app-disposition/SKILL.md)。

## 直接使用脚本

### 只读检查

```bash
python3 skills/mac-app-disposition/scripts/inspect_app.py "/Applications/Example.app"
```

有日志时增加 `--log "/path/to/run.log"`。报告会区分应用崩溃、dyld/签名故障、外部结束日志和来源未确定的 SIGKILL。

### 创建测试副本

```bash
python3 skills/mac-app-disposition/scripts/app_test.py "/Applications/Example.app" \
  --name LocalApp-Test --bundle-id local.apptest.copy
```

默认创建 `~/Applications/LocalApp-Test.app`，拒绝覆盖现有目标。原安装目录和用户数据不作修改。运行结束的 `DONE` 只表示构建和静态校验完成，实际启动仍需测试。

脚本默认使用临时签名。对启用 Hardened Runtime 的测试进程，会添加 Library Validation 例外，以处理无厂商 Team ID 的框架加载；这会降低**该测试副本**的库加载约束。可用 `--identity "你的签名身份"` 使用已有合适证书，或用 `--library-validation preserve` 保留原配置。工具不修改 SIP 或系统级安全设置。

### Tauri 专用适配

```bash
python3 skills/mac-app-disposition/scripts/app_test.py "/Applications/Example.app" \
  --adapter tauri --name LocalApp-Test --bundle-id local.apptest.copy
```

可增加 `--tauri-config "/project/src-tauri/tauri.conf.json"`，审计版本、声明的 sidecar 和更新器配置。sidecar 缺失或源码配置身份与应用不符时，会停止自动修改。

Tauri 的编译内置配置不会因修改 `Info.plist` 自动改变。需要同步运行时身份时，生成源码构建覆盖文件：

```bash
python3 skills/mac-app-disposition/scripts/tauri_support.py "/project/src-tauri/tauri.conf.json" \
  --output "/project/src-tauri/tauri.local-test.conf.json" \
  --name LocalApp-Test --bundle-id local.apptest.copy
```

再用项目已有的 Tauri CLI 重建。v2 的 `createUpdaterArtifacts=false` 只控制构建产物，**不代表运行时更新器被禁用**。详见 [Tauri 文档](skills/mac-app-disposition/references/tauri.md)。

### 修复已有副本签名

```bash
python3 skills/mac-app-disposition/scripts/app_test.py "$HOME/Applications/LocalApp-Test.app" \
  --name LocalApp-Test --bundle-id local.apptest.copy --repair-signature
```

修复前核对生成标记和身份，拒绝把原应用作为测试副本处理。退出测试副本后，用 Finder 删除或移走它即可回滚；保留原应用和用户配置。

## 验证状态

| 层级 | 当前记录 |
|---|---|
| 回归测试 | 22 项通过：9 项通用 + 13 项 Tauri |
| 原生及 Electron 结构样本 | 真实编译、签名、动态库加载和 Helper 验证通过；不是完整生产 Electron 应用 |
| 真实 Tauri 2.11.5 | 自动识别、主程序改名、签名修复、Tauri resource_dir 读取及 sidecar 启动验证通过 |
| Tauri GUI / Wry | 完整入口测试收到 SIGABRT，原因未确定，尚未验证通过 |
| Tauri v1 | 已验证配置覆盖生成和结构逻辑，未完成真实 v1 GUI 测试 |
| 已测环境 | macOS 15.7.9 / x86_64；其他系统与 Apple Silicon 需要补充实测 |

副本不等于完整的数据隔离环境。登录、Keychain、协议、插件、更新和应用自有身份绑定，都需要按目标应用验证。

## 运行测试

标准库回归：

```bash
python3 -m unittest discover -s skills/mac-app-disposition/scripts -p 'test_*.py'
```

有 Xcode Command Line Tools 的 Mac 可执行真实签名测试：

```bash
python3 skills/mac-app-disposition/scripts/test_app_tools.py --macos-smoke
```

附带 [真实 Tauri 最小样本源码](skills/mac-app-disposition/assets/tauri-smoke)，可在已有 Rust 与依赖缓存时离线构建。测试没有把静态检查通过等同于 GUI 或业务功能通过。

## 项目结构

| 路径 | 内容 |
|---|---|
| `skills/mac-app-disposition/SKILL.md` | Agent 执行流程与能力边界 |
| `skills/mac-app-disposition/scripts/` | 检查、适配、签名修复、配置覆盖与测试 |
| `skills/mac-app-disposition/references/` | 框架、签名、Tauri、故障与验证说明 |
| `skills/mac-app-disposition/assets/tauri-smoke/` | 可复现的真实 Tauri 样本源码 |
| `docs/announcement.zh-CN.md` | 开源介绍和可复用宣发文案 |

## 参与贡献

欢迎提交真实框架样本、Apple Silicon 测试结果和能复现的故障。请提供系统、架构、应用框架、命令、错误和预期行为，并移除账户令牌及个人路径。详见 [贡献说明](CONTRIBUTING.md)。

MIT License · [DamomHd](https://github.com/DamomHd)
