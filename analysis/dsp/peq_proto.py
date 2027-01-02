# -*- coding: utf-8 -*-
"""PEQ 定点 biquad 原型 + 数值验证（rev-E 预备件 · 阶段 XVI）

对照实现：
  - float64 DF2T 参考实现（RBJ cookbook 系数）
  - int32 Q28 系数 + int64 状态 的定点 DF2T（XMOS 上可直接照搬的算术）
指标：SNR（定点输出 vs float 参考），目标 ≥ 90 dB（24bit 音频）
用法：python analysis/dsp/peq_proto.py
"""
import numpy as np

FS = 48000
N = FS * 2
Q = 28
ONE = 1 << Q


def rbj_peaking(fs, f0, gain_db, q):
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * np.pi * f0 / fs
    alpha = np.sin(w0) / (2 * q)
    b0 = 1 + alpha * A
    b1 = -2 * np.cos(w0)
    b2 = 1 - alpha * A
    a0 = 1 + alpha / A
    a1 = -2 * np.cos(w0)
    a2 = 1 - alpha / A
    return np.array([b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0])


def rbj_lowshelf(fs, f0, gain_db, q=0.707):
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * np.pi * f0 / fs
    alpha = np.sin(w0) / (2 * q)
    c = np.cos(w0)
    s = 2 * np.sqrt(A) * alpha
    b0 = A * ((A + 1) - (A - 1) * c + s)
    b1 = 2 * A * ((A - 1) - (A + 1) * c)
    b2 = A * ((A + 1) - (A - 1) * c - s)
    a0 = (A + 1) + (A - 1) * c + s
    a1 = -2 * ((A - 1) + (A + 1) * c)
    a2 = (A + 1) + (A - 1) * c - s
    return np.array([b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0])


def rbj_highshelf(fs, f0, gain_db, q=0.707):
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * np.pi * f0 / fs
    alpha = np.sin(w0) / (2 * q)
    c = np.cos(w0)
    s = 2 * np.sqrt(A) * alpha
    b0 = A * ((A + 1) + (A - 1) * c + s)
    b1 = -2 * A * ((A - 1) + (A + 1) * c)
    b2 = A * ((A + 1) + (A - 1) * c - s)
    a0 = (A + 1) - (A - 1) * c + s
    a1 = 2 * ((A - 1) - (A + 1) * c)
    a2 = (A + 1) - (A - 1) * c - s
    return np.array([b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0])


def chain_float(x, coefs):
    y = x.astype(np.float64)
    for c in coefs:
        b0, b1, b2, a1, a2 = c
        o = np.zeros_like(y)
        z1 = z2 = 0.0
        for i in range(len(y)):
            v = y[i]
            t = b0 * v + z1
            z1 = b1 * v - a1 * t + z2
            z2 = b2 * v - a2 * t
            o[i] = t
        y = o
    return y


def q28(v):
    return int(round(v * ONE))


def chain_fixed(x, coefs_q):
    """int32 输入 (24bit PCM)，int64 状态，Q28 系数 → 输出（<<Q 域流转）"""
    y = x.astype(np.int64) << Q
    for c in coefs_q:
        b0, b1, b2, a1, a2 = c
        o = np.zeros(len(y), dtype=np.int64)
        z1 = z2 = 0
        for i in range(len(y)):
            v = int(y[i])
            t = (b0 * v + z1) >> Q
            z1 = b1 * v - a1 * t + z2
            z2 = b2 * v - a2 * t
            o[i] = t
        y = o
    return (y >> Q).astype(np.int64)


def snr_db(ref, got):
    err = ref - got
    return 10 * np.log10(np.mean(ref ** 2) / max(np.mean(err ** 2), 1e-30))


def run(name, coefs):
    rng = np.random.default_rng(42)
    x = rng.integers(-(1 << 23), 1 << 23, N).astype(np.int64)  # 24bit 级宽噪声
    ref = chain_float(x / float(1 << 23), coefs) * float(1 << 23)  # 回到同域
    got = chain_fixed(x, [tuple(q28(v) for v in c) for c in coefs])
    s = snr_db(ref, got.astype(np.float64))
    print("%-24s sections=%2d  SNR=%6.1f dB  %s" % (name, len(coefs), s, "PASS" if s >= 90 else "FAIL"))
    return s


def main():
    low = rbj_lowshelf(FS, 100.0, 6.0)
    hs = rbj_highshelf(FS, 8000.0, 3.0)
    peaks = [rbj_peaking(FS, f, g, 1.4) for f, g in [(250, -2), (500, 2), (1000, -3), (2000, 2), (4000, -2), (6000, 2)]]
    c8 = [low] + peaks + [hs]
    c32 = [low] + peaks * 5 + [hs]
    ok = []
    ok.append(run("8-section PEQ", c8) >= 90)
    ok.append(run("32-section PEQ", c32) >= 90)
    mx = max(abs(q28(v)) for c in c32 for v in c)
    print("max |coef Q28| = 0x%08x  %s" % (mx, "OK" if mx < 0x7FFFFFFF else "OVERFLOW"))
    print("VERDICT:", "ALL PASS" if all(ok) else "SOME FAIL")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
