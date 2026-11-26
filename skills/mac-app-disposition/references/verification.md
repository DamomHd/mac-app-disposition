# 验证、交付与回滚

## 构建后的人工验证

1. 在 Finder 或用户终端关闭旧副本，避免观察错误实例；不自动批量 kill 进程。
2. 打开本次报告中的精确路径：`open -n "/absolute/path/LocalApp-Test.app"`。
3. 检查窗口、Helper、一个核心操作，以及使用到的登录或插件功能。对尚未验证的功能逐项写明。
4. 对比启动后的时间、PID、执行路径和新日志。不用旧 PID 或旧的 `/Volumes` 路径作结论。
5. 核对是否仍有针对该副本的结束日志；同时记录观察时长与触发动作。没有日志但应用未启动，不算成功。

## 结果模板

```text
目标应用与版本：
原路径 / 测试副本路径：
系统版本 / CPU 架构：
已确认的原因与证据：
尚未确认的规则字段：
适配器与修改范围：
签名身份与权限变化：
静态结构：passed / failed / not_tested
签名与权限：passed / failed / not_tested
实际启动与核心操作：passed / failed / not_tested
应用管控观察：passed / failed / not_tested
观察时间窗口与触发动作：
遗留问题与下一步：
原应用保留情况与回滚方法：
```

把程序输出中的 `build-report.json`、`signing-report.json` 和失败时的 `error-diagnostic.txt` 与本次结果对应保存。不要把签名通过写成“所有问题已解决”。

## 回滚

退出测试副本，用 Finder 将精确的生成副本移到废纸篓。仅清理本次报告明确列出的构建或签名修复目录。不要删除同一父目录中的其他测试、原应用、用户配置、Keychain 项或缓存。

若本次操作确实调整了用户自己的规则，恢复该规则的操作前快照并验证。对用户未授权修改的管理规则，不执行变更。

## 开发与维护验证

运行 `python3 scripts/test_app_tools.py` 验证缺失字段、元数据 Helper、歧义诊断、框架检测、日志分流和原副本保护。运行 `python3 scripts/test_app_tools.py --macos-smoke` 在有 Xcode Command Line Tools 的 Mac 上编译最小应用/Framework，并实际验证重签和动态库执行。增加 Tauri 适配时运行 `python3 scripts/test_tauri_support.py` 并按 [Tauri 适配](tauri.md) 验证真实样本的 sidecar 和资源解析。

模拟结构测试、真实最小程序测试、目标第三方应用测试分别记录；不得相互替代。新框架适配器必须增加对应真实样本验证，不得只因为结构相似就标为完整支持。
