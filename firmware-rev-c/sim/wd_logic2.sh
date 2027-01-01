#!/bin/bash
# 独立逻辑仿真·XN 修复版：FB236 封装（工具链可解析）+ 小 tick 间隔 + max-cycles 干净退出
export PATH=/home/ubuntu/udp3ii_build/toolchain/bin:/usr/bin:/bin
cd /tmp/wdsim
# 1) 造一个可解析的 XN（拷 platform_def.xn，换封装名）
sed 's/XS2-UnA-512-TQ128/XS2-UnA-512-FB236/' /tmp/rsplit_revc/platform_def.xn > /tmp/wdsim/platform_sim.xn
head -15 /tmp/wdsim/platform_sim.xn

# 2) 独立逻辑程序（tick 间隔降到 1000，整个用例几千周期即可跑完）
cat > wd_logic2.xc <<'XCEOF'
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
    time += 300;   /* tick2 之前置位 */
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
        time += 1000;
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

xcc /tmp/wdsim/platform_sim.xn -o wd2_no_host.xe wd_logic2.xc 2>cc2a.err; echo "ccA rc=$?"; head -3 cc2a.err
xcc /tmp/wdsim/platform_sim.xn -DWD_HOSTSIM=1 -o wd2_host.xe wd_logic2.xc 2>cc2b.err; echo "ccB rc=$?"; head -3 cc2b.err

echo "===== LOGIC2-A (no host -> expect RESCUE chain) ====="
timeout 120 xsim --max-cycles 500000000 wd2_no_host.xe 2>&1 | tee logic2A.log
echo "rcA=$?"
echo "===== LOGIC2-B (host sets flag -> expect disarm) ====="
timeout 120 xsim --max-cycles 500000000 wd2_host.xe 2>&1 | tee logic2B.log
echo "rcB=$?"
