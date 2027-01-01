# fix: LRCLK 1P -> 1N（rev-C 对账②修正表遗漏项）
P = '/home/ubuntu/udp3ii_build/work/app_usb_aud_xk_216_mc/src/core/udp3ii.xn'
s = open(P, encoding='utf-8').read()
old = '<Port Location="XS1_PORT_1P"  Name="PORT_I2S_LRCLK"/>'
new = '<Port Location="XS1_PORT_1N"  Name="PORT_I2S_LRCLK"/>'
assert old in s, 'LRCLK line not at 1P?'
assert new not in s
s = s.replace(old, new, 1)
open(P, 'w', encoding='utf-8').write(s)
import re
ports = re.findall(r'<Port Location="(XS1_PORT_\w+)"\s+Name="(\w+)"/>', s)
from collections import Counter
d = Counter(x[0] for x in ports)
print('1P users:', [n for l,n in ports if l=='XS1_PORT_1P'])
print('1N users:', [n for l,n in ports if l=='XS1_PORT_1N'])
print('1O users:', [n for l,n in ports if l=='XS1_PORT_1O'])
for loc, name in ports:
    if loc in ('XS1_PORT_1P','XS1_PORT_1N','XS1_PORT_1O','XS1_PORT_1M'): print(' ', loc, name)
