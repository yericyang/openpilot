# Odyssey 12 月 21 日运行版本备份

本分支保存 [odyjdm-1221 原始源码](https://github.com/yericyang/openpilot/tree/c8ce2fce19bf4c1bb259c9836d8214cbce522a76) 和修复后从 C4 取回的两个模型。源码、子模块指针、启动流程和车辆控制逻辑保持不变。此分支没有 2.0 原厂 ACC 改动，原有加速和跟车刹停问题仍未解决。

## 归档内容

- AGNOS 20.8，openpilot 1.0，Panda 构建标识 DEV-2ac5253d-DEBUG。
- [模型存档](models.tar.xz) 取自 openpilot/selfdrive/locationd/models/generated。包含 car 和 pose 各自的 .cpp、.h、.os 和 .so 文件。解压后按 [SHA256SUMS](SHA256SUMS) 校验。
- 存档 SHA-256 为 `111f1ba441a6a28deafdb36a7d5036cdcac26802b4e9a77373d1456597f27ea4`。
- 不含设备参数、行车记录、个人密钥或整机镜像。没有归档与运行无关的 5 个二维码测试数据变动。

这份备份不会自动将二进制文件写入设备。普通安装仍会从源码构建，不能据此保证重刷后与原机状态相同。仅用于匹配版本的归档和离线复核。
