# RC4 · 1221-fixed + OEM ACC 2.0 · Offline only

**禁止安装。两个启动入口直接退出。此分支只用于离线评审，不能用于驾驶。**

基线为 odyjdm-1221-fixed 1b183a33，保留 libcar.so、libpose.so 及构建规则。沿用 2.0 的 72dcf127 离线补丁组，opendbc 981c4167、Panda 2ac5253d。原版说明在 [README.upstream.md](README.upstream.md)。

仅针对旧 C2 线束曾识别出的 HONDA_ODYSSEY_TWN 配置。没有新增车型指纹，不支持识别失败的双 CAN 线束。候选方案由原厂负责加减速、刹停和驾驶员确认恢复。主机不代发纵向指令或巡航按键，保留 C4 转向计算及车道显示。主机与安全层变动只保存在补丁中，测试时在临时目录应用。没有安装器、固件镜像或自动刷写流程。

## C2 只读日志回放

| 数据 | 原厂 0x1FA 总帧 | 请求位置位 | 模拟允许转发 | 模拟拒绝主机同帧发送 | 原厂转向帧被隔离 |
|---|---:|---:|---:|---:|---:|
| 原厂停车 20 | 3000 | 713 | 3000 | 3000 | 6001 |
| 原厂停车 21 | 3001 | 543 | 3001 | 3001 | 6001 |
| 原厂巡航 25 段 | 74223 | 527 | 74223 | 74223 | 148446 |

仅统计 CAN 2 的一份，全部可读样本中未出现 0x30C。末段尾部截断，缺少结束标记。对照为原版普通制动路径，固定未进入 AEB 转发状态，允许转发 0 帧。原始数据未出现 AEB_REQ_1 或 AEB_STATUS 非零。详见 [汇总结果](replay-results.json)。

回放把选定 ID 与载荷交给主机编译的安全钩子。逐帧独立比较地址转发决定，另将同一制动载荷模拟为主机发送，检查拒绝。未模拟真实接收时序、连续安全状态、继电器或 ECU 响应。横向验证覆盖转向生成代码前缀一致和安全边界，不能证明实车横向表现相同。没有重放完整控制闭环。原厂巡航可能在横向退出后继续工作，接管提示和故障处理仍需评审。

## Reproduction

Use Python 3.12, pycapnp, zstandard, Git, tar and a host C compiler with assertions enabled. Use a separate output directory. Run verify.py with the pinned opendbc Git repository and compiler arguments. Run replay.py with the repository, Cap'n Proto schema directory, private stop root, private trip root and compiler arguments. The schema directory contains cereal log, custom, deprecated and include/c++.capnp from f87fdbd and car.capnp from d738c15c. Private logs are intentionally absent. The script expects the original directory layout. Use an empty output directory for replay-results.json.

The inherited check_pair.py mock tests take a temporary copy of the base pandad.py with host-check.patch applied. The Panda marker patch is archived only. No firmware was built or installed in this run. The 7 mock checks and host-side tests cannot validate firmware compatibility. Hardware validation of fault response, driver override, cancellation, AEB, standstill and release remains outstanding.
