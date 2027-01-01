# UDP-3ii rev-A bring-up firmware (stage VI)

自研固件的第一个可编译版本。板级文件由厂商固件逆向证据推导，构建于云服务器
lib_xua 5.5.0 + XTC 15.3.0（构建环境见 [server/build-server-setup.md](../server/build-server-setup.md)）。

## 端口映射（rev-A，XU216-512-TQ128）

| tile | 端口 | 功能 | 证据来源 |
|---|---|---|---|
| 0 | 1B/1C/4B | QSPI flash (CS/SCLK/SIO) | 参考布局；厂商 24 口初始化表提示 rev-B 观察点为 4E |
| 0 | 1A | PLL_REF | 同上（留用） |
| 0 | 1E | I2S BCLK（时钟口） | 固件 0x40dac `getts/setpt ts+100` 半周期定时证据 |
| 0 | 1P | I2S LRCLK（兼 DSD_CLK） | 固件 LRCLK 口交替写 |
| 0 | 1N | I2S DAC0（PCM 数据；DSD DAC0） | 厂商输出主循环 `out PORT_1N` |
| 0 | 1O | DSD DAC1 | 同上（数据对 1N+1O） |
| 0 | 1F | MCLK_IN | lib_xua USB 音频反馈计算（mclk 计数口在 tile1） |
| 0 | 4A | I2C（ES9038 寄存器，bring-up 未用） | 保留 |
| 1 | 1H/1J/1K/1I/1E/1F/1G/8A/8B | XUD USB 组 | 216-MC 同款（XU216 USB 在 tile1） |
| 1 | 1L / 16B | MCLK_IN_USB / MCLK_COUNT | USB 异步反馈采样计数 |

## 构建

`bash ~/udp3ii_build/build216.sh` on the build server. 关键覆盖（Makefile）：

```
-DI2S_CHANS_DAC=2 -DI2S_CHANS_ADC=0 -DDSD_CHANS_DAC=0
```

（216-MC 应用层默认 8 声道，应用侧 `#ifndef` 包装可被命令行覆盖；库默认钩子
`AudioHwConfig` 为 weak no-op，勿自写应用存根，签名是 5 参。）

产物：`bin/2AMxxo2xxxxx/app_usb_aud_xk_216_mc.xe`（Build Complete；tile[1]
43456/262144，余量充足可放 DSP）。**.xe 二进制按仓库声明不发布。**

## 已知观察点（rev-B 待验证）

- xmap：XS1_PORT_1I（tile1 / USB FLAG0）在 TQ128 封装无引脚——若实机 USB 枚举异常，调整 USB flag 组合
- flash 若启动失败：rev-B 将 SIO 从 4B 换 4E（厂商 24 初始化表的暗示）
