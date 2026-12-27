# RC4 停车数据复核 · 只读

本分支不提供驾驶控制。无需重新安装。设备运行内容与 rc4-readonly f87fdbd 相同，横向和纵向控制均关闭。保留 MVL odyjdm 71cbc57 的 opendbc 及 Panda 提交，未改动转向算法或制动上限。见 [原只读版说明](README.recorder.md)。

## Offline recording checks

Use Python 3.10+ on a desktop from rc4_diagnostics. No car, device or network is needed.

    python -m unittest -v test_stop_audit
    python stop_audit.py single-event.txt

The input is one exported ACC window in the whitespace format documented in stop_audit.py. Use the portion after initial pedal release and before driver braking. The program reads only previously decoded samples. It cannot open rlog.zst directly. No private recordings are included.

- Report which observed field contains requests, including unknown and conflicting evidence. This is retrospective and cannot identify a vehicle at startup.
- Split the final low-speed interval from preceding movement by examining the entire recording. The analysis uses an absolute speed of at most 0.2 km/h for at least half a second. This is a reporting convention only.
- Count transitions of carState.standstill separately from the speed estimate. Do not conflate this bit with cruiseState.standstill, physical motion, parking brake engagement, or AUTO HOLD.
- Reject gaps, invalid states, pedal braking, missing requests and incomplete stops. Synthetic tests include stationary starts and a noisy flag.

No controller is under test here. Observed request values are neither pressure measurements nor calibration targets. Further validation requires verified fault and hold feedback, driver overrides, release behavior and emergency braking arbitration on an instrumented bench.
