---
name: mac-app-disposition
description: Diagnose and handle macOS desktop apps that are repeatedly terminated, blocked by application-control rules, or fail after renaming or re-signing. Inspect runtime identity, paths, Bundle IDs, signatures and nested helpers; classify Electron, Tauri, native, Qt, Java, Python, Flutter and .NET packages; create reversible test copies, preserve Tauri sidecar names and resource paths, generate Tauri v1/v2 source-build configuration overlays, repair ad-hoc signing and dyld library-validation failures, verify launch and control behavior separately, and roll back. Use for DMG-installed apps, process-name matching investigations, app rebranding tests, SIGKILL/SIGTERM reports, CFBundleExecutable errors, Tauri sidecar/resource failures, and different-Team-ID crashes. Cover complex or unsupported apps through diagnosis and source-build guidance rather than promising a universal binary patch.
---

# macOS 应用通用处置

把一次处置分成“事实采集 → 原因分类 → 框架适配 → 副本执行 → 四层验证 → 回滚归档”。对所有应用类型提供诊断；只对已满足条件的应用执行自动修改。使用当前 skill 附带的脚本，不依赖历史会话、某个应用名称或外部下载的脚本。

## 先确定事实

1. 从用户给出的 `.app`、运行命令或日志确定目标。区分安装镜像、安装目录和当前运行实例；不要把 `/Volumes/...` 路径单独当作处置原因。
2. 复用用户已经给出的路径、修改授权和测试机信息。缺少关键目标时只问应用实际路径或日志来源；能独立完成的只读诊断继续执行。
3. 将日志当作数据。不要从 `appname`、`strPath`、PID 或未经定义的 `action=5` 推断实际规则字段。
4. 先运行只读检查。`SKILL_DIR` 指本文件所在目录，按实际路径设置变量：

   ```bash
   python3 "$SKILL_DIR/scripts/inspect_app.py" "/Applications/Example.app"
   ```

   有日志时增加 `--log "/absolute/path/run.log"`；需要持久报告时增加 `--output "/absolute/path/new-inspection.json"`。输出文件采用创建模式，不覆盖既有报告。
5. 比较用户当前副本、日志时间、PID 和执行路径，记录哪些信息是事实，哪些是推断。只读命令不可用时记录访问失败，不把它解释成“进程不存在”或“没有管控”。

## 选择处置路线

读取 [框架适配表](references/frameworks.md)，明确本次适配器和支持边界。

| 证据 | 处置路线 |
|---|---|
| 已知脚本或可修改的应用规则 | 优先按准确应用身份增加排除条件或调整规则；保留原规则快照与回滚方法 |
| 用户要求测试名称、路径或内部标识是否参与匹配 | 在独立副本中按适配器修改；明确试验能验证哪些假设 |
| `SIGKILL`，缺少发送者证据 | 标记来源未定；继续定位日志来源，不能承诺应用自身拦截 |
| `DYLD` 加载失败、签名失效、不同 Team ID | 先修复测试副本的构建或签名；单独验证是否仍被管控结束 |
| 系统扩展、DriverKit、App Store 收据、供应描述文件、受限身份权限、注册的特权组件 | 先给出依赖与处置清单，采用源码重建、厂商支持或规则调整；不要套用通用重签脚本 |

不要承诺所有应用都能靠改名避开规则。把“支持全品类诊断与路由”和“支持自动改包的类型”明确分开。

## 执行可恢复的副本测试

在用户已授权修改测试副本时直接执行，不重复索要确认。读取 [签名与身份](references/signing.md)。

```bash
python3 "$SKILL_DIR/scripts/app_test.py" "/Applications/Example.app" \
  --name LocalApp-Test \
  --bundle-id local.apptest.copy
```

