# 开源发布文案

项目：https://github.com/DamomHd/mac-app-disposition

## 简短介绍

Mac 上有些应用正在正常使用，却会被某些系统软件监控识别后强制 kill。为解决这个持续打断使用的问题，我开源了 mac-app-disposition：通过调整应用身份，测试能否避开相应规则，并处理改名后的 Helper、签名、Tauri sidecar 与资源问题。支持可回滚副本，MIT 开源。

## 可选标题

- 应用总被某些系统软件强制 kill？我把处置流程做成了一个 Skill
- 改 .app 名称没用之后，我做了一个 macOS 应用身份适配工具
- 从避免应用被强制结束，到 Electron / Tauri 的可回滚适配

## 技术社区版

我遇到了一个很具体的问题：Mac 上的应用正在正常使用，却会被某些系统软件反复强制 kill。

这些软件会监控正在运行的应用，命中规则后按 PID 结束进程。正常工作不断被打断，日志里可能只剩下一行 kill pid。

我想解决的就是这件事：调整规则可能识别的应用身份，让需要使用的应用避免持续被匹配和结束。

一开始试着改外层 .app 名称，发现不够。内部还有主可执行文件名、路径、Bundle ID 和 Helper。继续修改，又遇到了 Helper 找不到、签名失效、different Team IDs。Tauri 还得照顾固定名称的 sidecar、资源目录和编译配置。

所以我把这一整套处置沉淀成了 mac-app-disposition，一个 Codex Skill + Python 工具集。

它会先检查应用身份、路径、签名和日志，再按 Electron、Tauri 或通用主包结构生成测试副本。Electron 会同步处理已识别的 Helper；Tauri 会保留 sidecar 名称与资源路径，并提供 v1/v2 源码配置覆盖文件。修改后分别验证结构、签名、运行和管控观察，保留原应用以便回滚。

目前 22 项核心回归测试通过，真实 Tauri 2.11.5 样本的资源读取与 sidecar 启动也完成了验证。实际能否避开识别取决于匹配规则；完整 GUI 初始化仍有未解决的中止问题，当前状态为 experimental。

项目采用 MIT License。欢迎提交可复现问题、Apple Silicon 结果及新的框架适配。

https://github.com/DamomHd/mac-app-disposition

## English short post

Some system utilities monitor macOS apps and forcibly kill matching processes. I built mac-app-disposition to test app-identity changes that may avoid those repeated terminations, while handling Electron helpers, Tauri sidecars/resources and signing failures. Reversible test copies, 22 core regression tests, MIT licensed. Effectiveness depends on the matching rule; experimental.

https://github.com/DamomHd/mac-app-disposition

## 发布定位

- About：Help macOS apps avoid rule-based forced termination through app-identity adaptation. Codex skill for Electron/Tauri.
- Topics：macos、codex、agent-skills、tauri、electron、code-signing、python、developer-tools。
- 不使用“不可 kill”“万能防检测”“全应用兼容”等未经验证的宣传表述。
