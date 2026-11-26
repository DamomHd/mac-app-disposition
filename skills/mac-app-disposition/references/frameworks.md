# 框架适配与支持边界

| 类型 | 可识别证据 | 通用脚本范围 | 进一步处置 |
|---|---|---|---|
| Electron / Chromium 桌面应用 | `Electron Framework.framework`、Helper app、Resources/app 或 app.asar | `electron`：主应用及命名规则明确的 Helper；保留 ASAR 和业务资源 | 如业务代码写死旧路径或原身份，检查实际报错后使用源码重新打包；不要全量替换 |
| 原生 Cocoa / Swift / Objective-C | 主 Mach-O；未发现其他框架标记只表示 native-or-unknown | `generic-main-only`：主包身份和主可执行文件；对嵌套代码统一签名 | 检查授权、Keychain、协议、XPC、登录项等身份依赖 |
| Qt | Qt*.framework 或相关 dylib | 仅主包身份 | 检查插件路径、qt.conf、QtWebEngineProcess；用 Qt 打包工具生成一致布局 |
| Java / JVM | jar、libjvm、内置 Java runtime | 仅主包启动器身份 | 保留 JVM、classpath、模块和资源路径；需要时从 jpackage 配置重新生成 |
| Python / PyInstaller / py2app | Python.framework、libpython、打包运行时 | 仅主包启动器身份 | 保留归档、_internal、动态库；需要时从原打包配置重建 |
| Flutter | FlutterMacOS.framework | 仅主包身份 | 检查 App.framework、插件注册和配置；需要时从 Xcode Runner 重建 |
| .NET / Mono | libcoreclr、libhostfxr、Mono.framework | 仅主包身份 | 保留 runtimeconfig、deps、assembly 路径；需要时重新 publish |
| Tauri v1 / v2 | 主二进制 Tauri 标记、用户提供或可选打包配置；记录置信度 | `tauri`：主包身份、sidecar 名称/权限和资源路径保护、签名后保留项校验、配置/更新器审计 | 读取 [Tauri 适配](tauri.md)；需要编译身份一致时生成源码覆盖文件并重建 |
| 其他 WebView / 未知混合框架 | 标记可能不足，按事实记录 | 使用 generic-main-only；不要把“未识别”当作确定原生 | 检查嵌入资源、Updater 和各自打包器配置 |
| App Store / App Sandbox / App Groups | 收据、sandbox 权限、app groups、Keychain groups | 提供诊断，拒绝通用自动改包 | 原身份绑定功能需要专门适配；不得删除收据或声称临时签名保留授权 |
| XPC / Login Items / 特权 Helper | xpc、Library/LoginItems、SMPrivilegedExecutables 等 | 诊断；普通 XPC 如存在隐式身份绑定仍需验证；注册组件阻止自动改包 | 同步源码中的 designated requirements、登记信息和主/子组件关系 |
| 系统扩展 / DriverKit / 网络或安全组件 | systemextension、dext、受限 developer 权限 | 只读诊断与专门路线 | 使用相应开发签名、系统激活流程或管理端规则；不使用普通包重签模板 |
| DMG / PKG / CLI | 安装载体或独立可执行文件 | 不把安装包当作运行中的 app；当前改包脚本要求 `.app` | 定位安装结果；CLI 单独检查真实二进制、启动参数和服务配置 |

“通用处置”是统一调查、选择适配器、执行和验证的方法，不表示每类第三方二进制都有可用的身份替换补丁。

只改一个维度时只验证一个假设。显示名、包目录、可执行文件名、Bundle ID、签名 Team ID、签名要求、文件哈希和子组件都是不同身份维度；其中任意字段出现在日志里，都不足以说明规则使用了它。

对未知组件保持原有相对路径。源代码中写死路径、许可证、联网账号、更新和身份绑定功能不属于通用二进制改写的保证范围。
