/* dbg.xc - rev-C-ddd debug legs: bit-banged UART TX logger (115200 8N1) on PORT_UART_TX.
 * Prints one line whenever observable state changes:
 *   SR=<samfreq> D=<dsdmode> HW=<hwcount> F=<4f shadow> H=<hostconfigured> W=<wdticks> */
#include <platform.h>
#include <xs1.h>

port p_uart_tx = PORT_UART_TX;

static unsigned rd_samfreq(void) { unsigned v; asm("ldw %0, dp[g_dbg_samfreq]" : "=r" (v) : : "memory"); return v; }
static unsigned rd_dsdmode(void) { unsigned v; asm("ldw %0, dp[g_dbg_dsdmode]" : "=r" (v) : : "memory"); return v; }
static unsigned rd_hwcount(void) { unsigned v; asm("ldw %0, dp[g_dbg_hwcount]" : "=r" (v) : : "memory"); return v; }
static unsigned rd_4f(void)      { unsigned v; asm("ldw %0, dp[g_dbg_4f]"      : "=r" (v) : : "memory"); return v; }
static unsigned rd_host(void)    { unsigned v; asm("ldw %0, dp[g_wd_host_configured]" : "=r" (v) : : "memory"); return v; }
static unsigned rd_wdticks(void) { unsigned v; asm("ldw %0, dp[g_dbg_wdticks]" : "=r" (v) : : "memory"); return v; }

static void uart_putc(unsigned c)
{
    timer t;
    unsigned time;
    unsigned bt = 868;      /* 100MHz / 115200 */
    int i;

    t :> time;
    p_uart_tx <: 0;
    time += bt;
    for (i = 0; i < 8; i++)
    {
        t when timerafter(time) :> void;
        p_uart_tx <: (c >> i) & 1;
        time += bt;
    }
    t when timerafter(time) :> void;
    p_uart_tx <: 1;
    time += bt;
    t when timerafter(time) :> void;
}

static void uart_puts(const char *s)
{
    while (*s != 0)
        uart_putc((unsigned char) *s++);
}

static void uart_putu(unsigned v)
{
    char buf[12];
    int n = 0;
    if (v == 0)
    {
        uart_putc('0');
        return;
    }
    while (v != 0)
    {
        buf[n] = (char)('0' + (v % 10));
        n++;
        v /= 10;
    }
    while (n != 0)
    {
        n--;
        uart_putc((unsigned char) buf[n]);
    }
}

void DebugLoggerTask(void)
{
    unsigned last_sr = 0xFFFFFFFF;
    unsigned last_dsd = 0xFFFFFFFF;
    unsigned last_hw = 0xFFFFFFFF;
    unsigned last_f4 = 0xFFFFFFFF;
    unsigned last_host = 0xFFFFFFFF;
    unsigned last_wd = 0xFFFFFFFF;
    timer t;
    unsigned time;

    uart_puts("\r\nrevC-dbg UART ready\r\n");
    while (1)
    {
        unsigned sr = rd_samfreq();
        unsigned dsd = rd_dsdmode();
        unsigned hw = rd_hwcount();
        unsigned f4 = rd_4f();
        unsigned host = rd_host();
        unsigned wd = rd_wdticks();
        if (sr != last_sr || dsd != last_dsd || hw != last_hw || f4 != last_f4 || host != last_host || wd != last_wd)
        {
            last_sr = sr; last_dsd = dsd; last_hw = hw; last_f4 = f4; last_host = host; last_wd = wd;
            uart_puts("SR="); uart_putu(sr);
            uart_puts(" D="); uart_putu(dsd);
            uart_puts(" HW="); uart_putu(hw);
            uart_puts(" F="); uart_putu(f4);
            uart_puts(" H="); uart_putu(host);
            uart_puts(" W="); uart_putu(wd);
            uart_puts("\r\n");
        }
        t :> time;
        time += 20000000;       /* 200 ms poll */
        t when timerafter(time) :> void;
    }
}
