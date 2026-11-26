# 错误处置表

| 可观察证据 | 可得结论 | 下一步 |
|---|---|---|
| `kill pid:...,name:...` | 日志声称执行结束操作；不能确定规则字段 | 定位日志生产者、规则来源、发生时间和真实目标路径 |
| `action=5` | 私有动作编号 | 读取该软件定义或规则；不自行解释编号 |
| `SIGKILL` | 进程收到不可由自身处理的结束信号 | 查发送来源、系统原因和同一时间的管控日志；不把它自动归因于某软件 |
| 外层 app 改名后仍命中 | 外层名称修改未达到本次目标 | 检查路径、主/子进程、Bundle ID、签名等其他维度；不要断言已证明按 Bundle ID 匹配 |
| 旧日志指向 `/Volumes/...`，新进程指向 `/Applications/...` | 两条记录的副本或时点不同 | 对齐时点与当前实例；不能只凭路径认定故障原因 |
| `KeyError: CFBundleExecutable` | 脚本对元数据结构作了不成立的假设 | 检查确切 Info.plist 和 MacOS 目录；明确选择同名或唯一可执行文件，无歧义才补全 |
| 只有元数据、没有 MacOS 可执行文件的 Helper | 不能当作普通可执行包改名 | 跳过并报告，不伪造可执行字段 |
| `different Team IDs` / `mapped file has no Team ID` | 库签名校验失败 | 核对签名身份、实际 Framework 签名和最终权限；临时副本使用本 skill 的签名修复 |
| `DYLD ... Library missing` | dyld 未能加载库；文件可能存在但签名被拒绝 | 读取完整 Reason；区分文件不存在、架构不兼容和 Team ID 错误 |
| `Namespace CODESIGNING` / invalid page | 签名或映射内容有问题 | 停止叠加修改，检查签名后的文件变化、嵌套顺序和权限 |
| Helper 找不到、render process 无法启动 | 主/子名称或路径可能不一致 | 核对 Electron Helper 后缀、对应 CFBundleExecutable 和实际执行文件；检查业务硬编码路径 |
| Tauri 主程序改名后 sidecar 或资源缺失 | 相对布局、sidecar 名称、声明或自定义解析存在差异 | 使用 tauri 适配器核对保留项和 externalBin；不要按主程序新名字重命名 sidecar |
| Tauri 的 Info.plist 已修改，应用内配置仍是旧 identifier | 编译内置配置未被 Info.plist 修改 | 使用源码配置覆盖文件重新构建，不做二进制字符串替换 |
| Tauri v2 已设置 createUpdaterArtifacts=false，运行时仍检查更新 | 该字段控制构建产物 | 检查项目的 updater 插件注册和调用，不能声称更新器已被禁用 |
| 只能显示 `DONE`，应用尚未打开 | 仅完成静态构建阶段 | 明确运行和管控状态为 not_tested |
| `rg: command not found` | 依赖未安装 | 使用 macOS 自带 `/usr/bin/grep -E`，不要让用户无必要安装依赖 |
| 终端显示 `pipe>` / `dquote>` | 粘贴命令未结束或引号不闭合 | Control+C 后重新粘贴完整命令，保持带空格路径的引号 |
| `Operation not permitted` / sandboxed | 当前执行环境无法完成该检查 | 明确缺失证据；提供等价只读命令供本机终端运行，不宣称目标不存在 |

每次迭代只修复当前有证据支持的失败；保留原测试副本和完整诊断路径。先让测试副本正常启动，再评价它是否达到应用管控试验目标。
