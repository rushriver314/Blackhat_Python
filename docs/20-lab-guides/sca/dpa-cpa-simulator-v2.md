# Lab SCA-03: Simulator DPA/CPA v2 — mô hình rò rỉ, biện pháp chống và đánh giá SR/GE

| Trường | Giá trị |
|---|---|
| Phân loại | INTERNAL |
| Chủ sở hữu | `<OWNER>` |
| Phiên bản | 2.0 |
| Ngày tạo | 2026-11-29 |
| Ngày review kế tiếp | 2027-05-29 |
| Thời lượng | 3–4 giờ |
| Trình độ | Đã làm xong [Lab SCA-01 (CPA v1)](cpa-aes128-cwlite.md) |

## Authorization & Scope
- Cơ sở cho phép: bài lab học tập nội bộ, ref `<REF>`
- Lab chạy **hoàn toàn trên dữ liệu giả lập**, không cần thiết bị.
- Khi áp dụng `attack.py` lên trace thật: chỉ dùng cho target học tập của lab
  hoặc thiết bị đã có phê duyệt trong phạm vi
  (xem [`../../00-policies/authorization-scope.md`](../../00-policies/authorization-scope.md)).

## Quan hệ với bản v1
Bản v1 **giữ nguyên, không sửa**: `code/simulate_traces.py`, `code/cpa_attack.py`.
Bản v2 nằm riêng trong [`code/v2/`](code/v2/) và đọc được cả dữ liệu của v1 lẫn dữ liệu thu từ
`capture_traces.py` (cùng định dạng `<prefix>_traces.npy`, `<prefix>_textin.npy`).

| Tính năng | v1 | v2 |
|---|---|---|
| Mô hình rò rỉ | HW, 1 mẫu | HW / HD / ID, xung Gauss nhiều mẫu |
| Nhiễu thời gian | Không | Jitter ±J mẫu, tín hiệu clock, dạng sóng lệnh cố định |
| Biện pháp chống | Không | Masking Boolean bậc 1, shuffling thứ tự byte |
| Tấn công | CPA (HW) | CPA (HW/HD/ID), DPA Kocher (1 bit hoặc 8 bit), CPA bậc 2 |
| Tiền xử lý | Không | Cửa sổ mẫu, căn chỉnh cross-correlation |
| Đánh giá | Hạng khóa | Success Rate, Guessing Entropy, tỉ lệ đúng đủ 16 byte theo N |

## 1. Mục tiêu học tập
1. Phân biệt **DPA** (difference of means) và **CPA** (tương quan Pearson), hiểu vì sao CPA cần ít trace hơn.
2. Thấy hậu quả của việc **chọn sai mô hình rò rỉ** (HW so với HD).
3. Quan sát tác động của **jitter**, **masking** và **shuffling**, và cách vượt qua từng loại.
4. Đo hiệu quả tấn công bằng **SR** và **GE** thay vì chỉ một lần chạy.

## 2. Kiến thức nền

### 2.1 DPA (Kocher, 1999)
Với khóa đoán `k`, chia trace thành 2 nhóm theo **một bit** của `v = SBOX[pt ^ k]`:

```
Δ_k(t) = mean(T(t) | bit = 1) − mean(T(t) | bit = 0)
```

Khóa đúng cho đỉnh |Δ| lớn nhất. DPA chỉ dùng 1/8 thông tin của byte, nên cần nhiều trace hơn.
Biến thể **multi-bit** (`--bit -1`) cộng |Δ| của cả 8 bit.

### 2.2 CPA
Tương quan Pearson giữa giả thuyết `h = M(v)` (M là mô hình HW, HD hoặc ID) và trace.
Dùng toàn bộ thông tin của mô hình, nên hiệu quả nhất **khi mô hình đúng**.

### 2.3 Mô hình Hamming distance
Nếu thanh ghi đang chứa `x = pt ^ k` và bị ghi đè bởi `y = SBOX[x]`, điện năng tỉ lệ với số
bit bị lật: `HD = HW(x ^ y)`. Thiết bị rò rỉ HD thì tấn công bằng mô hình HW có thể thất bại hoàn toàn.

### 2.4 Masking bậc 1 và tấn công bậc 2
Thiết bị dùng mặt nạ ngẫu nhiên `m` cho mỗi lần mã hóa, chỉ xử lý `S(x) ⊕ m` và `m`.
Mỗi điểm mẫu riêng lẻ **độc lập** với khóa, nên CPA bậc 1 thất bại.
Tấn công bậc 2 ghép hai điểm bằng **centered product**:

```
C(t1, t2) = (T(t1) − mean(T(t1))) · (T(t2) − mean(T(t2)))
```

Kỳ vọng của `C` phụ thuộc tuyến tính vào `HW(S(x))`, nên CPA với mô hình HW lại tìm được khóa.
Cái giá là cần nhiều trace hơn và số cột tăng theo O(w²) với w là độ rộng cửa sổ.

### 2.5 SR và GE
- **SR(N)**: xác suất khóa đúng đứng hạng 0 khi dùng N trace.
- **GE(N)**: `log2(1 + hạng trung bình)` (bit). GE = 0 nghĩa là luôn xếp đầu; 8 bit là đoán mò.

## 3. Mã nguồn

| File | Chức năng |
|---|---|
| `code/v2/sca_core.py` | Lõi: mô hình rò rỉ, simulator, căn chỉnh, tổ hợp bậc 2, DPA, CPA, hạng khóa |
| `code/v2/simulate.py` | CLI sinh trace; lưu `_traces`, `_textin`, `_key`, `_meta.json` |
| `code/v2/attack.py` | CLI tấn công DPA/CPA, bậc 1 hoặc 2, có căn chỉnh và cửa sổ |
| `code/v2/evaluate.py` | CLI đo SR/GE theo N, so sánh nhiều tấn công, xuất CSV |

