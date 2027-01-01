# 云服务器 lib_xua 构建环境搭建（阶段 V 实录）

从零到 `xmake rc=0 / Build Complete` 的完整步骤与坑清单。环境：Ubuntu 22.04（2C/2G/40G 足够）。

## 1. 工具链

XTC 15.3.0 为 Linux ELF 动态链接，Windows 侧不能直接运行。方案：上传到构建服务器。

```
~/udp3ii_build/
├─ toolchain/     XTC 15.3.0（解自 xcore_builder 镜像 layer_03.tar，374MB）
├─ src/           各 XMOS 库仓库（-develop 外壳 + 模块实体目录）
├─ work/          app + 模块 symlink（xcommon 布局）
└─ build216.sh    构建入口
```

## 2. 坑清单（每条都真实踩过）

1. **SetEnv 用 `$PWD`**：必须 `cd toolchain && . ./SetEnv`；且**不改 PATH**，需手动 `export PATH=$TOOLCHAIN/bin:$PATH`。
2. **xmake ≠ make**：`Makefile.common` 强制 xmake。
3. **模块结构**：`work/` 下只放模块实体目录的 symlink（`lib_xua-develop/lib_xua` → `work/lib_xua`）。`VERSION = x.y.z` 加 `DEPENDENT_MODULES` 的 `module_build_info` 缺一不可。
4. **新增模块后必须 `rm -rf app/.build_*`**：`_iflag.rsp` 缓存 include 列表，不清则新依赖的头永远找不到。
5. **版本搭配**（XS2/XU216 约束）：
   - `lib_sw_pll` develop 用 XS3-only API（`VX_SSB_CSR_*`）→ **回退 tag v2.4.1**
   - `lib_xs3_math`：仓库改名 lib_xcore_math；**codeload 老名 + tag v2.1.2** 仍可下且含 `xmath/xmath.h` 兼容层
   - `lib_mic_array` develop 已 CMake 化无 `module_build_info` → 手写一份（见下），并删 `src/*.cpp`（与 .c 重复定义）
   - `lib_xua` 的 `xua_conf.h` include `../../../shared/version.h` → 把 `sw_usb_audio/shared` 拷到 work 平级
6. **传输坑**：远端 shell 脚本走 base64（scp 的 CRLF 转换会把 `echo` 损成 `cho`）；PowerShell 脚本含中文必须 UTF-8 **带 BOM**；ssh 双引号里别用带 `|` 的 grep 正则（引号层级会被吞）。

## 3. 手写的 lib_mic_array/module_build_info

```
VERSION = 7.2.0

DEPENDENT_MODULES = lib_xs3_math(>=2.1.0) \
                    lib_xassert(>=4.3.2)

MODULE_XCC_FLAGS = $(XCC_FLAGS) -g -O2 -xc++ -std=c++14

EXPORT_INCLUDE_DIRS = api

SOURCE_DIRS = src
```

（`-std=c++17` 会报 invalid value——XCC 15.3.0 的 clang 前端较老。）

## 4. 依赖树全量（15 模块）

| 模块 | 版本 | 备注 |
|---|---|---|
| lib_xua | 5.5.0 | 主协议栈 |
| lib_i2c | 6.4.1 | 打包注意传内层目录 |
| lib_i2s / lib_xud / lib_dfu | 6.0.1 / 4.0.1 / 2.1.0 | |
| lib_board_support | 1.5.0 | |
| lib_sw_pll | **2.4.1**（回退） | |
| lib_xs3_math | **2.1.2**（老名 tag） | |
| lib_mic_array | 7.2.0（手写构建信息） | |
| lib_adat/locks/logging/spdif/xassert | develop | |
| lib_basix | 0.1.1 | xcommon 系必需 |

## 5. 构建与产物

`bash ~/udp3ii_build/build216.sh` → app_usb_aud_xk_216_mc（XU216 双 tile 参考设计）5 个配置 `2AM*` 系 .xe 全产出，tile[1] 约束检查通过（57980/262144 used，余量充足可放 DSP）。

下一步（阶段 VI）：定制 XN（dump 端口表映射）→ lib_xua 源码级 DSP 注入 → `xflash --factory` 打包。
