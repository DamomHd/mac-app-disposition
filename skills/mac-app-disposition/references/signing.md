# 签名、身份与动态库

## 操作顺序

1. 检查收据、供应描述文件、扩展、服务和身份绑定权限。
2. 创建独立副本，保留原安装包及用户数据。
3. 修改适配范围内的元数据和对应文件名；记录改动。
4. 读取所有签名目标的原权限。避免先签外层包、后读取被覆盖的嵌套权限。
5. 对真实 Mach-O 文件和有效嵌套包按深度从内向外签名，最后签主 app。处理 Framework 的真实 Versions 目录，跳过重复符号链接。
6. 使用 `codesign --verify --deep --strict --verbose=2` 校验，随后读取最终进程权限。`--deep` 用于验证，不用于代替签名顺序。
7. 在目标机器进行实际启动、核心功能和管控观察。

## 临时签名的限制

临时签名 `--sign -` 不携带原厂商 Team ID。保留 Hardened Runtime 时，测试进程加载本机重签框架可能触发 Team ID 检查。对该测试进程设置 `com.apple.security.cs.disable-library-validation=true` 可允许相应库加载，但会降低该进程的库加载约束。将变化记入报告，不修改全局系统配置。

用户有合适证书时，主包与嵌套代码应统一使用该身份签名。不要假装该证书是原厂商证书；不要将 Developer ID 证书、私钥或账户令牌打包进 skill。

保留原有 JIT 等运行所需权限；不添加无关调试、注入或无限制可执行内存权限来猜测性修复。受限身份权限必须单独适配，不能靠原样拷贝 Google、Apple 或其他厂商的 Team ID 来获得。

## 不同验证含义

| 检查 | 能证明 | 不能证明 |
|---|---|---|
| Info.plist 与对应文件存在 | 静态字段和文件结构一致 | 业务代码没有写死旧名称 |
| codesign 验证通过 | 当前包的代码签名结构一致 | 公证通过、Gatekeeper 接受、动态库一定能加载 |
| 最终权限读取正确 | 被签入的权限符合本次配置 | 所有原身份绑定功能仍正常 |
| 实际窗口和操作正常 | 该机器上测试过的功能可运行 | 所有应用管控规则都不再匹配 |

## 原始资料

- [Electron Application Packaging](https://www.electronjs.org/docs/latest/tutorial/application-distribution)：主包和 Helper 名称及可执行文件的同步关系。
- [Apple Code Signing Tasks](https://developer.apple.com/library/archive/documentation/Security/Conceptual/CodeSigningGuide/Procedures/Procedures.html)：签名时机、嵌套签名顺序和验证。
- [Apple Disable Library Validation](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.cs.disable-library-validation)：Hardened Runtime 默认库校验和例外的范围。

以上机制于 2026-11-26 核对。遇到不同系统或打包器行为，优先核对对应版本的官方文档。
