# rppair — OpenMinis 本机控制 iPhone（iOS 27+）

不装 iCTRL、不用电脑。在 Minis 里完成配对、建隧道、操作界面并**验证结果**。

## 链路（全部在 iPhone 本机实测）

```
minis-bonjour advertise _remotepairing-pairable-host._tcp
   → 手机上 设置 → 开发者 → Paired Macs → Minis，输入 6 位码
   → 经 10.7.0.1（Quantumult X 本地回环）做 Pair-Verify
   → 用户态隧道（pymobiledevice3 UserspaceRsdTunnel，纯 Python，不要 TUN / root）
   → mobile_image_mounter 挂个性化 DDI（RSD 服务 64 → 85）
   → AppService 启动 App · screencaptureservice 截图 · IndigoHIDService 点击
   → apple-vision OCR 读屏 · Python 独立计算 · 两次截图确认才报 VERIFIED
```

## 文件

| 文件 | 作用 |
|---|---|
| `rppair.py` | 固定主机身份 + 接收设备发起的配对，写配对记录（权限 600） |
| `rsd.py` | 建隧道并列出 RSD 服务（`--all` 列全部） |
| `ddi.py` | 查开发者镜像挂载状态 |
| `mount.py` | 挂载个性化 DDI（需联网） |
| `probe.py` | 最小隧道探针 |
| `ctl.py` | `launch` / `shot` / `tap` 多条命令串在一次运行里 |
| `bench.py` | 计算器基准：随机算式 → 点击 → OCR → 独立验证 → 报告 |
| `bench/*.json` | 基准的执行报告 |

## 前提

- **Quantumult X 的本地回环开着**。`remotepairingd` 会拒绝设备自己的
  127.0.0.1 / Wi-Fi IP 连接，只接受经回环 VPN 地址 `10.7.0.1` 进来的连接。
  `ctl.py` / `bench.py` 启动时会先探测，不通会提示。
- `pip install sslpsk_pmd3`（Python 3.12 的 TLS-PSK）。
- 开发者模式已开启；DDI 重启后需要重新 `mount.py`。

## 基准结果（计算器，全部本机，0 次云端 AI 调用）

| 运行 | 任务数 | VERIFIED | FAILED | UNCERTAIN | 错误成功 |
|---|---|---|---|---|---|
| seed 2026 | 20 | 20 | 0 | 0 | 0 |
| seed 12 | 6 | 6 | 0 | 0 | 0 |

每个 VERIFIED 都要满足：OCR 读出的数字等于 Python 算出的结果、置信度 ≥ 0.9、**第二张
独立截图的 OCR 读出同一个数**。读不清就报 UNCERTAIN，不报成功。

```sh
python3 bench.py --udid <UDID> --runs 20 --seed 2026 --out /tmp/bench001
```

截图含状态栏（时间、电量），默认不保留；报告中不含个人内容。

## 踩过的坑

- 不要过滤回环来源的连接：`minis-bonjour` 从 127.0.0.1 转发手机连接。
- 广播的 `authTag` 由 `alt_irk`+`identifier` 派生，必须持久化稳定。
- Minis 在后台时 Bonjour 转发暂停；手机先停在 Paired Macs 页，再切回 Minis。
- `shell_execute` 退出后后台进程会被回收；长驻要放在同一次阻塞调用里。
- 点计算器 `AC` 只清当前输入，开头连点两次。
- OCR 会把负数拆成 `-` 和 `111`，要拼回来；算式行有时认不出，不能拿它当失败依据。
