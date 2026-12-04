# Detector: đánh giá hiện trạng và kế hoạch nâng cấp giữ tốc độ (bản nháp 01/12/2026)

> **Trạng thái:** chỉ là kế hoạch, chưa triển khai, chưa tải gì. Theo người dùng (01/12): **chỉ bắt đầu khi H3 (thăm dò hướng
> phòng) đạt luật giữ** trong journal `L3-sequential.md`. Mọi bước tải model cần người dùng duyệt riêng. Test set chỉ đọc một lần.

## 1. Pipeline nhận thức hiện tại

| Tầng | Hiện tại | Nguồn |
|---|---|---|
| Model | YOLOE-26m-seg (open-vocabulary bằng prompt chữ, mã hóa bởi MobileCLIP2-B; có mask), imgsz 640, tối đa 30 phát hiện | `configs/demo-00806.hydra-tour-slm.experimental.local.json` |
| Chạy | OpenVINO trên iGPU Intel UHD (i5-13420H, không có GPU rời), dự phòng Torch CPU | như trên |
| Từ vựng | `taxonomy-v1`: 59 lớp cố định, mỗi lớp **một prompt = tên lớp**; tên lớp được nướng vào IR OpenVINO | `configs/taxonomy-v1.json` |
| Ngưỡng sàn | 0,25 (riêng plant có worker thứ hai sàn 0,10) | profile, `low_conf` |
| Nhãn → goal | chair ← chair, armchair; tv_monitor ← television; sofa ← sofa; vase → plant (≥ 0,5) | `goal-categories-v1.json`, `target_labels` |
| Xác nhận ứng viên | ngưỡng / số khung tối thiểu / bỏ phiếu theo lớp (vd. sofa 0,50, 3 khung, có vote) | `configs/objectnav/b0-detection-v1.json` |
| Xác minh tầng 2 | SigLIP2-base trên ảnh cắt, biên 0,15, **chỉ sofa và bed** | `clip_verify` trong config find |
| Dùng ở L3 | **mọi** nhãn từng gán cho ứng viên + vật ngữ cảnh đi vào bằng chứng phòng (`in_room`) | `l3/in_room.py` |

**Tốc độ đo được** (lượt `l3-l3b3-dev40`, 40 tập, trung bình 283 bước/tập, tổng 2 giờ 13 phút ≈ 0,70 s/bước):

| Thành phần | Thời gian / khung | Tỉ trọng mỗi bước |
|---|---|---|
| Detector | trung bình 0,292 s (trung vị 0,287, max 0,641) | ~42 % |
| SigLIP2 (value map) | 0,065 s | ~9 % |
| Còn lại (sim, bản đồ, lập kế hoạch, phòng) | ~0,34 s | ~49 % |

## 2. Chất lượng: số liệu đã đo

**Đo offline (11/11, 4.170 khung, 6 cảnh dev; `docs/objectnav/phase2-detector-results.md`):**

| Lớp | Recall theo khung (0,25) | Precision (IoU ≥ 0,5) | Recall theo instance sau luật xác nhận | Nhầm chủ yếu |
|---|---|---|---|---|
| bed | 0,76 | 0,56 | 0,94 | bench, desk; cabinet/couch bị gọi là bed |
| toilet | 0,58 | 0,74 | 0,69 | stool, bathtub |
| sofa | 0,55 | 0,48 | 0,76 | armchair bị gọi là sofa 296 lần; 2,83 vật sai được xác nhận / cảnh |
| tv_monitor | 0,43 | 0,47 | 0,62 | mirror, painting, picture |
| chair | 0,41 | 0,75 | 0,68 | ghế bị gọi là sofa 327, bench 255, pillow 168 |
| plant | 0,02 | 0,81 | 0,16 (trước khi vá vase → plant) | vase 184 |

**Ảnh hưởng tới SR từng tầng:**

