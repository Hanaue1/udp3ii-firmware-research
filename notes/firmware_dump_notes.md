# UDP-3ii 固件回读（DFU Upload）记录

## 结果

- 时间：2026-12-31 21:22:50
- 方式：`dfu_upload_probe.py`（Thesycon TUSBAudio API：`TUSBAUDIO_StartDfuUpload(0, 0, 0)` → 轮询 `GetDfuStatus` → `GetFirmwareImageSize(flags=1)` → `GetFirmwareImage` → `EndDfuProc`）
- 状态流水：Idle → Initializing → EnteringDfuMode → InProgress（每次约 4200 字节）→ EnteringAppMode → Finished
- 大小：**119808 字节（0x1D400）**
- SHA-256：`7b23c77815d772d6ec5d2f81e428e9a5da5131c6391e90fe19fce905699d4bc2`
- MD5：`df6a2f0919cd72228f8aadba749bef38`
- 文件：`dump/udp3ii_fw_upload_20261231_212250.bin`
- 回读后设备状态：Enumerate=1，Open 成功，采样率 44100，PnP 显示 `JC USB Audio 2.0`（MEDIA 与 JCAUDIOUsbAudio_sc 两项 OK）→ 已正常回到 APP 模式

## 初步观察

- 前 0x50 字节像头部/地址表：`7b 8a ff 00 51 78 b7 50 eb 77 ee 06 02 00 00 00 0c cb 80 00 80 00 00 00 0c cb 80 00 40 00 00 00 ...`，0x50 起为 XCore 指令样式（`00 0f 02 ee ...`）
- 各 16 KB 块熵约 7.0–7.5（正常代码密度），无明显压缩痕迹
- 全文件搜不到 ASCII/UTF-16/UTF-32 的 `JC AUDIO`、`DFU`、`XMOS`、`Audio` 等字符串，也没有 USB 配置描述符字节（`09 21 07 FA 00 40 00 10 01` 等）→ 该 target 可能只是升级/应用镜像，或字符串在别处/由代码生成
- 末尾 208 字节全 0 填充

## 下一步（破解方向）

1. 用 XMOS XTC 工具链（xcore-objdump 等）或带 XCore 支持的 Ghidra 反汇编；本机目前没有装 XMOS 工具
2. 尝试 `StartDfuUpload` 的 targetIndex = 1、2… 看是否还有其它目标镜像（仍属只读放行范围）
3. 在固件里找 USB setup 请求分发 / vendor 请求处理 / DFU 实现，判断是否存在隐藏的 PC 调参命令
4. 结合 UAC2 描述符：AudioControl 无 Feature Unit、无 Extension Unit → 若无 vendor 请求处理，则 PC 调参无固件基础，只能改固件

## 追加记录（继续研究）

### targetIndex 扫描（`dfu_upload_targets.py`）
- targetIndex 1：成功，119808 字节，SHA-256 与 target 0 完全一致 → target 0/1 指向同一镜像
- targetIndex 2、3：`TUSBAUDIO_StartDfuUpload` 返回 `0xEE000035`（被拒绝）→ 设备只暴露一个固件目标
- 扫描后设备自动回 APP 模式（Enumerate=1、采样率 44100、PnP 两项 OK）

### Ghidra 反汇编环境（已装，位于 D:\Tools）
- `D:\Tools\ghidra_12.2_PUBLIC`（Ghidra 12.2）+ `D:\Tools\jdk-25.0.5.1+2`（JDK 25，Ghidra 12.2 要求）
- xCORE SLEIGH 扩展（Ghidra-Rare v1.1.0，`xCORE:LE:32:XS1/XS2/XS3`）已装到用户扩展目录
- 无头导入成功：`-processor "xCORE:LE:32:XS2" -loader BinaryLoader -loader-baseAddr 0x0`

### 反汇编初步结果：镜像不是从 0 开始的裸 XCore 代码
- 从 0x50 强制反汇编得到 28 条不连贯指令（大量 `stw r0,r0[0x0]`）；从 0x54 只能解出 1 条（`clz r4,r0`）→ 0x50 附近不是可执行代码入口
- XU216 数据手册的 ROM boot image 格式：`32-bit 字数 s` + `s×4 字节程序` + `32-bit CRC（或 0x0D15AB1E 表示无 CRC）`
  - 文件开头 dword `0x00FF8A7B` 不是合理字数；0x50 处 `0x32CD`=13005 字经 CRC32 校验也不匹配
  - 全文件按 2 字节对齐扫描，无任何 size+crc32 命中的内嵌 boot image，也无 `0x0D15AB1E` 标记
- 结论：119808 字节是一层 **xflash upgrade image 容器/头部**（0x50 字节头 + 之后的数据），不是纯代码镜像；需先弄清容器格式（或找 XMOS 工具解析），才能定位代码段再反汇编

### 容器格式调查（继续）
- 拉取了 XMOS 官方开源代码到 `D:\Tools\xmos_src`（sw_usb_audio、lib_xua、lib_dfu、sw_flashlib_examples）
- `lib_dfu/lib_dfu/flash/quad/dfu_flash.c` 证实：DFU Upload 读到的是 libflash 的 upgrade image 原始字节（`fl_startImageRead(&upgrade_image)`，长度为 `upgrade_image.size`），即 119808 字节就是 xflash 生成的 upgrade image 原样
- lib_xua 文档（doc/rst/sw_dfu.rst）确认 DFU 1.1 流程与「upload/download 的对象是 firmware upgrade image」，但没有写镜像文件的字节格式
- 可用 Ghidra 脚本 `ScanStarts` 扫描 0x40–0x300 的候选起始偏移：各候选在 0x400 窗口内只解出 30–40 条、且是 `setc res[r3],0x3f` 一类不重复的随机模式，看不出有效代码 → 需先搞清 upgrade image 头
- xcore.com（406）、CSDN（521）反爬取不到；需要 XMOS XTC 工具链（下载要开发者账号）里的 xflash 或格式文档来拆容器

### 容器破解成功：xflash 镜像是逐字节 bit-reverse 存的
- 找到 XMOS 开源的 sc_flash（github.com/xcore/sc_flash，`module_flash/src/flashlib.c`）：镜像头字段用 `sortBits()` 存取，`sortBits(x) = byterev(bitrev(x))` 等价于**逐字节位反转**（bitrev8）
  - image tag：`IMAGETAG = 0x1a551e5`，`IMAGETAG_13 = 0x0ff51de`（tools 13 新格式）
  - 新格式：`version = sortBits(header[5])`，`size = sortBits(header[6])`
- 实测验证：`sortBits(0x00ff8a7b) = 0x00ff51de = IMAGETAG_13` ✓；`version = 1`；`size = 0x1d330 = 119600`
  - dump 总长 119808，119600 之后 208 字节为 0 填充，对得上
- 对整份 dump 逐字节 bitrev8 得到逻辑镜像：`dump/udp3ii_fw_decoded.bin`
  - SHA-256 `4072e269f9fce4c5f82a07f1c1f9864414f82eeaa4b204f039c5e819a8f43d5d`
  - 解码后字符串出现：JC AUDIO、Analogue 1/SPDIF 1、Clock Selector、Internal Clock、USB Audio 2.0、iAP Interface、DFU
  - 解码后 0x50 起在 Ghidra（xCORE:LE:32:XS2）从 0x50 反汇编，得到 646 条连续有效指令（`entsp` / `ldaw cp` / `set cp` / `bl ...`）→ 代码入口找到
- 复现脚本：`decode_firmware.py`

### 全镜像反汇编（进行中）
- `entsp` 函数序言的字节模式为 `00 f0 4x 77`（如 `entsp 0x0`=0xF000/0x7740）；全镜像命中 46 处，偶数对齐 29 处
- Ghidra 脚本 `BulkDisasm.java` 以这 29 个地址为种子 + 0x50 启动流程：共解出 **1349 条指令**（0x54–0x1bcd6），分布零散（按 4KB 页 0–690 条不等），仍未覆盖全部代码；0xb7xx 一段是把跳转表当代码解了
- 未见 EP0 请求分发 / VendorRequests 钩子的踪迹（`ldc rX,0x40/0xc0` 只在 0x602/0x658 出现，是别的用途）
- 清单：`dump/ghidra_listing_bulk.txt`
- 下一步：找 XMOS 线程入口表（par 线程 / init），或用 lib_xua ep0 特征常量（bRequest=6 GET_DESCRIPTOR 等）在整个镜像里定位 EP0 线程

### 终止符生长反汇编（GrowDisasm）
- 脚本 `GrowDisasm.java`：在每条终止指令（retsp 等）之后取下一个地址当新入口，反复迭代
- 结果：初始 1330 → pass0 1352 → pass1 1356 → pass2 无新增，**收敛在 1356 条指令**（0x54–0x115ce）
- 按平均 ~2.4 字节/条估算约 3.3KB 代码，镜像 119600 字节 → 大部分区域是数据或入口不在这几种启发式里
- 仍未定位 EP0 分发 / vendor 请求分支；清单：`dump/ghidra_listing_grow.txt`

### 头部字段与 EP0 特征搜索（未果）
- 头部 0x2c–0x50 的字段：0x34、0x3c、0x54、0x1d6、0x7ac、2、0x262e、0xa064、0x10002、0x4cb3 → 像段偏移/入口表（0x7ac、0xa064 恰好是 `entsp` 函数入口）
- 以这些头字段为种子 BulkDisasm：1062 条指令（几乎都在已覆盖区域），无新增
- 按 `ldc rX,imm` 的编码（`03 f0 imm reg`）搜 bRequest 常量 1/3/5/6/9/10/11：只命中 1、3、0xa，6/9/11 无命中（小立即数可能走 16-bit ldc 形式）
- 解码镜像内无 ELF/符号（`\x7fELF` 0 命中）

### 镜像分段与 RAM 重定位（关键进展）
- LinearSweep 全镜像（0x50–0x1d330）解出 49284 条指令（含数据噪声）、bad 字节 14754
- 在 0x7ac 发现 bootstrap 代码：
  - `ldap r11,0x7ac` → `ldap r11,0x36e74` → `ldc r1,0x262d` → 循环 `ldw r2,r0[r1] / stw r2,r11[r1]`
  - 即把 0x262d words（0x98b4 字节）从文件偏移 **0x7ac** 复制到 RAM **0x36e74**，然后 `bl 0x4068e`（= 文件偏移 0x9fc6，在复制区内）
- 镜像头字段对上：0x3c=0x7ac（block1 文件偏移）、0x44=0x262e（=0x262d+1 字数）、0x48=0xa064（block2 起始）、0x50=0x4cb3（block2 字数）
- 结构：
  - 0x54–0x7ac：启动代码
  - **0x7ac 起 0x262d words → RAM 0x36e74（block1，入口 0x4068e / 文件 0x9fc6）**
  - **0xa064 起 0x4cb3 words → 到 0x1d330 恰好结束（block2）**
- 0x9fc6 处字节 `02 f0 3a 68 02 f0 69 68 ...` 是 ldc 序列，像真正的入口指令
- 下一步：把 block1 以基址 0x36e74、block2 以其运行地址加载进 Ghidra，找 EP0 分发 / vendor 请求

### LZ 解压出应用程序（重大进展）
- block1 入口 0x4068e（文件 0x9fc6）其实是 **LZ 解压器**：标记字节 0xBA / 0xA9 / 0xDF（后面跟着 0x00 表示转义为字面量）
  - `0xBA`: len=(x>>4)+3，dist=(x&0x0F)*2
  - `0xA9`: len=(x>>6)+3，dist=((x&0x3F)+15)*2
  - `0xDF`: len=(x>>4)+3，dist=((((x&0x0F)<<8)|next)+15)*2
  - 然后从输出当前位置回拷 dist 前的 len 个字节
- 压缩流范围 0x36eaa–0x4068e（block1 相对 0x36–0x981a），解压写到 **RAM 0x40000**，完成后 `bau` 跳进 0x40000
- Python 复原解压器成功：得到 **app 52232 字节（0xCC08）**，SHA-256 `7ba4ed0d56501249e0e2878603cac1d4c4c3e3c0dcc72dfc2f6ed8d6581dea27`
  - 字符串：JC AUDIO×4、DFU×1、USB×2
  - 文件：`dump/udp3ii_app_40000.bin`，脚本 `decompress_app.py`
- Ghidra 以 base **0x40000** 反汇编 app：从 0x40000 出发得到 **3087 条指令**（`dump/ghidra_listing_app.txt`）
- app 里 ldc 常量聚类：0x45abc–0x45e90 一段出现 4/5/6/8/9/10/11/0x80 等一串 bRequest 类似常量，疑似 USB 控制请求处理；下一步验证它是否就是 EP0 分发、里面有没有 vendor 分支

### 应用镜像内的描述符与 EP0 线索（继续）
- 在 app（0x40000 基址）里定位到 USB 描述符/字符串数据区：
  - 字符串 `JC AUDIO`×4 @ 0x4aa64/0x4aa70/0x4aa88/0x4aa98，`DFU` @ 0x4aa91，`USB`/`Audio` @ 0x4aab3–0x4aacb
  - 设备描述符 @ **0x4ac60**（12 01 00 02 EF 02 01 40 2A 15 E2 88 …）
  - 配置描述符 @ **0x4ac78**（09 02 0A 01 03 01 00 C0 00）
- 0x45abc 那一簇常量经查不是 EP0 的 bRequest switch：那段代码在用 `out/in/chkct` 和 `dp[0xecc]` 资源做通道协议（操作码 0x40/0x41/0x51/0x52），属于线程间接口
- 当前 3087 条指令的清单里没有任何指令直接引用 0x4a900–0x4ad00（描述符区）→ 描述符地址很可能是 dp 相对寻址/指针表间接引用，EP0 代码尚未定位到
- 待办：确定 app 的 dp 基址与指针表，或继续恢复更多函数后再找引用 0x4ac60/0x4ac78 的代码

### app 的 dp 基址与扩大反汇编
- app 入口处：`ldap r11,0x4a4d0; set cp,r11; ldw dp,cp[0x106]`
  - cp 基址 = 0x4a4d0；cp[0x106] 在 0x4a8e8，值 = **0x4aba0** → **dp 基址 0x4aba0**
  - 设备描述符 0x4ac60 = **dp[0x30]**；配置描述符 0x4ac78 = **dp[0x36]**（对上了）
