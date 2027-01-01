# ARTIFACTS — 待命镜像与构建产物哈希登记

> 用途：任何时间点对工作区镜像/产物做完整性复核；**每次刷写前必验**。
> 登记日：2027-01-02 · 位置均为工作区（不入库文件，仓库不携带任何原厂二进制）

## 待命镜像（工作区 `UDP-3ii_DFU只读探测\`）

| 文件 | 位置 | 大小 | SHA256 |
|---|---|---|---|
| `udp3ii_revc_dfu.bin`（**canonical**，rev-C 待刷） | `.temp\` | 119808 | `9AAE8A1E4502B04FCC2B447207E7D1C078BDBD94C7283544BE5AAA0E9CE49E8B` |
| `udp3ii_revc_dfu_rebuild.bin`（复现验证产物） | `.temp\` | 119808 | 同上（**逐位一致**，2027-01-02 复现验证） |
| `udp3ii_fw_patchtest_crc.bin`（canary，曾实机验证） | `dump\` | 119808 | `86E1BB22035A5B4E351934AD594A94F8788BC42E6BBCD4D55FE355A09AC231D2` |
| `udp3ii_fw_upload_20261231_212250.bin`（原厂升级镜像备份） | `dump\` | 119808 | `7B23C77815D772D6EC5D2F81E428E9A5DA5131C6391E90FE19FCE905699D4BC2` |

## 构建锚点（复核构建是否偏离产线）

| 项 | 值 |
|---|---|
| 容器 w2（E2 CRC） | `86ec4b09` |
| tile0 可加载镜像 | 45628B → b1 压缩 31625 / 流区 38884 |
| tile1 可加载镜像 | 2474B → b2 压缩 1850 / 流区 78328 |
| 容器自检锚点 | `raw[0:4]==vendor[0:4]` 且 `raw[0x0C:0x7E2]==vendor[0x0C:0x7E2]` |
| 产线 .xe（2027-01-02 复现重建版） | 2535088B，md5 `a1ba2f6d4b480f85d7d8817972a24121` |
| 产线 watchdog.xc | md5 `ccf9199d328d92d98b48ca9c04a9e203` |
| 产线 watchdog.c | md5 `b519ed57dd68df683f2729de128dd174` |
| 产线 udp3ii.xn / user_main.h | md5 `48004d4beed3a089a908f9b6b5c048b8` / `401bef7e378f37111b254fbd23481cb1` |

> 注：canonical .xe（01:41 产线首构建）已被 xsim 仿真变体覆盖且未及备份——**canonical 锚以 split ELF（rsplit_revc）与 DFU bin 为准**；复现重建已证明从产线源码可逐位重建出同一 DFU bin。

## 服务器 /tmp 易失备份（重启丢失；IP 见本地 LOCAL-ACCESS.md）

| 路径 | 内容 |
|---|---|
| `/tmp/watchdog.xc.prod` | 产线 watchdog.xc 备份（md5 ccf9199d…） |
| `/tmp/wd_prod_rebuild.xe` | 复现验证的重建 .xe（md5 a1ba2f6d…） |
| `/tmp/rsplit_revc/` | canonical split ELF（含 image_n0c0_2.elf 等） |
| `/tmp/rsplit_revc2/` | rebuild split ELF |
| `/tmp/wdsim/` | xsim 仿真台（a2_full.xe、wd2_*.xe、logic*.log、a2_run.log） |

## 复核命令（PowerShell，工作区）

```powershell
Get-FileHash .temp\udp3ii_revc_dfu.bin -Algorithm SHA256   # 应等于上表 canonical 行
Get-FileHash dump\udp3ii_fw_upload_20261231_212250.bin -Algorithm SHA256  # 刷写前必验
```
