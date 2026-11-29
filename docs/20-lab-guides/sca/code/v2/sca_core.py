"""Lõi dùng chung cho simulator SCA v2: mô hình rò rỉ, sinh trace, DPA, CPA, hạng khóa.

Bản v1 (../simulate_traces.py, ../cpa_attack.py) được giữ nguyên, không phụ thuộc file này.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aes_common import SBOX, HW  # noqa: E402

# Khóa kiểm thử công khai trong FIPS-197 (không phải bí mật)
DEFAULT_KEY = "2b7e151628aed2a6abf7158809cf4f3c"

LEAK_START = 100   # mẫu bắt đầu rò rỉ của byte 0
LEAK_STEP = 20     # khoảng cách giữa hai "khe" xử lý byte liên tiếp
MASK_OFFSET = 8    # với masking: mặt nạ m rò rỉ ở khe + MASK_OFFSET


# ----------------------------------------------------------------------------
# Mô hình rò rỉ / giả thuyết
# ----------------------------------------------------------------------------
def intermediate(pt_col, k):
    """Giá trị trung gian vòng 1: SBOX[pt ^ k]. k là số hoặc mảng broadcast được."""
    return SBOX[np.bitwise_xor(pt_col, k)]


def leakage_value(pt_col, k, model):
    """Giá trị rò rỉ (float) theo mô hình.

    hw : HW(SBOX[pt ^ k])
    hd : HW((pt ^ k) ^ SBOX[pt ^ k])  -- thanh ghi chứa x = pt^k bị ghi đè bởi S(x)
    id : SBOX[pt ^ k] (giá trị thô, dùng làm mô hình "lý tưởng")
    """
    x = np.bitwise_xor(pt_col, k)
    y = SBOX[x]
    if model == "hw":
        return HW[y].astype(np.float64)
    if model == "hd":
        return HW[np.bitwise_xor(x, y)].astype(np.float64)
    if model == "id":
        return y.astype(np.float64)
    raise ValueError(f"mô hình không hỗ trợ: {model}")


def hypotheses(pt_col, model):
    """Ma trận giả thuyết (n, 256) cho mọi khóa đoán."""
    guesses = np.arange(256, dtype=np.uint8)
    return leakage_value(pt_col[:, None], guesses[None, :], model)


# ----------------------------------------------------------------------------
# Simulator
# ----------------------------------------------------------------------------
def _pulse_kernel(width):
    """Xung Gauss chuẩn hóa đỉnh = 1. width = 0 -> xung một mẫu."""
    if width <= 0:
        return np.array([1.0])
    half = int(np.ceil(3 * width))
    x = np.arange(-half, half + 1)
    return np.exp(-0.5 * (x / width) ** 2)


def _add_pulse(traces, pos, amp, kernel):
    """Cộng amp[i] * kernel vào traces[i] tại vị trí pos[i] (vector hóa)."""
    n, s = traces.shape
    half = len(kernel) // 2
    rows = np.arange(n)
    for j, kv in enumerate(kernel):
        idx = pos + (j - half)
        ok = (idx >= 0) & (idx < s)
        traces[rows[ok], idx[ok]] += amp[ok] * kv


def simulate(n, samples=500, noise=2.0, key=DEFAULT_KEY, model="hw", leak_scale=1.0,
             pulse_width=0.0, jitter=0, clock=0.0, pattern=0.0, masking=False,
             shuffle=False, seed=1):
    """Sinh trace giả lập.

    Trả về dict: traces (n, samples) float32, textin (n,16) uint8, key (16,) uint8,
    và meta (dict tham số + vị trí rò rỉ).
    """
    if masking and model == "hd":
        # Nếu dùng cùng mặt nạ cho đầu vào và đầu ra S-box thì HD triệt tiêu mặt nạ
        # (lỗi cài đặt có thật, nhưng không phải điều bài lab muốn mô phỏng ở đây).
        raise ValueError("--masking chỉ hỗ trợ mô hình hw hoặc id")
    rng = np.random.default_rng(seed)
    key_b = np.frombuffer(bytes.fromhex(key), dtype=np.uint8)
    pt = rng.integers(0, 256, size=(n, 16), dtype=np.uint8)

    last = LEAK_START + LEAK_STEP * 15 + (MASK_OFFSET if masking else 0)
    if samples <= last + jitter:
        raise ValueError(f"--samples phải > {last + jitter}")

    # Phần tín hiệu không phụ thuộc dữ liệu, giống nhau ở mọi trace
    base = np.zeros(samples)
    if clock > 0:
        base += clock * np.sin(2 * np.pi * np.arange(samples) / 5.0)
    if pattern > 0:
        # "Dấu vân tay" lệnh cố định (không tuần hoàn) -> giúp căn chỉnh khi có jitter
        base += pattern * np.random.default_rng(12345).standard_normal(samples)
    traces = np.tile(base, (n, 1))

    kernel = _pulse_kernel(pulse_width)
    shift = rng.integers(-jitter, jitter + 1, size=n) if jitter > 0 else np.zeros(n, int)

    # Thứ tự xử lý byte: cố định hoặc xáo trộn (shuffling) theo từng trace
    if shuffle:
        order = np.argsort(rng.random((n, 16)), axis=1)   # order[i, slot] = byte
    else:
        order = np.tile(np.arange(16), (n, 1))

    rows = np.arange(n)
    for slot in range(16):
        b = order[:, slot]
        p = pt[rows, b]
        k = key_b[b]
        pos = np.full(n, LEAK_START + LEAK_STEP * slot)
        if masking:
            m = rng.integers(0, 256, size=n, dtype=np.uint8)
            # Boolean masking bậc 1: chỉ S(x)^m và m bị rò rỉ, không bao giờ S(x) trực tiếp
            y = np.bitwise_xor(intermediate(p, k), m)
            if model == "id":
                v1 = y.astype(np.float64)
            else:
                v1 = HW[y].astype(np.float64)
            v2 = HW[m].astype(np.float64)
            _add_pulse(traces, pos, leak_scale * v1, kernel)
            _add_pulse(traces, pos + MASK_OFFSET, leak_scale * v2, kernel)
        else:
            v = leakage_value(p, k, model)
            _add_pulse(traces, pos, leak_scale * v, kernel)

    # Jitter: dịch TOÀN BỘ trace (giống trigger lệch), rồi mới cộng nhiễu đo
    for s in np.unique(shift):
        if s != 0:
            rows_s = shift == s
            traces[rows_s] = np.roll(traces[rows_s], s, axis=1)
    traces += rng.normal(0, noise, size=(n, samples))

    meta = dict(n=n, samples=samples, noise=noise, model=model, leak_scale=leak_scale,
                pulse_width=pulse_width, jitter=jitter, clock=clock, pattern=pattern, masking=masking,
                shuffle=shuffle, seed=seed,
                leak_samples=[LEAK_START + LEAK_STEP * s for s in range(16)],
                mask_offset=MASK_OFFSET if masking else None)
    return dict(traces=traces.astype(np.float32), textin=pt, key=key_b.copy(), meta=meta)


# ----------------------------------------------------------------------------
# Tiền xử lý
# ----------------------------------------------------------------------------
def parse_window(spec, samples):
    """'a:b' -> slice(a, b). None -> toàn bộ."""
    if not spec:
        return slice(0, samples)
    a, b = spec.split(":")
    return slice(int(a) if a else 0, int(b) if b else samples)


def align(traces, ref_window, max_shift):
    """Căn chỉnh trace bằng cross-correlation với trace trung bình trong ref_window.

    Mỗi trace được dịch nguyên mẫu (np.roll) trong [-max_shift, max_shift] sao cho
    tích vô hướng với mẫu tham chiếu là lớn nhất. Trả về (traces_aligned, shifts).
    """
    t = np.asarray(traces, dtype=np.float64)
    ref = t[:, ref_window].mean(axis=0)
    ref = ref - ref.mean()
    best = np.full(t.shape[0], -np.inf)
    shifts = np.zeros(t.shape[0], dtype=int)
    for s in range(-max_shift, max_shift + 1):
        seg = np.roll(t, -s, axis=1)[:, ref_window]
        score = (seg - seg.mean(axis=1, keepdims=True)) @ ref
        better = score > best
        best[better] = score[better]
        shifts[better] = s
    out = np.empty_like(t)
    for s in np.unique(shifts):
        rows = shifts == s
        out[rows] = np.roll(t[rows], -s, axis=1)
    return out, shifts


def second_order_combine(traces, max_dist=None):
    """Tổ hợp bậc 2 'centered product' cho mọi cặp mẫu (i < j) trong cửa sổ.

    Dùng để tấn công masking bậc 1. Số cột tăng theo O(w^2) nên cửa sổ phải nhỏ.
    Trả về (combined, pairs).
    """
    c = traces - traces.mean(axis=0)
    w = c.shape[1]
    ii, jj = np.triu_indices(w, k=1)
    if max_dist is not None:
        keep = (jj - ii) <= max_dist
        ii, jj = ii[keep], jj[keep]
    return c[:, ii] * c[:, jj], np.stack([ii, jj], axis=1)


# ----------------------------------------------------------------------------
# Tấn công
# ----------------------------------------------------------------------------
class Centered:
    """Thống kê trace đã trừ trung bình, tính một lần dùng cho cả 16 byte."""

    def __init__(self, traces):
        t = np.asarray(traces, dtype=np.float64)
        self.t = t
        self.c = t - t.mean(axis=0)
        self.ss = np.sqrt((self.c ** 2).sum(axis=0))


def cpa_scores(cent, pt_col, model="hw"):
    """|ρ| Pearson, kích thước (256, samples)."""
    hyp = hypotheses(pt_col, model)
    hyp -= hyp.mean(axis=0)
    hss = np.sqrt((hyp ** 2).sum(axis=0))
    num = hyp.T @ cent.c
    den = np.outer(hss, cent.ss)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(den > 0, num / den, 0.0)
    return np.abs(r)


def dpa_scores(cent, pt_col, bit=0):
    """DPA kiểu Kocher (difference of means), kích thước (256, samples).

    bit 0..7 : chia nhóm theo bit đó của SBOX[pt ^ k].
    bit -1   : cộng |DoM| của cả 8 bit (multi-bit DPA).
    """
    guesses = np.arange(256, dtype=np.uint8)
    y = intermediate(pt_col[:, None], guesses[None, :])        # (n, 256)
    bits = range(8) if bit < 0 else [bit]
    total = np.zeros((256, cent.t.shape[1]))
    for bb in bits:
        sel = ((y >> bb) & 1).astype(np.float64)               # (n, 256)
        n1 = sel.sum(axis=0)
        n0 = sel.shape[0] - n1
        s1 = sel.T @ cent.t
        s0 = cent.t.sum(axis=0)[None, :] - s1
        with np.errstate(divide="ignore", invalid="ignore"):
            dom = np.where((n1 > 0)[:, None] & (n0 > 0)[:, None],
                           s1 / n1[:, None] - s0 / n0[:, None], 0.0)
        total += np.abs(dom)
    return total


def attack_byte(cent, pt_col, method="cpa", model="hw", bit=0):
    if method == "cpa":
        return cpa_scores(cent, pt_col, model)
    if method == "dpa":
        return dpa_scores(cent, pt_col, bit)
    raise ValueError(f"phương pháp không hỗ trợ: {method}")


def key_rank(peak, true_k):
    """Số khóa đoán có điểm LỚN HƠN khóa đúng. 0 = khóa đúng xếp đầu."""
    return int((peak > peak[true_k]).sum())
