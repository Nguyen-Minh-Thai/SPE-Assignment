# runtime_nodejs_Bun_JavaSpringLoom

So sánh 3 máy chủ web: **Node.js**, **Bun** và **Java Spring Boot + virtual thread (Project Loom)**,
bằng 3 cách bổ sung cho nhau:

| Cách | Thư mục | Làm gì |
|---|---|---|
| Đo thật | `1_do_that/` | Bật máy chủ thật, bắn request HTTP thật, đo bằng đồng hồ thật |
| Mô phỏng | `2_mo_phong/` | Mô hình hàng đợi chạy trong thời gian ảo (không cần máy chủ) |
| Tính toán | `3_tinh_toan/` | Công thức lý thuyết để kiểm tra 2 cách trên |

Giới hạn an toàn: **mỗi chương trình tối đa 10 000 request / 10 000 kết nối** mỗi lần chạy.

---

## 0. Chạy nhanh (bảng điều khiển `chay.py`)

```bash
python3 chay.py                                # menu: chọn phần rồi chọn mô hình
python3 chay.py tinh-toan                      # chỉ tính toán lý thuyết (vài giây)
python3 chay.py mo-phong --runtime node loom   # chỉ mô phỏng, chỉ Node.js và Loom
python3 chay.py do-that  --runtime bun         # chỉ đo thật, chỉ Bun
python3 chay.py all                            # tính toán -> mô phỏng -> đo thật
python3 chay.py kiem-tra                       # kiểm tra file điều khiển, không chạy gì
python3 chay.py all --dry-run                  # in các lệnh sẽ chạy, không chạy
python3 chay.py mo-phong --debug               # in mọi biến của từng dòng (để debug)
```

Kết quả gom vào `ket_qua/`: bảng `.csv`, file `.json` của đo thật và **mọi ảnh** trong `ket_qua/anh/`.
**Nên dùng `python3 chay.py all`**: một lần chạy ra đủ bảng tính toán, mô phỏng, đo thật, một ảnh độ trễ đo thật
(`do_that_do_tre.png`, gộp đủ các mô hình vừa đo) và một ảnh so sánh req/s đủ 3 cột.
Ảnh trùng tên không bị ghi đè: `mo_phong_R.png` → `mo_phong_R_2.png` → `mo_phong_R_3.png`…

Cuối mỗi lần chạy, `chay.py` gom kết quả thành **bảng so sánh req/s của Node.js – Bun – Java Spring Loom**:
`ket_qua/so_sanh_req_s.csv` và ảnh `ket_qua/anh/so_sanh_req_s.png` (cột: X_max lý thuyết, X mô phỏng, X đo thật;
phần nào không chạy lần này thì lấy kết quả **mới nhất** đã có trong `ket_qua/`; chưa từng chạy thì để trống). Chạy lại → `so_sanh_req_s_2.csv/.png`.

Luồng chạy:

```
chay.py ──► đọc 0_dieu_khien/dau_ra.toml ([runtime.*] chọn mô hình, [tham_so], [may])
   ├─ tinh-toan ► 3_tinh_toan/tinh_toan.py ─┐
   ├─ mo-phong  ► 2_mo_phong/run_compare.py ├─► BangKetQua(dau_ra.toml) ► màn hình + .csv + ảnh .png
   └─ do-that   ► 1_do_that/run_bench.py ───┘     (mỗi mô hình 1 lần; ảnh đo thật do chay.py vẽ gộp sau cùng)
                                                     │  (kèm file .bien.json = biến thô)
chay.py gom .bien.json (lần này + mới nhất của phần không chạy) ──► [so_sanh] ► so_sanh_req_s.csv + anh/so_sanh_req_s.png
```

---

## 1. Cấu trúc

