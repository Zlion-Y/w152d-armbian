# W152D 与 ophub 的组件关系

本目录保存 W152D 板级贡献的索引，以及独立版的配置、设备树补丁和 U-Boot 启动脚本。从 U 盘开始试用请看[主教程](../../README.md)。镜像和独立内核包的选择规则见[发布流程](../../releases/README.md)。

| 上游 | 内容与状态 |
| --- | --- |
| `ophub/amlogic-s9xxx-armbian` | W152D USB 板型和 HDMI 控制台、CPU 调频策略、CP2 日志配置已合并。[板型 #3796](https://github.com/ophub/amlogic-s9xxx-armbian/pull/3796) · [板级配置 #3808](https://github.com/ophub/amlogic-s9xxx-armbian/pull/3808) |
| `ophub/linux-6.12.y` | GXLX4、USB、eMMC 设备树、无线唤醒日志，以及 HS200、内置 PHY、显示、温度和调频内核支持已合并。[USB #10](https://github.com/ophub/linux-6.12.y/pull/10) · [eMMC DTB #11](https://github.com/ophub/linux-6.12.y/pull/11) · [无线日志 #12](https://github.com/ophub/linux-6.12.y/pull/12) · [后续支持 #15](https://github.com/ophub/linux-6.12.y/pull/15) |
| `ophub/kernel` | W152D stable 6.12 构建选项已合并，二进制内核包在 `kernel_stable` 发布。[构建配置 #53](https://github.com/ophub/kernel/pull/53) · [内核包](https://github.com/ophub/kernel/releases/tag/kernel_stable) |
| `ophub/firmware` | SC2355 的 `wcnmodem.bin` 和 `wifi_56630001_3ant.ini` 由上游 `firmware/uwe5622_sc3255/` 提供。W152D 板型配置指定这两份固件，其他板型可继续沿用通用 UWE5622 路径。[固件 #9](https://github.com/ophub/firmware/pull/9) · [源目录](https://github.com/ophub/firmware/tree/main/firmware/uwe5622_sc3255) |
| 盒子上的原厂 U-Boot | 通过环境变量打开 USB 供电并配置启动顺序。[操作与恢复](../../docs/USB_BOOT_AND_RECOVERY.md) |

## USB 板型

在 ophub 板型表中，`701`（`ZTE-W152D`）对应构建名 `w152d`，内核分支为 stable 6.12.y。月度发布选取这个板型的成品镜像，并沿用镜像自己的编号。镜像用 U-Boot 的 `aml_autoscript` 入口与 `uEnv.txt`，启动后按 UUID 挂载根分区并由 Armbian 扩容。原帖记录了 USB3 和三个 USB2 外口冷启动、拔盘回 Android、百兆有线、SC2355 与显示等实测结果。[板型与验收 #3770](https://github.com/ophub/amlogic-s9xxx-armbian/issues/3770)

## eMMC 安装

上游内核已包含 eMMC DTB 与 HS200 支持。标准 `armbian-install` 所需的 W152D 分区布局和原厂 U-Boot 安装入口曾在 #3798 提交，PR 已关闭且未合并。月度构建把 [安装器补丁](w152d-emmc-install.patch) 和 [原厂 U-Boot eMMC 脚本](w152d-boot-emmc.cmd) 加进两个上游镜像，制作 `_usb-emmc.img.gz`。该实现基于 #3798 的分区布局和 eMMC 脚本，写入时要求 W152D、从 USB 启动、唯一的内置 eMMC 和目标确认。[上游 #3798](https://github.com/ophub/amlogic-s9xxx-armbian/pull/3798) · [安装与验收](../../docs/EMMC_INSTALL.md)

## 本地适配文件

- [`kernel-board.patch`](kernel-board.patch) 和 [`w152d.config`](w152d.config) 保存早期内核补丁与配置片段。历史本地构建使用固定的 unifreq 6.12.118 基线 `237b076a69ad`。按构建说明下载源归档后，可以用 `JOBS=8 bash tools/build_w152d_kernel.sh --ophub /path/to/unifreq-237b076a.tar.gz outputs/w152d-ophub` 复现。[基线提交](https://github.com/unifreq/linux-6.12.y/commit/237b076a69ad793cad84c3997645275696bbe678) · [构建说明](../../docs/BUILD.md#ophub-候选基线)
- [`armbian-board.patch`](armbian-board.patch) 保存早期试制的首启、扩容及内核更新处理，以 ophub 提交 `f816cfcca674` 为基线。当前上游实现见各 PR。[基础提交](https://github.com/ophub/amlogic-s9xxx-armbian/commit/f816cfcca674a312985cb76271c9d28753d6dd76)
- [`w152d-hdmi-usb.cmd`](w152d-hdmi-usb.cmd) 是独立版打包进 `aml_autoscript` 的 HDMI 启动脚本，沿用原厂 U-Boot 的 EDID 输出时序。[显示链路与实测](../../docs/GPU_AND_HDMI.md)
