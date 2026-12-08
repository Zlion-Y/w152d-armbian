# U-Boot USB 入口与恢复

适用于提示符为 `gxlx4_bt203#` 的 W152D 原厂 U-Boot 2019.01。USB 优先设置会先打开 USB3 和三个 USB2 口的供电，然后调用原厂 USB 入口，执行启动盘 FAT 分区里的 `aml_autoscript`。[原帖 #3770](https://github.com/ophub/amlogic-s9xxx-armbian/issues/3770)

## 一次性配置 USB 优先

1. 按[主教程](../README.md#2-校验并写入-u-盘)写好 U 盘。连接 TTL 串口，参数设为 **921600、8N1、无流控**。盒子上电时按 **Ctrl+Z** 中断倒计时。
2. 执行 `printenv bootcmd`，把完整原值复制到电脑留作恢复。
3. 依次执行下面两行。第一行整行粘贴，第二行保存到 U-Boot 环境区。

```text
setenv bootcmd 'gpio set GPIOAO_11; gpio set GPIOC_2; gpio set GPIOC_3; gpio set GPIOC_4; gpio clear GPIOH_6; setenv w152d_bootargs "${bootargs}"; run recovery_from_udisk; setenv bootargs "${w152d_bootargs}"; setenv w152d_bootargs; run common_dtb_load; run storeboot'
saveenv
```

串口确认保存成功后，插上刷好的 U 盘并重启。首次使用只插一只 USB 存储设备。正常情况下，插盘优先进入 Armbian，关机拔盘后回到原厂系统。需要写入内置 eMMC 时，使用能从内置盘加载 `/boot.scr` 的专用安装流程。[eMMC 安装教程](EMMC_INSTALL.md)

## USB2 Hub 和三个外置口

`GPIOAO_11` 打开 USB3 供电。`GPIOC_2`、`GPIOC_3`、`GPIOC_4` 打开三个 USB2 口的供电，`GPIOH_6` 拉低使板载 Hub 可见。四个外置口均有冷启动实测记录。[实测验收 #3770](https://github.com/ophub/amlogic-s9xxx-armbian/issues/3770)

插盘仍进入原厂系统时，先只保留这一只 U 盘并换到 USB3 口冷启动。可在 U-Boot 用 `usb start` 和 `usb storage` 检查枚举，并用 `printenv bootcmd` 确认保存的启动设置。[常见问题](GETTING_STARTED.md#5-常见问题和恢复)

## 回到设备自带启动路径

先在 Armbian 执行 `sudo poweroff`，关机后拔掉 U 盘并重新上电。若要恢复修改前的启动顺序，再次进入 U-Boot，将下面第一行的占位文本替换为之前备份的完整命令，执行后保存。

```text
setenv bootcmd '之前记录的完整命令'
saveenv
```

早期 USB 预览版还可以在电脑上删掉 `w152d/mainline/continuous`，把 `boot.arm` 写成四字节 `STOP`，再安全弹出。下一次 U 盘脚本将返回 U-Boot，后续由设备启动顺序决定。
