#!/bin/bash
# rev-C step2 v2: watchdog split into .c (flag + UserHostActive) + .xc (task, asm read)
set -e
E=/home/ubuntu/udp3ii_build/work/app_usb_aud_xk_216_mc/src/extensions

cat > $E/watchdog.c <<'CEOF'
/* rev-C boot watchdog, part 1 (C side, no XC task-access checks).
 * Strong override of lib_xua weak hook (src/core/user/hostactive/hostactive.c):
 * called by XUA_Endpoint0 when the device enters the USB configured state. */
volatile unsigned g_wd_host_configured = 0;

void UserHostActive(int active)
{
    if(active)
        g_wd_host_configured = 1;
}
CEOF

cat > $E/watchdog.xc <<'XCEOF'
/*
 * rev-C boot watchdog, part 2 (task side).
 * If USB never reaches the configured state within 60s after power-on,
 * erase the head sector of the existing upgrade image (fl_startImageReplace
 * semantics — factory image is never touched) and reset the tile via PLL.
 * The device then boots the vendor factory firmware: USB + DFU return.
 * Flag is read via asm ldw (same proven pattern as xuduser.xc
 * reading g_currentConfig) to keep clear of XC shared-state checks.
 */
#include <xs1.h>
#include <platform.h>
#include <syscall.h>
#include "dfu_flash.h"

static unsigned wd_read_flag(void)
{
    unsigned v;
    asm("ldw %0, dp[g_wd_host_configured]" : "=r" (v) : : "memory");
    return v;
}

static void wd_rescue_erase(void)
{
    if(flash_init() != DFU_FLASH_OK)
        return;
    int32_t ss = flash_get_sector_size();
    /* Mirror of lib_dfu action_revert_factory(): async erase polled to completion */
    while(flash_erase_sector_async(ss) == DFU_FLASH_BUSY)
        ;
}

static void wd_reset_device(void)
{
    unsigned pll_ctrl_val;
    read_sswitch_reg(get_local_tile_id(), 6, pll_ctrl_val);
    pll_ctrl_val &= 0x7FFFFFFF;
    write_sswitch_reg_no_ack(get_local_tile_id(), 6, pll_ctrl_val);
    while(1)
        ;
}

void WatchdogTask(void)
{
    timer t;
    unsigned time;
    unsigned i;
    t :> time;
    for(i = 0; i < 6; i++)
    {
        time += 1000000000;    /* 10s steps @ 100MHz */
        t when timerafter(time) :> void;
        if(wd_read_flag())
            return;            /* host configured once — healthy, stay idle forever */
    }
    /* 60s without a configured host -> self rescue */
    wd_rescue_erase();
    wd_reset_device();
}
XCEOF

rm -rf /home/ubuntu/udp3ii_build/work/app_usb_aud_xk_216_mc/.build_*
bash /home/ubuntu/udp3ii_build/build216.sh > /tmp/revc_build2.log 2>&1
rc=$?
echo "BUILD_RC=$rc"
grep -c "Build Complete" /tmp/revc_build2.log || true
grep -n "error" /tmp/revc_build2.log | head -10 || true
ls -la /home/ubuntu/udp3ii_build/work/app_usb_aud_xk_216_mc/bin/2AMxxo2xxxxx/
#[ $rc -eq 0 ]
