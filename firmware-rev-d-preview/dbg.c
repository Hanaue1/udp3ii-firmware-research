/* dbg.c — rev-D 预览件：rev-C‴ 调试腿 + 0xE1/0xE2 写命令（阶段 XV-G / XVI，未入 canonical）
 *
 * 在 rev-C‴ dbg.c 基础上：
 *   + volatile unsigned g_dbg_scratch
 *   + 0xE1 H2D vendor device：wValue=cmd（1=写 scratch）、wIndex=值、wLength=0
 *   + 0xE2 D2H vendor device：返回 4 字节 g_dbg_scratch
 * 构建结果（2027-01-02）：.xe 2554124B md5 ee2fcbfdec61efdd881c9a941af31810
 *   tile0 ELF 1535007（canonical 1534545，+462）；存服务器 /tmp/revd_preview_0xe1.xe
 * （未入 ARTIFACTS 登记，非待刷镜像）
 */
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
volatile unsigned g_dbg_scratch = 0;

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
    if (bm == USB_BMREQ_H2D_VENDOR_DEV && sp->bRequest == 0xE1)
    {
        if (sp->wValue == 0x0001) g_dbg_scratch = sp->wIndex;
        return XUD_DoSetRequestStatus(ep0_in);
    }
    if (bm == USB_BMREQ_D2H_VENDOR_DEV && sp->bRequest == 0xE2)
    {
        unsigned v = g_dbg_scratch;
        return XUD_DoGetRequest(ep0_out, ep0_in, (unsigned char *)&v, sizeof(v), sp->wLength);
    }
    return XUD_RES_ERR;
}
