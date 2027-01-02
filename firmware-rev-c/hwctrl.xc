/*
 * hwctrl.xc - rev-C-dp: drive PORT_4F control bits exactly like the vendor
 * firmware AudioHub hook (0x40aa4 -> 0x40100 port bit RMW):
 *   bit0 (mask 1): sample-rate family = 44.1k (vendor: rate-family == 44100<<10)
 *   bit1 (mask 2): sample-rate family = 48k
 *   bit3 (mask 8): DSD active (DoP=1 or native=2)
 * lib_xua calls AudioHwConfig(samFreq, mClk, dsdMode, ...) on each rate/mode
 * change (xua_audiohub.xc) - the same place the vendor hook sits.
 */
#include <platform.h>
#include <xs1.h>

port p_4f = PORT_4F_CTRL;

static void ctrl_mask(unsigned mask, int val)
{
    unsigned v;
    v = peek(p_4f);
    if (val) v |= mask; else v &= ~mask;
    p_4f <: v;
}

void AudioHwInit(void)
{
}

void AudioHwConfig(unsigned samFreq, unsigned mClk, unsigned dsdMode,
                   unsigned sampRes_DAC, unsigned sampRes_ADC)
{
    int fam44;
    fam44 = (samFreq != 0) && ((45158400u % samFreq) == 0);
    ctrl_mask(1, fam44);
    ctrl_mask(2, !fam44);
    ctrl_mask(8, (dsdMode == 1) || (dsdMode == 2));
    /* rev-C-ddd debug legs: publish state for USB 0xE0 + UART logger */
    {
        unsigned v, c;
        v = peek(p_4f);
        asm("stw %0, dp[g_dbg_4f]" :: "r"(v));
        asm("stw %0, dp[g_dbg_samfreq]" :: "r"(samFreq));
        asm("stw %0, dp[g_dbg_dsdmode]" :: "r"(dsdMode));
        asm("ldw %0, dp[g_dbg_hwcount]" : "=r"(c));
        c++;
        asm("stw %0, dp[g_dbg_hwcount]" :: "r"(c));
    }
}
