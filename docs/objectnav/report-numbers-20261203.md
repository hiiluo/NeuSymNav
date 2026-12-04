# Số liệu cho báo cáo — ObjectNav (L1) và L3 (cập nhật 03/12/2026)

Nguồn: `docs/objectnav/journal/B3-semsearch.md`, `docs/objectnav/journal/L3-sequential.md`; mọi số tính lại từ
`runs/objectnav/*/score-*-outcomes.jsonl` hoặc `tools/objectnav/paper/dev167_gate.py`. Chế độ đánh giá: ObjectNav paper
protocol (HM3D v2 val, thành công trong 0,1 m của view point, 500 bước); L3 = LangMap room goals (thành công 0,25 m).

## 1. ObjectNav HM3D v2

### 1.1 DEV167 (60 tập dev + 107 tập dev-extra; 6 cảnh dev — tập đã dùng để tinh chỉnh)

| Cấu hình | SR | SPL | So với B0 (thắng / thua, ròng, p) |
|---|---|---|---|
| B0 (frontier + YOLOE, luật phát hiện) | 93 / 167 (55,7 %) | 0,209 | — |
| B3-v5 (semantic search: value map SigLIP2 + context prior) | 113 / 167 (67,7 %) | 0,273 | 27 / 7, +20, p 0,001 |
| B3-v5 + label_ns v1 (xác nhận nhãn neuro-symbolic) | **120 / 167 (71,9 %)** | **0,297** | 32 / 5, +27, p < 0,001 |

label_ns v1 so với B3-v5: thắng 12 / thua 5, ròng +7, p 0,143 (chưa có ý nghĩa thống kê; DEV60 ròng 0, dev-extra +7).

### 1.2 val1000 (toàn bộ HM3D v2 val)

| Cấu hình | SR | SPL | Ghi chú |
|---|---|---|---|
| B0 | 574 / 1000 (57,4 %) | 0,200 | |
| B3-v5 | 649 / 1000 (64,9 %) | 0,257 | ròng +75 so với B0, McNemar p < 0,001; bootstrap 95 % SR [0,619; 0,679] |
| B3-v5 + label_ns v1 | *đang chạy* (833 tập chưa tinh chỉnh, bắt đầu 03/12) | | luật giữ đăng ký trước: ròng > 0 và ΔSPL ≥ 0 trên 833 tập |

Trên 833 tập không tinh chỉnh: B0 57,7 %, B3-v5 64,3 %.
Tham khảo (số do paper báo cáo, cài đặt khác): VLFM 63,6 / 32,5; ApexNav 76,2 / 38,0.

### 1.3 label_ns v1 theo lớp (DEV167, số lần dừng ở vật đúng / sai)

| Lớp | B3-v5 | + label_ns |
|---|---|---|
| chair | 29 / 3 | 34 / 1 |
| tv_monitor | 7 / 6 | 10 / 5 |
| bed | 17 / 4 | 18 / 5 |
| sofa | 19 / 7 | 14 / 10 |

Sofa đi lùi do armchair: 4/9 armchair được nhận là sofa lại chính là instance đích của tập sofa trong HM3D (nhập nhằng
nhãn dữ liệu); kích thước không tách được (armchair 0,9–1,7 m, sofa 0,3–4,4 m).

## 2. L3 — LangMap room goals (dev40, "tìm <vật> trong <phòng>")

| Phiên bản | Thành phần | SR | SPL |
|---|---|---|---|
| p2b | find skill (B3-v5 + ràng buộc quan hệ), chưa có phạm vi phòng | 16 / 40 (0,400) | 0,184 |
| l3b v1 | + phạm vi phòng: vị từ in_room (bộ phân loại loại phòng v3 + phòng HOV-SG) | 16 / 40 (0,400) | 0,148 |
| l3b v2 / v3 / v4, h3 | các biến thể in_room (không gian mở, hành lang) | 17 / 40 (0,425) | 0,153–0,166 |
| NS | in_room neuro-symbolic | 18 / 40 (0,450) | 0,165 |
| **NS + RoomAdj8 (nsadj) — baseline L3** | + khám phá hướng phòng: SigLIP loại phòng + bảng kề phòng (tri thức thường thức) | **23 / 40 (0,575)** | **0,198** |
| nsadj + Stay | + ở lại phòng đích | 22 / 40 (0,550) | 0,199 |
| nsadj + label_ns v1 | + xác nhận nhãn neuro-symbolic | 23 / 40 (0,575) | 0,207 |

nsadj so với NS: thắng 5 / thua 0 (p 0,0625); trung vị bước tới khi vào phòng đích 129 → 122; dừng sai phòng 12 → 9.
Lưu ý: phát lại offline không tách được riêng đóng góp của bảng kề (RoomVM8 không có kề ≈ RoomAdj8).

### 2.1 Phân loại 17 tập thua của nsadj

| Loại lỗi | Số tập |
|---|---|
| Dừng sai loại vật (cửa, tranh thay TV, cửa sổ) | 4 |
| Dừng đúng loại nhưng sai instance / sai phòng | 5 |
| Vật đích đã được phát hiện nhưng không được xác nhận (3 hết bước, 2 bị in_room loại) | 5 |
| Vào phòng đích nhưng detector không phát hiện vật đích | 3 |

## 3. Các thử nghiệm đã bỏ (kèm lý do)

| Thử nghiệm | Kết quả | Lý do bỏ |
|---|---|---|
| label_ns v2 (nhãn gần đúng mirror/painting → tv, bench/stool → chair; prompt phủ định; θ tv/bed 0,7; chặn fallback) | DEV167 120 → 116 (thắng 4 / thua 8) | ứng viên giả tốn bước (một tập 29 ứng viên tv), dừng ở tranh, θ 0,7 bỏ lỡ TV thật |
| Hạ ngưỡng detector 0,25 → 0,10 (phát lại offline 114 tập) | +6 tập nhận nhầm, −1 tập đúng | nhiễu tăng nhiều hơn recall |
| KB kích thước / prompt phủ định riêng | ±1–2 tập offline | dưới mức nhiễu sim |
| Nới in_room khi label_ns chắc (P ≥ 0,9) | ước lượng ròng −1..+1 trên dev40 | lợi không rõ |
| Lọc ứng viên trước khi đi kiểm | trần lợi ≤ 440 bước / 26 825 (1,6 %) | label_ns đã giảm một nửa bước lãng phí |
| Stay (ở lại phòng đích) | 22/40 so với 23/40 | không hơn |

## 4. Giới hạn đã ghi nhận

- Mesh cảnh hỏng: sofa của cảnh k1cupFYWXJ6 thủng lỗ / méo, detector không phát hiện ở bất kỳ ngưỡng nào (9 tập sofa).
- Nhập nhằng nhãn armchair / sofa trong HM3D ObjectNav.
- dev40 của L3 dao động ±3 tập giữa các lượt; DEV167 là tập đã tinh chỉnh.
