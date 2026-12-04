# L3 — Ba hướng sau kết quả âm của P_S (03/12/2026, đêm)

Tiếp theo [kết quả âm L3](L3-layout-negative-result.md). Người dùng cho phép thử chuyên sâu ba hướng trong một đêm.
Đăng ký trước trong `journal/L3-sequential.md`, mục "03/12/2026 (đêm)".

- Cùng 314 quyết định trung chuyển, 650 nhánh, nhãn dương và mốc của L3 (dev40, `l3-nsadj-dev40`).
- Offline, evaluator-only. Không chỉnh tham số sau khi thấy kết quả.
- val833 được tạm dừng từ 21:50 tới 23:19 (holdout180 dừng ở 137/180) để dùng GPU, rồi chạy tiếp. Chuỗi hàng đợi không đổi:
  val833 → 26l DEV167 → noun dev40.

## Tóm tắt

| Hướng | Câu hỏi | Kết quả chính | Cổng |
|---|---|---|---|
| **H1 — độ nhạy** | P_S cần tốt tới đâu thì lập kế hoạch bố cục có lợi? | **Cần AUC ≈ 0,75 mới hòa nsadj**; 0,85 thì −15 %; 0,90 thì −21 % | mô tả |
| **H2 — ngó qua cửa** | Đi tới sát lối thông, nhìn 3 hướng, rồi mới đoán | AUC **0,622** [0,549; 0,707], top-1 **0,645** [0,537; 0,772] (ngẫu nhiên 0,460); mỗi lần ngó tốn 3,2 m | **TRƯỢT** (AUC < 0,70; Brier kém) |
| **H3 — VLM** | Qwen3-VL-2B: "sau cửa là phòng gì?" | AUC **0,602** [0,539; 0,674], top-1 0,562; trả lời "unknown" 37 %; đúng 45 % khi có trả lời | **TRƯỢT** |

So với các mức trước:

| Nguồn P_S | AUC gộp | top-1 nhãn lẫn |
|---|---|---|
| chỉ diện tích | 0,545 | 0,405 |
| L3 ban đầu (ảnh cả khung) | 0,564 | 0,496 |
| L3 sửa (crop xuyên lối thông) | 0,586 | 0,504 |
| H3 VLM trên crop | 0,602 | 0,562 |
| **H2 ngó qua cửa (SigLIP + detector)** | **0,622** | **0,645** |
| cần để hòa nsadj (H1) | ≈ 0,75 | — |

**Kết luận chung:** nguồn tốt nhất (ngó qua cửa) vẫn thiếu khoảng **0,13 AUC** so với mức hòa nsadj. Theo đường cong H1,
AUC 0,62 làm quãng đường trước khi vào T **dài hơn** nsadj khoảng 10 %, chưa kể chi phí ngó. Hướng lập kế hoạch bố cục
**không khả thi với cảm nhận zero-shot hiện có**. Khoảng cách này là đo được, không phải suy đoán.

## H1 — Độ nhạy P_S

`tools/objectnav/l3/layout_sensitivity.py` → `runs/objectnav/l3-layout/H1_SENSITIVITY.txt`.

- Bộ mô phỏng vĩ mô L1, 29 tập mà nsadj thật có vào T, 30 seed.
- P_S = softmax(μ·y + nhiễu chuẩn), với μ = √2·Φ⁻¹(AUC).
- AUC thực nghiệm khớp mục tiêu (0,497 … 0,986).

| AUC P_S | Quãng đường trước khi vào T | so với nsadj thật (16,78 m) | Tập tốt hơn / xấu hơn |
|---|---|---|---|
| 0,50 | 20,27 m | +21 % | 8 / 17 |
| 0,60 | 18,99 m | +13 % | 8 / 16 |
| 0,65 | 18,02 m | +7 % | 9 / 15 |
| 0,70 | 17,42 m | +4 % | 9 / 15 |
| **0,75** | **16,29 m** | **−3 %** | 10 / 11 |
| 0,80 | 15,44 m | −8 % | 13 / 10 |
| 0,85 | 14,34 m | −15 % | 15 / 8 |
| 0,90 | 13,34 m | −21 % | 16 / 7 |
| 0,95 | 12,23 m | −27 % | 16 / 7 |
| 0,99 | 11,34 m | −32 % | 16 / 7 |

- AUC nhỏ nhất **trên lưới** để hòa / −10 % / −20 %: **0,75 / 0,85 / 0,90**. Nội suy tuyến tính giữa hai điểm lưới
  (0,693 → +4 %, 0,742 → −3 %), mức hòa là **AUC ≈ 0,72** (dùng trong hình `figures/fig_layout_ps_*`).