```
chay.py                bảng điều khiển: chọn phần + mô hình
0_dieu_khien/
  dau_ra.toml          FILE ĐIỀU KHIỂN: tên, công thức, câu chữ, cột, ảnh, tham số
  dau_ra.py            đọc file trên, tính cột, vẽ ảnh (không cần sửa)
1_do_that/
  app_node.js          máy chủ Node.js   (cổng 8001)
  app_bun.ts           máy chủ Bun       (cổng 8002)
  spring-loom/         máy chủ Spring Boot + virtual thread (cổng 8004)
  loadgen.mjs          máy phát tải: gửi đúng RATE request/giây
  measure_scpu.py      đo S_cpu = thời gian CPU mỗi request
  run_bench.py         chạy trọn 1 lần đo (dùng được cả Ubuntu lẫn Windows)
2_mo_phong/
  engine.py            lõi mô phỏng (đồng hồ ảo, hàng đợi sự kiện)
  model.py             mô hình máy chủ: c kênh CPU + chờ I/O
  run_compare.py       chạy mô phỏng 3 runtime, in kết quả
  analysis.py          cầu nối tới 3_tinh_toan (không sửa)
3_tinh_toan/
  cong_thuc.py         TẤT CẢ công thức toán – sửa công thức ở đây
  tinh_toan.py         chỉ tính lý thuyết, in bảng + vẽ ảnh
tests/                 100 kiểm thử tự động (đúng +1, sai -1)
docs/Huong_dan_setup.docx   bản Word của README này
```

Mỗi request ở cả 3 máy chủ làm đúng cùng một việc:
băm SHA-256 `CPU_ITERS` lần (phần CPU) → chờ `IO_MS` mili giây không chặn (phần I/O) → trả JSON `PAYLOAD` byte.

---

## 2. Cài đặt

Cần: **Python ≥ 3.11**, **Node.js 22**, **Bun**, **JDK 21** và **Maven** (Maven chỉ cần cho Spring).

### Ubuntu (máy thật, VMware hoặc WSL2)

```bash
sudo apt update
sudo apt install -y python3 python3-pip curl unzip openjdk-21-jdk maven
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt install -y nodejs
curl -fsSL https://bun.sh/install | bash && source ~/.bashrc
cd runtime_nodejs_Bun_JavaSpringLoom
pip3 install -r requirements.txt          # Ubuntu 23.04+: thêm --break-system-packages
```

**Riêng VMware:** tắt VM → Settings → Processors: cấp **ít nhất 4 nhân**, Memory **≥ 4 GB**;
cài `open-vm-tools`. Chép thư mục vào ổ của Ubuntu (không chạy từ thư mục chia sẻ với Windows).

### Windows 10/11 (ASUS TUF, Lenovo LOQ, Acer Nitro…)

Mở **PowerShell** và chạy:

```powershell
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS
winget install Oven-sh.Bun
winget install EclipseAdoptium.Temurin.21.JDK
# Maven: tải "Binary zip" tại https://maven.apache.org/download.cgi, giải nén (ví dụ C:\maven),
# thêm C:\maven\bin vào biến môi trường Path.
# đóng PowerShell, mở lại, rồi:
cd runtime_nodejs_Bun_JavaSpringLoom
py -m pip install -r requirements.txt
```

Trên Windows dùng `py` thay cho `python3` trong mọi lệnh bên dưới.

**Để số đo ổn định trên laptop:** cắm sạc; Windows → Settings → Power mode **Best performance**;
trong Armoury Crate (ASUS TUF), Lenovo Vantage (LOQ) hoặc NitroSense (Acer Nitro) chọn chế độ **Performance/Turbo**;
tắt trình duyệt và chương trình nặng khi đo.

### Kiểm tra đã cài đủ

```bash
python3 --version; node --version; bun --version; java -version; mvn -v
```

---

## 3. Chạy 100 kiểm thử (nên làm đầu tiên)

```bash
python3 -m pytest tests -q
```

Cuối kết quả có dòng **BẢNG ĐIỂM: đúng X (+X), sai Y (-Y) → ĐIỂM = X − Y**.
Test nào cần công cụ chưa cài (ví dụ Bun) sẽ được *bỏ qua* (0 điểm) chứ không tính sai.

---

## 4. Mô phỏng (nhanh, chỉ cần Python)

```bash
cd 2_mo_phong
python3 run_compare.py                                   # 10 000 request/lần, ρ = 0.5 và 0.85, 3 lần lặp
python3 run_compare.py --rho 0.3 0.5 0.7 0.85 0.95 --reps 10
python3 run_compare.py --closed 100                      # tải đóng: 100 kết nối
```

