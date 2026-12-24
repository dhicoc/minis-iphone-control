# Minis iPhone Control / MinisAgent

**An on-device iOS agent that learns, acts, verifies, and recovers.**

iCTRL 让 AI 能够操作 iPhone，MinisAgent 让 AI **学会如何可靠地完成** iPhone 上的任务：
执行后独立验证结果，确认不了就报 `UNCERTAIN`，从不虚报成功。


在同一台 iPhone 上，用 OpenMinis 启动系统计算器、查看屏幕、逐键输入 `123 + 456 =`，再截图确认 **579**。测试时没有电脑常驻。

<img src="demo/result.png" width="240" alt="实测截图：123+456=579">

## 实测与复现范围

实测环境：iOS 27.0.1、OpenMinis、Quantumult X 本地回环、[CDTK](https://github.com/OpenMinis/MinisSkills/tree/main/coredevice-toolkit) 和 [pymobiledevice3](https://github.com/doronz88/pymobiledevice3)。测试前已有有效的设备配对记录；不代表首次配对可以脱离电脑完成。

本仓库首批公开的是**实测记录、裁剪后的结果图和可离线运行的按键区域校验代码**。不是 Derrors/iphone-control 的移植版，也还不是可直接导入的 Skill。离线示例不连接设备、不执行点击。

## 试一下画面校验

```sh
# 依赖 Python 3 和 Pillow（Alpine: apk add py3-pillow）
python3 check_layout.py demo/result.png
```

返回 `MATCH` 表示按键区域与参考图接近。可以传入另一个同尺寸裁剪图作对比。演示画面来自 1206×2622 竖屏，等比缩到宽 360，再裁去顶部 120 像素。程序只比较下方按键区，忽略算式和结果；本次结果由查看截图确认，不是 OCR。

## 真机实验是怎样做的

1. 用 CDTK 启动计算器，不终止已有进程。
2. 获取截图，确认应用和布局，选取按键中心。
3. 按 `AC → 1 → 2 → 3 → + → 4 → 5 → 6 → =` 的顺序操作。每次触摸前都重新比较键盘区域，画面明显变化则停止。
4. 再次截图，核对算式和结果。上图只保留了计算器画面。

图像相似不保证前台应用身份，不能单独作为操作授权。仅在自己的设备上测试。请勿在 Issue 或提交中附上配对文件、私钥、完整设备日志或个人截图。

## 进展：本机控制 + 自验证（2026-12-24）

现在可以在 Minis 里**不用 iCTRL、不用电脑**完成整条链路：免线配对该 iPhone →
经 Quantumult X 本地回环建用户态隧道 → 挂 DDI → 启动 App / 截图 / 点击 →
OCR 读屏 → 独立计算 → 两次截图确认才报 VERIFIED。详见 [rppair/README.md](rppair/README.md)。

计算器基准（`rppair/bench.py`）：20 次随机加减乘除全部 VERIFIED，0 错误成功，
0 次云端 AI 调用；报告在 `rppair/bench/`。

```
VERIFIED   预期结果已由独立来源确认（算式回读 + Python 计算 + 第二张截图一致）
FAILED     确认读到了不同的结果
UNCERTAIN  读不清，不报成功
```

## 后续计划

- 封装可导入的 OpenMinis Skill
- 增加不同屏幕尺寸的布局测试和结果识别

原创代码使用 MIT 许可；依赖由各上游项目独立维护，截图中的系统界面归原权利人所有。
