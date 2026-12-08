# 中兴 W152D Armbian

本仓库是中兴 W152D（Amlogic S905L4 / GXLX4）的 Armbian 镜像、板级源码与教程入口。W152D 使用盒子自带的 U-Boot。ophub 提供板型打包、内核发行包和 SC2355 Wi-Fi 固件，本仓库维护对应的移植补丁、实验驱动、构建工具和实机记录。

- **从 U 盘试用**。在最新月度 Release 选择文件名含 `_amlogic_w152d_` 的 Ubuntu 或 Debian ARM64 Server 镜像，以及同页的 `SHA256SUMS`。[下载月度镜像](https://github.com/Zlion-Y/w152d-armbian/releases/latest)
- **写入内置 eMMC**。同批 Release 带有实测过的 `Armbian_W152D_Bookworm_6.12.119_v0.4.2.img.gz` 安装盘。从 U 盘启动此镜像后，再用内置安装器写入 eMMC。[eMMC 安装教程](docs/EMMC_INSTALL.md)
- **寻找已实测的独立版 USB 镜像**。v0.4.3 是已验收的 Bookworm USB 镜像。[v0.4.3 发布页](https://github.com/Zlion-Y/w152d-armbian/releases/tag/v0.4.3)

## 1. 确认设备与准备材料

- 适用机型是中兴 W152D，SoC 为 S905L4 / GXLX4。教程用 2 GB RAM、64 GB eMMC 的样机验证。ophub 的 USB 打包板型编号是 `701`，构建名是 `w152d`。[原帖与实机验收 #3770](https://github.com/ophub/amlogic-s9xxx-armbian/issues/3770)
- 准备一只可清空的 U 盘、写盘电脑、HDMI 屏幕、USB 键盘和网线。先用 USB3 口试启动，只连接一只 USB 存储设备。
- 原厂启动顺序的盒子需要 USB 转 TTL 适配器。连接前确认板上焊盘和逻辑电平，GND 共地，适配器 TX/RX 与盒子 RX/TX 交叉。用盒子自己的电源供电，保留适配器的电源线悬空。串口设为 **921600、8N1、无流控**。已设 USB 优先的盒子可以直接从第 2 步写好的盘尝试启动。

## 2. 校验并写入 U 盘

1. 从同一个 Release 下载所选的 `.img.gz` 和 `SHA256SUMS`。每批月度发布还带有独立内核归档，写盘用的是 `.img.gz`。
2. 在下载目录校验镜像。Linux 从校验表里找出镜像那一行。若下载了同批全部附件，也可以运行 `sha256sum -c SHA256SUMS`。

   ```sh
   image='替换为下载的实际文件名.img.gz'
   sha256sum -- "$image"
   awk -v name="$image" '$2 == name { print }' SHA256SUMS
   ```

   Windows PowerShell 运行下列命令。换成实际文件名并逐位比较两条输出的 64 位 SHA-256。若校验表中找不到对应项或哈希不同，重新下载。

   ```powershell
   $image = '替换为下载的实际文件名.img.gz'
   (Get-FileHash -LiteralPath $image -Algorithm SHA256).Hash.ToLowerInvariant()
   Get-Content .\SHA256SUMS | Where-Object { $_.EndsWith("  $image") }
   ```

3. 解压 `.img.gz` 得到 `.img`。在 balenaEtcher 中选择 `.img`，按容量和设备名核对目标，确认可以清空这只 U 盘后再刷写。等待验证完成并安全弹出。Windows 如果提示格式化 Linux 分区，选择取消。[balenaEtcher](https://etcher.balena.io/)

## 3. 从原厂 U-Boot 启动

盒子断电时接上 HDMI 和网线，插入刚写好的 U 盘。上电后在 TTL 串口按 **Ctrl+Z** 中断倒计时，看到 `gxlx4_bt203#`。本教程的环境变量适用于已验证的原厂 U-Boot 2019.01。先记录完整的 `bootcmd`，保存到电脑。确认其余三个启动变量存在。

```text
printenv bootcmd recovery_from_udisk common_dtb_load storeboot
help saveenv
```

先验证插盘启动。把第一条命令**整行粘贴**到 U-Boot，再执行第二条。这一步只在当前 U-Boot 会话里试运行。

```text
setenv bootcmd 'gpio set GPIOAO_11; gpio set GPIOC_2; gpio set GPIOC_3; gpio set GPIOC_4; gpio clear GPIOH_6; setenv w152d_bootargs "${bootargs}"; run recovery_from_udisk; setenv bootargs "${w152d_bootargs}"; setenv w152d_bootargs; run common_dtb_load; run storeboot'
run bootcmd
```

| 参数或命令 | 作用 |
| --- | --- |
| `GPIOAO_11` | 打开 USB3 外部供电。 |
| `GPIOC_2`、`GPIOC_3`、`GPIOC_4`、`GPIOH_6` | 使能三个 USB2 口的供电与板载 Hub，先供电再扫描。 |
| `recovery_from_udisk` | 调用原厂 USB 启动入口，加载 U 盘 FAT 引导分区的脚本。 |
| `w152d_bootargs` | 临时保存原启动参数。USB 路径返回后恢复 `bootargs`，再清除这个临时变量。 |
| `common_dtb_load`、`storeboot` | 重新载入内置设备树并继续原厂启动。 |

如需**永久 USB 优先**，先在 Armbian 关机，拔盘后再次进入 U-Boot，重输同一条 `setenv` 和 `run bootcmd`，验证能回到原系统。插盘和拔盘两条路径都通过后，再次进入 U-Boot，重输 `setenv`，用 `printenv bootcmd` 核对并执行 `saveenv`。等待串口报告保存成功再断电。此后插盘先启动 Armbian，拔盘回到原启动路径。

`saveenv` 会写入持久 U-Boot 环境。要恢复，进 U-Boot 执行 `setenv bootcmd '备份的完整原值'`，替换引号内内容后执行 `saveenv`。仅试用时省略保存步骤。安装到 eMMC 会改写内置存储，应单独进行并先备份。[USB 启动与恢复](docs/USB_BOOT_AND_RECOVERY.md) · [独立版 eMMC 安装](docs/EMMC_INSTALL.md)

## 4. 首次登录与启动验收

1. 在 HDMI 或 TTL 控制台等待 Armbian 首次登录。ophub 月度 Server 镜像的默认账号为 `root`，初始密码为 `1234`。首次登录按提示立即更换密码、创建日常账号，并等待初始化和扩容结束。[ophub 构建与默认账号](https://github.com/ophub/amlogic-s9xxx-armbian)
2. 执行 `ip -br -4 addr` 查看有线 DHCP 地址。用 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` 在盒子控制台读取主机指纹，再从电脑运行 `ssh 用户名@盒子IP`，核对指纹后连接。
3. 在盒子上检查系统、内核、挂载、扩容和故障服务。

   ```sh
   cat /etc/os-release
   uname -r
   lsblk -o NAME,SIZE,FSTYPE,TRAN,MOUNTPOINTS
   findmnt -no SOURCE,FSTYPE /
   findmnt -no SOURCE,FSTYPE /boot
   df -h /
   systemctl --failed --no-pager
   ```

   月度镜像的系统代号与内核版本应和对应 Release 一致。只插一只 U 盘时，`/` 通常是 `/dev/sda2` 上的 ext4，`/boot` 是同一 U 盘上的 FAT32。根分区应扩容到接近 U 盘可用空间。关机拔盘、重新上电，确认原系统仍能启动。

4. 按需检查 `ip -br link` 的网口状态、`nmcli device wifi list` 的 SC2355 扫描结果，以及 `ls -l /dev/fb0 /dev/dri/` 的显示节点。#3770 记录了对应候选版本的四口冷启动、百兆有线、Wi-Fi、HDMI 控制台、Lima、温度和 CPU 调频验收。月度发布提供校验后的镜像，具体硬件表现以实测为准。[验收范围 #3770](https://github.com/ophub/amlogic-s9xxx-armbian/issues/3770)

如果直接进入 Android，先换 USB3 口并只保留一只启动盘，再通过 U-Boot 的 `usb storage` 检查枚举。如果 HDMI 无画面，确认输入源，在电视已接通时冷启动，并用串口或网线区分显示问题和启动问题。提交问题请附发布标签、启动介质、`uname -r` 和脱敏日志。[详细排查](docs/GETTING_STARTED.md) · [提交问题](https://github.com/Zlion-Y/w152d-armbian/issues/new)

## 写入内置 eMMC

写入会覆盖原厂 Android 和数据。先把这台盒子的原厂全盘备份保存在另一台设备，并确认能进入串口恢复。将月度 Release 随附的 **v0.4.2 Bookworm eMMC 安装镜像**校验后刷入 U 盘，按 eMMC 专用教程配置能加载内置 `/boot.scr` 的启动环境。从安装盘正常启动并识别内置 eMMC 后，执行 `sudo armbian-install`，选择 **602（ZTE-W152D）** 和 **ext4**。602 是独立版安装菜单项。ophub 的 701 用于 USB 镜像打包，W152D 专用 eMMC 安装 PR 已关闭且未合并。[完整写入与恢复步骤](docs/EMMC_INSTALL.md) · [上游 eMMC PR #3798](https://github.com/ophub/amlogic-s9xxx-armbian/pull/3798)

写完执行 `sudo poweroff`，拔盘后冷启动。用 `findmnt -no SOURCE,FSTYPE /` 和 `findmnt -no SOURCE,FSTYPE /boot` 核对内置盘的 ext4 根分区与 FAT32 引导分区。64 GB 样机上分别为 `/dev/mmcblk0p2` 和 `/dev/mmcblk0p1`。

## 源码和组件

| 路径 | 内容与来源 |
| --- | --- |
| [`mainline/`](mainline) | W152D 设备树、驱动、内核配置和补丁。完整基线由构建脚本按固定版本取得。[本地构建](docs/BUILD.md) |
| [`contrib/ophub/`](contrib/ophub/README.md) | 与 ophub 板型、Linux 6.12.y、内核配置和 Wi-Fi 固件的关系，以及独立版复现材料。 |
| [`gpu-hdmi-driver/`](gpu-hdmi-driver/README.md)、[`thermal-driver/`](thermal-driver/README.md)、[`cpufreq-driver/`](cpufreq-driver/README.md) | 独立镜像的 HDMI/Lima、温度与 CPU 调频驱动和实测说明。 |
| [`wifi/`](wifi)、[`usb/`](usb)、[`src/`](src) | 预览版的联网、USB 启动与探针脚本。SC2355 固件由上游固件库提供。[固件来源](https://github.com/ophub/firmware/tree/main/firmware/uwe5622_sc3255) |
| [`tools/`](tools)、[`tests/`](tests)、[`docs/`](docs) | 本地构建和打包工具、源码检查及分项教程。 |
| [`releases/`](releases/README.md) | 月度工作流、版本选择、来源校验和历史独立版索引。 |

月度发布每月 1 日 10:23 UTC 检查上游最新 W152D 镜像，并另附 ophub stable 6.12.y 的最新完整内核包。镜像内置版本和独立内核包版本可以不同。来源和哈希在同批 `sources.json` 与 `SHA256SUMS` 中。[发布流程](releases/README.md)

感谢 mmlxm2025 和 haospage 参与驱动适配和实机复测。[贡献记录](https://github.com/Zlion-Y/w152d-armbian/pull/1) · [第三方来源](docs/THIRD_PARTY.md)
