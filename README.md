# RC4 混动制动格式候选修复 · 仅限离线

**请勿在 C4 上选择本分支。两个启动脚本会退出，误选后可能停在开机画面。** 这份实现只处理已保存的日志，不向车辆发送数据。没有可刷写版本。

基于 MVL odyjdm 71cbc5770fcf1814b41bb513a560bda2edf8f25c 和 opendbc d738c15cf91cca219b833baf88858096a42b38ba。保留原子模块指针。原版说明见 [上游 README](README.upstream.md)。

[候选实现及回放](rc4_bench/review.py) · [安全边界测试](rc4_bench/limits.c)

## 处理范围

- 沿用 HONDA_ODYSSEY_TWN 的横向配置。只在离线回放中，结合两条总线的报文长度、连续记录中多次带校验的原厂混动制动请求来识别候选布局。没有制动样本、存在冲突或车型不符时拒绝判断。该方法依赖事后证据，不能用于开机时自动选车。
- 让主机打包和 Nidec 安全参数同时选择上游已有的混动布局。对该样本选用 0x223 驻停状态，保留原先 0x1B0 的故障位读取。缺少 0x184，直接套用通用混动配置会引用未观测到的故障消息。上述状态和故障位仍需本田资料或台架注入确认。
- 不更改横向算法、AEB 逻辑、制动上限、原厂报文转发策略或固件。仍然研究 MVL 纵向控制，和原厂 ACC 接管方案分开。代码未接入车辆启动流程。

## Reproduction on an isolated development host

Use the pinned MVL environment with submodules and its normal Python dependencies. From the repository root with applicable modules on PYTHONPATH, run:

```
python3 -B rc4_bench/review.py /path/to/positive/rlog.zst
python3 -B rc4_bench/review.py --expect-unknown /path/to/no-demand/rlog.zst
cc -Iopendbc_repo rc4_bench/limits.c -o limits
./limits
```

Local recordings are excluded. Two positive segments and one no-demand control each contain 3,000 camera brake frames. Each positive run checks 11 rejection cases, 256 paired brake encodings and 1,026 steering packer comparisons at identical inputs. C tests cover 1,028 brake boundary cases and 2,052 steering gates from reset states. Tests do not exercise a running vehicle, fault transitions or full closed-loop control.

## Outstanding safety issues

A factory raw request reached 320 while the pinned controller and safety limit remain 255. Units and response are unverified. No rescaling or limit increase is proposed. No complete low-speed ACC stop was observed. Confirm ECU identity, fault signals, hold/release, AEB arbitration, pedal takeover, relay failures and matched host/firmware on a hardware bench before considering integration. Identical steering encoding cannot establish identical engagement or road behavior.
