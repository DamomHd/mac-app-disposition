# mac-app-disposition v0.1.0

首次公开发布：将 macOS 应用诊断、副本身份调整和签名修复整理成可复用 Codex Skill。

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