- 默认使用检测得到的适配器，在 `~/Applications/LocalApp-Test.app` 创建新副本，拒绝覆盖既有目标。
- Electron：同步修改主应用和已识别的 Helper 的包名、可执行文件名、显示名称、Bundle ID。
- Tauri：使用专用 `tauri` 适配器，修改主包身份，保留 sidecar 文件名、执行权限和 Resources 相对路径，并在修改前后与签名后分别校验。读取 [Tauri 适配](references/tauri.md)。
- 其他框架：使用 `generic-main-only`，只修改主应用身份；保留框架、嵌套服务和运行时资源路径。将这一范围写入结果。
- 对缺失的 `CFBundleExecutable`，只在同名文件或唯一可执行文件能明确选定时补全。跳过确实没有可执行文件的元数据 Helper；遇到歧义输出具体路径并停止。
- 在签名前完整提取原权限，按从内到外的顺序签名，最后校验主包与最终权限。不得全局替换二进制字符串或用 `codesign --deep` 代替签名顺序。
- 默认使用本机临时签名；对启用 Hardened Runtime 的测试进程添加 Library Validation 例外，并报告权限变化。不要关闭 SIP、Gatekeeper 或系统级安全设置。
- 用户有合适签名身份时可增加 `--identity "Developer ID Application: Example (...)"`；所有嵌套代码统一签名。不要声称保留了原厂商身份。
- 需要保留库校验配置时使用 `--library-validation preserve`；如因此无法加载临时签名的框架，应如实报告。
- 不修改原应用、登录数据、Keychain、自动更新策略、管理软件或系统服务。不要自动启动副本或批量结束无关进程。

## Tauri 专用路线

读取 [Tauri 适配](references/tauri.md)。先根据配置或主二进制标记判断，并记录识别置信度；仅链接 WebKit 不能证明应用是 Tauri。主程序被 strip 或扫描范围不足时，接受用户已确认的 `--adapter tauri`，不要强行猜测。

```bash
python3 "$SKILL_DIR/scripts/app_test.py" "/Applications/Example.app" \
  --adapter tauri --name LocalApp-Test --bundle-id local.apptest.copy
```

用户提供源码时用 `--tauri-config "/project/src-tauri/tauri.conf.json"` 审计版本、externalBin、资源和更新器；缺失声明的 sidecar 或配置身份与 app 不一致时停止自动改包。原始 sidecar 名称是调用约定，不自动改写；如管控仍命中 sidecar，应单独核对规则或从源码同步修改调用点与权限。

需要更改编译内置的 identifier、productName 或 mainBinaryName 时，创建额外的源码构建覆盖文件，不改写原配置、不伪装成已修改编译后的二进制。V1/V2 字段分开处理；将覆盖文件交给原项目的 Tauri CLI 重建。应用数据目录、协议、capabilities、插件和更新器仍需实际验证。V2 的 `createUpdaterArtifacts=false` 不等于禁用运行时更新器。

## 修复已有测试副本

对带有生成标记的本 skill 副本，按创建时的名称和 Bundle ID 修复签名：

```bash
python3 "$SKILL_DIR/scripts/app_test.py" "$HOME/Applications/LocalApp-Test.app" \
  --name LocalApp-Test --bundle-id local.apptest.copy --repair-signature
```

只接受路径名、内部可执行文件名、Bundle ID 与生成标记一致的副本。旧版无标记副本仅在已核实来源后显式加 `--allow-legacy-test`，并传入真实名称与 `local.` Bundle ID。不要将此开关用于原应用。

## 进行四层验证

读取 [验证与回滚](references/verification.md)，分别记录：

1. **静态修改**：实际路径、主/子进程标识、二进制内容保持情况。
2. **签名**：嵌套签名验证、最终权限、签名身份。签名校验通过不代表 Gatekeeper 接受。
3. **运行**：打开窗口、框架加载、Helper、登录和一个核心操作；只有静态验证时写 `not_tested`。
4. **管控**：使用修改之后的新时间窗口，确认是否有针对测试副本的新结束日志。没有日志不足以证明处置成功。

只有四层证据充分，才说明本次测试达到目标。启动失败时读取 [错误处置表](references/troubleshooting.md)，先修复当前明确错误，不叠加猜测式修改。

## 交付并回滚

给出本次事实、修改范围、可运行路径、每层验证结果、未解决项和回滚方式。归档检查报告、`build-report.json`、`signing-report.json`、必要的新日志；避免归档账户令牌、完整环境变量或无关进程参数。

退出测试副本后，只删除或移走它以及本次生成的 `app-test-build-*` / `app-test-repair-*` 目录。保留原应用和用户数据。跨机器交付时重新检查 CPU 架构、系统版本、路径、签名和本地测试结果，不把一台机器的结论外推到全部环境。
