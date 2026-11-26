# mac-app-disposition v0.1.0

首次公开发布：为避免 macOS 应用被某些系统软件监控识别后反复强制 kill，将应用身份调整、副本测试和签名修复整理成可复用 Codex Skill。

项目起因是应用正常使用时不断被外部软件按 PID 结束。外层改名可能无效，内部身份调整又会引入 Helper、签名和资源问题，因此提供从识别匹配线索、生成身份调整副本，到修复并验证其可运行性的完整流程。实际效果取决于对方的匹配规则。

## 功能

- 只读检查应用身份、组件、签名、权限和结束日志。
- Electron Helper 同步适配，Tauri sidecar/资源保护，以及其他框架的通用主包测试。
- 按依赖关系签名、修复临时签名的库加载问题，并校验最终权限。
- 生成 Tauri v1/v2 源码构建覆盖文件。
- 保留原应用，提供构建记录、失败诊断和回滚流程。

## 验证

22 项回归测试通过；真实编译样本通过签名与动态库测试；真实 Tauri 2.11.5 样本通过资源读取、sidecar 启动和签名修复验证。

当前为 experimental：完整 Tauri/Wry GUI 入口仍中止，原因未确定；Apple Silicon 和真实 Tauri v1 GUI 尚未验证。静态成功不等于运行或管控目标达成。

## 开始使用

```bash
git clone https://github.com/DamomHd/mac-app-disposition.git
cd mac-app-disposition
python3 scripts/install_skill.py
```

MIT License。欢迎提交可复现问题和更多框架测试。
