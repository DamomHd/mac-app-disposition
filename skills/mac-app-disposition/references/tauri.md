# Tauri v1 / v2 专用适配

## 识别与检查

运行 `inspect_app.py APP --tauri-config SOURCE_CONFIG`（源码配置可选）。优先使用明确配置证据；从主程序的 Rust 符号、前端桥接、协议或插件标记推断时记录 medium 置信度。标记扫描最多读取主二进制前 64 MiB，并报告是否截断。生产程序经过 strip、不同 Tauri 版本或自定义打包时，识别可能不足；使用用户确认的 `--adapter tauri`。

不要仅从 WebKit、Rust、Info.plist 或目录名认定 Tauri。不要要求已安装应用一定携带 tauri.conf.json；正常配置可能已经编译进程序。

## 安装包副本路线

```bash
python3 "$SKILL_DIR/scripts/app_test.py" "/Applications/Example.app" \
  --adapter tauri --name LocalApp-Test --bundle-id local.apptest.copy
```

可选追加 `--tauri-config "/project/src-tauri/tauri.conf.json"`。该参数只读取与核对配置，不将其写入编译后的程序。

| 对象 | 处理 |
|---|---|
| 外层 .app、主可执行文件、CFBundle 字段 | 按测试名称和标识同步修改 |
| Contents/MacOS 内其他可执行文件 | 记录为 sidecar 候选，保持文件名和执行权限，参与适当的签名处理 |
| 声明的 externalBin | 核对打包后的 basename 位于 Contents/MacOS；缺失时停止，不猜测重命名或补文件 |
| Contents/Resources | 保留文件路径、普通资源内容与执行权限；记录并比较哈希 |
| 嵌入的 Mach-O sidecar / 动态库 | 签名前比较原文件哈希；签名后允许签名数据变化，但核对路径、类型和执行权限 |
| 编译配置、数据目录身份、capabilities、协议、前端代码 | 不做字节替换；明确标记未修改 |
| 更新器公钥和 endpoints | 不改写、不提取私钥、不制造或发布更新包 |

Tauri 的标准资源目录在主可执行文件目录的 `../Resources`，shell sidecar 按主可执行文件目录定位指定文件名。保持目录层级与 sidecar 名称，避免修改调用约定。自定义路径或应用自有解析逻辑必须实测。

构建报告中的 `tauri_preservation` 区分静态保留验证、实际 sidecar 调用与资源读取；不能把哈希检查通过写成运行通过。修复带 Tauri 标记副本的签名时也重复保留项检查。

## 源码构建路线

运行下列命令生成额外覆盖文件，保留原配置不变，且拒绝覆盖已有输出：

```bash
python3 "$SKILL_DIR/scripts/tauri_support.py" "/project/src-tauri/tauri.conf.json" \
  --output "/project/src-tauri/tauri.local-test.conf.json" \
  --name LocalApp-Test --bundle-id local.apptest.copy
```

在项目目录使用项目已有的 Tauri CLI：

```bash
cargo tauri build --config "/project/src-tauri/tauri.local-test.conf.json" --bundles app
```

按项目实际的 npm、pnpm 或 cargo 命令执行；不要额外安装 CLI 或修改依赖版本来凑齐步骤。读清 beforeBuildCommand 等项目构建动作后再执行。

| 版本 | 覆盖字段 | 更新器处理 |
|---|---|---|
| v1 | package.productName、tauri.bundle.identifier | 在新测试构建配置中设置 tauri.updater.active=false；不改原配置 |
| v2 | productName、identifier、mainBinaryName | 设置 bundle.createUpdaterArtifacts=false；这仅控制构建产物，运行时 updater 插件仍需项目显式处理 |

覆盖文件保留原项目的 externalBin、resources、权限和插件配置。侧边二进制在源码目录可能带目标架构后缀，打包后按实际 basename 检查。不要把源码带 triple 的文件名直接当成运行时 sidecar 名。

配置审计支持严格 JSON；Python 3.11+ 可读取 TOML。JSON5 注释配置需要原 Tauri CLI 或先导出 JSON，不使用正则删注释。平台覆盖、CLI 覆盖及环境配置可能影响最终结果，必须与实际构建产物再核对。

改 Info.plist 不能改变已编译的 Tauri identifier。需要测试数据隔离、插件身份或更新逻辑时，优先走源码构建，并分别验证协议、登录、数据目录和核心业务。

## 验证

运行 `python3 scripts/test_tauri_support.py`，再运行通用回归。实际样本应至少验证：自动或手动选择 tauri 适配器、主程序重命名后可执行、原 sidecar 可启动、资源可读取、签名可验证、源码覆盖字段符合版本。

完整 GUI 初始化、无 GUI 的 Tauri 路径解析测试、模拟包结构测试是不同层级。如果窗口服务或执行沙箱阻止 GUI 初始化，报告这一限制，不将 CLI 验证视为 GUI 通过。

附带 `assets/tauri-smoke/` 的真实 Tauri 2.11.5 最小样本源码、锁文件、资源和 sidecar。仅在明确需要真实样本验证且已有 Rust 与依赖缓存时运行：

```bash
sh "$SKILL_DIR/assets/tauri-smoke/build-fixture.sh"
```

此脚本使用 `cargo build --offline --locked`，不下载依赖。构建后用 app_test.py 生成独立副本，再运行该副本的主入口并传入 `--verify-without-runtime`。该参数只用于附带样本，不应套用到任意第三方 Tauri 应用。

已于 2026-11-26 在 macOS 15.7.9 / x86_64 完成真实样本的自动识别、主程序改名、sidecar 签名顺序、资源内容保护、签名修复，以及 Tauri 自身 resource_dir 解析和 sidecar 实际启动验证。完整 Tauri/Wry 入口收到 SIGABRT，未进入 setup，原因未确定；GUI 初始化仍标记为未通过。Tauri v1 目前验证到配置覆盖生成与结构回归，不宣称通过了真实 v1 GUI 测试。

## 官方依据

- [Tauri macOS Application Bundle](https://v2.tauri.app/distribute/macos-application-bundle/)
- [Tauri Sidecar](https://v2.tauri.app/develop/sidecar/)
- [Tauri shell sidecar path implementation](https://docs.rs/tauri-plugin-shell/latest/src/tauri_plugin_shell/process/mod.rs.html)
- [Tauri resource_dir](https://docs.rs/tauri-utils/latest/tauri_utils/platform/fn.resource_dir.html)
- [Tauri configuration extensions](https://v2.tauri.app/develop/configuration-files/)
- [Tauri v1 configuration](https://v1.tauri.app/v1/api/config/)
- [Tauri v2 updater](https://v2.tauri.app/plugin/updater/)

机制核对日期：2026-11-26。源码构建功能以对应项目锁定的 Tauri 版本为准。
