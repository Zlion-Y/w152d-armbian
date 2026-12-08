# W152D eMMC 安装与验收

本仓库文件名以 `_usb-emmc.img.gz` 结尾的月度 Ubuntu 和 Debian 镜像已加入 W152D 专用安装器。独立 Bookworm v0.4.2 和 v0.4.0 在 64 GB 样机上验证过原厂 Android 到 eMMC 安装、从 USB 重装和拔盘冷启动。ophub 标准安装器的相关改动在 #3798 关闭，未合并。[上游 #3798](https://github.com/ophub/amlogic-s9xxx-armbian/pull/3798)

## 安装盘和原厂 U-Boot

从本仓库 Release 选择 `_usb-emmc.img.gz` 月度镜像或独立版 v0.4.2 / v0.4.0。镜像默认选择 `meson-gxlx4-w152d-emmc.dtb`，从 U 盘启动时识别内置 eMMC。v0.4.2 另带有 4 MHz 回退设备树。[本仓库 Release](https://github.com/Zlion-Y/w152d-armbian/releases) · [v0.4.2](https://github.com/Zlion-Y/w152d-armbian/releases/tag/v0.4.2) · [校验和写盘](../README.md#2-校验并写入-u-盘)

安装会覆盖原 Android 系统和用户数据。安装前在设备之外保留该盒子的原厂完整备份。实测沿用原厂 U-Boot 2019.01，并通过 921600、8N1、无流控的 TTL 串口设置启动环境。

1. 在原厂 U-Boot 输入 `printenv bootcmd storeboot`，把完整原值记录到电脑。用 `help saveenv` 检查持久保存命令。
2. 把下面 eMMC 专用的 `setenv` 整行输入 U-Boot，接着执行 `saveenv`。等串口报告保存成功，插入安装盘并重启。
3. 从安装盘启动并完成首次设置。运行 `lsblk -o NAME,SIZE,FSTYPE,TRAN,MOUNTPOINTS`，确认当前根分区在 U 盘上，且内置 eMMC 容量和设备相符。若看不到内置盘，先停在这里检查镜像与 DTB。
4. 用 `sudo armbian-install` 打开安装器。按菜单选 **ZTE-W152D** 和 **ext4**。独立版的编号为 602，月度版沿用板型表里的编号，当前为 701。月度版会要求输入显示的目标设备路径。核对它确实是本机内置 eMMC 再确认，保持供电直至安装器完成。
5. 执行 `sudo poweroff`。保留串口连接，拔掉 U 盘，断电后重新通电，确认盒子自动进入 eMMC 上的 Armbian。

```text
setenv bootcmd 'gpio set GPIOAO_11; gpio set GPIOC_2; gpio set GPIOC_3; gpio set GPIOC_4; gpio clear GPIOH_6; if usb start; then if fatload usb 0:1 0x03000000 aml_autoscript; then source 0x03000000; fi; fi; if fatload mmc 1:2 0x03000000 /boot.scr; then source 0x03000000; fi; run storeboot'
saveenv
```

此启动项先打开四个外置 USB 口。`usb 0:1` 是第一只 USB 存储的 FAT 引导分区，`aml_autoscript` 会从那里加载。`mmc 1:2` 是原厂 U-Boot 的 eMMC 分区编号，从该分区读取 `/boot.scr`。`0x03000000` 是脚本加载到 RAM 的地址，`source` 执行已加载的脚本，`storeboot` 是回退的原厂入口。

## 验收与恢复

```sh
uname -r
lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS
findmnt -no SOURCE,FSTYPE /
findmnt -no SOURCE,FSTYPE /boot
systemctl --failed --no-pager
dpkg --audit
```

核对内核与所下载镜像的 Release 一致。64 GB 实测样机上，`/dev/mmcblk0p2` 挂载为 ext4 根分区，`/dev/mmcblk0p1` 挂载为 FAT32 `/boot`。确认没有失败服务，`dpkg --audit` 没有输出，并验证网口获取地址及 SSH 登录。

拔盘启动失败时，保留串口日志，关机并插回安装盘，通过 USB 优先进入救援系统再检查 eMMC 的分区、设备树与 `/boot.scr`。需要回到 Android 时，使用写入前保留的本机完整备份执行原厂恢复，再按记录恢复原 `bootcmd`。单独恢复环境变量无法还原已被改写的系统分区。

## eMMC 布局

| 用途 | 布局 |
| --- | --- |
| `/boot` | 108–408 MiB，300 MiB FAT32，与原厂 Amlogic 表的 `cache` 区间重合 |
| `/` | 1280 MiB 至盘尾，ext4，以 UUID 挂载 |
| 原厂引导与设备数据 | 通用安装器备份并回写本机 bootloader。原厂 Amlogic 分区表、`reserved` 和 `env` 位于保留区域 |

安装器使用通用 MBR 建表、格式化和复制流程。原厂 U-Boot 按 Amlogic 分区表用 `fatload mmc 1:2` 读取 FAT32 上的 `/boot.scr`，Linux 按 MBR 识别两个分区。v0.4.0 安装镜像的 eMMC DTB 采用本机实测的 4 MHz 上限。

## 实机结果

- 从原厂 Android 冷启动后保存环境，拔盘仍能进入 Android，插盘能自动进入安装镜像。
- 完整执行通用 `armbian-install`，核对分区边界、引导文件、启动参数及 `fstab`。安装后从 USB3 和第二个 USB2 口通过 USB 优先启动，拔盘从 eMMC 自动冷启动。
- eMMC 上的 `/` 和 `/boot` 正常挂载，Wi‑Fi 与 SSH 可用，systemd 为 `running`，`dpkg --audit` 无输出。
- 安装前后确认原厂引导数据、三码密钥区、有线及 Wi‑Fi MAC 一致。完整备份和原始设备标识保留在本地。[发布资料范围](PRIVACY_AND_ARTIFACTS.md)

## Linux 6.12.119 HS200 实机验收

在一台 64 GB W152D 上，从干净的 USB 测试镜像完成首次设置，运行 `armbian-install` 选择 602 和 ext4。关机拔盘后重新上电，Linux `6.12.119-ophub` 将 `/dev/mmcblk0p2` 挂载为 `/`，将 `/dev/mmcblk0p1` 挂载为 `/boot`。systemd 为 `running`，无失败服务。

- eMMC 协商为 HS200，实际时钟 192 MHz，8 位总线和 1.8 V 信号电压。
- 从 USB 启动时在两个偏移各直读 4 GiB，测得 141–142 MB/s。256 MiB 临时文件写入并读回，SHA-256 一致。
- 拔盘冷启动后顺序直读 1 GiB，测得 139 MB/s，MMC 的 CRC、超时和调谐错误计数均为 0。

测试镜像的构建方法见 [ophub HDMI 发布镜像](BUILD.md#ophub-hdmi-发布镜像)。
