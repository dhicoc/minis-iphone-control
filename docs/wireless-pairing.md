# OpenMinis 无线配对与原生控制（iOS 27+）架构笔记

基于 [Derrors/iphone-control](https://github.com/Derrors/iphone-control)（MIT）与 [Derrors/idevice](https://github.com/Derrors/idevice) 源码分析，记录如何在 OpenMinis / iSH 环境中**不依赖 iCTRL Runner**，直接走 Apple 原生协议链路实现无线配对与控制。

## 1. 核心协议栈

```text
iOS 27+ 设备（设置 → 隐私与安全 → 开发者模式 → 其他设备 → Pair with <主机名>）
        │
        │  mDNS: _remotepairing-pairable-host._tcp
        ▼
OpenMinis Bonjour 桥接 (minis-bonjour advertise)
        │
        │  TCP 转发至 127.0.0.1:<guest_port>
        ▼
PairableHost (RPPairing: SRP-6a + Ed25519 + OPACK, 6 位 PIN)
        │  生成并校验固定 peer_public_key / peer_identifier 的 RpPairingFile
        ▼
RemotePairingClient (Pair-Verify M1-M4 -> createListener)
        │  TLS 1.2 PSK + CDTunnel (MTU=1280) + 用户态 TCP 栈 (jktcp)
        ▼
RSD (Remote Service Discovery) 隧道内服务
  ├── com.apple.accessibility.axAuditDaemon.remoteAXService   (读界面)
  ├── CoreDevice HID / dtuhidd                                (点击/滑动/按键)
  ├── com.apple.coredevice.screencaptureservice               (PNG 截图)
  ├── CoreDevice AppService                                   (启停 App / URL)
  └── com.apple.mobile.lockdown.remote.trusted                (锁屏状态 / 设备信息)
```

## 2. 本机已验证的事实（2026-12-24）

1. **Bonjour 原生发布已就绪**  
   OpenMinis 的 `minis-bonjour` 白名单已内置 `_remotepairing-pairable-host._tcp`、`_remotepairing._tcp`、`_remoted._tcp`。  
   已实测调用：
   ```sh
   minis-bonjour advertise _remotepairing-pairable-host._tcp "Minis" 49152 --compact
   ```
   返回 `state: ready`，由 iOS App 层 `Network.framework` 完成广播并将连接转发至 shell 的 `127.0.0.1:49152`。

2. **不依赖 `usbmuxd` 与 `iCTRL`**  
   RemotePairing B 路（iOS 27+ `PairableHost` + `RemotePairingClient`）直接通过 TCP + TLS-PSK + `jktcp` 用户态协议栈建立加密隧道，无需 `usbmuxd`、无需在手机端安装控制 App、无需 7 天重签。

3. **iSH 沙盒内的编译限制**  
   - `Derrors/idevice` 使用 Rust edition 2024（需 Rust >= 1.89）。
   - Alpine 3.21 默认源提供 Rust 1.83，通过 `rustup-init` 安装 Rust 1.89.0 可正常满足版本要求。
   - `/var/minis/workspace/`（共享挂载）下 `cargo` 会因 `could not canonicalize path` / dep-info 缺失失败，必须把构建目录放在 `/tmp` 等 Linux 根文件系统路径。
   - 在 iSH 模拟环境下从源码全量编译 `idevice` + `mdns-sd` + `tokio` 耗时极长（单线程 15 分钟仅完成约 44 个基础 crate）。
   - **正确发布形态**：在 macOS / Linux CI（GitHub Actions）上交叉编译 `aarch64-unknown-linux-musl` 静态二进制（类似 OpenMinis `ish-pkgs` 的 `zig cc` 方案），而不是在手机端现场编译。

## 3. 安全要点（必须遵守）

- 必须使用已补齐双向 Ed25519 验签的 `Derrors/idevice`（`tag = "v0.1.68-9"` 或更高版本），禁止使用不校验 M2/M5 签名的旧实现。
- `pair_host` 监听必须过滤本机回环异常连接并支持循环 `accept()`，避免首次误触导致退出。
- `CDTunnel` 无线链路 MTU 固定为 `1280`。
- 不要将 `RpPairingFile`、私钥、完整设备日志或个人截图提交到仓库。

## 更正（2026-12-24 实测）

此前"同机 RemotePairing 不可行、remotepairingd 拒绝自连"的结论是错的。
它只拒绝设备自己的 127.0.0.1 / Wi-Fi IP；经回环 VPN 地址 **10.7.0.1**（Quantumult X
本地回环，LocalDevVPN/MLoc 同一约定）连则正常。已实测 Pair-Verify → 用户态隧道
→ 挂 DDI → 85 个 RSD 服务 → 启动/截图/点击 → OCR 验证。

## 4. 下一步里程碑

1. **里程碑 1（最小配对器 `minis-rppair`）**  
   在独立小型 Rust crate 中只依赖 `idevice`（`remote_pairing` + `ring` + `rsd`，去掉 `mdns-sd` / `nusb` / `openssl` 等无关依赖），改由 `minis-bonjour advertise` 负责广播，输出 6 位 PIN 并在配对完成后将 `RpPairingFile` 写入权限 `0600` 的本地目录。
2. **里程碑 2（GitHub Actions 交叉编译）**  
   为本仓库配置 workflow，产出 `aarch64-unknown-linux-musl` 静态二进制，直接下载到 OpenMinis 中运行。
3. **里程碑 3（RSD 隧道探针）**  
   在 OpenMinis 中使用配对文件完成 `Pair-Verify -> createListener -> TLS-PSK -> CDTunnel -> RSD handshake`，读取 `PasswordProtected` 与服务清单。
4. **里程碑 4（接入计算器端到端校验）**  
   用 `AppService` + `screencaptureservice` + `HID` 复现 `123 + 456 = 579`，复用 `check_layout.py` 做点击前防误触校验。
