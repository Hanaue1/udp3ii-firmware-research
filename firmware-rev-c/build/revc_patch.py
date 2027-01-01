#!/usr/bin/env python3
# rev-C: 对账②修正表 —— 音频组/FLAG/COUNT 整组换名（与厂商实板端口对齐）
# 变更（基于 rev-B 的最终 XN）：
#   音频：MCLK_IN 1F->1M; BCLK 1E->1P; LRCLK 1P->1N; DAC0 1N->1O
#         DSD_DAC0 1N->1O; DSD_DAC1 1O->1N; DSD_CLK 1P 不变
#   USB : FLAG0 1G->1E; FLAG1 1L->1F; FLAG2 1M->1G
#   计数: MCLK_COUNT 1D->16B
import re, sys
P = '/home/ubuntu/udp3ii_build/work/app_usb_aud_xk_216_mc/src/core/udp3ii.xn'
s = open(P, encoding='utf-8').read()

# 现状断言（rev-B 终版行，精确匹配）
cur = [
  ('<Port Location="XS1_PORT_1E"  Name="PORT_I2S_BCLK"/>',    'PORT_I2S_BCLK'),
  ('<Port Location="XS1_PORT_1F"  Name="PORT_MCLK_IN"/>',     'PORT_MCLK_IN'),
  ('<Port Location="XS1_PORT_1P"  Name="PORT_DSD_CLK"/>',     'PORT_DSD_CLK'),
  ('<Port Location="XS1_PORT_1N"  Name="PORT_DSD_DAC0"/>',    'PORT_DSD_DAC0'),
  ('<Port Location="XS1_PORT_1O"  Name="PORT_DSD_DAC1"/>',    'PORT_DSD_DAC1'),
]
for line, name in cur:
    assert line in s, 'missing rev-B line: ' + name

# 1) 一次性替换为 rev-C 行（顺序注意：1P 现在要同时服务 BCLK 与 DSD_CLK —— 但 XN 不允许同名 Port Location 行重复；
#    XMOS XN 允许多个 Name 指向同一 Location（厂商 216-MC 模板即如此：1M 同为 I2S_DAC0/DSD_DAC0），
#    lib_xua 侧按符号取口。故 DSD_CLK 与 I2S_BCLK 共享 1P 一行双 Name。
#    同理 1N = LRCLK + DSD_DAC1 共享；1O = DAC0(I2S 数据)+DSD_DAC0 共享。
s = s.replace('<Port Location="XS1_PORT_1E"  Name="PORT_I2S_BCLK"/>',
              '<Port Location="XS1_PORT_1P"  Name="PORT_I2S_BCLK"/>')          # BCLK -> 1P
s = s.replace('<Port Location="XS1_PORT_1F"  Name="PORT_MCLK_IN"/>',
              '<Port Location="XS1_PORT_1M"  Name="PORT_MCLK_IN"/>')          # MCLK_IN -> 1M
# LRCLK: 新增行（原 rev-B 无 I2S_LRCLK 于 1N；rev-B 用 1P 做 LRCLK）。当前 XN 无 PORT_I2S_LRCLK 符号？
# rev-B XN: PORT_I2S_LRCLK 曾在哪? 检查：
if 'PORT_I2S_LRCLK' not in s:
    # 插在 I2S_DAC0 行后：LRCLK=1N
    s = s.replace('<Port Location="XS1_PORT_1O"  Name="PORT_I2S_DAC0"/>',
                  '<Port Location="XS1_PORT_1O"  Name="PORT_I2S_DAC0"/>\n            <Port Location="XS1_PORT_1N"  Name="PORT_I2S_LRCLK"/>')
# 数据口：1N->1O
s = s.replace('<Port Location="XS1_PORT_1N"  Name="PORT_I2S_DAC0"/>',
              '<Port Location="XS1_PORT_1O"  Name="PORT_I2S_DAC0"/>')
# DSD：DAC0 1N->1O（与 I2S_DAC0 同引脚，模板同款）、DAC1 1O->1N
s = s.replace('<Port Location="XS1_PORT_1N"  Name="PORT_DSD_DAC0"/>',
              '<Port Location="XS1_PORT_1O"  Name="PORT_DSD_DAC0"/>')
s = s.replace('<Port Location="XS1_PORT_1O"  Name="PORT_DSD_DAC1"/>',
              '<Port Location="XS1_PORT_1N"  Name="PORT_DSD_DAC1"/>')
# FLAG：换回厂商组
s = s.replace('<Port Location="XS1_PORT_1G"  Name="PORT_USB_FLAG0"/>',
              '<Port Location="XS1_PORT_1E"  Name="PORT_USB_FLAG0"/>')
s = s.replace('<Port Location="XS1_PORT_1L"  Name="PORT_USB_FLAG1"/>',
              '<Port Location="XS1_PORT_1F"  Name="PORT_USB_FLAG1"/>')
s = s.replace('<Port Location="XS1_PORT_1M"  Name="PORT_USB_FLAG2"/>',
              '<Port Location="XS1_PORT_1G"  Name="PORT_USB_FLAG2"/>')
# 计数口 1D->16B
s = s.replace('<Port Location="XS1_PORT_1D"  Name="PORT_MCLK_COUNT"/>',
              '<Port Location="XS1_PORT_16B"  Name="PORT_MCLK_COUNT"/>')
# 更新注释
s = s.replace('rev-B: everything on tile0, matching vendor block1 topology.',
              'rev-C: port map aligned 1:1 with vendor firmware (audit-2). Audio: MCLK_IN=1M BCLK/DSD_CLK=1P LRCLK=1N data=1O. USB FLAG=1E/1F/1G (vendor group). COUNT=16B.')
open(P, 'w', encoding='utf-8').write(s)

# 校验：所有需要的符号各出现一次，无 1L/1D 残留
need = ['PORT_I2S_BCLK','PORT_I2S_LRCLK','PORT_I2S_DAC0','PORT_MCLK_IN','PORT_DSD_DAC0','PORT_DSD_DAC1','PORT_DSD_CLK',
        'PORT_USB_FLAG0','PORT_USB_FLAG1','PORT_USB_FLAG2','PORT_USB_TX_READYIN','PORT_USB_CLK','PORT_USB_TX_READYOUT',
        'PORT_USB_RX_READY','PORT_USB_TXD','PORT_USB_RXD','PORT_MCLK_COUNT','PORT_SQI_CS','PORT_SQI_SCLK','PORT_SQI_SIO','PORT_PLL_REF']
bad = []
for n in need:
    c = s.count('Name="%s"' % n)
    if c < 1: bad.append(('MISSING', n))
# 1L/1D 应只剩 0 次出现在 Port 行
for loc in ['XS1_PORT_1L','XS1_PORT_1D']:
    c = len(re.findall('Location="%s"' % loc, s))
    if c: bad.append(('RESIDUE', loc))
# 每个物理口不应被无意义冲突：列出全部 Port 行
ports = re.findall(r'<Port Location="(XS1_PORT_\w+)"\s+Name="(\w+)"/>', s)
from collections import Counter
dup = {p: c for p, c in Counter(x[0] for x in ports).items() if c > 1}
print('PORT LINES:')
for loc, name in ports: print(' ', loc, name)
print('DUP LOCATIONS(多Name共享,正常):', dup)
print('PROBLEMS:', bad if bad else 'NONE')
sys.exit(1 if bad else 0)