Đọc mỗi dòng kết quả:

| Cột | Nghĩa |
|---|---|
| `X` | số request xong mỗi giây (thời gian ảo) ± khoảng tin cậy 95% |
| `R` | thời gian phản hồi trung bình |
| `trung vị` | request đứng giữa khi xếp từ nhanh tới chậm |
| `99% ≤` | 99% request nhanh hơn hoặc bằng mức này |
| `chờ CPU` | thời gian chờ tới lượt CPU |
| `U_cpu` | mức bận CPU (0–1) |
| `R_lt`, `X_max` | giá trị lý thuyết từ `3_tinh_toan/cong_thuc.py` |

**Đưa số đo thật vào mô phỏng:** sửa `S_cpu` trong `[runtime.<tên>]` của `0_dieu_khien/dau_ra.toml`
(tính bằng **giây**, ví dụ đo được 1,6 ms → `0.0016`). Không cần sửa code Python.

---

## 5. Đo thật

```bash
cd 1_do_that
python3 run_bench.py node --rate 100  --requests 10000
python3 run_bench.py bun  --rate 200  --requests 10000
python3 run_bench.py loom --rate 1000 --requests 10000     # lần đầu tự build Spring (cần internet)
python3 run_bench.py node --dry-run                         # chỉ xem kế hoạch, không chạy
```

`run_bench.py` tự làm 4 bước:

1. Bật máy chủ trên **nửa đầu** số nhân CPU, chờ tới khi trả lời được.
2. Đo **S_cpu** bằng các request gửi lần lượt (tải nhẹ).
3. Dùng `loadgen.mjs` bắn `--requests` request với tốc độ `--rate` request/giây trên **nửa sau** số nhân,
   đồng thời ghi %CPU, RAM, số lần chuyển ngữ cảnh mỗi giây.
4. Tắt máy chủ, in tóm tắt và lưu `ket_qua/<runtime>_rate<RATE>_<giờ>.json`.

Thời gian một lần đo ≈ `requests / rate` giây (ví dụ 10 000 / 100 = 100 s).

Tham số thường dùng:

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `--rate` | 100 | request/giây |
| `--requests` | 10 000 | tổng request (10 … 10 000) |
| `--connections` | 500 | số kết nối tối đa của máy phát tải (1 … 10 000) |
| `--cpu-iters`, `--io-ms`, `--payload` | 2000, 20, 1024 | công việc của mỗi request |
| `--server-cores`, `--load-cores` | tự chia đôi | chọn nhân, ví dụ `--server-cores 0-3 --load-cores 4-7` |

**Chọn `--rate`:** tăng dần tới khi `X` không theo kịp `rate` hoặc độ trễ tăng vọt → đó là X_max của runtime.
Sau đó đo ở các mức `rate = ρ × X_max` với ρ = 0,3 / 0,5 / 0,7 / 0,85 / 0,95.

---

## 6. Sửa công thức toán

Mọi công thức nằm trong **một file**: `3_tinh_toan/cong_thuc.py`.

| Hàm | Công thức |
|---|---|
| `erlang_c(c, a)` | xác suất phải chờ CPU trong hàng M/M/c |
| `theory_response_time(rt, lam, D_io)` | R = Wq + S_cpu + D_io |
| `throughput_bound(rt, N, D_io)` | X_max = c / S_cpu; tải đóng: min(…, N / (S_cpu + D_io)) |
| `ci95(xs)` | khoảng tin cậy 95% (hệ số `Z_95 = 1.96`) |
| `percentile(xs, q)` | trung vị (q = 0.5), mức 99% (q = 0.99) |

- Sửa nội dung hàm → chạy lại `run_compare.py`, cột `R_lt`/`X_max` đổi theo. Không cần sửa file khác.
- Tắt cột lý thuyết: đặt `BAT_LY_THUYET = False`.
- Sau khi sửa, chạy `python3 -m pytest tests/test_analysis.py -q` để kiểm tra.

---

## 7. File điều khiển `0_dieu_khien/dau_ra.toml`