- app 内 `entsp` 候选 202 处 → 以它们为种子 BulkDisasm：**8581 条指令**（listing_app_full）
- 在 8581 条里搜 `dp[0x30]/dp[0x36]` 的引用：0 条（dp[0x3x] 只有 0x3b）→ 描述符很可能经指针表间接引用，EP0 仍未定位

### 20 分钟集中研究（指针表 + block2 解压）
- 指针搜索：0x4ac28–0x4ac5c 是一张“字符串指针表”（16 个 char* 指向 0x4aa38–0x4aae8 一带），0x4ac60 起才是设备/配置描述符结构体；全 app 搜不到任何指向 0x4ac60/0x4ac78 的 32 位字面量
- 对 app（0x40000–0x4cc08）做 LinearSweep：20464 条指令；扫全部立即数 0x4a000–0x4b500 只有 17 个（0x4a12c…0x4b4e6），没有落在 0x4ac60/0x4ac78 的 → 当前能解出的代码里没有直接引用描述符
- **发现并解压了 block2**：
  - block2 头同样先做自我复制：把 0x4cb2 words 从 0xa064 复制到 RAM 0x36d18，然后 `bl 0x49f46`
  - 0x49f46 是**第二个 LZ 解压器**：标记 {0xF6, 0xDF, 0xDE}，压缩流 0x36d4e–0x49f46，输出到 0x40000
    - 0xF6: len=(x>>5)+3, dist=(x&0x1F)*2
    - 0xDF: len=(x>>6)+3, dist=((x&0x3F)+31)*2
    - 0xDE: len=(x>>4)+3, dist=((((x&0xF)<<8)|next)+31)*2
  - Python 解压成功：**app2 116949 字节（0x1c8d5）**，sha256 5dedb829…e92925；几乎没有字符串（只有 MQADecoder/MQARenderer 噪声）
  - Ghidra 以 0x40000 反汇编 app2：5718 条指令（listing_app2_initial）
  - 推测：镜像含两份解压后的程序——app1（52KB，带 USB 描述符/字符串）与 app2（117KB，无字符串），可能是 XU216 两个 tile 的程序或两份变体
- 产出：`decompress_app2.py`、`dump/udp3ii_app2_40000.bin`、`dump/ghidra_listing_app2_initial.txt`

### 找到 EP0 / USB 请求处理代码（app1）
- `dualentsp` 指令模式（`.. 7f .. f9`，如 `84 7f 05 f9`）不在之前的 entsp 扫描里 → 补扫 28 处，与 202 个 entsp 合并成 230 个种子：BulkDisasm → **11896 条指令**（listing_app3）
- 用 `dp` 索引反查：在线性扫描清单里发现 0x40618–0x40628 一段：
  - `ldaw r0,dp[0x36]`（配置描述符）、`ldaw r2,dp[0x30]`（设备描述符 0x4ac60）、`ldc r3,0x12`（18 字节 = 设备描述符长度）→ `bl 0x45526` —— 就是把设备/配置描述符塞进回复的标准 GET_DESCRIPTOR 路径
- 0x4031c–0x403c0 附近识别出 UAC 类请求处理（bRequest 0x1/0x9/0xb、0xa1/0x21 等分支），属 AudioClassRequests 一类逻辑
- 在 EP0 区域（0x40000–0x40a00）没有找到 bmRequestType=0x40/0xC0 之类的 vendor 分支立即数；全 app 也没有 0xF1（XMOS_DFU_REVERTFACTORY）
- app 内字符串无 MSOS / WINUSB（bcdUSB=0x0200，本来也没 MSOS 描述符）；DFU 功能描述符字节（09 21 07 FA 00 40 00 10 01）在 0x4ad79 与 0x4adb2 出现两处（运行态 + DFU 态配置）
- 目前证据倾向：EP0 只有标准请求 + UAC 类请求 + DFU 类请求，没有给 PC 调参用的 vendor 请求/接口

### app2 补充
- app2 的运行时：`cp = 0x5b500`，`ldw dp,cp[0x90]` → dp=0x5ba60；app2 范围 0x40000–0x5c8d5
- app1 与 app2 前 0x20 字节完全相同（同一套 C 运行时启动 stub），0x20 起分叉（各自 cp/dp 等）；推测分别为 XU216 两个 tile（USB tile / audio tile）的程序
- 阶段汇总另见：`阶段报告.md`

### app2 扩大反汇编
- app2 内 `dualentsp` 类模式 63 处，与 93 个 entsp 合并 156 个种子 → BulkDisasm 得 **36422 条指令**
- 分布均匀覆盖 0x40000–0x5bfff（每 16KB 约 4–6 千条），数据在末尾 0x5c000 之后
- 常量里能看到 0xac44(44100)、0xbb80(48000) 各 1 次 → 像与音频/采样率相关，但无 USB 字符串
- 清单：`dump/ghidra_listing_app2_full.txt`

### EP0 描述符引用的 dp 槽位确认（app1）
- dp=0x4aba0；EP0 代码引用的槽位值核对：
  - dp[0x22]=0x4ac28 → 字符串指针表（0x4ac28 内容是 0x4aa38…）
  - dp[0x30]=0x4ac60 → 设备描述符（首 dword 0x02000112 = 12 01 00 02）
  - dp[0x36]=0x4ac78 → 配置描述符（首 dword 0x010a0209 = 09 02 0A 01）
  - dp[0x44]=0x4acb0 等 → 配置描述符内部字段/其它描述符
- 0x40600 的 `ldaw r2,dp[0x22]` 等指令与 0x40618/0x40620 一起，构成 GET_DESCRIPTOR 的回应构造代码

### 黑盒实测：vendor 请求被 STALL（无 handler）
- 用 Ghidra 反编译 `JCAUDIOUsbAudioapi_x64.dll` 的 `TUSBAUDIO_ClassVendorRequestIn`，参数表 10 个：
  `(handle, 1, 0, bRequest, wValue, wIndex, wLength, dataBuf, &bytesReturned, 64)`
  （与 GoXLR-utility 的 Rust 绑定 `VendorRequestIn = fn(u32,u32,u32,u32,u32,u16,u16,*mut u8,*mut u8,u32)` 一致）
- 实测：打开设备后对 bRequest ∈ {0x00,0x01,0x02,0x03,0x04,0x05,0x20,0xF1} 发 vendor IN（wValue=0,wIndex=0,wLength=4），
  **全部返回 0xEF000004 = TSTATUS_USBD_STATUS_STALL_PID**（用 TUSBAUDIO_StatusCodeStringA 解码确认）；bytesReturned=0
- 调整第二个参数（0/1/2/3）结果相同，都是 STALL
- 结论：设备固件没有可用的 vendor 请求处理（IN 方向），与静态分析一致 → PC 端没有调参通道
- 探测脚本仅发 IN（只读）请求，未发 OUT

### 改固件技术路线（准备工作，尚未刷写）
- 实现 `repack_firmware.py`：app1 → LZ 重压（等价格式 0xBA/0xA9/0xDF，lazy 匹配）→ 压缩 38838 B（≤ 原 0x97E4=38884）→ 尾部用字面量 0 补满 → 回填 decoded 0x7E2..0x9FC6 → 全镜像 bitrev8 → 得到可刷的 upgrade image
- 自检：repack(none) 的产物解码后 = app1 + 46 个 0（多出的 0 落在 app1 之后，原 SRAM 本来为 0）；解码正确
- 生成测试镜像 `dump/udp3ii_fw_patched_test.bin`（app1 里把第一个 "JC AUDIO" 改成 "JC AUDIT"，长度不变）→ 重压后解码可见 "JC AUDIT"
- 观察：原镜像里有 4 处 "JC AUDIO" 字符串，改第一处即造出一个可肉眼验证的「无害补丁」
- 下一步（需用户确认）：用 Thesycon API 的 LoadFirmwareImageFromFile + StartDfuDownload 把原样镜像/测试镜像写回，验证写入+回读；风险：可能卡 DFU 模式，有原 dump 可重刷兜底
- 备注：header 的 0x0aed1e8a / 0x6077eed7 未知（未找到与常见 CRC/哈希的对应），可能是时间/ID；若 boot 有未知校验，风险自负（失败应回退 factory）

### 刷写前安全核查 + dfu_flash.py（2026-12-31 会话续，仍未刷写）
- **镜像头定案**：w[2]=0x6077eed7 是 Unix 时间戳 → 2021-04-15 07:44:23 UTC（固件构建时间）；w[1]=0x0aed1e8a 对整镜像/头部/引导段/块段/app1/app2/raw 的 CRC32/adler32/sum32/xor32 全部不命中 → 不是标准数据校验。sc_flash flashlib.c 的镜像扫描（fl_getFactoryImage / fl_getNextBootImage）**只比对 tag，不校验 CRC** → 镜像头无校验障碍
- **重打包差异核对**（.temp/fw_safety_check.py）：repack(none) 与 patched_test 相对原始解码镜像的字节差异 **100% 位于 block1 压缩流区间（约 0x7e2–0xa5c6，各 37814/37864 字节）**；头部 0x0–0x54、引导代码 0x54–0x7ac、block2 0xa064+ 与原镜像**逐字节一致** → ROM→二级loader→引导代码→解压器 的启动路径零改动，仅 LZ 流内容变化
- **lib_dfu 源码确认**（D:\Tools\xmos_src\lib_dfu-develop）：
  - flash 布局：扇区 0 = [字数s][二级boot loader][CRC]（ROM 格式，DFU 升级**永不触碰**）→ 工厂镜像 → 升级镜像（更后扇区）
  - DFU download 走 fl_startImageReplace（只擦升级镜像区）→ fl_writeImagePage（256B/页，含 verify）→ fl_endWriteImage
  - **升级镜像无效时设备自动回退工厂镜像**（lib_dfu.rst 原文："If the upgrade image is invalid, the factory image will be loaded"）
  - XMOS_DFU_REVERTFACTORY（bRequest 0xF1）可主动擦除升级镜像回工厂
- **Thesycon DLL 下载 API 定案**（导出表 + Ghidra headless 反编译，脚本 D:\Tools\ghscripts\DecompDfu.java）：
  - `TUSBAUDIO_LoadFirmwareImageFromBuffer(buf, size)`
  - `TUSBAUDIO_LoadFirmwareImageFromFile(wchar_t* path)`（宽字符路径）
  - `TUSBAUDIO_StartDfuDownload(deviceIndex, targetIndex, flags)`（与实测过的 StartDfuUpload(0,0,0) 同构）
  - `TUSBAUDIO_StartDfuRevertToFactoryImage(deviceIndex, flags)`、`TUSBAUDIO_UnloadFirmwareImage()`
- **新工具 `dfu_flash.py`**：默认 dry-run（镜像自检 IMAGETAG_13/size/总长 119808 + 与机内差异报告，不加载 DLL 不碰设备）；`--execute --yes` 刷写（备份基线 → Load → StartDfuDownload(0,0,0) → 轮询 GetDfuStatus → EndDfuProc → 等设备回 APP）；**失败自动刷回原始 dump（重试 2 次）**；`--verify-dump` 刷后回读比对哈希；`--revert-factory` 最后兜底
- dry-run 实测：原始 dump（0 字节差异）、udp3ii_fw_patched.bin、udp3ii_fw_patched_test.bin 三镜像自检全过
- probe_baseline 复测（23:45）：设备在线（根集线器 port 7）、DFU Idle、config sha256 与 22:26 基线一致（71bc28e9…）、string[1]="JC AUDIO"（=iManufacturer，改 JC AUDIT 后可用此只读验证）
- **建议三步安全阶梯**：① 回刷原始字节（内容与机内 100% 一致，只验证 DFU 写入链路，内容风险为零）→ ② 回刷 repack(none)（验证重打包+设备端解压链路）→ ③ 回刷 JC AUDIT 测试镜像（验证字符串补丁，probe 看 string[1] 变化）
- 本会话未执行任何写设备操作

### 设备端解压器逆向 + 重打包流最终验证（2026-12-31 会话续二：离线研究收尾）
- 用户决策：暂不刷写，先离线研究，有把握后再申请
- Ghidra headless 反汇编引导区（0x54）与解压器（0x9fc6）→ `dump/ghidra_listing_boot_dec.txt`（710 条指令）
- **解压器（文件 0x9fc6..0xa060 = RAM 0x4068e..0x40728）精确语义**（逐条从反汇编推导）：
  - r0/r1/r2 = 0xBA/0xA9/0xDF；r3 = 解压器自身位置（ldap 自我定位）→ **循环上界 = 输入指针到达 0x4068e，输入驱动**
  - 输出基址 r4 = 0x40000；r5 = 0x40000（完成后 `bau r5` 跳入 app1 入口）
  - BA: len=(x>>4)+3, dist=(x&0xF)*2；A9: len=(x>>6)+3, dist=((x&0x3F)+15)*2；DF: len=(x>>4)+3, dist=((((x&0xF)<<8)|x2)+15)*2
  - **marker 后跟 0x00 = 转义字面量**（三种 marker 通用，反汇编 0xa000–0xa004 证实）
  - 拷贝循环逐字节重算源地址（r4 - dist，重叠拷贝正确）；解压器内**无任何校验/和**
  - 0xa03e 后为死代码（跳过），直接 bau 0x40000
- 与 repack_firmware.py 编码器逐项比对：三种 token 的 len/dist 公式、转义规则全部一致；边界安全：BA n=0 需 dist=0（不可能）；A9 n=0 需 dist=30 但 dispatch 顺序使 dist=30 走 BA 分支（结构上不可能）；DF n1=0 被 enc_ok 显式排除；len≤18/dist 偶数/DF dist≤8220 均满足
- **独立验证器** `.temp/device_exact_decode.py`（全新实现，不依赖旧 decompress_app.py）：
  - 原始流（0x7e2..0x9fc6）→ 解码 == app1，52232 字节逐字节一致 ✓
  - udp3ii_fw_patched.bin：解压器代码区(0x9fc6-0xa060)、头部+引导+cp/dp 表(0x0-0x7e2)、block1 尾段、block2(0xa064+) 与原镜像逐字节一致 ✓；解码 = app1 + 46 个 0（落在 app 镜像 0x4CC08 之外的未初始化区，CRT 自行初始化，无害）✓
  - udp3ii_fw_patched_test.bin：同上结构一致 ✓；解码 = 改后 app1（"JC AUDIT" @0x4AA64）+ 45 个 0 ✓
