"""Đánh giá Success Rate (SR) và Guessing Entropy (GE) theo số trace, so sánh DPA và CPA.

Với mỗi N trong --steps, lặp --repeats lần: lấy ngẫu nhiên N trace (không lặp) từ bộ dữ
liệu, tấn công, ghi lại hạng của khóa đúng cho từng byte.

  SR(N)      = tỉ lệ (lần thử, byte) mà khóa đúng xếp hạng 0
  GE(N)      = log2(1 + hạng trung bình) (bit) — 0 nghĩa là luôn xếp đầu
  full16(N)  = tỉ lệ lần thử khôi phục đúng cả 16 byte

Ví dụ:
    python evaluate.py --prefix sim2 --steps 25,50,100,200,400 --repeats 20
    python evaluate.py --prefix sim2 --attacks cpa:hw,dpa:0,dpa:-1 --csv sr_ge.csv
"""
import argparse
import csv

import numpy as np

from attack import load
from sca_core import Centered, attack_byte, key_rank, parse_window


def parse_attacks(spec):
    out = []
    for item in spec.split(","):
        meth, arg = item.split(":")
        if meth == "cpa":
            out.append(dict(name=f"CPA-{arg}", method="cpa", model=arg, bit=0))
        elif meth == "dpa":
            out.append(dict(name=f"DPA-b{arg}" if arg != "-1" else "DPA-all",
                            method="dpa", model="hw", bit=int(arg)))
        else:
            raise SystemExit(f"tấn công không hợp lệ: {item}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prefix", default="sim2")
    ap.add_argument("--steps", default="25,50,100,200,400,800")
    ap.add_argument("--repeats", type=int, default=10)
    ap.add_argument("--attacks", default="cpa:hw,dpa:0,dpa:-1",
                    help="danh sách 'cpa:<hw|hd|id>' hoặc 'dpa:<bit|-1>'")
    ap.add_argument("--window", default=None, help="cửa sổ mẫu 'a:b' để tăng tốc")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--csv", default=None, help="ghi kết quả ra file CSV")
    a = ap.parse_args()

    traces, pt, key = load(a.prefix)
    if key is None:
        raise SystemExit("Cần <prefix>_key.npy để tính hạng khóa đúng")
    traces = traces[:, parse_window(a.window, traces.shape[1])]
    steps = [int(x) for x in a.steps.split(",")]
    if max(steps) > traces.shape[0]:
        raise SystemExit(f"Bộ dữ liệu chỉ có {traces.shape[0]} trace")
    attacks = parse_attacks(a.attacks)
    rng = np.random.default_rng(a.seed)

    rows = []
    print(f"{'Tấn công':<9} | {'N':>6} | {'SR':>6} | {'GE (bit)':>8} | {'full16':>6}")
    print("-" * 47)
    for atk in attacks:
        for n in steps:
            ranks = np.zeros((a.repeats, 16))
            for r in range(a.repeats):
                idx = rng.choice(traces.shape[0], size=n, replace=False)
                cent = Centered(traces[idx])
                for b in range(16):
                    sc = attack_byte(cent, pt[idx, b], atk["method"], atk["model"], atk["bit"])
                    ranks[r, b] = key_rank(sc.max(axis=1), int(key[b]))
            sr = float((ranks == 0).mean())
            ge = float(np.log2(1 + ranks.mean()))
            full = float((ranks == 0).all(axis=1).mean())
            rows.append(dict(attack=atk["name"], n=n, sr=sr, ge_bits=ge, full16=full))
            print(f"{atk['name']:<9} | {n:>6} | {sr:6.3f} | {ge:8.3f} | {full:6.2f}")
        print("-" * 47)

    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"Đã ghi {a.csv}")


if __name__ == "__main__":
    main()
