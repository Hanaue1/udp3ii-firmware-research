#!/bin/bash
# 看门狗验证台 v3（终版）：SetEnv 修复 + platform_def.xn 修复 + 产线恢复 + 确定性校验
APP=/home/ubuntu/udp3ii_build/work/app_usb_aud_xk_216_mc
XE=$APP/bin/2AMxxo2xxxxx/app_usb_aud_xk_216_mc.xe
EXT=$APP/src/extensions
TC=/home/ubuntu/udp3ii_build/toolchain
cd $TC && . ./SetEnv >/dev/null 2>&1
export PATH=$TC/bin:/usr/bin:/bin

step(){ echo; echo "########## $1 ##########"; }

step "0) restore prod + build (SetEnv fixed)"
cp /tmp/watchdog.xc.prod $EXT/watchdog.xc
md5sum /tmp/watchdog.xc.prod $EXT/watchdog.xc
rm -rf $APP/.build_2AMxxo2xxxxx
cd $APP
xmake bin/2AMxxo2xxxxx/app_usb_aud_xk_216_mc.xe > /tmp/wd_build0.log 2>&1
echo "prod build rc=$?"
ls -la $XE
cp $XE /tmp/wd_prod_final.xe

step "1) xmap check"
for M in $(find $APP/.build_2AMxxo2xxxxx -name "*.map" -o -name "*.xmap" 2>/dev/null | head -3); do
  echo "--- $M"; grep -n "WatchdogTask" "$M" | head -3
done

step "2) standalone logic sim"
mkdir -p /tmp/wdsim
cat > /tmp/wdsim/wd_logic.xc <<'XCEOF'
#include <xs1.h>
#include <platform.h>
#include <print.h>
#include <syscall.h>

unsigned g_wd_host_configured = 0;

static unsigned wd_read_flag(void)
{
    unsigned v;
    asm("ldw %0, dp[g_wd_host_configured]" : "=r" (v) : : "memory");
    return v;
}

#if WD_HOSTSIM
static void HostSim(void)
{
    timer t; unsigned time;
    t :> time;
    time += 5000000;
    t when timerafter(time) :> void;
    asm volatile("stw %0, dp[g_wd_host_configured]" :: "r"(1) : "memory");
    printstrln("hostsim: SET_CONFIGURATION -> flag=1");
}
#endif

static int flash_init(void){ printstrln("wd: [stub] flash_init -> OK"); return 0; }
static int flash_get_sector_size(void){ return 4096; }
static int flash_erase_sector_async(int ss){ static int polls = 0; polls += 1; if(polls < 3) return 1; return 0; }

static void wd_rescue(void)
{
    flash_init();
    int ss = flash_get_sector_size();
    while(flash_erase_sector_async(ss) == 1)
        ;
    printstrln("wd: erase polled to completion");
    unsigned pll;
    read_sswitch_reg(get_local_tile_id(), 6, pll);
    pll &= 0x7FFFFFFF;
    write_sswitch_reg_no_ack(get_local_tile_id(), 6, pll);
    printstrln("wd: PLL reset written -> spin (real HW reboots here)");
    while(1)
        ;
}

static void wd_loop(void)
{
    timer t; unsigned time; unsigned i;
    printstrln("wd: standalone task started");
    t :> time;
    for(i = 0; i < 3; i++)
    {
        time += 5000000;
        t when timerafter(time) :> void;
        printstr("wd: tick "); printuint(i+1); printstrln("");
        if(wd_read_flag())
        {
            printstrln("wd: host configured -> disarmed, exit quietly");
            return;
        }
    }
    printstrln("wd: window elapsed, host never configured -> RESCUE");
    wd_rescue();
}