- 修正早期笔误：block1 流区上界应为 0x9fc6（流区 0x7e2..0x9fc6 = 0x97E4 字节，其后 0x9fc6..0xa060 才是解压器代码）；repack_firmware.py 本就只替换流区切片，解压器代码不受影响，已逐字节确认
- **结论：重打包链路已在设备端语义层面完全验证**。剩余风险仅：① Thesycon 下载 API 首次实际调用（第①步刷内容一致的原始镜像规避）② 闪写数秒窗口内断电（物理风险）③ flash-0 二级 loader 若有未知校验失败 → 自动回退工厂镜像（可恢复路径）
- 下一步：向用户申请按三步阶梯刷写

### 三步阶梯实战结果（2026-01-01 凌晨，重大发现 + 完整恢复）
- **第①步（回刷原始镜像）成功**：DFU download 119808/119808 Finished；补做回读（注意：GetFirmwareImageSize/GetFirmwareImage 必须在 EndDfuProc 之前调用，之前脚本顺序错误致回读失败，已修复 dfu_flash.py/step1_verify.py）→ 机内镜像 sha256 7b23c778… 与原始 dump 逐字节一致 ✓；设备正常回 APP，config 哈希与基线一致 ✓
- **第②步（原样重打包镜像）失败 → 触发自动安全网**：DFU download 本身完成（Finished），但设备重启后**没有以 JC AUDIO 枚举**，全总线无 VID 152A；随后发现设备以 **「Gustard USB Audio 2.0」（VID 20B1:3033，bcdDevice 0x0f1a）正常出声**。经用户确认"是同一台设备，名字变了"
- **重大发现：UDP-3ii 的工厂分区烧的是 Gustard（歌诗德）版固件**——JC AUDIO 是同 XMOS 方案的贴牌。这解释了：
  - 第②步镜像被 flash 启动加载器判定**无效 → 自动回退工厂镜像**（libflash 承诺的安全网真实生效，设备硬件零损伤）
  - 判"无效"证明**镜像内存在我们未破解的数据校验**（头 w1/w2 未动、仅 block1 压缩流字节不同即被拒 → 最可能是 w1=0x0aed1e8a 对压缩流的覆盖校验；之前离线假设检验的范围不含新改的流区组合）
  - 第②步在此止步=阶梯设计起效：fail-fast，没有盲目进入第③步（其内容同为重打包流，会被同样拒之门外）
- **恢复过程**（用户确认方案后执行）：
  - Thesycon 现有驱动只认 VID_152A&PID_88E2，不认 20B1:3033 → 从歌诗德官网下载 XMOS 通用驱动 Gustard_UsbAudio_v6.16（D:\Tools\gustard_drv），静默安装到 C:\Program Files\Gustard（INF 确认覆盖 VID_20B1&PID_3033；API DLL=GustardUsbAudioapi_x64.dll ver 0x50010，DFU 导出齐全）
  - dfu_flash.py 增加 UDP3II_API 环境变量切换驱动（gust→Gustard 驱动刷工厂模式态；默认 jc）
  - 经 Gustard 驱动把原始 JC AUDIO 版镜像刷回升级区 → 设备重启即以 JC USB Audio 2.0（152A:88E2）枚举
  - 终态三通道验证：字符串/描述符全回 JC AUDIO，config sha256 71bc28e9… 与基线一致；Thesycon 枚举 1 台、采样率 44100（出声中）、DFU Idle；升级区回读 119808 B sha256 7b23c778… 与原厂内容逐字节相同 ✓
- **结论与状态**：
  - 设备现状与购买时完全一致（升级区=原厂内容，工厂区未动过），foo bar 出声正常
  - DFU 写入通道（第①步）已被证实可用；但**重打包链路在真机上被启动加载器的数据校验拦截**，改固件路线必须先破解该校验（首选方向：拉 XMOS xflash/tools 源码找 image header 生成逻辑，弄清 w1/w2 究竟覆盖什么区间）
  - 意外收获：设备拥有第二身份「Gustard」（20B1:3033 工厂固件）+ 已装 Gustard 驱动 → 以后设备即使只剩工厂镜像也可刷写（第二恢复通道）；Gustard 驱动建议保留
  - dfu_flash.py 的"45 秒未回 APP"告警在跨 VID 恢复场景必然误报（刷完设备换成另一家 VID，当前 API 看不见）——按 PnP/双 API 判断即可，不必改代码结构

### 镜像 CRC 破破破破！（2026-01-01 深夜·改机链路全线打通）
**核心成果：UDP-3ii 升级镜像的启动校验算法已完全破解，自定义固件已实机运行。**

- **oracle 实验链**（失败模式=回退 Gustard，均零损伤）：
  - EXP-1（改 0xa060 块1尾部 4 字节）→ 被拒；EXP-3（改 0x1d32c 末词）→ 被拒 → 证明存在数据校验且这些位置在校验域内
- **权威源码获取**：从 ghr.io 匿名拉取 ghcr.io/xmos/xcore_builder Docker 层（617MB/5 层，registry API + anon token），提取 XTC 15.3.0 工具链（D:\Tools\xtc_builder\layer_03.tar 含 bin/xflash、**target/lib/xs2a/libstage2loader.a**、xflash 手册 PDF）
- **libstage2loader.a 解包**（.temp\unpack_s2l.py 等）：Stage2Loader_CalcCRC 使用 XS2 硬件 `crc32` 指令（poly 0xEDB88320 常量在 .cp.rodata）；SetImageCRC 把结果存 image+8
- **E2 镜像 LFSR 引擎**（从 xflash 的 XFlash_Utils::CalcCRC 位循环提取）：
  ```
  per word w: for 32 bits: inb = w&1; out = crc&1; crc = (crc>>1)|(inb<<31); if out: crc ^= 0xEDB88320  [w >>= 1]
  CRC = ~E2(0xFFFFFFFF, words[0x0C..0x1D334))    # 词按 <I 读自 dec 域
  ```
- **数值复现**：CRC(原始镜像)== 0x6077eed7 == 头部 w2（此前一直误判为"构建时间戳"）——**w2 才是全镜像校验和，写入 header+8（dec 偏移 0x08）；w1 是别的东西（大概率真是时间戳/构建ID，不参与校验）**
- 设备侧语义：flash loader 启动时验算 w2，不符 → 回退工厂镜像。EXP-1/EXP-3/第②步全部由此解释（改了数据没重算 w2）
- **工具**：`image_crc.py`（校验+`--fix` 重算写入 w2）；dfu_flash.py 自检已接入 CRC 验证，且放宽"头部不变"约束为"仅允许 w2 变更"
- **实机验证（2026-01-01 深夜）**：
  1. 刷 `udp3ii_fw_patched_crc.bin`（自研重压缩镜像 + w2=fca7368c）→ **设备以 JC AUDIO 正常启动**（此前未修 w2 时被拒）✓；升级区回读哈希=该镜像 ✓；出声 44100Hz ✓
  2. 刷 `udp3ii_fw_patchtest_crc.bin`（JC AUDIT 字符串补丁 + w2=56b4d1db）→ **probe 读到 iManufacturer="JC AUDIT"** ✓（原为 JC AUDIO）——自定义内容生效的直接证据
- **完整工具链沉淀**（工作空间 UDP-3ii_DFU只读探测\ 下）：probe/probe_baseline.py（hub 级只读探测）→ dfu_upload_probe.py（回读）→ decode_firmware/decompress_app{,2}.py（容器解剖）→ repack_firmware.py（LZ 重打包）→ image_crc.py（CRC）→ dfu_flash.py（刷写+自动恢复，UDP3II_API 切驱动）→ step1_verify.py（回读对账）
- 改机路线图（全部就绪）：改 app1/app2 内容 → repack_firmware.py 重压 → image_crc.py --fix → dfu_flash.py 刷入。下一步真正目标：在 EP0/USB 层加 vendor 命令入口，实现 PC 端调机身参数

### 功能改机阶段 I：全功能清单 + 架构判定（2026-01-01 深夜续）
- **机上功能清单**（UDP-3ii 说明书第4页，扫描件 .temp\manual\）：
  1. 输入模式：USB / 同轴(COA) / 光纤(TOS) / 蓝牙(BT)
  2. PCM 数字滤波器 6 种：快滚降/慢滚降/短延迟快/短延迟慢/超慢滚降/低色散短延迟（典型 ESS 滤波集）
  3. 输出模式 4 种：All / DAC+Amp / DAC+Pre / Pure DAC（继电器域）
  4. 显示亮度 1–5 档；5. 音量（模拟域）
- **姊妹型号功能**（网络）：UDP-6Pro（XU216+ES9039PRO）：7种PCM滤波+8种超采样组合+DAC声道/相位反转+同轴/光纤外部/本地时钟切换；UDP-5（XU316+9039Q2M×2）：32段PEQ+三档音色+8滤波
- **固件栈确认 = XMOS lib_xua**（字符串铁证：lib_xua/src/core/endpoint0/chanstrings.h 含 "Analogue 1..15"；host_usb_mixer_control 走 libusb UAC 类请求；vendorrequests.c 为官方 vendor 扩展点）
- **tile 架构判明**（app 结构统计 + 数据区覆盖分析 .temp\arch_recon.py/.datazone_scan.py/.block_peek.py）：
  - tile0(app1, 52KB)：lib_xua USB/E0(dsp descriptors/EP0@0x4022e/UAC分支)+DFU server(quad-spi trampoline→36处port ops)
  - tile1(app2, 114KB)：**AudioHub(I2S)+CODECINIT(I2C DAC寄存器表)+(疑似)面板菜单应用**
  - 铁证：app2 @0x5b5ca 数据块 = 结构化配置表（1770 0000=6000ms 菜单自动返回！"00ff/0101..0505"=亮度1-5档！+ ad/54 前缀16位对=SPDIF双相符号表/段码表）→ **面板菜单逻辑住在 XMOS 固件内，没有独立面板 MCU**
- **控制面可达性结论**：机上全部 5 组功能都在 XMOS 两 tile 固件域内 → PC 接管理论可行；唯一工程难题 = tile0(USB)↔tile1(状态) 跨核参数传输
- 待用户确认两问题：断电是否保留滤波/亮度/输出设置（RAM vs flash store）；功能优先级
  - 已知候选方案：A) EP0 vendor 通道(tile0)+新增跨tile chanend 对（XS2 两节点 fabric 可路由）B) 面板状态直接改写+重启生效 C) 从 lib_xua 源码重建整固件（需提取板级端口表，风险较高）

### 音频通路定位阶段 II（2027-01-01 凌晨·双 tile 全面审计，多项重大修正）
本轮纯离线分析（设备未动、未刷写）。工具：.temp/pcm_loop_hunt.py、pcm_hunt3~10.py（合并 5 份 app1 清单=20469 条、2 份 app2 清单=36422 条；端口 I/O 操作数寄存器回溯定源；cp/dp 表在镜像内静态解引用）。

1. **重大修正（推翻上轮 tile 判定）**：app1 的 0x44a92–0x47bxx 簇 = **flash 服务 + kcall/thunk/事件 trampoline 基础设施**，与音频无关：
   - 0x44a92 = EEU 事件 trampoline（端口事件向量 ldap 0x44acc/0x44aca + waiteu）；0x44b7c = `call *cp[0x1b]`（cp[0x1b]=0xfff01770，kcall 门）；0x44b38 = `call 0x47114` 跳表壳
   - **“0x472d4 DSD 主写循环 / 0x471e4 从机读循环 / 0x473xx DAC 写链”三个标签全部作废**：0x471e4/0x4748c/0x47460/0x472d4 是 QSPI flash 位敲子程序簇（1bit+7bit MSB 串行、outshr/outpw 拼位、syncr）。其资源槽 dp[0xc7a..0xc7e] 全在 .bss（0x4dd88..0x4dd98，镜像外）且全清单无 stw 写入者 → 初始化来源待查（疑似 crt0 lm 数据搬运填充）
   - 0x44f18“疑似 PCM 主循环”实为 trivial getter（`return dp[0xec0]->w[1]`），唯一调用者 0x472ec 在 flash 簇内
2. **lib_xua 码型确认 vs 固件现实**（xua_audiohub.xc 383/510 行）：`p_i2s_dac <: bitrev(samplesOut)`（32bit I2S）/`partout`。**两 tile 全清单均无 “bitrev→out res” 直连**（app1 的 27 处 bitrev 全在 flash 簇与 64bit 数学库；app2 仅 2 处且无 out 近邻）→ 本固件 I2S 写法不走 lib_xua 32bit 位反转模式
3. **端口资源字格式破译**：dp/cp 表内的静态端口常量 `(宽度<<16)|(序号<<8)`，宽度 1/4/8/16、序号 0=A。完整清单：
   - app1 dp 29 个：1bit #0-10/#12-16（dp[0x1c..0x1f]=#0..3，CRT setc 0x17 初配）、4bit #2/#4/#5/#9/#11、8bit #0/#1/#2、16bit #1
   - app2 dp 15 个：1bit #0(#0x21b/#0x232)、#13(1N)/#15(1P)、4bit #0(4A)/#1(4B)/#4(4E)、8bit #0；0x14000/0x18000/0x1c000 三条为非端口伪命中