Sửa file này bằng Notepad/VS Code (lưu UTF-8), rồi chạy `python3 chay.py kiem-tra`.

| Muốn | Sửa ở đâu |
|---|---|
| Đổi tên mô hình hiển thị | `[runtime.node] ten = "..."` |
| Bỏ một mô hình khỏi "all" | `[runtime.bun] bat = false` |
| Số nhân / S_cpu / rate mặc định | `[runtime.loom] cpu = 8`, `S_cpu = 0.0012`, `rate = 1000` |
| Số request, ρ, lần lặp, I/O | `[tham_so]` (requests ≤ 10 000) |
| Chọn nhân CPU cho đo thật | `[may] server_cores = "0-5"`, `load_cores = "6-11"` (`"tu_dong"` = chia đôi) |
| Đổi câu tiêu đề | `[mo_phong] tieu_de = "..."` (dùng `{bien}`) |
| Thêm công thức (biến mới) | `[mo_phong.cong_thuc]  ten_moi = "R * 1000 / S_cpu"` |
| Thêm / xoá / ẩn cột | thêm hoặc xoá khối `[[mo_phong.cot]]`; ẩn: `bat = false` |
| Đổi chữ, đơn vị, số lẻ | `ten = "R="`, `don_vi = "ms"`, `dinh_dang = ".2f"` |
| Đổi / tắt ảnh + CSV so sánh 3 mô hình | `[so_sanh]` (`bat`, `ten_file`, `ten_csv`, `tieu_de`) và các khối `[[so_sanh.nguon]]` (`phan`, `nhan`, `y`, `gop` = max/min/tb) |
| Thêm / xoá / tắt ảnh | khối `[[mo_phong.anh]]`: `ten_file`, `loai = "cot"`/`"duong"`, `x`, `y`, `nhom`, `tieu_de`, `truc_x`, `truc_y`, `bat` |

Liệt kê biến dùng được trong công thức/ảnh: `python3 0_dieu_khien/dau_ra.py --bien`.
Hàm dùng được: `abs min max round sqrt log exp pow erlang_c R_ly_thuyet X_toi_da`.
Công thức sai (biến không có, cú pháp lạ) → báo rõ dòng nào trong file, không chạy nửa chừng.

---

## 8. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `Không tìm thấy 'bun'` (hoặc node, java, mvn) | Cài theo mục 2, **mở terminal mới** rồi chạy lại |
| `Cổng 8001 đang bị dùng` | Máy chủ cũ còn chạy: Ubuntu `pkill -f app_node`; Windows mở Task Manager tắt `node.exe` |
| Không có ảnh, báo "chưa cài matplotlib" | `pip install -r requirements.txt` |
| `LỖI CẤU HÌNH: ...` | Sửa đúng dòng được báo trong `dau_ra.toml`, chạy `python3 chay.py kiem-tra` |
| `ModuleNotFoundError: psutil` | `pip install -r requirements.txt` (Windows: `py -m pip ...`) |
| Build Spring lỗi | Cần internet tới Maven Central; chạy lại `cd 1_do_that/spring-loom && mvn -DskipTests package` để xem lỗi |
| `X` thấp hơn nhiều so với `--rate`, nhiều lỗi | `rate` vượt X_max: giảm `--rate` hoặc tăng `--connections` (tối đa 10 000) |
| S_cpu dao động lớn giữa các lần | Máy nóng hoặc chạy pin: cắm sạc, chế độ Performance, nghỉ 1–2 phút giữa các lần |
| Chữ tiếng Việt lỗi trên Windows | Dùng Windows Terminal; chương trình đã tự chuyển sang UTF-8 |
| VMware chậm, số đo dao động | Cấp ≥ 4 nhân cho VM, tắt bớt chương trình bên Windows, ghi rõ "đo trong VMware" trong báo cáo |

Phần mô phỏng cho **cùng kết quả trên mọi máy** (cùng seed); máy chỉ ảnh hưởng tốc độ chạy.
Phần đo thật phụ thuộc máy: luôn ghi CPU, RAM, hệ điều hành (và VMware/WSL nếu có) vào báo cáo.
