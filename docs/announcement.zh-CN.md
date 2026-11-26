# 开源发布文案

项目：https://github.com/DamomHd/mac-app-disposition

## 简短介绍

开源了 mac-app-disposition：把 macOS 应用的终止诊断、身份调整和签名修复做成了 Codex Skill。支持 Electron/Tauri 专用适配、可回滚的副本测试，以及 sidecar、资源和签名校验。22 项回归测试通过，附带真实 Tauri 最小样本。MIT 开源，欢迎补充框架和跨架构测试。

## 技术社区版

遇到过这些情况吗：Mac 应用被结束，日志只留下一个 PID；改了外层 .app 名称，问题仍然存在；调整内部名称后，又碰到 Helper 找不到或 different Team IDs？

我把这类问题的处理流程整理成了 mac-app-disposition，一个 Codex Skill + Python 工具集。

它会先检查应用身份、路径、签名和日志，再按 Electron、Tauri 或通用主包结构生成测试副本。Electron 会同步处理已识别的 Helper；Tauri 会保留 sidecar 名称与资源路径，并提供 v1/v2 源码配置覆盖文件。修改后分别验证结构、签名、运行和管控观察，保留原应用以便回滚。

目前 22 项回归测试通过，真实 Tauri 2.11.5 样本的资源读取与 sidecar 启动也完成了验证。完整 GUI 初始化仍有未解决的中止问题，所以发布状态明确标为 experimental，不宣称通用兼容或保证规避所有规则。

项目采用 MIT License。欢迎提交可复现问题、Apple Silicon 结果及新的框架适配。

https://github.com/DamomHd/mac-app-disposition

## English short post

Open-sourced mac-app-disposition: a Codex skill + Python toolkit for macOS app diagnostics, reversible test-copy rebranding, and signing repair. Includes Electron/Tauri adapters, sidecar/resource preservation, 22 regression tests, and a real Tauri fixture. Experimental, MIT licensed. Contributions and cross-architecture results welcome.

https://github.com/DamomHd/mac-app-disposition

## 发布定位

- About：macOS app diagnostics, reversible test-copy rebranding & signing repair. Codex skill with Electron/Tauri adapters.
- Topics：macos、codex、agent-skills、tauri、electron、code-signing、python、developer-tools。
- 不使用“不可 kill”“万能防检测”“全应用兼容”等未经验证的宣传表述。