4. **crt0 双 tile 同构解读**（sc_flash 风格）：getr 0x3(SYNC) → init t:pc 0x40088（设 kep 0x40080/cp/dp/sp）→ 数据搬运双 thunk → init 数组：
   - **app1 cp[0x108]@0x4aae8 = 24 个端口初始化函数（0x44664 起每 +0x30）：PORT 4E/4F/1E/1F/8A/1N/1O/1P 逐个 setc 0x8/reset、setclk、setc 0x200f、settw**；cp[0x109]@0x4ab48 为 +0x1c 配对数组；cp[0x10e]=24、cp[0x10d]=0x16
   - app2 对应段 0x414ac–0x41600：PORT_1P(1bit#15)/CLK 0x106/PORT_1N(#13)/PORT_4A(#0)/PORT_4B(#1)/PORT_4E(#4) + UserInit@0x40126（`setclk(clock0x106, 1N)`、1P 就绪轮询、0x44f8c）
   - app1 cp 相关键值：cp[0x106]=0x4aba0(dp）、cp[0x10a]=0x7ff78（sp）、cp[0x10b]=0x1c68（搬运尺寸）、cp[0x111]=0x11e02（远端 chanend）、cp[0x1b]=0xfff01770（kcall 门）
5. **par 运行时破译**：app1 创建者 0x46e1e、app2 0x455d0/0x455e0（task 表 {pc,stack} 对、init t[r3]:pc/sp、bl 调用方式 trampoline app1=0x4926c/app2=0x49920：`bl 0x44b84; bla r3; bl 0x44b98`——**0x4926c 后邻接的不是业务码而是 64bit 数学库**（divu/remu/clz 混合段））。**app2 par 任务表 dp[0x18c]@0x5c090：{0x401e0,stk0x30},{0x401a8,stk0xa},0 终止**；表后邻接 0x45588/0x455a0/0x45550/0x455b4（+0x9d8/0x26c/0x8d/0x1f 栈）与 0x5b9xx 指针群、0xffffffff 分隔、**0x19660d/0x3c6ef35f/0x17385ca9/0x47502932/0x0979e791/0xaaf95334 六词疑似 DSP/MQA 系数区**
6. **app2 = 信道 RPC 机器**：dp[0x3b4] 96 处引用集中 0x416e8–0x421ac 巨函数（out/outct/in/int/chkct 长序列）；dp[0x3b9] 56 处 in/out 配对散布 0x47a2c–0x4ebd4（RPC 调用点）；dp[0x3b7] 7 个小函数 = `SEND(cmd,a,b)` 型（0x4534e: ldc 0x100…）；dp[0x3b3]/[0x3b8] 为 getr-0x5 资源（app2 init-runner 0x4561c 内 getr）。**app2 静态端口运行清单零 in/out（仅 init 配置）** → app2 大概率是“处理/协同 tile”
7. **音频输出端口写的现场仍未钉死**；当前最强候选（均在 app1 运行簇）：①0x40a78 PORT_4E 写小函数；②0x40f24–0x41134 PORT_1O/1N 对写小函数群（每次连写两值）；③0x48854–0x49246 PORT_1E/1F 事件簇（setv 0x48880 + in + 计时 + bitrev 0x4938c/0x493c8）；④0x49e90–0x49f2e PORT_8A outpw+syncr
8. GETR 类型（部分实证）：**0x3=SYNC**（msync/mjoin）、**0x2=chanend**（setd 成对）、0x1/0x5 待定（0x5 资源 in/out 成对出现；0x1 与 setv/“get r11,id”共现）
9. 工程含义：**DSP 若落在 app2（处理 tile），PC 端 EP0 vendor→app1 之后不必新建跨 tile 通道——app1↔app2 已有现成 RPC 机器（dp[0x3b7] 发送器/dp[0x3b9] 应答孔），扩展命令字即可**；“跨核传参”难点可能被现成机制化解
10. 下轮路线：Ghidra headless 批量反编译（线性反汇编+ent 建函数+DecompInterface）目标函数：app1 的 0x40exx–0x411xx/0x48xxx–0x49xxx/0x49exx/0x413a4；app2 的 0x416e8–0x421ac、0x401e0/0x401a8、0x45550/0x45588/0x455a0/0x455b4、0x420xx–0x421xx → 钉死 DAC 数据通路与样本装载点 → 定 DSP 挂点与 EP0 vendor 注入方案

### 阶段 III：音频通路全线钉死（2027-01-01 凌晨二·Ghidra 42 函数批量反编译）
工具升级：D:\Tools\ghscripts\DecompX2.java（timeout 900s）；decomp_head_finder.py 以清单内 entsp 定头；run_decomp.ps1。**坑：PS1 必须写 UTF-8 带 BOM，否则 PS5.1 按 ANSI 读中文路径崩**。产物 .temp/decomp_app1.txt（17 函数）/decomp_app2.txt（25 函数）。项目 D:\Tools\ghproj\UDP3ii（两条 program 已入库可 -process 复用）。

1. **★ 音频输出主循环身份定案（本轮最大成果）**：
   - **app1(tile0) 0x40dac/0x40dae = XUA AudioHub 采样输出循环本体**：样本 `in(chanend param_1)`（来自 Decouple 线程）→ 存 **dp+0x3a54 / dp+0x3a58**（左右声道样本缓存 dp[0xe95]/[0xe96]，.bss）→ 软件 32bit 位反转（编译器把 `bitrev()` 展开成 SWAR 级联 = lib_xua `p_i2s_dac <: bitrev(samplesOut)` 的真实形态）→ `out(PORT)` 位敲 I2S
   - **I2S 数据口 = PORT_1O + PORT_1N**：`out(dp+0x220)`=dp[0x88]=1bit#14(1O)、`out(dp+0x224)`=dp[0x89]=1bit#13(1N)；另有别名槽 dp[0x813]=#13、dp[0x814]=#15(1P)；dp+0x808(#4=1E) `getts/setpt ts+100` 半周期定时 → **1E=BCLK**
   - **端口编号修正**：XMOS 1bit 口 #0=1A..#4=1E,#5=1F,#6=1G...#13=1N,#14=1O,#15=1P（此前把 #6 当 1P 系错误）
   - 模式分支 dp+0x3a5c：=0 普通 I2S（getts/syncr 软件同步）；=1 半字移位+16bit 位反转（**DoP 拼装**：0x05/0xFA 交替 marker `uStack_24^0xff`、32 帧计数切换 = DoDsdDopCheck）；=2 双声道全位反转直写（DSD native）
   - **0x41186 = AudioHub 调度外壳线程**（XUA_AudioHub 对应物）：in 采样率(0xac44 表)→0x406c8 配 BCLK/LRCLK 口→0x40aa4 时序→循环调 0x40dac
   - **0x4022e = AudioHub 命令状态机**（chan 协议；状态字 dp+0x3910=dsdMode、dp+0x3914=curSamFreq、dp+0x391c）
2. **app2(tile1) 身份判读**：
   - **0x40126 = 数字输入 SPDIF RX 主循环**（setclk(1N,CLK)+0x44f8c 1P 就绪+死循环 0x41208）；**0x41208 = 采样率识别+dispatch**（查 cp 频率表 0x334..×→ 按 uVar2 分频比调 0x407a0/0x40a28/0x40d70）→ **COA/TOS 接收链在 tile1**
   - **0x416e2+0x4175e = DAC I2C master**（dp[0x3b4]：case 0x00–0x15 器件地址+寄存器写序列；0x4574c/0x457d8 组包 helper）
   - **0x49760 = RPC 远程资源创建者**（getr-5 → dp+0xee4(dp[0x3b9] 环形应答口)/dp+0xef8 + 状态 dp+0xee8..efc）；**0x4a02e/0x49b4e = 四槽环形缓冲组包器+面板事件协议机**（cp+0x284 掩码、`dp+0xe44+((v>>0x1b)&7)` 8 选项缓存、0x4ff7c/0x4fdb4/0x4fea4/0x50274 未反编译=面板/显示功能族）
   - 0x473fe 疑似 MQA/水印段（crc8(cp+0x404)+PRNG `*=cp+0x384;+=cp+0x3d0`+0x4e4c6）；0x49ec8/0x4911c = 开发测试口（PORT_8A=dp+0x202c deadloop，候选④排除）；0x46018/0x45a3c = dp+0x3b2c 远程资源环（app1 内部）；**0x4926c 确认为 64bit 软除法库**（LZCOUNT/bitrev 级联，“par 业务线程”判断作废）；0x4163a = par 启动 wrapper
3. **DSP 挂点最终定案**：音频流完整闭环在 **tile0 内**（XUD→Decouple→0x41186→0x40dac→dp+0x3a54/0x3a58→bitrev→PORT_1N/1O）。**DSP 注入点 = 0x40dac 循环内样本写入缓存之后、位反转之前**（改两个 word/帧即可；DSD/DoP 模式可按 dp+0x3a5c 旁路）。**无需任何跨 tile 通信**——面板/DAC/数字输入事务天然分居 tile1，与 USB 音频流互不依赖
9→(修正) 工程含义: “跨核传参”难题正式解除（音频流根本不经过 tile1）；app2 侧后续接面板功能时再用其现成 RPC 机器
4. EP0 vendor：0x4022e 是 AudioHub 命令 chan 状态机而非 USB EP0 本体；EP0 USB 处理器在 app1 0x40xxx（UAC 分支 0x4031c–0x403c0，未反编译）。注入候选：AudioClassRequests 分支表加 vendor case，或直接复用 0x4022e 状态机（dp+0x3910/3914/391c 本身就是控制字区）
5. 待办：①App1 EP0 区（0x40200–0x40a00 的 0x402xx/0x403xx 段）补反编译定 vendor 注入点；②找 app1 代码洞安放 DSP 代码（app1 镜像区 0x4cc08 前后空间评估，受 XU216 每 tile RAM 限制约束）；③DSP 算法分级：先零延迟 word 运算（数字音量/相位反转/声道交换/pan），后 PEQ biquad 链；④repack→image_crc→实机刷写（须用户确认）

### 阶段 IV：容量红线 + vendor 注入点定案（2027-01-01 凌晨三）
产物：decomp_app1_b.txt（19 函数）/decomp_app2_b.txt（17 函数）；holes_scan.py；lz_capacity_test2.py。0x43288 反编译失败（Bad instruction count）无碍大局。

1. **0x4022e 身份终判（再次修正，合并前两轮）**：它是 **XUD EP0 事件循环本体 = lib_xua XUA_Endpoint0()**：调 0x44340（XUD_GetSetupBufferData 形）→ 标准/类请求分发（uVar6=wvalue 混合；0x21/0xa1→0x41ae0 采样率 CUR/RANGE 表构建；-1→0x40d34 读采样率）。状态字 dp+0x3910/0x3914/0x391c 中 dp+0x391c=dsdMode、dp+0x3914=curSamFreq。**vendor 注入点 = 0x4022e 分支链**（或 0x41ae0 的 bRequest switch）
2. **app1 代码洞盘点（holes_scan）**：全0洞仅 706B（最大 209B@0x4adc7 系 dp 表区间空槽，其余 94B@0x48aa2 / 92B@0x48c00 / 28B@0x48de0 等零碎）
3. **★ LZ 容量红线（决定性实验）**：block1 LZ 流区上限 38884，原压缩 38838 → **净余 46 字节**。填洞实验（lz_capacity_test2）：
   - 186B 高熵 → 净增 +165 超限；186B 结构化(仿真 DSP 指令形) → 净增 +88 超限；94B 也 +82 超
   - 原因：洞原本全 0，在 LZ 里是极廉价重复匹配；任何非全 0 内容都是净增
   - 结论：**“在现有 app1 里塞新代码”路线正式判死**——46B 装不下任何 EP0 case + DSP trampoline（需 ≥120B）
   - 附注：结构化填充 186→1200B 时 LZ 几乎不变（重复自折叠），但都越不过红线
4. **三路线抉择（需用户决策）**：
   - A. 扩 block1 布局：挪解压器/block2 → 改头字段（0x34/0x44/0x48/0x50、size 0x1d330）+ 引导码块1复制常量 0x262d + image 总长 → image_crc 重算。物理可行（tile0 RAM 256KB 足够），工程量 1–2 轮，改动点 8–10 处，中等风险（双恢复通道兜底）
   - B. lib_xua 源码全量重建：**端口表已全部提取**（1E=BCLK、1N/1O=I2S data、1P、DSD clk、I2C chan 面、SPDIF 口、MCLK 分频表 cp 0x334..），用已提取的 XTC 15.3.0（D:\Tools\xtc_builder\x15）+ lib_xua-develop 源码 + 自写 XN 板文件编译整固件，xflash 打包（合法 w2 自动生成）。一次性解决所有容量问题，以后功能随意加；工程量 2–4 轮。风险：重编译固件的音频行为（时钟树/毛刺）需实测调优，DSD/SPDIF/面板行为要逐步验证
   - C. 46B 极限微补丁：仅塞一个最小 vendor case（~26 指令），DSP 靠“改写现有指令的操作数”实现音量/反转（如把 bitrev 输入换 neg 等）——功能极有限，不推荐
5. 待用户选择路线后继续；刷写实机前照例申请确认






### 阶段 V：lib_xua 源码重建——构建环境全绿（2027-01-01 上午）
用户拍板路线 B 后：服务器构建方案（ubuntu@<SERVER_IP>，2C/2G/40G，免密 ed25519 已装）。

1. **工具链**：发现 layer_03.tar 实为完整 XTC 15.3.0（374MB：xcc/xmake/xsim/gtest…），此前只解过 xflash 等散件。解压至服务器 ~/udp3ii_build/toolchain。**注意：SetEnv 用 `$PWD` 须 cd 进目录 source，且不改 PATH，需手动 export PATH=$TOOL/bin:$PATH**（~/.bashrc 加了 alias xtc 亦可）。
2. **模块依赖树 15 个全补齐**（坑全记录）：
   - lib_xua 5.5.0 / lib_i2s 6.0.1 / lib_xud 4.0.1 / lib_dfu 2.1.0 / lib_board_support 1.5.0（空壳事故：本机先解压再打包，勿只传目录名）
   - lib_i2c 6.4.1：本机 zip 外层含壳，须 tar 内层 lib_i2c 目录
   - lib_xs3_math：仓库已改名 lib_xcore_math，**codeload 老名 lib_xs3_math + tag v2.1.2** 可下且含 xmath/xmath.h 兼容层（mic_array filters_default.h 需要）
   - lib_sw_pll：develop 用 XS3 only API（VX_SSB_CSR_*），XS2 编不过 → **回退 tag v2.4.1**
   - lib_mic_array develop 是 CMake 化：手写 module_build_info（VERSION 7.2.0、-xc++ -std=c++14、EXPORT_INCLUDE_DIRS=api、SOURCE_DIRS=src），并 **删除 src/*.cpp（与 .c 重复定义 stg2_filter_state_mem 等）**；mic 版本声明曾出 “missing separator”（多行尾]]）
   - lib_basix 0.1.1（xcommon 系 app Makefile 必需）
   - lib_xua 的 xua_conf.h include ../../../shared/version.h → **把 sw_usb_audio/shared 拷到 work/ 平级**
3. **基础构建设施**：xmake 走 toolchain/build/xcommon（`ln -s build/xcommon toolchain/xcommon`），XMOS_MAKE_PATH=toolchain 根。**新增模块后必须 rm .build_***（_iflag.rsp 缓存 include 列表）。
4. **传输坑**：PS1 含中文必须 **UTF-8 带 BOM**；远端 shell 脚本走 **base64**（scp 的 CRLF 转换会把 echo 损成 cho）；ssh 远端双引号内别用带 | 的 grep -E。
5. **成果**：`xmake rc=0，Build Complete，Built all configurations`；5 个配置 .xe 产出（bin/2AMi10o10xssxxx、2AMi16o16xxxaax、2AMi8o10mxsxxx、2AMi18o18mssaax、2ASi10o10xssxxx，各 ~3MB）；约束 tile[1] 262144 available/57980 used 提示参考设计仍有大裕量可放 DSP。xs3_math 的 undefined-ref 警告（XS3 汇编例程）不影响 USB audio。
6. build216.sh（~/udp3ii_build/）为标准入口；下次直接 `ssh ubuntu@<SERVER_IP> 'bash ~/udp3ii_build/build216.sh'`。
7. **下轮路线**：①按 dump 端口证据写定制 XN（1E=BCLK/1N+1O=I2S data/1P+4口=DSDCLK+SPDIF+USB在tile1——参照 xk-audio-216 XN 结构与 XU216-512-TQ128 pkg pin 表）；②lib_xua 加我们的 DSP（源码级：UserDSPProcess/或 0x40dac 对应 xua_audiohub.xc 采样点）；③编译→**xflash --factory-image 打包**（合法 w2 自动生成）→dfu_flash 刷入（须用户确认）。固件描述符定制（VID/PID/JC AUDIO 字串）同批。

### 阶段 VI 之一：定制 XN rev-A 全绿（2027-01-01 中午）
产物：work/app_usb_aud_xk_216_mc/src/core/udp3ii.xn（自制 XN，来自 dump 端口证据）+ bin/2AMxxo2xxxxx/app_usb_aud_xk_216_mc.xe（2.5MB，Build Complete，tile[1] 43456/262144 PASSED）。

1. **XN rev-A 端口映射**（XU216-512-TQ128，tile0=音频/tile1=USB，与厂商固件一致）：
   - tile0：SQI(1B/1C/4B，rev-B 备选 4E)、PLL_REF=1A、MCLK_IN=1F、I2S：BCLK=1E、LRCLK=1P、DAC0=1N；DSD：DAC0=1N/DAC1=1O/DSD_CLK=1P；I2C=4A（保留给 ES9038 配置）
   - tile1：USB 组 1H/1J/1K/1I/1E/1F/1G/8A/8B（216-MC 同布局）+ MCLK_IN_USB=1L + MCLK_COUNT=16B（USB 异步反馈用）
2. **构建机制四坑**（全解）：
   - lib_xua main.xc 端口符号全走 `XN_SOURCE_FILES` 命令行注入（`xcc -x none <xn>`），**非 -D 宏**；XN 必须与 TARGET 同名并在 FULL_SOURCE_DIRS 内
   - 216-MC 应用层 xua_conf.h 硬编码 I2S_CHANS_DAC=8 → **Makefile -DI2S_CHANS_DAC=2 -DI2S_CHANS_ADC=0 -DDSD_CHANS_DAC=0** 覆盖（应用层是 #ifndef 包装可覆盖；但注意库默认会拉 MCLK/USB 反馈口符号，需 XN 补 PORT_MCLK_IN/IN_USB/COUNT）
   - **AudioHw 钩子双重定义**：lib_xua 自带 `src/core/user/audiohw/audiohw.c`（weak no-op，5 参签名 `AudioHwConfig(samFreq,mClk,dsdMode,samRes_DAC,samRes_ADC)`）；应用侧不要自写存根（签名不符即链接错误），bring-up 直接落库默认钩子
   - hidbuttons.xc 引板级键口 → `.off` 禁用；`-std=c++17` 不支持（用 c++14）
3. **待观察**：xmap 警告 XS1_PORT_1I（tile1）TQ128 无引脚——USB FLAG0 映射，若实机 USB 枚举异常则 rev-B 调整 USB flag 组合
4. 下一步：①xflash 打包（xflash --factory app.xe --boot-partition...→ 升级区镜像格式适配：先 xflash 生成标准 boot image，再按阶段 I 记录的 `image_crc --fix` 重算 w2 后走 dfu_flash 刷写；须用户确认）；②固件描述符换 JC AUDIO 身份（xua_conf.h VENDOR_ID/PRODUCT*/iManufacturer 串）；③实机 bring-up（首刷 USB 枚举 + 出声验证）

### 阶段 VI 之二：DFU 镜像移植全链贯通（2027-01-01 午后）
产物：`.temp\udp3ii_reva_dfu.bin`（119808B，sha256 acca91b2…5e715）。内容：rev-A 自研固件（身份 152A:88E2 "JC AUDIO UDP-3ii (rev-A)"，DFU_PID 0xD8E2 与原厂一致）双 tile + 厂商容器引导机完全保留。

1. **镜像格式判定**：xflash 15.3 的 `-o` 直产物（65536B）与 `--factory-version 13.2 --upgrade`（57344B）都不是厂商容器血统（无 IMAGETAG_13 头）——厂商 119808 是 XTC13 工具链的 upgrade image 产物，15.3 已换 ABI。**最终路线：厂商容器流替换**（阶段 I 已实机验证的模式扩展）。
2. **per-tile 提取**：`xobjdump --split .xe` → image_n0c0_2.elf（tile0=音频）+ image_n0c1_2.elf（tile1=USB）；32 位 ELF、空 PT_LOAD 需按 32 位头解析。每 tile 合并装载段：tile0 16596B（_start@0x40000）、tile1 32320B（_start@0x40000）——与厂商解压目标 0x40000 完全同构。
3. **双 LZ 压缩**（回环+实装）：
   - 块1流区 [0x7E2, 0x97E4)：复用 repack_firmware 压缩器（0xBA/0xA9/0xDF），tile0 → 12564B（占用 32%）
   - 块2流区 [0xA0A0, 0x1D292)：新写 compress_b2（0xF6: len=(x>>5)+3 dist=(x&0x1F)*2；0xDF: len=(x>>6)+3 dist=((x&0x3F)+31)*2→**dist 上界 188** 非 146；0xDE: 3 字节 dist≤8190），tile1 → 21710B（28%）。find 阶段按 enc2_fit 收缩（长度分桶 3..10/3..6/3..18），emit 逐桶选型
4. **容器组装**：双流 0x00 填充补满流区（0x00 非 marker，解压器输出尾 0 落 RAM 原零区）→ w2 重算 E2 CRC = 0x2dc2861f → 整镜像 bitrev → 119808B DFU 镜像
5. **自检**：`dfu_flash.py` dry-run 全过（IMAGETAG_13/size=119600/w2 CRC OK/头+引导代码 0x0-0x7ac 与原厂逐字节一致）。与原厂镜像差异 114527B（两条流区全换）。
6. 工具链沉淀：`.temp\port5~8.py`（移植流水线）；块2压缩器即 port7。下轮可整成 repo scripts。
7. **待用户确认后**：`python dfu_flash.py <img> --execute --yes --verify-dump` 首刷 → USB 枚举/出声诊断；恢复通道（revert-factory + Gustard 20B1:3033 驱动）全程有效。

### 阶段 VI 之三：rev-A 首刷战报与根因定案——tile1 无引脚（2027-01-01 下午）
1. **rev-A 首刷成功**：119808B 完成，设备上线（152A:88E2 = 我们设定的身份），但仅暴露 DFU 运行态接口（27B 配置）：**遗留 DFU RAM 魔数 0x11042011 @0x7FFCC**（lib_dfu `dfu_check_init_state`→`GetDFUFlag`）使固件每次开机进 DFU guard。软复位/pnputil 均拒绝，交换版二次刷写被当前固件拒（0xef000011 TSTATUS_INVALID_CONFIGURATION）。
2. **断电重启后总线完全静默**（60s×15 次扫描无瞬态、无未知设备、连 bootloop 闪现都没有）。
3. **根因定案（引脚级证据链）**：XS2-UnA-512-TQ128.pkg 引脚表显示 **tile1（X1 组）物理上没有 1E/1F/1G/1H/1I/1J/1K 引脚**——而 rev-A 的 XN 把 XUD USB 组（恰为七个口：FLAG0/1/2=1E/1F/1G + TX_READYIN=1H + RX_READY=1I + CLK=1J + TX_READYOUT=1K）布在 tile1。XUD 在物理不存在的端口上死等事件 → D+ 上拉都不拉 → 总线彻底静默。xmap 曾警告 XS1_PORT_1I 无引脚即此因。**根因是我 rev-A 照抄 216-MC 双 tile 布局；厂商固件拓扑实为 XUD+AudioHub 全在 tile0（阶段 III 的 app1 证据）**。
4. **rev-B 引脚级方案**（已完成排布并发起构建）：
   - USB 全组进 tile0：1H/1I/1J/1K + 8A/8B + FLAG0/1/2=1G/1L/1M（tile0 十六 1bit 全有引脚）
   - flash SIO 4B→4E（4B 与 8A 引脚重叠 X0D04-07；4E=X0D26-33 独立）——恰为厂商 24-init 暗示的备选
   - 4A I2C 删除（与 8A 重叠；bring-up DAC 自振）
   - 音频组不变（1E BCLK/1F MCLK_IN/1N 数据/1O DSD1/1P LRCLK/1A PLL_REF）
   - tile1 清空；`xua_conf.h` 直改 XUA_XUD_TILE_NUM (1)→(0)（裸 #define 会覆盖命令行 -D，只改源码有效）
5. **风险现实**：当前设备完全静默 = 无任何写入通道（DFU 亦需固件应答）。恢复路径：物理重插 USB 观察；若仍静默 → XTAG2 JTAG 重刷（**工厂区 Gustard 从未动过，永远可完整救回**）。
6. 备用镜像（已生成待命）：`udp3ii_reva_swapped.bin`（容器块映射对照实验镜像，w2=9dcf0396）。教训：刷写窗口若被 DFU guard 拒绝，勿再硬试——先断电清 RAM 标志。

### 阶段 VI 之四：rev-B 就绪与通路盘点（2027-01-01 傍晚）
1. **rev-B 全绿并完成移植**：`udp3ii_revb_dfu.bin`（119808B，w2=fcff8a39，sha256 883e28d6…）。拓扑完全复刻厂商：tile0=45420B（XUD+AudioHub+EP0+全功能，b1 压缩 31438/38884），tile1=2474B（空壳），MCLK_COUNT=1D。物理重插/换口均无枚举；机身面板可控（rev-A 固件在跑）→ USB 组悬空判定不变。
2. **通路盘点结果：本机无任何 JTAG 资源**（无 XTAG/J-Link/FTDI 在册或断连历史；未装过 xtimecomposer）。软件侧已尽：设备写入只剩 JTAG 一条路。
3. **xtag 刷写流程已备好**（XTAG 到货即用）：服务器 XTC 有 xflash/xrun；流程=xtalk JTAG 探测芯片→`xflash --write-all revb_dfu.bin 映射回升级区`（或 xrun RAM 验证后 xflash 固化）→断电重启。工厂区 Gustard 完整，任何失败都可 xflash --write-all 原厂 dump 全盘救回。
4. 决策挂起：等 XTAG2 到货（用户暂未拍板购买）。
### 恢复原厂能力调研（2027-01-02 早 · 用户询问）
结论分三层（自弱到强）：
1) **机身面板/说明书层：无任何"恢复出厂"功能**。UDP-3ii 说明书全文（PDF 转录 txt）无恢复/复位/重置/长按组合键条款；仅有驱动安装与 foobar2000 DSD 教程。设置项（滤波/亮度/输出模式）断电存 flash，但固件没有面板恢复入口。
2) **USB DFU 层（原厂固件时代可用）**：lib_dfu 标配 `XMOS_DFU_REVERTFACTORY`（bRequest 0xF1，Thesycon 驱动≥2.66 以 H2D vendor 请求发出）——`dfu_flash.py --revert-factory` 即封装它的 PC 侧调用。它会**擦除升级区镜像并重启进工厂区**（Gustard）。首轮（跑原厂固件时）可用；但当日实测当前运行的 rev-A/实验固件拒绝（0xee000052），因其 DFU server 不认 Thesycon 的 flash 状态。该能力依赖"固件里 DFU server 存活"，当前静默态无效。
3) **底层保底（不依赖任何固件，永远可用）**：flash 里厂区（Gustard 工厂镜像）从未被写过——boot ROM 永远能找到它启动。恢复手段按成本序：
   a) **XTAG4+JTAG**（已在途）：xflash --write-all 直接整片写回原厂 dump（dump/udp3ii_fw_upload_20261231_212250.bin，SHA256 7b23c778…）——一步到位，也可只擦升级区让芯片直接落厂区
   b) 机身断电（清 DFU RAM 标志）对"未写坏 flash"的情况有效（rev-A 刷入成功那次就是闪存健康的），但治不了 USB 悬空本身
   c) 送修点 JTAG：同 a
