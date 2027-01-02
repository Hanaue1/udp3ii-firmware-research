/* peq_dsp.c — rev-E 预备件：定点 PEQ biquad（阶段 XVI 原型，未集成未构建）
 *
 * 定点模型与 analysis/dsp/peq_proto.py 完全一致（已做数值验证：
 *   8 段级联 SNR 126.5 dB、32 段级联 SNR 118.7 dB vs float 参考）：
 *   - 系数 int32 Q28（±8 范围，实测最大 0x1fc0314c）
 *   - 状态 int64 z1,z2
 *   - 信号：int32 24bit PCM → <<28 进入 Q28 域 → 逐段 DF2T → >>28 输出
 *
 * 约束（阶段 XVI 资源账）：8 段×双声道 ≈ 160-224 instr/样本，单线程 OK；
 * 32 段×双声道 ≈ 640-900 instr/样本，需独立线程或放 tile1。
 */
#include <stdint.h>

typedef struct { int32_t b0, b1, b2, a1, a2; } bq_coef_t; /* Q28 */
typedef struct { int64_t z1, z2; } bq_state_t;

static inline int64_t peq_biquad_q28(int64_t v, const bq_coef_t *c, bq_state_t *s)
{
    int64_t t = ((int64_t)c->b0 * v + s->z1) >> 28;
    s->z1 = (int64_t)c->b1 * v - (int64_t)c->a1 * t + s->z2;
    s->z2 = (int64_t)c->b2 * v - (int64_t)c->a2 * t;
    return t;
}

/* 级联 nsections 段处理一个声道（原地） */
void peq_process(int32_t *buf, int n, int nsections, const bq_coef_t *c, bq_state_t *s)
{
    for (int i = 0; i < n; i++) {
        int64_t v = (int64_t)buf[i] << 28;
        for (int k = 0; k < nsections; k++)
            v = peq_biquad_q28(v, &c[k], &s[k]);
        buf[i] = (int32_t)(v >> 28);
    }
}
