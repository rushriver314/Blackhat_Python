"""Simulator trace v2 cho lab DPA/CPA (không cần phần cứng).

So với v1 (../simulate_traces.py), v2 thêm:
  * mô hình rò rỉ hw / hd / id
  * xung Gauss (rò rỉ trải trên nhiều mẫu), jitter (lệch thời gian), tín hiệu clock
  * biện pháp chống: masking Boolean bậc 1, shuffling thứ tự byte
  * lưu file _key.npy và _meta.json để các script khác tự kiểm tra

Ví dụ:
    python simulate.py --n 3000 --out sim2
    python simulate.py --n 3000 --model hd --out sim2_hd
    python simulate.py --n 5000 --jitter 4 --pattern 3 --out sim2_jit
    python simulate.py --n 20000 --masking --noise 1.0 --out sim2_mask
    python simulate.py --n 20000 --shuffle --out sim2_shuf
"""
import argparse
import json

import numpy as np

from sca_core import DEFAULT_KEY, simulate


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=3000, help="số trace")
    ap.add_argument("--samples", type=int, default=500, help="số mẫu mỗi trace")
    ap.add_argument("--noise", type=float, default=2.0, help="độ lệch chuẩn nhiễu Gauss")
    ap.add_argument("--key", default=DEFAULT_KEY)
    ap.add_argument("--model", choices=["hw", "hd", "id"], default="hw",
                    help="mô hình rò rỉ của thiết bị giả lập")
    ap.add_argument("--leak-scale", type=float, default=1.0, help="biên độ rò rỉ")
    ap.add_argument("--pulse-width", type=float, default=0.0,
                    help="σ (mẫu) của xung Gauss; 0 = rò rỉ đúng một mẫu")
    ap.add_argument("--jitter", type=int, default=0, help="lệch thời gian ngẫu nhiên ±J mẫu")
    ap.add_argument("--clock", type=float, default=0.0, help="biên độ tín hiệu clock xác định")
    ap.add_argument("--pattern", type=float, default=0.0,
                    help="biên độ dạng sóng lệnh cố định (hỗ trợ căn chỉnh khi có jitter)")
    ap.add_argument("--masking", action="store_true", help="masking Boolean bậc 1")
    ap.add_argument("--shuffle", action="store_true", help="xáo trộn thứ tự xử lý 16 byte")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="sim2", help="tiền tố tên file đầu ra")
    a = ap.parse_args()

    d = simulate(a.n, a.samples, a.noise, a.key, a.model, a.leak_scale, a.pulse_width,
                 a.jitter, a.clock, a.pattern, a.masking, a.shuffle, a.seed)
    np.save(f"{a.out}_traces.npy", d["traces"])
    np.save(f"{a.out}_textin.npy", d["textin"])
    np.save(f"{a.out}_key.npy", d["key"])
    with open(f"{a.out}_meta.json", "w", encoding="utf-8") as f:
        json.dump(d["meta"], f, indent=2)

    m = d["meta"]
    print(f"Đã lưu {a.n} trace x {a.samples} mẫu -> {a.out}_traces.npy")
    print(f"Mô hình={m['model']}  nhiễu σ={m['noise']}  jitter=±{m['jitter']}  "
          f"masking={m['masking']}  shuffle={m['shuffle']}")
    snr = a.leak_scale ** 2 * 2.0 / a.noise ** 2 if a.model != "id" else float("nan")
    if a.model == "hw" and not (a.masking or a.shuffle):
        print(f"SNR lý thuyết tại điểm rò rỉ (Var(HW)=2): {snr:.3f}")


if __name__ == "__main__":
    main()