附：原厂固件源里也无 vendor 请求通道（笔记 line 146 证据），所以不存在"隐藏的工厂恢复命令"。

### 阶段 VII：rev-C 构建全绿 + 看门狗交付（2027-01-02 · 免 XTAG 新路线 P0）
背景：用户放弃 XTAG4（不愿焊接），路线改为"原厂修复 + DFU 刷写 + 看门狗自救"（路线 v2）。rev-C = 对账②端口表 + 60s 看门狗。
1. **XN 换名（对账②修正表落地）**：`.temp\revc_patch.py`（服务器 /tmp/revc_patch.py 同份）。一处自纠错：初版漏改 LRCLK（rev-B 旧符号仍在 1P），`revc_fix_lrclk.py` 补至 1N。终版 21 行：1P=BCLK+DSD_CLK、1N=LRCLK+DSD_DAC1、1O=I2S_DAC0+DSD_DAC0、1M=MCLK_IN、FLAG0/1/2=1E/1F/1G、COUNT=16B、1L/1D 释放、flash 1B/1C/4E 不变——与厂商固件逐口一致。
2. **看门狗实现（watchdog.c + watchdog.xc，app extensions 目录）**：
   - 信号：UserHostActive(1)（覆盖 lib_xua weak 钩子 hostactive.c；XUA_Endpoint0 在 USB_SET_CONFIGURATION 且 wValue==1 时调用，742 行）→ 置 volatile flag（C 侧，无 XC 任务检查问题）
   - 任务：USER_MAIN_CORES 注入 tile0（user_main.h 尾部），10s×6 轮询，60s 无 configured → 救援
   - 救援动作 = 复刻 lib_dfu action_revert_factory：flash_init → flash_erase_sector_async(sector_size)（内部 fl_startImageReplace——**只擦现有升级镜像自身扇区，工厂区永不被触碰**，flash/quad/dfu_flash.c 92 行实证）→ read/write_sswitch_reg(6) PLL 复位重启 → 落工厂区 → Gustard 出厂固件复活，USB/DFU 恢复
   - flag 读取走 asm ldw（xuduser.xc 读 g_currentConfig 的同款已验证模式）
   - **XC volatile 坑**：volatile 全局不能放 .xc（"can only specify volatile on unsafe pointer target type"），拆 .c/.xc 两文件解决；构建 EXIT=0 + Build Complete
