/* rev-C boot watchdog, part 1 (C side, no XC task-access checks).
 * Strong override of lib_xua weak hook (src/core/user/hostactive/hostactive.c):
 * called by XUA_Endpoint0 when the device enters the USB configured state. */
volatile unsigned g_wd_host_configured = 0;

void UserHostActive(int active)
{
    if(active)
        g_wd_host_configured = 1;
}