int main(void)
{
    par
    {
        wd_loop();
#if WD_HOSTSIM
        HostSim();
#endif
    }
    return 0;
}
XCEOF
cd /tmp/wdsim
XN=/tmp/rsplit_revc/platform_def.xn
ls $XN || XN=/tmp/rsplit_revb/platform_def.xn
xcc $XN -o wd_no_host.xe wd_logic.xc 2>cc_a.err; echo "ccA rc=$?"; head -3 cc_a.err
xcc $XN -DWD_HOSTSIM=1 -o wd_host.xe wd_logic.xc 2>cc_b.err; echo "ccB rc=$?"; head -3 cc_b.err
echo "===== LOGIC-A (no host -> rescue) ====="
timeout 60 xsim wd_no_host.xe 2>&1 | tee /tmp/wdsim/logicA.log | head -25
echo "===== LOGIC-B (host at 0.05s -> disarm) ====="
timeout 60 xsim wd_host.xe 2>&1 | tee /tmp/wdsim/logicB.log | head -25

step "3) full-app short-window sim (A2: 3 x 0.05s)"
cat > $EXT/watchdog.xc <<'XCEOF'
/* [SIM-A2] 0.15s window, verbose, rescue path real */
#include <xs1.h>
#include <platform.h>
#include <print.h>
#include <syscall.h>
#include "dfu_flash.h"

static unsigned wd_read_flag(void)
{
    unsigned v;
    asm("ldw %0, dp[g_wd_host_configured]" : "=r" (v) : : "memory");
    return v;
}

void WatchdogTask(void)
{
    timer t;
    unsigned time;
    unsigned i;
    printstrln("wd: [full-app sim] task started, 0.15s window");
    t :> time;
    for(i = 0; i < 3; i++)
    {
        time += 5000000;
        t when timerafter(time) :> void;
        printstr("wd: tick "); printuint(i+1); printstrln("");
        if(wd_read_flag()) { printstrln("wd: disarmed"); return; }
    }
    printstrln("wd: RESCUE path entered");
    printstrln("wd: flash_init() real, no flash model in xsim -> expected block");
    if(flash_init() != 0) { printstrln("wd: flash_init rc!=0"); }
    else
    {
        printstrln("wd: flash_init OK");
        int32_t ss = flash_get_sector_size();
        while(flash_erase_sector_async(ss) == 1) ;
        printstrln("wd: erase done");
    }
    unsigned pll_ctrl_val;
    read_sswitch_reg(get_local_tile_id(), 6, pll_ctrl_val);
    pll_ctrl_val &= 0x7FFFFFFF;
    write_sswitch_reg_no_ack(get_local_tile_id(), 6, pll_ctrl_val);
    printstrln("wd: PLL reset written");
    while(1);
}
XCEOF
rm -rf $APP/.build_2AMxxo2xxxxx
cd $APP
xmake bin/2AMxxo2xxxxx/app_usb_aud_xk_216_mc.xe > /tmp/wd_buildA2.log 2>&1
echo "A2 build rc=$?"
ls -la $XE
timeout 240 xsim $XE > /tmp/wd_simA2.log 2>&1
echo "xsimA2 rc=$?"
cat /tmp/wd_simA2.log

step "4) final prod restore + determinism check"
cp /tmp/watchdog.xc.prod $EXT/watchdog.xc
md5sum /tmp/watchdog.xc.prod $EXT/watchdog.xc
rm -rf $APP/.build_2AMxxo2xxxxx
cd $APP
xmake bin/2AMxxo2xxxxx/app_usb_aud_xk_216_mc.xe > /tmp/wd_build_final.log 2>&1
echo "final build rc=$?"
ls -la $XE
md5sum /tmp/wd_prod_final.xe $XE
# 确定性：重拆分对比 ELF
rm -rf /tmp/rsplit_revc2
mkdir -p /tmp/rsplit_revc2
xobjdump --split $XE --split-dir /tmp/rsplit_revc2 >/dev/null 2>&1
md5sum /tmp/rsplit_revc/image_n0c0_2.elf /tmp/rsplit_revc2/image_n0c0_2.elf
md5sum /tmp/rsplit_revc/image_n0c1_2.elf /tmp/rsplit_revc2/image_n0c1_2.elf
echo "ALL DONE"