3. **rev-C 镜像**：`.temp\udp3ii_revc_dfu.bin`，119808B，w2=86ec4b09，SHA256 9AAE8A1E…9CE49E8B。tile0 45628B（b1 压缩 31625/38884=81%），tile1 2474B。容器自检过：magic+引导段与原厂逐字节一致，仅流区/w1/w2 改写。**未刷任何设备，纯待命文件。**
4. **自检断言修正记录**：原"尾部 0x1D292+ 一致"断言不成立——那是压缩流（b2）自然结尾段，我们写入的流比原厂短时尾巴前移 6 字节，设计内行为；正确锚点是 magic[0,4) + 引导段[0x0C,0x7E2)。port_revc2.py 已按此固化。
5. **看门狗安全性推演（P0-6）**：
   - 误触发代价 = 擦自己升级区重启落工厂区（回原厂），**不变砖**；最坏情形 = 用户正在播放时恰好重置（但触发条件是 60s 无 configured，播放中必然 configured → 条件互斥，除非主机全程断开 60s——那种状态下音频本来就是死的）
   - 不触发条件：任一时刻进入过 configured 就永久退出看护（g_wd_host_configured 单向置位）= 断电重插/换主机不会重复看护
   - flash_init 失败（理论罕见）→ wd_rescue_erase 直接 return，仅跳过 erase 不复位？否——看代码顺序 erase 后仍执行 wd_reset_device；erase 失败重启 = 落回现有 rev-C（无效镜像字头已坏的sector？未破——重启时 flash loader 验证升级区 CRC 失败 → 落工厂区）。两条路径殊途同归
   - 局限（已知盲区，如实记录）：若固件 bug 在 **decouple/XUD 起来之前**就死机（如 crt0 层 bug），看门狗任务同样没起来，无保护——但此类 bug 在 rev-A/rev-B/C 系列中均未出现（rev-A 死在更高层），保持观察
6. 待办：①机器取回后 P1 验收（枚举+出声+整片 dump）；②首刷 rev-C 前需用户确认；③bring-up 王牌仍是"描述符先行验证"（usbview 抓包对照）。
7. **产物清单**：服务器 work/.../udp3ii.xn（rev-C）、src/extensions/watchdog.{c,xc}、src/core/user_main.h（+WatchdogTask）；本地 .temp/revc_*、port_revc*.py、`udp3ii_revc_dfu.bin`。

### 风险登记册（FMEA）与预案总表（2027-01-02 · 对账②后、rev-B′ 构建前）
路径四阶段：A=[XTAG 复活+RAM 试运行] → B=[固化 rev-B′] → C=[bring-up 出声] → D=[功能开发]。风险按 概率/后果/可诊断性/可恢复性（H/M/L）评级；恢复力底线=工厂区 Gustard 完整 + 原厂 dump 可整片写回。
- **F1 音频不对（能枚举，无声/毛刺/左右反）**：A/C。概率 M（时钟树新实现 vs 厂商手工调优），后果 M，诊断 H（示波器直接进 1P/1M/1N 量波形），恢复 H。预案：播 1kHz -3dBFS 数字正弦，示波器按端口表逐口量；无声先查 4F GPIO Bank，再查时钟块 divide/2。
- **F2 USB 不枚举（rev-A 同形态复发）**：A/B。概率 L（核心 9 口全对齐厂商表），后果 H，诊断 M（无瞬态即端口级；有瞬态即描述符层），恢复 H。预案：30 分钟内无瞬态 → 直接回炉改 XN 复核，不硬调试；有瞬态 → usbview 抓描述符。
- **F3 XTAG 焊接损伤（pin 1/2/127/128 飞线）**：A。概率 M（0.4mm QFP 手焊/外包），后果 H，诊断 M（焊后蜂鸣档全部复查+上电量 pin123 高电平），恢复 M（焊盘拔起则需外部帮忙）。预案：上电前 TRST_N=pin123 必须量到高；飞线全部带应力缓解。
- **F4 XTAG 不识别/座距不符**：A。概率 M（淘宝兼容品 + 1.27mm），后果 L，诊断 H，恢复 H。预案：到货量针距备转接板；不识别走 7 天无理由；替代链 CH341A+SOIC8 夹已备。
- **F5 OTP 安全位意外**：A。概率 L，后果 H，诊断 H（xflash --list-devices 即知），恢复 L→改走 CH341A 直接写 flash 路线。
- **F6 xflash 写入中物理断电**：B。概率 L（XTAG 刷写不依赖主机 USB），后果 H，诊断 H，恢复 H（XTAG 仍连即可重写；真绝物理组合损伤=需返修）。预案：固化分两步——先擦+写工厂镜像副本，后写升级区；不连续通电操作。
- **F7 描述符/驱动层异常（音频一切正常但 PC 侧行为怪）**：B/C。概率 M（identity 为我们新写），后果 L，诊断 H（usbview/USBlyzer），恢复 H。预案：描述符用 Wireshark USB 抓包对照厂商栈；ID 维持 DFU_PID 0xD8E2 家族。
- **F8 EP0 vendor 注入点选错破坏标准请求**：D。概率 M，后果 H，诊断 M，恢复 H。预案：vendor case 放 0x4022e 分支链尾（标准/类请求之后），任何异常先回退注入点再查逻辑；RAM 试运行验证 EP0 全标准请求 pass 后才动 vendor。
- **F9 DSP 挂点写超时→underrun 杂音**：D。概率 M，后果 M，诊断 M，恢复 H。预案：先零延迟 word 运算（音量/反转/pan），后 PEQ；每帧预算 ≤ 若干百 tick，超时即降级。
- **F10 DFU RAM 魔数再次卡 DFU guard**：B/C。概率 L（rev-A 教训已知），后果 L，诊断 H，恢复 H。预案：每次实验后断电清 RAM；刷写窗口被拒不硬试。
- **F11 主机驱动覆盖问题（新 VID 无现成驱动）**：C。概率 M，后果 L，诊断 H，恢复 H。预案：优先复用厂商 ID 族或双 idConfig；控制面板装 Thesycon 通用版前先备份系统还原点。
- **F12 DAC 无 I2C 配置静默（bring-up 已知边界，非故障）**：A/C。概率 M，后果 M，诊断 M（ES9038 上电默认自由运行，无声时需区分 DAC 默认态 vs 时钟错），恢复 H。预案：bring-up 出声后第一件事就是辨 4C/4F 归属，若为 DAC I2C 则 rev-B″ 加回（4A 与 flash 不冲突，厂商正是这么用的——4C/4F 的独立意义待上声后确认）。
- **F13 原厂 dump 意外损坏/丢失**：全阶段。概率 L，后果 H，诊断 H，恢复 M。预案：dump 三副本（本机 dump/、GitHub 私仓、服务器）已存在；每次刷写前校验 SHA256。
- **总原则**：每一步实验前问一句“这步失败最坏是什么”——凡最坏为砖的，必须有 XTAG 在场+原厂 dump 在手才执行；凡最坏为现象的，直接做。

### 对账②：0x406c8/0x40aa4 补反编译——BCLK/MCLK_IN 钉死 + 厂商音频组全定案（2027-01-02 续）
工具：Ghidra headless 第三~五批（`.temp\run_decomp_c/d/e/f.ps1` → decomp_app1_c/d/e/f.txt；DumpListing 重导 `listing_app_now.txt` 6799 条 + `region_40600.txt`）。xcc trampoline 层层转发：0x406c8→0x4a468→**0x42254**；最后与 lib_xua-develop/src/core/ports/audioports.{c,xc} 逐指令同型匹配定名。
1. **定名（同型铁证）**：
   - **0x406c8 = ConfigAudioPortsWrapper**（8 参：p_dac[], numPortsDac, p_lrclk, p_bclk, p_mclk_in, clk, divide, curSamFreq——与 0x41186 调用点 8 参全等）
   - **0x42254 = ConfigAudioPorts**：setc(clk,7)=stop_clock；**0x461b4 = configure_clock_src_divide(clk, p_mclk_in, divide/2)**（setclk+setd；`(param_5>>1)&0xff` 与源码 `divide/2` 全等）；0x46194 = configure_port_clock_output(p_bclk, clk)（0x500f）；0x46170 = configure_out_port_no_ready（0x5007/0x4764c=初值 setd/setclk/0x3007）；末 setc(clk,0xf)=start_clock。DSD 分支 p_lrclk=null（param_3=0）与源码注释 "DSD mode p_lrclk is null" 一致
   - 0x40aa4 = 采样率变更钩子（dp+0x3a50 缓存比对）；**0x40100 = 对 PORT_4F 的 peek/或|与非/out 单控制位操作**（锁 dp+0x390c）→ 4F = 4-bit DAC 硬件控制 GPIO Bank（mask 1/2/4/8 四脚）
2. **★ 厂商音频组最终钉死（本次修正对账①中"三元组角色"的未定部分）**：
   - **p_mclk_in = PORT 1M**（时钟块之源："xcore 为 master 时必有 mclk 脚"）
   - **p_bclk = PORT 1P**（I2S 位时钟 = DSD_CLK，硬件 clock-output 引脚）
   - **p_lrclk = PORT 1N**（I2S 帧时钟；DSD 时 1N 改任 DSD_DAC1 数据线——口复用，audioports.c "DSD ports could be reused for I2S ports"）
   - **数据 = PORT 1O**（I2S_DAC0 = DSD_DAC0，单 32bit 口双声道）
   - p_mclk_count = 16B 维持；4E/4C（4-bit）角色仍未明；8C/4J/1Q 等池内命中属它处
3. **★★ rev-B 音频组整组错位（比对账①的 FLAG 错位更严重，全部换名即修复）**：
   | 角色 | 厂商（板上实接） | rev-B 现版 |
   |---|---|---|
   | MCLK_IN | **1M** | 1F（=板上 USB FLAG1 线！）❌ |
   | BCLK/DSD_CLK | **1P** | 1E（=板上 USB FLAG0 线！）❌ |
   | LRCLK | **1N** | 1P ❌ |
   | 数据 D0 | **1O** | 1N ❌ |
   | DSD_DAC0/DAC1 | **1O / 1N** | 1N / 1O（对调）❌ |
   | FLAG0/1/2 | 1E/1F/1G | 1G/1L/1M ❌ |
   | MCLK_COUNT | 16B | 1D ❌ |
   | USB 9 口+flash 1B/1C/4E | — | ✅ 一致 |
   即：rev-B 若刷入，音频时钟块将从 USB FLAG1 线取源、XUD FLAG2 将被 DAC 的 MCLK 方波喂入——两子系统互染。
4. **rev-B′ XN 终版**（一次到位）：PORT_MCLK_IN=1M；PORT_I2S_BCLK=1P；PORT_I2S_LRCLK=1N；PORT_I2S_DAC0=1O；PORT_DSD_DAC0=1O；PORT_DSD_DAC1=1N；PORT_DSD_CLK=1P；PORT_USB_FLAG0/1/2=1E/1F/1G；PORT_MCLK_COUNT=16B；1L/1D 释放；USB 7 口+8A/8B、flash 1B/1C/4E、PLL_REF=1A、tile1 空置维持；CODEC_MASTER=0（xcore master，厂商同路径）。现有 `udp3ii_revb_dfu.bin` 维持"不建议直刷"结论。

### 对账①：厂商 tile0 XUD/音频端口安放提取——rev-B 差异定案（2027-01-02 · 用户送修等待期，纯离线）
方法：`.temp/audit_vendor_ports.py` + `audit_slots.py`。证据源三线交叉：①crt0 端口初始化表 cp[0x108]@0x4aae8（24 槽@0x4cbb0–0x4cc04）②dp 池全量端口常量扫描 ③Ghidra 反编译（0x40dae 主循环、0x41186 调度外壳）。DPB=0x4aba0；端口字格式 (宽<<16)|(序<<8)，序按 1A..1P。
1. **厂商 tile0(app1) 24-init 表解出（17 端口+2 对时钟资源）**，按表序即 lib_xua/lib_xud 的声明序：
   - **USB/XUD 组（12 口，在 tile0，铁证）**：FLAG0=**1E**、FLAG1=**1F**、FLAG2=**1G**、TX_READYIN=1H、RX_READY=1I、CLK=1J、TX_READYOUT=1K、TXD=8A、RXD=8B —— 与 lib_xud-develop api/xud.h 默认值**完全一致**（xud.h 88-102 行：FLAG0=1E/FLAG1=1F/FLAG2=1G）
   - **音频组**：数据=**1N+1O**（0x40dae 主循环 setpt(ts+100) 双口时序；0x41186 把 (1O,1N,1P) 传 0x406c8 配置；DSD 分支 (1O,–,1P)）；LRCLK/DSD_CLK=**1P**；**1M**（CRT 槽 17，主循环未引用——BCLK 或 MCLK_IN 候选，需反编译 0x406c8/0x40aa4 钉死）；**16B**（槽 18，= 216-MC 模板同款 MCLK_COUNT 口位，厂商把它放 tile0）
   - 其他：4F（槽 0）、4E（槽 2，与 rev-B XN 的 flash SIO 暗合）、4C（槽 21）；1B/1C（flash 位敲簇自配，不入 CRT 表）；4 个 0x?06 项 = 时钟块资源非端口