| Tầng | Tập thua liên quan detector | Ghi chú |
|---|---|---|
| L1 (v5, val1000, 345 thua) | wrong_object_stop 114 + seen_not_detected 29 = **143 (41 %)** | SR theo lớp khớp độ yếu detector: bed 0,84 … plant 0,45, **tv 0,42**. Một phần dừng sai là vật thật dataset không gán nhãn. |
| L2 (dev160, 61 wrong_instance) | 27 tập đích là ứng viên nhưng thua, phần lớn vì vật mốc không được phát hiện | Từ vựng cố định: "dresser" không bao giờ được phát hiện; 137/795 đích không có vật mốc trong taxonomy |
| L3 (v2 dev40, 23 thua) | ~8 trực tiếp + ~3 gián tiếp (nhầm nhãn làm sai bằng chứng phòng) ≈ **11 (48 %)** | vd. sofa bị đếm thêm 11 lần "bed" → luật E1 loại phòng khách |

Phần còn lại (~50 %) là thăm dò, quyết định dừng, tiếp cận (depth tối đa 5 m): detector tốt hơn **không** tự sửa được.

## 3. Detector hiện tại có "quá đơn giản"?

**Model không yếu; phần bao quanh model mới mỏng.**

- YOLOE-26 là detector open-vocabulary đời mới, cùng họ và mới hơn YOLO-World, có mask. Các hệ tham chiếu cũng dùng
  detector cỡ này: VLFM dùng YOLOv7 (lớp COCO) + Grounding DINO + MobileSAM; ApexNav kế thừa ngăn nhận thức kiểu VLFM
  (chưa đối chiếu chi tiết, cần kiểm lại trước khi trích dẫn).
- Chỗ đơn giản nằm ở pipeline:
  1. **Prompt một từ cho mỗi lớp**, không có đồng nghĩa ("couch", "armchair" vs "sofa"; "flat screen tv"; "potted plant").
  2. **Nhãn = lớp điểm cao nhất ở từng khung.** Nhầm lẫn có hệ thống (ghế ↔ sofa ↔ bench ↔ giường) không được mô hình
     hóa; hợp nhất nhiều khung chỉ là đếm phiếu.
  3. **Xác minh tầng 2 chỉ cho sofa và bed**; chair và tv (hai lớp yếu nhất) không có.
  4. **Bằng chứng phòng ở L3 nhận mọi nhãn từng gán**, kể cả nhãn nhầm của chính ứng viên.
  5. **Từ vựng đóng 59 lớp**: L2 thiếu vật mốc.
  6. Một lần chạy ở 640 px; vật nhỏ hoặc xa (TV, cây) ít pixel.

## 4. Ràng buộc hiệu năng (đề xuất, cần người dùng chốt)

- Detector mỗi khung: trung vị ≤ **0,35 s** (+20 %), tức tổng thời gian bước tăng ≤ ~8 %.
- Phần xác minh tầng 2 (chỉ chạy trên ứng viên): ≤ **20 s mỗi tập** (≈ +10 % của ~200 s/tập).
- Paper mode giữ detector **chạy đồng bộ mỗi bước** (ngoại lệ D1 trong AGENTS.md): không bỏ khung để bù tốc độ.
- Bộ nhớ dưới `ulimit -v 16000000`; chỉ iGPU/CPU; một workload GPU tại một thời điểm.

## 5. Các phương án, xếp theo chi phí

### T0 — không tải, không đổi model (làm trước)
| # | Thay đổi | Nhắm vào | Tốc độ |
|---|---|---|---|
| T0.1 | **Tập prompt đồng nghĩa** cho lớp goal và lớp hay nhầm: sofa ← couch, sectional sofa; tv ← tv, flat screen tv; plant ← potted plant, houseplant, flower pot; chair ← dining chair, office chair. Xuất lại IR OpenVINO bằng `ultralytics 8.4.24` + `mobileclip2_b.ts` đã có trong máy | recall chair/tv/plant, nhầm sofa | gần như không đổi (thêm vài lớp ở đầu ra) |
| T0.2 | **Hậu nghiệm nhãn theo ma trận nhầm lẫn** đo trên dev: mỗi ứng viên giữ phân bố P(lớp thật \| chuỗi nhãn đã thấy) thay vì đếm phiếu; L3 chỉ dùng nhãn có hậu nghiệm cao làm bằng chứng phòng | nhầm ghế/sofa/giường; bằng chứng phòng sai | không đáng kể (CPU, số học) |
| T0.3 | **Mở rộng xác minh SigLIP2 cho chair và tv** (model đã có, ~0,065 s/ảnh cắt) | dừng sai ở chair/tv | vài giây mỗi tập |
| T0.4 | Ngưỡng xác nhận theo lớp chỉnh lại trên dev **sau** T0.1 (ngưỡng cũ được chọn với prompt cũ) | cân bằng recall / vật sai | 0 |

