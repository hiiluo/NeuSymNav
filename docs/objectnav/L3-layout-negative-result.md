# L3 — Kết quả âm: ước lượng "phòng đích nằm sau nhánh nào" (P_S) chưa đủ để lập kế hoạch bố cục (03/12/2026)

Tài liệu đóng gói bước L3 của [kế hoạch bố cục](L3-layout-plan.md). Mọi số đo là offline, evaluator-only, trên `l3-nsadj-dev40`.
Cổng và phương pháp được đăng ký trước trong `journal/L3-sequential.md`, mục 03/12 (khuya / tối).

## 1. Câu hỏi và tiêu chí

Tại mỗi quyết định trung chuyển (robot ở phòng GT khác loại, trước khi vào phòng đích T), robot có xếp đúng nhánh nào dẫn tới
T không? P_S được ước lượng chỉ từ dữ liệu runtime. Nhánh lấy từ bước L2 (BN+RC).

- Nhãn: nhánh **dương** nếu từ lối ra GT đầu tiên của nhánh đi tới được T trong đồ thị phòng GT mà không đi qua phòng robot.
- **Cổng (chốt trước):** AUC gộp ≥ 0,70 **và** Brier tốt hơn P_S chỉ theo diện tích.
- Luật: được sửa một lần; trượt lần sửa thì dừng hướng.

## 2. Mẫu

| | Số lượng |
|---|---|
| Tập có quyết định trung chuyển được đánh giá | 34 (trong dev40) |
| Quyết định trung chuyển | 314 |
| Nhánh được đánh dấu | 650, trong đó 329 dương (51 %) |
| Quyết định có ≥ 1 nhánh dương | 237 |
| Quyết định có ≥ 2 nhánh và ≥ 1 dương (top-1 gốc) | 172 |
| **Quyết định có nhãn lẫn** (vừa nhánh dương vừa nhánh âm), dùng cho top-1 có ý nghĩa | **121, từ 26 tập** |

## 3. Kết quả

Khoảng tin cậy 95 % lấy từ bootstrap theo **tập** (2 000 lần lấy mẫu lại, seed 0;
`tools/objectnav/l3/layout_ps_bootstrap.py` → `runs/objectnav/l3-layout/L3_PS_BOOTSTRAP.txt`).

| Biến thể | AUC gộp (650 nhánh) | Brier (mọi nhánh) | top-1, 121 quyết định nhãn lẫn |
|---|---|---|---|
| ngẫu nhiên | 0,500 | — | 0,460 |
| chỉ diện tích chưa biết | 0,545 [0,470; 0,616] | **0,2359** [0,2209; 0,2531] | 0,405 [0,265; 0,552] |
| **L3 ban đầu** (diện tích × KB × ảnh cả khung × vật) | 0,564 [0,507; 0,622] | 0,2615 [0,2353; 0,2858] | 0,496 [0,378; 0,621] |
| **L3 sửa** (crop xuyên lối thông + KB lan × vật; diện tích chỉ phá hòa) | **0,586** [0,521; 0,660] | 0,2425 [0,2138; 0,2676] | **0,504** [0,362; 0,664] |
| Chênh AUC (sửa − ban đầu) | +0,024 [−0,033; +0,081] | | |

Áp luật:

- L3 ban đầu **trượt**: AUC 0,564 < 0,70, và Brier kém bản chỉ diện tích.
- L3 sửa **trượt**: AUC 0,586 < 0,70, Brier 0,2425 không tốt hơn 0,2359. Cận trên khoảng tin cậy của AUC (0,660) cũng dưới
  0,70.
- ⇒ **Dừng hướng bố cục.** Không làm L4–L7.

### Ablation của L3 ban đầu (mô tả, không chọn)

| Biến thể | AUC | Brier | top-1 (172) |
|---|---|---|---|
| đầy đủ | 0,564 | 0,2615 | 0,645 |
| bỏ ảnh nhìn | 0,582 | 0,2388 | 0,634 |
| bỏ KB | 0,545 | 0,3097 | 0,645 |
| bỏ vật | 0,538 | 0,2411 | 0,605 |
| chỉ diện tích | 0,545 | 0,2359 | 0,581 |

Bằng chứng riêng lẻ trên 121 quyết định nhãn lẫn (top-1):

| Nguồn | top-1 |
|---|---|
| vật thấy phía sau lối thông (có ở 57 % nhánh) | **0,661** |
| ngẫu nhiên | 0,460 |
| ảnh cả khung hướng về lối thông | 0,438 (AUC trong quyết định 0,458) |
| diện tích | 0,405 |

## 4. Crop xuyên lối thông: có cải thiện, nhưng không đủ

- Bằng chứng nhìn tốt hơn khi crop đúng phần sau lối thông: AUC gộp của crop q(S) đứng riêng là **0,574** (598 nhánh có
  crop). Ảnh cả khung chỉ đạt 0,525 (AUC gộp của LR ảnh nhìn, 650 nhánh).