2. **★ 笔记旧错修正**：阶段 II/III 所记"dp+0x808=1E=BCLK"有误——dp+0x808=0x4b3a8=**1O**（dp+0x204c=0x4cbec=1N、dp+0x2050/0x788=1P）。**厂商固件中 1E/1F 是 USB FLAG0/1，不是音频口**；厂商音频根本没有专用 BCLK 输出口（软节拍双口时序），1E=BCLK 一说作废。
3. **rev-B 对账结论（差异四处，两处实质）**：
   - ✅ 一致：USB 核心 7 口（1H/1I/1J/1K）+ 8A/8B + USB 全部在 tile0 + flash 1B/1C/4E + tile1 空置
   - ❌ **差异 A（实质）**：FLAG0/1/2——厂商 **1E/1F/1G**，rev-B 现为 **1G/1L/1M**。rev-B 又把 1E/1F 当音频口（I2S_BCLK=1E、MCLK_IN=1F）——厂商板上这两个引脚属 USB 侧；且 rev-B 的 FLAG1=1L 厂商从未用（无走线证据）、FLAG2=1M 占用了厂商音频族成员
   - ❌ **差异 B（实质）**：MCLK_COUNT——厂商 **16B**（16bit 口，CRT 真初始化），rev-B 现为 **1D**（1bit 口，厂商固件从未初始化、走线不明）→ rev-B 的 USB 异步反馈计数测不到真实 MCLK
   - ⚠️ 次要：厂商 4C/4F/16B 外 rev-B 未复刻（4C/4F 角色不明，暂标记待查）
4. **rev-B′ 端口方案（待构建，先不动手）**：完整复刻厂商族——FLAG0=1E/FLAG1=1F/FLAG2=1G；音频=1N/1O+1P（BCLK 与 MCLK_IN 在 1M/厂商软节拍模式中确定，补反编译 0x406c8+0x40aa4 后定）；MCLK_COUNT=**16B**（放弃 1D）；1L 释放。XudInput/输出其余不变。当前 `udp3ii_revb_dfu.bin` 判定：**USB 枚举大概率可成（核心 7 口+8A/8B 全对），但 FLAG 空缺 + 1E 打 I2S 时钟在板级走线上属错位，音频不出声/反馈漂移风险高**——不建议直接刷，先出 rev-B′。

### "从 Gustard 找线索"调研（2027-01-02）
方向：同方案贴牌链（JC AUDIO←Gustard 同一 XMOS 平台）上有没有现成的官方恢复/刷写工具。结论：无软件可直接救当前静默机，但有重要旁证。
1. **Gustard 官网驱动页**（gustard.com page_id=8956）：只有 USB 驱动安装包，XMOS 方案全系无一台提供"固件下载/刷写工具/恢复说明"（与 UDP-3ii 说明书一致——该方案系产品从不发布固件，刷写全部依赖 Thesycon DFU API 在线进行）。无 J.C AUDIO（UDP 系列）官固件可下载。
2. **双驱动 DLL 验证**：GustardUsbAudioapi_x64.dll 与 JCAUDIOUsbAudioapi_x64.dll 均导出完整 DFU API 面（Upload/Download/RevertToFactoryImage/GetDfuStatus）——证实"恢复出厂"在两家都是驱动内置能力，不是独立工具；两者同样仅当设备固件 DFU server 存活时有效。当前静默机上均不可用（此前实测 0xee000052）。
3. **CPL 面板扫描**（GustardUsbAudioCpl.exe）：无 DFU/恢复 UI 字符串；"Revert"命中只是 Win32 API 名（Wow64RevertWow64FsRedirection），无用户入口。
4. **J.C 附件包全清单**（解压 D:\Downloads\Edge\J.C_unpack）：仅驱动 setup、foobar2000、SACD 插件源码、说明书 PDF——无任何固件 bin/刷写器。
5. **关键旁证链**：Gustard 出厂厂区固件 = 本机芯片里的 Gustard 镜像（我们从未写过）；官网驱动 v6.16 与我们 C:\Program Files\Gustard 安装集一致。意味着：如果走"恢复通道"，机器将以 VID 20B1:3033 (Gustard) 姿态出现且现有驱动即刻可用——与我们笔记记录的"跨 VID 恢复"路径完全吻合，无需任何额外采购。
最终结论不变：当前唯一可靠恢复=XTAG4 JTAG 整片写回原厂 dump；Gustard 链确认了"恢复后驱动即插即用"这一点（无需找 J.C 厂商要任何东西）。

### 阶段 VIII：rev-C 四重验证 + 复现性终裁 + git 交接（2027-01-02 续）
1. **产线重建与复现性**：watchdog.xc 恢复产线版（md5 ccf9199d…）后全量重建 rc=0（.xe 2535088B）；与 canonical（rsplit_revc）对比：config.xml / platform_def.xn / program_info.txt 全一致；`_2` ELF 差 894B（文件偏移 270207 起，符号表字符串区）+ 引导镜像 ELF 差 6B（疑似构建时间戳）——均为元数据差异。**终裁：rebuild split ELF 走同一移植流水线（port_revc2_rebuild.py）产出 `udp3ii_revc_dfu_rebuild.bin`，SHA256 与 canonical 完全一致**（9AAE8A1E…，0/119808 字节差，w2 同为 86ec4b09）→ 可加载内容逐位复现，构建可复现。重建 .xe md5 a1ba2f6d…（canonical .xe 已被仿真变体覆盖未存，以 split ELF / DFU bin 为 canonical 锚）。
2. **xsim 行为验证**：
   - 独立逻辑 A（wd2_no_host.xe，无主机，stub flash）：tick×3 → window elapsed → RESCUE → [stub] flash_init → erase 轮询完成 → **PLL 写入即刻节点复位**（日志 5 轮循环重演、"PLL reset written"打印从未出现 = 复位先于后继指令发生；xsim 将 sswitch reg6 写建模为节点复位——比打印更强的行为证据）
   - 独立逻辑 B（wd2_host.xe，主机早置位）：task started → hostsim flag=1 → tick1 → disarmed → 程序自然结束 rc=0
   - 全量 A2（a2_full.xe，0.15s 短窗口变体，实测 ~0.12Mcycles/s）：**完整跑到救援链入口**——task started → tick 1/2/3 → RESCUE path entered → 真实 flash_init 返回 rc!=0（xsim 无 flash 器件模型）→ 仿真终止于 ILLEGAL_RESOURCE 异常（flash 口无模型的设计内结局）；全量上下文证据边界 = RESCUE 打印，擦除+PLL 链由独立仿真 A + Ghidra 静态覆盖
   - 陷阱修正：①xsim 打印实时流出（早前"timeout 丢打印"判断修正为"仿真速度不够"）；②xcc 单文件仿真必须 source SetEnv（XPATH 包解析），"FB236 封装"理论作废；③v2/v3 并发跑 xmake 撞写 .build（xs3_memcpy.S.pca.xml.decouple 损坏）→ 勿并行构建
3. **Ghidra 静态验证（canonical ELF，sym_revc.py 定位）**：WatchdogTask@0x41478 / UserHostActive@0x40100 / __main__main_tile_0_task_WatchdogTask_0@0x41810（tile0 主 par 注入直接证据）/ g_wd_host_configured@0x4d27c（=dp+0x3614）；反编译与源码逐句对应：6×(cp+900=1e9 ticks) 定时 → dp+0x3614 非零即 return → flash_init → erase 轮询 → sswitch(6) 掩码 cp+0x44c=0x7FFFFFFF → 复位后死循环；launcher 0x41810 直接调 WatchdogTask。
4. **Git 交接**：rev-C 全套构建/移植/仿真/审计脚本入仓（port_revc*.py 的服务器地址脱敏为 UDP3II_SERVER 环境变量）：firmware-rev-c/（源码+build+sim）、analysis/port-audit/、analysis/ghidra/sym_revc.py、notes/watchdog-sim-report.md、HANDOVER.md 交接手册、ARTIFACTS.md 哈希登记、scripts/flash_and_watch.ps1；笔记仓库版同步至阶段 VIII 并脱敏 IP。**服务器 IP 泄露事项随本轮交付一并上报用户**（旧 commit 的 notes 含明文 IP；选项：转私仓 / git filter-repo 重写历史 / 更换服务器 IP）。
5. **服务器 /tmp 易失备份清单**（重启即失，重要锚点已固化到本地与仓库哈希登记）：/tmp/watchdog.xc.prod（产线源备份）、/tmp/wd_prod_rebuild.xe（重建 .xe）、/tmp/rsplit_revc/（canonical split）、/tmp/rsplit_revc2/（rebuild split）、/tmp/wdsim/（仿真台与日志）。

### 阶段 VIII 补：刷写防护加固——L0/L2.5/L6 + 深砖判读（2027-01-02 续2）
应用户"增加更多变砖防护"要求，在**不动 dfu_flash.py**（久经验证的工具不轻改）的前提下为 flash_and_watch.ps1 加三层防护：
1. **L0 哈希闸门**：刷前强制镜像 SHA256 与内置登记表（= ARTIFACTS.md 三镜像指纹）或 -ExpectedHash 一致 + 尺寸 119808，不符直接拒绝刷写（防拿错文件/位腐）；登记表外的新镜像需显式 -ExpectedHash 或 -AllowUnknownHash。
2. **L2.5 回读对账默认开启**：dfu_flash.py 的 --verify-dump（DFU Upload 回读机内镜像比对 SHA256）从可选项变为默认；canary（原厂系）必然可用，rev-C 视其 DFU server 尽力而为、回读失败不判砖。
3. **CYCLING 判读 + 双 VID 监视**：监视范围从 VID_152A 扩到 VID_20B1（Gustard 工厂身份）；新增 FACTORY（152A 消失 + 20B1 出现 = 看门狗落工厂区的"确认"证据）与 CYCLING（≥2 次消失≈60s 周期 = 看门狗复位循环，即"擦除失败+USB 死"深砖特征）两种自动判读。
4. **残余风险全景**（HANDOVER §8.3 同步更新）：rev-C 看门狗与 XUD 同 par 并行调度于独立核，rev-A 型 XUD 死锁不会饿死它；残余仅 crt0 级死机（镜像 CRC 仍有效 → 每次都进坏镜像）与"擦不动 flash + USB 死"组合，两者概率极低，唯一物理级兜底为 L6。
5. **L6 离线救援**：CH341A 编程器 + SOIC8 测试夹（约 ¥30-60，需开盖）——深砖场景的唯一手段，建议机器寄回前提前采购备着。另：dfu_flash.py 仓库副本与工作区正本 md5 一致（439a0b75…）；.gitignore 增加 flash_watch_*.log（监视日志不入库）。

### 阶段 IX：rev-C ↔ 厂商 USB 描述符 parity 审计（2027-01-02 续3 · 送修等待期固件研究）
方法：解析厂商 app1 描述符区（0x4ac60/0x4ac78/0x4ada0）+ rev-C canonical ELF 静态描述符（0xa680/0xa698/0xa778）+ lib_xua 源码 + 驱动 INF。完整报告：仓库 notes/revc-vendor-parity.md。
1. **★ 高危 P1：DFU 态 PID 错**。vendor 的 DFU 态设备描述符保持 PID=0x88E2（与运行时相同，驱动 INF 只匹配 USB\VID_152A&PID_88E2）；rev-C 的 xua_conf.h 把 DFU_PID 定义为 (0xD000+PID_AUDIO_2)=0x158E2 截断后 = **0x58E2**（ELF 0xa778 实证）。后果：rev-C 进入 DFU 模式后 Windows 无驱动绑定 → L4 revert-factory / 重刷 / --verify-dump 回读全部失效（设备停在无驱动 DFU 态，断电才回 rev-C）。修复：xua_conf.h 改 `#define DFU_PID PID_AUDIO_2`。lib_xua 默认本就是 PID_AUDIO_2（"this is probably what we want"），是我们的 xua_conf.h 显式改坏的。
2. 次要差异清单：P2 BOS/MSOS 被启用（bcdUSB 0x0201 + MSOS 声明 DFU 口 WinUSB；vendor 无，0x0200）→ 建议关（需 patch xua_endpoint0.c 的 _XUA_ENABLE_BOS_DESC 判定）；P3 Feature Unit 10 存在（vendor 无 FU，IT2→OT20 直连；OUTPUT_VOLUME_CONTROL 默认 1）→ 建议 `OUTPUT_VOLUME_CONTROL 0`；P4 位深/DSD altset（vendor alt1 32bit/alt2 24bit/alt3 DSD；rev-C alt1 24bit/alt2 16bit 无 DSD）；P5 最高采样率（vendor wMaxPk 776≈768k；rev-C 200/MAX_FREQ 192000）；P6 bcdDevice（vendor 0x0212；rev-C 0x0920）；P7 字符串（"XMOS" 前缀 + 产品串带 "(rev-A)"）；P8 bNumConfigurations 1 vs 2；P9 DFU bmAttributes 0x0F vs 0x07；P10 iSerialNumber 0 vs 2（空串）。
3. 一致项（✓）：VID/PID、UAC2 结构、时钟源 41/选择器 40、IT 2/OT 20 编号、异步反馈 EP81(4B,bInt4)、DFU runtime IF2(FE/01/01)、DFU func(250/64/0x0110)、2ch out/0 in、自供电。
4. 结论：**首刷前做 rev-C′**（xua_conf.h 4 处 + xua_endpoint0.c 1 处 → 重建 → 重跑 port 流水线 → 新 bin → 更新 ARTIFACTS/HANDOVER 的全部 SHA 引用）。修完 P1 后 DFU 救援链与厂商行为一致。