### T1 — tải nhỏ, cần duyệt
| # | Thay đổi | Ghi chú |
|---|---|---|
| T1.1 | **Grounding DINO-T (hoặc bản nhẹ tương đương) chỉ làm bộ xác minh ứng viên**, OpenVINO trên iGPU; khoảng 5–20 lần gọi mỗi tập | ước ~0,6–3 s/lần (chưa đo) → nằm trong ngân sách 20 s/tập; tải ~0,7 GB |
| T1.2 | YOLOE-26l-seg thay 26m | ước chậm ~1,5–2× (chưa đo) → **vượt** ngân sách 0,35 s nếu chạy mỗi bước; chỉ xét nếu đo thực tế nằm trong ngân sách |

### T2 — thay cả ngăn nhận thức (không khuyến nghị lúc này)
Detector đổi thì L1/L2 đổi theo: phải khóa lại mốc v5 (val1000 mất nhiều ngày sim). Chỉ cân nhắc sau khi T0/T1 cạn.

## 6. Quy trình đánh giá (pre-register trước mỗi bước)

| Cổng | Đo gì | Chi phí | Đạt khi |
|---|---|---|---|
| G0 offline khung hình | Lấy lại 4.170 khung dev bằng `tools/objectnav/detector_eval/run_phase2.sh` (bộ khung cũ không còn trên đĩa, phải lấy mẫu lại bằng Habitat); recall / precision / ma trận nhầm / thời gian mỗi khung trên iGPU | ~1–2 giờ, dùng GPU (không chạy song song sim) | recall lớp goal tăng, vật sai xác nhận mỗi cảnh không tăng, thời gian trong ngân sách |
| G1 offline L3 | Phát lại `in_room` (`inroom_replay.py`) với nhãn đã hiệu chỉnh | vài phút CPU | loại nhầm giảm, chấp nhận sai phòng không tăng |
| G2 sim L3 | dev40 so với bản H3 đã chốt | ~2 giờ 15 phút | luật giữ đăng ký trước (SR ròng, SPL) |
| G3 sim L1 | DEV167 so với v5 (detector dùng chung) | ~8–9 giờ | không tụt so với v5; nếu tăng thì là phiên bản nhận thức mới cho cả L1/L2 |

Ngưỡng và prompt chỉ được chọn trên dev; test205 (L3) và các tập test L1 không dùng để chọn.

## 7. Thứ tự đề xuất
1. (Chờ H3 đạt luật giữ.)
2. T0.1 + T0.4 → G0. Nếu đạt → T0.2 + T0.3 → G1 → G2.
3. Nếu dừng sai ở chair/tv/sofa vẫn chiếm phần lớn → xin duyệt tải T1.1 → đo tốc độ thật → G0/G2.
4. G3 trước khi đưa detector mới vào bản chốt chung.

## 8. Rủi ro
- Prompt mới đổi điểm của các lớp khác qua NMS giữa lớp; ngưỡng cũ mất hiệu lực → phải chỉnh lại (T0.4).
- Thêm đồng nghĩa có thể tăng phát hiện sai (vd. "flower pot" bắt chậu rỗng).
- Ma trận nhầm đo trên 6 cảnh dev, ít instance tv (8) và toilet (13): dễ overfit.
- Xuất lại IR OpenVINO phải ghi sha256 và provenance như bản hiện tại.
- Lợi ích tối đa bị chặn bởi phần lỗi không thuộc detector (~50 % ở mỗi tầng).

## 9. Chưa được chứng minh
- Mọi con số tốc độ của YOLOE-26l và Grounding DINO là ước lượng, chưa đo trên máy này.
- Lợi ích SR của T0/T1 chưa đo; con số "~41–48 % lỗi liên quan detector" là trần, không phải lợi ích kỳ vọng.
- Mô tả ngăn nhận thức của ApexNav cần đối chiếu paper trước khi trích dẫn.