Yêu cầu: Python ≥ 3.9, `numpy`. Lưu file `.npy` ngoài repo (`.gitignore` đã chặn `*.npy`).

## 4. Thực hiện
Tất cả lệnh chạy trong `docs/20-lab-guides/sca/code/v2`.
Kết quả bên dưới đã được kiểm chứng với `--seed` mặc định.

### Bước 1: DPA so với CPA
```bash
python simulate.py --n 3000 --out sim2
python attack.py --prefix sim2 --method cpa
python attack.py --prefix sim2 --method dpa --bit 0
python attack.py --prefix sim2 --method dpa --bit -1
```
Với 3000 trace, cả ba đều đúng 16/16 byte. Khác biệt chỉ thấy rõ khi đo theo N:

```bash
python evaluate.py --prefix sim2 --steps 25,50,100,200,400 --repeats 10 --window 90:420
```

| Tấn công | N=50 SR | N=100 SR | N=200 SR | N=400 SR |
|---|---|---|---|---|
| CPA-hw | 0.47 | 0.99 | 1.00 | 1.00 |
| DPA-all (8 bit) | 0.19 | 0.74 | 1.00 | 1.00 |
| DPA-b0 (1 bit) | 0.00 | 0.01 | 0.14 | 0.56 |

Nhận xét: CPA cần khoảng **2 lần ít trace** hơn DPA 8 bit, và ít hơn **hơn 4 lần** so với DPA 1 bit.

### Bước 2: Chọn sai mô hình
```bash
python simulate.py --n 3000 --model hd --out sim2_hd
python attack.py --prefix sim2_hd --model hw    # Đúng 0/16 byte
python attack.py --prefix sim2_hd --model hd    # Đúng 16/16 byte
```

### Bước 3: Jitter và căn chỉnh
```bash
python simulate.py --n 3000 --jitter 4 --pattern 3 --out sim2_jit
python attack.py --prefix sim2_jit                                  # Đúng 7/16 byte
python attack.py --prefix sim2_jit --align 90:420 --max-shift 5     # Đúng 16/16 byte
```
`--pattern` thêm một dạng sóng lệnh cố định (giống phần không phụ thuộc dữ liệu trên trace thật),
làm mốc để cross-correlation căn chỉnh.

### Bước 4: Masking — bậc 1 thất bại, bậc 2 thành công
```bash
python simulate.py --n 20000 --masking --noise 1.0 --out sim2_mask
python attack.py --prefix sim2_mask --bytes 0,1,2                          # Đúng 0/3 byte
python attack.py --prefix sim2_mask --order 2 --window 100:110 --bytes 0   # 0x2b, hạng 0, cặp 100x108
python attack.py --prefix sim2_mask --order 2 --window 120:130 --bytes 1   # 0x7e, hạng 0
```
Cặp điểm có tương quan cao nhất (`100x108`) chính là nơi rò rỉ `S(x) ⊕ m` và `m`.
Trên thiết bị thật bạn chưa biết vị trí này. Hãy tìm vùng bằng TVLA hoặc dùng `--max-dist`
để giới hạn khoảng cách giữa hai điểm.

### Bước 5: Shuffling
```bash
python simulate.py --n 20000 --shuffle --out sim2_shuf
python evaluate.py --prefix sim2_shuf --steps 500,2000,8000 --repeats 3 --attacks cpa:hw --window 90:420
```

| N | SR | GE (bit) |
|---|---|---|
| 500 | 0.00 | 6.7 |
| 2000 | 0.00 | 5.8 |
| 8000 | 0.92 | 0.2 |

Shuffling không chặn được CPA bậc 1, nhưng làm số trace cần dùng tăng khoảng **40–80 lần** so với Bước 1.

## 5. Bài tập
1. Tăng `--noise` từ 1 đến 8. Vẽ số trace cần để SR ≥ 0.9 theo SNR. Có tỉ lệ với 1/SNR không?
2. Với `--pulse-width 2`, so sánh lấy đỉnh một mẫu với cộng tương quan trên một cửa sổ nhỏ.
3. Kết hợp `--masking --shuffle`. Cần bao nhiêu trace cho tấn công bậc 2?
4. Viết thêm tấn công **vòng cuối** dùng ciphertext với mô hình HD, như bài mở rộng của Lab SCA-01.
5. Chạy `attack.py` trên dữ liệu thật của Lab SCA-01. Mô hình nào (HW, HD hay ID) cho đỉnh cao nhất?

## 6. Giới hạn của simulator
- Rò rỉ chỉ có ở vòng 1, mỗi byte một khe thời gian. Thiết bị thật rò rỉ ở rất nhiều điểm.
- Nhiễu Gauss trắng, không có nhiễu tương quan, trôi DC hay lượng tử hóa ADC.
- Masking mô phỏng là trường hợp lý tưởng: mặt nạ hoàn toàn ngẫu nhiên, không rò rỉ bậc 1 do glitch.

## Lịch sử thay đổi
| Phiên bản | Ngày | Người sửa | Nội dung |
|---|---|---|---|
| 2.0 | 2026-11-29 | Claude | Bản v2 tách riêng khỏi v1. Thêm DPA, mô hình HD/ID, jitter, masking, shuffling, CPA bậc 2, SR/GE. Mọi kết quả đã chạy kiểm chứng trên dữ liệu giả lập |