### 阶段 X：rev-C′ — 描述符 parity 修复落地（2027-01-02 续4）
按阶段 IX 审计执行 rev-C′，**只改 USB 描述符层，不动看门狗/XN**：
1. xua_conf.h 4 处：DFU_PID→(PID_AUDIO_2)（删 0xD000+ 偏移）→ DFU 态 PID=0x88E2；OUTPUT_VOLUME_CONTROL (0) → 去 Feature Unit；BCD_DEVICE_J/M/N = 0x02/0x1/0x2 —— 坑：work/shared/version.h 预定义了 9/2/0(0x0920) 且先被 include，必须 #undef 再重定义（第一轮重建白跑）；VENDOR_STR "JC AUDIO"；PRODUCT_STR_A2 "JC USB Audio 2.0"。
2. xua_endpoint0.c：_XUA_ENABLE_BOS_DESC 的 #if XUA_DFU_EN 分支 (1)→(0)（关 BOS/MSOS，bcdUSB 回 0x0200）。lib_xua 里此开关硬编码，只能改源码。
3. 重建（2527360B md5 2fab2b62…）；ELF 复读验证：bcdUSB 0200 / bcdDevice 0212 / DFU PID 88E2 / FU 消失 / JC AUDIO 字符串 ✓；WatchdogTask/UserHostActive 符号仍在 ✓。
4. 移植：port_revc.py（tile0 44372B）→ port_revc2.py → w2=a6e9c3f7 → **udp3ii_revc2_dfu.bin 119808B SHA256=AD74834E81607E50D60E377FBB7449CA2E630583EA3209A870B70AE3431C2E72**（b1 30885/38884、b2 1850/78328，锚点过）。旧 rev-C bin 改名 udp3ii_revc_dfu_old.bin 并退出登记；flash_and_watch.ps1 哈希闸门表换新条目（旧名被拒）。
5. 文档同步：ARTIFACTS（新锚点）、HANDOVER §0/§5.3/§6/§7/§12.6、firmware-rev-c/README + xua_conf.h 快照、revc-vendor-parity.md 实施记录；备份：本地 revc_old_*.elf、服务器 /tmp/udp3ii_revc_old.xe、/tmp/rsplit_revc_revcold。

### 阶段 XI：F12 追查（一）——纠错 0x416e2 + tile1 引脚认知修正（2027-01-02 续5）
送修期研究下一站：F12（DAC 初始化/I2C）。第一轮就把两个既有认知纠正了：
1. **纠错：0x416e2/0x4175e 不是 DAC I2C master**。Ghidra 反编译（.temp/decomp_app2_dac.txt）显示它们是 **xcore 通道协议分发器**：out/outct/chkct token 协议，opcode 0x00–0x22 / 0x30 / 0x40–0x42 / 0x51–0x52 / 0x70，应答通道 dp+0xed0、dp+0xecc；0x4574c/0x457d8 只是 LE 字节序读写打包 helper。阶段 III 笔记该条「DAC I2C master」作废。
2. **tile1 引脚认知修正**：XS2-UnA-512-TQ128.pkg 的 core=1（tile1）引脚 = 1A–1D、1L–1P、4A–4F、8A–8D（**只缺 1E–1K**——即 rev-A 死的 XUD 组）。tile1 不是无引脚，app2 用 PORT_4A/4B/4E 物理可行。rev-C 的 XN 里 tile1 仍 idle（未用，保留）。
3. **app2 端口初始化块解码**（0x414ac–0x41600，dp[0x374..] 表）：资源号 `0x10f00`=1P、`0x10d00`=1N（1bit 口 = 0x10000+0x100×序号）、`0x400`=4A、`0x401`=4B、`0x404`=4E、`0x106`=clock → tile1 初始化 **1P/1N（SPDIF RX 输入）+ 4A/4B/4E（4-bit 口）**。0x40126 反编译确认 = SPDIF RX 线程（setclk(0x106,1N) → 0x44f8c(1P) → setc 0x803f/0xf → 循环 0x41208），**只消费 1P/1N/clock**。4A/4B/4E 的句柄（dp[0x377/378/379]）只有 init/disable 小函数引用（setc 8 + setclk 6，与 1P/1N 同形态），全清单找不到消费端 → 用途未定（面板/显示/或 I2C，待更深追踪）。
4. 「CODECINIT 寄存器表」在 阶段报告.md / 本笔记中查无出处 → 阶段 II 的标签疑为猜测；全镜像 pair-table 扫描未在 app2 数据区检出成对的 ES9038 寄存器表。**F12 仍未解，但范围收窄**：候选 ①tile1 4A/4B/4E ②tile0 4F GPIO Bank（0x40100 控制位）③DAC 上电默认自由运行（无 I2C 初始化）。
5. 下一步（下轮）：在 app2 找 dp[0x374..378] 端口句柄的**消费函数**（读端口→toggle 的 I2C 位敲 vs 面板扫描）→ 定 4A/4B/4E 用途；若为 I2C → 挖寄存器写序列 → 决定 rev-D 是否复刻。

### 阶段 XI 续：4F 控制位语义钉死 = 采样率家族选择 + DSD 模式（2027-01-02 续6）
1. 4A/4B/4E 的 init/disable 小函数（0x41544 等）**没有任何调用方**（无 xref、无 32 位指针）→ 死代码/多产品遗留；tile1 I2C 假设进一步弱化（app2 活着的只有 SPDIF RX：1P/1N/clock 0x106）。对照官方 xk-audio-216-mc XN：tile1 = SPDIF_IN(1P/1O)+MIDI(1M/1N)，vendor 节选成 1P/1N。
2. **0x40100 = PORT_4F 位操作**（peek→改位→out，锁 dp+0x390c 互斥；端口句柄 dp[0x2010]）。调用点全在 **0x40aa4**（每轮采样率/模式变化钩子，AudioHub 外壳 0x41186 调 `fn_0x40aa4(uVar11, uVar2, param_3, iVar3=dsdMode)`；uVar2 = 定点频率常量 44.1k→0x02b11000=44100<<10 / 48k→0x02ee0000=48000<<10，按「谁被当前采样率整除」选族；uVar12=当前采样率）。
3. **4F 位语义（vendor 实际行为）**：bit0(mask1)=44.1 族置 1 否则 0；bit1(mask2)=48 族置 1 否则 0；bit3(mask8)=dsdMode∈{1:DoP,2:DSD native} 置 1 / PCM 清 0；bit2(mask4) 未见。→ 强烈指向**采样率家族选择（时钟 mux/晶振切换）+ DAC DSD 模式**控制线。
4. **★ 对 rev-C 的新发现缺口（F1 子项）**：rev-C 的 XN **没有声明 PORT_4F**，lib_xua 默认 AudioHwConfig() 是空 weak 实现 → 我们**不驱动家族选择位**。若 4F 真是 22.5792/24.576 双晶振 mux 选择 → rev-C 只可能一个族锁定正确（另一族变调/失锁）。rev-C′ 之前没暴露的新风险。
5. 修复路径已找到：lib_xua `AudioHwConfig(samFreq, mClk, dsdMode, …)`（`src/core/user/audiohw/audiohw.c` weak，xua_audiohub.xc:929 调用）= vendor 0x40aa4 的精确对应物 → 覆写它按上面语义驱动 PORT_4F（XN 声明 4F）→ 与厂商逐位一致。待决策：rev-C″（现在做）还是 bring-up 实测确认（示波器量 1M/晶振/4F 脚）再做。

### 阶段 XII：rev-C″ — PORT_4F 家族选择驱动落地（2027-01-02 续7）
按阶段 XI 续发现执行 rev-C″（只加 4F 驱动，watchdog/parity 不动）：
1. XN 加 `PORT_4F_CTRL`（tile0，`XS1_PORT_4F`）。注意 4F 4 脚 X0D28–31 与 16B bit2–5 同脚（pkg priority 4F=0 / 16B=2）；xcommon 构建**无冲突报错**，约束检查 PASS——与厂商同时用两口的实际配置一致。
2. 新文件 src/extensions/hwctrl.xc：覆写 lib_xua weak 钩子 `AudioHwConfig(samFreq, mClk, dsdMode, sampRes_DAC, sampRes_ADC)`（xua_audiohub.xc:929 每次率/模式变化调用=0x40aa4 对应物）：
   - `fam44 = samFreq && (45158400 % samFreq == 0)`（复刻 vendor 44100<<10 整除判族）
   - ctrl_mask(1, fam44); ctrl_mask(2, !fam44); ctrl_mask(8, dsdMode==1 || dsdMode==2)（DSD_MODE 数值 0/1/2 = vendor 一致）
   - `peek(p_4f)` 读-改-写（xs1.h `unsigned peek(void port)`）
3. 重建：2533816B .xe md5 3d7595a5c3d0e5ed127e19becea3ace0；ELF 复验：AudioHwConfig/AudioHwInit/WatchdogTask/UserHostActive 符号在、描述符仍 rev-C′ 值（bcdUSB 0200/bcdDev 0212/DFU PID 88E2）✓
4. port：tile0 44568→b1 31004/38884；w2=8462ee4c；**udp3ii_revc3_dfu.bin 119808B SHA256=84C8BB03BF647BAC6FB6640E0FAB7919F117786AA00E59FAAA5E207164B020E2**；锚点过。
5. 登记：ARTIFACTS（canonical=revc3）、HANDOVER §0/§5.3/§6/§7/§12.7、flash 闸门表换 udp3ii_revc3_dfu.bin 条目（revc2 撤档）、firmware-rev-c 加 hwctrl.xc + xn 更新 + README。旧 revc2（rev-C′）弃用。

### 阶段 XIII：EP0 vendor 注入图谱（P4 前置，2027-01-02 续8）
1. **lib_xua 现成扩展点（P4 不用碰厂商 blob）**：
   - `VendorRequests(ep0_out, ep0_in, USB_SetupPacket_t *sp …)` weak 钩子：xua_endpoint0.c:916 在标准/类/DFU 都未处理（result==XUD_RES_ERR）之后调用；默认实现返回 XUD_RES_ERR → STALL（正是我们黑盒实测 vendor 全部 vendor IN 请求 STALL 的原因）。
   - `VendorAudioRequests(...)`：UAC 类接口请求兜底（xua_endpoint0.c:843 附近）。
   - `VENDOR_REQUESTS_PARAMS` 宏：把自定义上下文/chanend 织入签名，XUA_Endpoint0 调用链全程透传（main.xc:617）。
   - `__xua_user_ep0_handler_h_exists__` + `xua_user_ep0_handler.h` include 点（xua_endpoint0.c:852）。
   - 若要 vendor 专用接口：XUA_USER_INTERFACES / XUA_USER_IN_ENDPOINTS 等 + xua_user_descriptors_*.h / xua_user_ep0_decl.h / xua_user_endpoint_init.h（doc opt_other.rst）。
   - 官方样例：tests/xua_hw_tests/test_dfu/src/vendorrequests.c（bmRequestType switch；USB_BMREQ_H2D_VENDOR_DEV / D2H_VENDOR_DEV；wIndex=res_id、wValue=cmd_id、wLength=len；XUD_GetBuffer / XUD_DoGetRequest / XUD_DoSetRequestStatus）。
2. 现状：rev-C′/″ 未覆写 VendorRequests（保持默认 STALL）、XUA_USB_CONTROL_DESCS=0；vendor 固件亦然（3 接口 = AC/AS/DFU，无 vendor 控制接口）。
3. **P4 设计草案（备案未实现）**：用 `VendorRequests()` 覆写——bmRequestType 0x40(H2D)/0xC0(D2H) vendor device；bRequest 自定（避开 DFU 0xF1、MSOS 0x20）；wValue=cmd、wIndex=arg、wLength=len，data stage 走 XUD_GetBuffer/XUD_DoGetRequest；**只应答自定义 bRequest，其余 return XUD_RES_ERR 走原 STALL 路径**（不破坏标准/DFU）。参数传 AudioHub：同 tile → 全局数组+序号，asm ldw 读（同 g_wd_host_configured 法）；大参数可经 VENDOR_REQUESTS_PARAMS 织入 chanend。DSP 挂点仍为 0x40dac 循环（dp+0x3a54/3a58 缓存后、bitrev 前）。
4. 旁注：app2 0x4175e 通道命令分发器（opcode 0x00–0x22/0x30/0x40–42/0x51–52/0x70）与 lib_xua 本版控制接口 opcode 对不上 → vendor 自有协议，用途待定，不影响 P4 路线。

### 阶段 XIV：调试腿（UART + USB 0xE0 状态块）—— rev-C‴（2027-01-02 续9）
1. XN +`PORT_UART_TX`=XS1_PORT_1D（pin X0D11，单独别名，vendor 未用）。
2. `dbg.c`：`g_dbg_samfreq/dsdmode/hwcount/4f/wdticks` 全局；**覆写 VendorRequests()**（lib_xua weak）——只应答 bmRequestType 0xC0 (D2H vendor device) + bRequest **0xE0** → XUD_DoGetRequest 32B dbg_status_t {magic 0x52433344, version, samfreq, dsdmode, hwcount, reg4f, hostconfigured, wdticks}；其余 XUD_RES_ERR（STALL=默认/vendor 一致）。
3. `dbg.xc`：DebugLoggerTask（USER_MAIN_CORES `{ WatchdogTask(); DebugLoggerTask(); }`）：每 200ms 轮询，状态变化时 bit-bang UART 115200 8N1 @1D 输出 `SR= D= HW= F= H= W=`（含开机 banner）。
4. hwctrl.xc AudioHwConfig 写 g_dbg_*（4F 影子=peek(p_4f)）；watchdog.xc 每 tick 写 g_dbg_wdticks=i+1。
5. 构建 2553612B .xe md5 0fc3dc72…；符号验证 DebugLoggerTask/VendorRequests/g_dbg_samfreq/AudioHwConfig/WatchdogTask 全在；描述符仍 0200/0212/88E2 ✓。
6. 移植：tile0 45604→b1 31811/38884；w2=3d17942e；**udp3ii_revc4_dfu.bin SHA256=DDF698FFC391A7BA423C8E0E1DE0230EB1D28C38443D343FF9D14A06B1F80D95**；锚点过。主机工具 scripts/dbg_status.py。
7. **F12 收尾结论（同轮）**：4F 四个调用点全对清（mask1/mask2/mask8，无 mask4）→ **bit2 未用**；4C（dp[0x819]，0x44a6c/0x44a88）只有 init/disable、无消费者（同 app2 4A/4B/4E）；全端口表里无 I2C 类消费者 → **vendor 无 DAC 初始化，ES9038 上电自由运行=原设计** → F12 风险消除（rev-C 与厂商一致）。