- Với P_S kém (< 0,7), lập kế hoạch còn **tệ hơn** nsadj, vì nó cam kết vào nhánh sai rồi phải quay lui. Đây chính là cơ chế
  người dùng nêu, nhưng ở chiều ngược lại: quay lui chỉ có lợi khi dự đoán nhánh đủ đúng.
- Lưu ý: mô phỏng giả định biết topo GT và nhận loại phòng ngay khi vào (lạc quan); cổng 0,70 của L3 vốn đã đặt dưới mức
  hòa thực tế.

## H2 — Ngó qua cửa

Công cụ: `tools/objectnav/l3/peek_render.py` (render GPU), detector runtime YOLOE (`run_detector.py`, OpenVINO GPU), và
`tools/objectnav/l3/layout_ps_alt.py --mode peek`. Kết quả: `runs/objectnav/l3-layout/H2_PEEK.txt`, dữ liệu
`runs/objectnav/l3-layout/peek/`.

- Có 1 950 view ngó (650 nhánh × 3 hướng). 1 880 view có crop xuyên lối thông; 70 view dùng cả khung.
- Detector thấy vật phía sau lối thông ở **520/650 nhánh** (4 584 vật), so với 57 % khi không ngó.

| | Giá trị |
|---|---|
| AUC gộp | 0,622 [0,549; 0,707] |
| Brier | 0,2869 [0,2410; 0,3303], kém bản chỉ diện tích (0,2359) |
| top-1, 121 quyết định nhãn lẫn | **0,645** [0,537; 0,772], ngẫu nhiên 0,460 |
| SigLIP ngó đứng riêng (q(S)) | AUC 0,584 |
| Chi phí ngó (đi tới + quay về) | trung vị 3,24 m, trung bình 3,40 m mỗi nhánh |

- **TRƯỢT cổng.**
- Ngó là nguồn **tốt nhất** và là nguồn **duy nhất có top-1 tách khỏi ngẫu nhiên** (cận dưới 0,537 > 0,460).
- Brier xấu: tích các tỉ số hợp lý (LR) cho P_S quá cực đoan, tức bị hiệu chỉnh sai.
- Chi phí 3,2 m mỗi nhánh là đáng kể, vì quãng đường trung bình trước khi vào T chỉ khoảng 17 m.

## H3 — VLM

- Model: Qwen3-VL-2B-Instruct Q4_K_M (local, đã kiểm SHA), llama.cpp, chạy CPU.
- 598 crop xuyên lối thông (crop lớn nhất của mỗi nhánh), trung bình khoảng 6,5 giây mỗi ảnh.
- Công cụ: `tools/objectnav/l3/vlm_portal.py`, chấm bằng `layout_ps_alt.py --mode vlm`. Kết quả:
  `runs/objectnav/l3-layout/H3_VLM.txt`, câu trả lời `H3_VLM_ANSWERS.jsonl`.

| | Giá trị |
|---|---|
| AUC gộp | 0,602 [0,539; 0,674] |
| Brier | 0,2443 [0,2107; 0,2739] (chỉ diện tích 0,2359) |
| top-1 nhãn lẫn | 0,562 [0,437; 0,698] |
| q(S) của VLM đứng riêng | AUC 0,565 |
| Trả lời "unknown" | 219/598 (37 %) |
| Độ đúng so với loại phòng GT của lối ra đầu tiên | **45 %** khi có trả lời (370 câu); 29 % trên tất cả 577 câu có nhãn GT |

- **TRƯỢT cổng.**
- Nhầm lẫn chính: hành lang bị gọi là "living room" (57 lần) hoặc "dining room" (28 lần); bếp bị gọi là "living room" (23 lần).
- Crop qua cửa thường nhỏ, chỉ thấy một mảng tường hoặc sàn, nên VLM 2B hay trả lời "unknown".
- VLM nhỉnh hơn SigLIP trên cùng crop (AUC 0,602 so với 0,586) nhưng kém ngó qua cửa.

## Kết luận và hướng tiếp

1. **Lập kế hoạch bố cục cần P_S với AUC ≳ 0,75–0,85.** Mọi nguồn zero-shot đã thử chỉ đạt 0,56–0,62. Khoảng hụt ít nhất
   0,13 AUC, nên **dừng hẳn nhánh lập kế hoạch bố cục cho L3** ở giai đoạn này.
2. Phát hiện cho paper (kết quả âm có định lượng):
   - có dư địa (trần −26 % đến −42 %);
   - trích nhánh làm được (precision 0,85);
   - mức cảm nhận cần thiết đo được (AUC 0,75 để hòa, 0,85 cho −15 %);
   - cảm nhận zero-shot hiện tại thiếu khoảng 0,13–0,2.
   Đây là một "đường cong yêu cầu cảm nhận" rõ ràng cho các công trình sau.
