/* dbg.c - rev-C-ddd debug legs: USB vendor-request status readback (read-only).
 * Responds ONLY to bmRequestType=0xC0 (D2H vendor device), bRequest=0xE0.
 * All other requests still return XUD_RES_ERR -> STALL (vendor-identical). */
#include <xs1.h>
#include <platform.h>
#include <stdint.h>
#include "xua.h"
#include "xud.h"
#include "vendorrequests.h"

volatile unsigned g_dbg_samfreq = 0;
volatile unsigned g_dbg_dsdmode = 0;
volatile unsigned g_dbg_hwcount = 0;
volatile unsigned g_dbg_4f = 0;
volatile unsigned g_dbg_wdticks = 0;

extern volatile unsigned g_wd_host_configured;

typedef struct {
    unsigned magic;
    unsigned version;
    unsigned samfreq;
    unsigned dsdmode;
    unsigned hwcount;
    unsigned reg4f;
    unsigned hostconfigured;
    unsigned wdticks;
} dbg_status_t;

int VendorRequests(XUD_ep ep0_out, XUD_ep ep0_in, USB_SetupPacket_t *sp)
{
    unsigned bm = (sp->bmRequestType.Direction << 7) | (sp->bmRequestType.Type << 5) | sp->bmRequestType.Recipient;
    if (bm == USB_BMREQ_D2H_VENDOR_DEV && sp->bRequest == 0xE0)
    {
        dbg_status_t st;
        st.magic = 0x52433344;      /* "RC3D" */
        st.version = 1;
        st.samfreq = g_dbg_samfreq;
        st.dsdmode = g_dbg_dsdmode;
        st.hwcount = g_dbg_hwcount;
        st.reg4f = g_dbg_4f;
        st.hostconfigured = g_wd_host_configured;
        st.wdticks = g_dbg_wdticks;
        return XUD_DoGetRequest(ep0_out, ep0_in, (unsigned char *)&st, sizeof(st), sp->wLength);
    }
    return XUD_RES_ERR;
}
