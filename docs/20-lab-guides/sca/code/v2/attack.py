"""Tấn công DPA hoặc CPA (bậc 1 hoặc bậc 2) lên đầu ra S-box vòng 1 của AES-128.

Đọc <prefix>_traces.npy, <prefix>_textin.npy và (nếu có) <prefix>_key.npy.
Dùng được với dữ liệu của simulate.py (v2), simulate_traces.py (v1) hoặc capture_traces.py.

Ví dụ:
    python attack.py --prefix sim2 --method cpa
    python attack.py --prefix sim2 --method dpa --bit 0
    python attack.py --prefix sim2 --method dpa --bit -1          # multi-bit DPA
    python attack.py --prefix sim2_hd --method cpa --model hd
    python attack.py --prefix sim2_jit --align 90:420 --max-shift 4
    python attack.py --prefix sim2_mask --order 2 --window 100:110 --bytes 0
"""
import argparse

import numpy as np

from sca_core import (Centered, align, attack_byte, key_rank, parse_window,
                      second_order_combine)


def load(prefix, n=None):
    traces = np.load(f"{prefix}_traces.npy").astype(np.float64)
    pt = np.load(f"{prefix}_textin.npy").astype(np.uint8)
    if n:
        traces, pt = traces[:n], pt[:n]
    try:
        key = np.load(f"{prefix}_key.npy").astype(np.uint8)
    except FileNotFoundError:
        key = None
    return traces, pt, key


def parse_bytes(spec):
    if spec in (None, "all"):
        return list(range(16))
    return [int(x) for x in spec.split(",")]


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prefix", default="sim2")
    ap.add_argument("--n", type=int, default=None, help="chỉ dùng n trace đầu")
    ap.add_argument("--method", choices=["cpa", "dpa"], default="cpa")
    ap.add_argument("--model", choices=["hw", "hd", "id"], default="hw", help="mô hình CPA")
    ap.add_argument("--bit", type=int, default=0, help="bit chọn cho DPA (0..7, -1 = cả 8)")
    ap.add_argument("--window", default=None, help="cửa sổ mẫu 'a:b' (mặc định: toàn bộ)")
    ap.add_argument("--align", default=None,
                    help="cửa sổ tham chiếu 'a:b' để căn chỉnh trace trước khi tấn công")
    ap.add_argument("--max-shift", type=int, default=5, help="độ dịch tối đa khi căn chỉnh")
    ap.add_argument("--order", type=int, choices=[1, 2], default=1,
                    help="2 = tổ hợp centered-product mọi cặp mẫu trong --window")
    ap.add_argument("--max-dist", type=int, default=None,
                    help="bậc 2: chỉ ghép cặp mẫu cách nhau ≤ max-dist")
    ap.add_argument("--bytes", default="all", help="byte cần tấn công, ví dụ '0,1,2'")
    ap.add_argument("--key", default=None, help="khóa đúng (hex), ghi đè <prefix>_key.npy")
    a = ap.parse_args()

    traces, pt, key = load(a.prefix, a.n)
    if a.key:
        key = np.frombuffer(bytes.fromhex(a.key), dtype=np.uint8)

    if a.align:
        traces, shifts = align(traces, parse_window(a.align, traces.shape[1]), a.max_shift)
        print(f"Căn chỉnh: độ dịch trong [{shifts.min()}, {shifts.max()}]")

    win = parse_window(a.window, traces.shape[1])
    offset = win.start
    traces = traces[:, win]
    pairs = None
    if a.order == 2:
        if traces.shape[1] > 120 and a.max_dist is None:
            raise SystemExit("Bậc 2: cửa sổ > 120 mẫu sẽ rất nặng; hãy thu hẹp --window "
                             "hoặc đặt --max-dist")
        traces, pairs = second_order_combine(traces, a.max_dist)
        print(f"Bậc 2: {traces.shape[1]} cặp mẫu")

    cent = Centered(traces)
    label = f"{a.method.upper()}" + (f" model={a.model}" if a.method == "cpa" else
                                      f" bit={a.bit}")
    print(f"{label} | order={a.order} | trace={traces.shape[0]} | điểm={traces.shape[1]}\n")
    print("Byte | Đoán | Điểm      | Vị trí     | Hạng khóa đúng")
    print("-----+------+-----------+------------+---------------")

    bytes_ = parse_bytes(a.bytes)
    rec = {}
    for b in bytes_:
        sc = attack_byte(cent, pt[:, b], a.method, a.model, a.bit)
        peak = sc.max(axis=1)
        best = int(peak.argmax())
        rec[b] = best
        pos = int(sc[best].argmax())
        where = (f"{offset + pairs[pos][0]}x{offset + pairs[pos][1]}" if pairs is not None
                 else str(offset + pos))
        rank = "-" if key is None else str(key_rank(peak, int(key[b])))
        print(f" {b:3d} | 0x{best:02x} | {peak[best]:9.4f} | {where:>10} | {rank}")

    if len(bytes_) == 16:
        rk = bytes(rec[b] for b in range(16))
        print(f"\nKhóa khôi phục: {rk.hex()}")
    if key is not None:
        ok = sum(rec[b] == key[b] for b in bytes_)
        print(f"Đúng {ok}/{len(bytes_)} byte")


if __name__ == "__main__":
    main()