3. Tín hiệu đáng giữ:
   - **Ngó qua cửa** cho top-1 tách khỏi ngẫu nhiên. Có thể dùng như một hành vi cục bộ, không cần cả bộ lập kế hoạch: ở
     ngã rẽ có nhiều lối thông, ngó trước khi chọn.
   - Mức −3 % đến +10 % theo H1 cho thấy phải đo trực tiếp bằng sim mới biết có lợi không; chưa đề xuất.
4. Những gì chưa thử (mỗi cái cần người dùng quyết):
   - VLM lớn hơn hoặc chạy GPU;
   - hỏi VLM trên view ngó thay vì crop nhỏ;
   - hiệu chỉnh P_S (ví dụ nhiệt độ) để sửa Brier, việc này không đổi AUC;
   - prior bố cục học từ dữ liệu (trái với zero-shot).

## Giới hạn

- Như kết quả âm L3: dev40 đã tinh chỉnh; 121 quyết định nhãn lẫn từ 26 tập, không độc lập; nhãn yếu vì nhà có vòng; bản
  đồ replay dựng từ depth thưa.
- H1 giả định topo GT và nhận phòng ngay; đường cong là cận lạc quan.
- H2 giả định robot tới được điểm ngó: chỉ render, không kiểm tra va chạm hay đường đi. Chi phí ngó tính theo đường thẳng.
- H3 dùng một prompt và một model, không chỉnh.

## Bổ sung 04/12 — "Ngữ pháp ngôi nhà": hình học lối thông (đăng ký trước) — **TRƯỢT**

Ý tưởng: luật thường thức về cấu trúc nhà, viết trước, không học:

- phòng riêng tư (ngủ, tắm, giặt, làm việc) thường sau **cửa hẹp**, mở ra từ **hành lang**;
- phòng chung (khách, ăn, bếp) thường sau **lối mở rộng**, phía sau là vùng mở.

Công cụ: đặc trưng tính trong `layout_ps.py` (trường `gram`, chỉ dùng bản đồ runtime; chạy lại số L3 không đổi) →
`runs/objectnav/l3-layout/L3_PS_GRAMMAR.jsonl`. Chấm bằng `tools/objectnav/l3/layout_grammar.py` → `GRAMMAR.txt`. Mẫu: 650 nhánh,
121 quyết định nhãn lẫn, bootstrap theo tập.

| Điểm | AUC | top-1 nhãn lẫn |
|---|---|---|
| ngữ pháp g | **0,510** [0,441; 0,576] | 0,463 (ngẫu nhiên 0,460) |
| ngó qua cửa (H2) | 0,622 [0,546; 0,701] | 0,645 |
| g + ngó (trung bình hạng) | 0,583 [0,530; 0,641] | 0,645 |

**Áp luật: TRƯỢT** (cần g ≥ 0,60 và g + ngó ≥ 0,72). Ngữ pháp **không có tín hiệu**, và ghép vào còn kéo nguồn ngó đi xuống.

Từng đặc trưng (AUC; riêng tư 208 nhánh / chung 340 nhánh):

| Đặc trưng | Riêng tư | Chung |
|---|---|---|
| cửa hẹp (≤ 1,1 m) | 0,501 | 0,530 |
| độ rộng (ngược) | 0,569 | 0,484 |
| phòng hiện tại dạng hành lang | 0,518 | 0,479 |
| độ mở phía sau | **0,641** | **0,652** |
| khoảng cách (ngược) | 0,447 | 0,422 |

Diễn giải:

1. Luật ngữ pháp **không phân biệt** được nhánh đúng: độ rộng cửa và hành lang ≈ 0,5.
2. Một phần là do **đo đặc trưng kém trên bản đồ replay**:
   - độ rộng lối thông trải 0,60–1,34 m (trung vị 1,00), tức cửa và lối mở bị lẫn vì bản đồ dựng từ depth thưa;
   - "phòng dạng hành lang" chỉ bật ở **3 %** quyết định, vì phân đoạn HOV-SG hiếm khi tách hành lang (khớp với HL1 trượt 02/12).
   Lần thử này vì vậy đo **cả luật lẫn khả năng trích đặc trưng**, và không tách được hai phần.
3. "Độ mở phía sau" có tín hiệu (0,64–0,65) nhưng **như nhau cho mọi loại phòng**. Đó là ưu tiên khám phá chung ("còn nhiều chỗ
   chưa thấy"), không phải ngữ pháp theo loại phòng.
4. Tương quan hạng g với ngó: 0,21. Nguồn độc lập nhưng không mang thông tin.
5. Muốn kiểm luật ngữ pháp một cách công bằng cần đặc trưng đo chính xác: độ rộng cửa từ depth dày của runtime hoặc từ mesh,
   và hành lang từ phân đoạn tốt hơn. Đây là việc riêng, nằm ngoài phép thử này.