- Bản sửa cải thiện mọi chỉ số so với L3 ban đầu:
  - AUC 0,564 → 0,586;
  - Brier 0,2615 → 0,2425;
  - top-1 nhãn lẫn 0,496 → 0,504.
- Mức cải thiện **nhỏ và chưa chắc chắn**: chênh AUC +0,024, khoảng tin cậy [−0,033; +0,081] chứa 0. Chưa đủ để đạt tiêu chí
  đã đặt.
- Kết luận đúng là: crop có ích ở mức nhỏ; với SigLIP zero-shot nó chưa đủ để phân biệt nhánh. **Không** kết luận crop vô dụng.

## 5. Sự cố vận hành và dữ liệu bị loại

- Lần chạy crop đầu (21:39, 03/12) lỗi ở crop đầu tiên: `ValueError: output array is read-only`. Mảng embedding trả về chỉ
  đọc, chuẩn hóa tại chỗ bị từ chối.
- Script khi đó **vẫn gọi bộ chấm** dù crop thất bại, nên đã ghi ra `L3_PS_FIX.txt` dựa trên **0 crop**. Mọi nhánh rơi về
  prior cũ: AUC 0,558, Brier 0,2660.
- File đó **không hợp lệ**: nó không đo bản sửa, chỉ đo đường dự phòng khi không có crop. Đã xóa trước khi chạy lại.
- Chuỗi hàng đợi đã khởi động lại val833 vài giây trước khi bị dừng. Không có tập nào được ghi thêm (holdout180 vẫn 124/180).
- Sửa:
  - sao chép mảng trước khi chuẩn hóa;
  - script chỉ chấm khi bước crop thoát với mã 0.
- Lần chạy lại (21:41–21:42): 2 453 việc; 2 206 crop; 247 bị bỏ vì vùng xuyên lối thông < 2 % ảnh; 0 lối thông nằm sau camera.
  Các số ở mục 3 đến từ lần chạy này.
- Chạy lại `layout_ps.py` (để ghi thêm view / lối thông) và `layout_ps_fix.py` (để xuất jsonl cho bootstrap) cho số **y hệt**
  lần trước.

## 6. Giới hạn

1. **121 quyết định nhãn lẫn là mẫu nhỏ và không độc lập.** Chúng đến từ 26 tập, 6 scene; nhiều quyết định liên tiếp của
   một tập gần như cùng một tình huống. Vì vậy dùng bootstrap theo tập: khoảng top-1 rộng ±0,13–0,15, và không phân biệt
   được bản sửa với ngẫu nhiên.
2. **dev40 là tập đã dùng để tinh chỉnh L3.** Không có tập dev phụ; test205 chưa được chạm.
3. **Nhãn yếu:** 30 % quyết định (trong 172) có mọi nhánh đều dương, vì nhà có vòng. Nhãn "tới được T" không phân biệt
   đường ngắn hay dài.
4. **Bản đồ replay** dựng từ depth thưa 24×32; runtime dày hơn. Đồ thị phòng GT chỉ nối phòng cùng tầng.
5. Chỉ thử SigLIP2 base zero-shot với 8 prompt phòng, cùng một cách crop. Không thử VLM hay prompt khác.
6. Cổng AUC 0,70 là ngưỡng thiết kế chọn trước, không suy từ yêu cầu của bộ lập kế hoạch. Mức P_S tối thiểu để L1 có lợi
   chưa được đo.

## 7. Điều rút ra cho paper

- Trần nhiều bước (L1) cho thấy dư địa thật: −26 % đến −42 % quãng đường trước khi vào phòng đích.
- Trích nhánh ở runtime làm được (L2: precision 0,85, recall 0,83).
- Mắt xích thiếu là **cảm nhận phía sau lối thông**. Với cảm nhận zero-shot hiện có, P_S chỉ hơn ngẫu nhiên một chút. Vì
  vậy lợi ích của lập kế hoạch có quay lui chưa thành hiện thực.

## 8. File

| Nội dung | File |
|---|---|
| Công cụ | `tools/objectnav/l3/layout_ps.py`, `gt_room_graph.py`, `portal_crop_embed.py`, `layout_ps_fix.py`, `layout_ps_bootstrap.py` |
| Kết quả | `runs/objectnav/l3-layout/L3_PS.{txt,jsonl}`, `L3_PS_FIX.{txt,jsonl}`, `L3_PS_BOOTSTRAP.txt`, `gt_room_graph_dev.json` |
| Crop | `runs/objectnav/l3-rerender/l3-nsadj-dev40-portals/` |
| Log crop | `runs/objectnav/l3-rerender/portal_crops.log` |

## 9. Tiếp theo

Ba hướng thử sau kết quả này (độ nhạy P_S, ngó qua cửa, VLM): [L3-layout-directions.md](L3-layout-directions.md).
