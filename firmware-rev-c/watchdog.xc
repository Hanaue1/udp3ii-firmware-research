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
        asm("stw %0, dp[g_dbg_wdticks]" :: "r"(i + 1));
        if(wd_read_flag())
            return;            /* host configured once — healthy, stay idle forever */
    }
    /* 60s without a configured host -> self rescue */
    wd_rescue_erase();
    wd_reset_device();
}
