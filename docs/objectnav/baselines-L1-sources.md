# Baseline L1 (ObjectNav HM3D) — đối chiếu nguồn và protocol (03/12/2026)

Mục đích: xác định số nào của paper được phép trích vào báo cáo cạnh số của NeuSymNav, kèm điều kiện và ghi chú.
Số của paper đọc trực tiếp từ arXiv (HTML), không dùng bản tóm tắt thứ cấp.

## 1. Nguồn đã đọc

| Paper | Bản đọc | Venue | Ghi chú |
|---|---|---|---|
| VLFM (Yokoyama et al.) | arXiv 2312.03275 v1 (06/12/2023), Table I; repo `rai-opensource/vlfm` README + `config/experiments/vlfm_objectnav_hm3d.yaml` | ICRA 2024 | chỉ có v1 |
| ApexNav (Zhang et al.) | arXiv 2504.14478 v3 (05/09/2025), Table I "Benchmark Comparisons", Sec. V-A | IEEE RA-L 2025 | code: `Robotics-STAR-Lab/ApexNav` (chưa đọc) |

## 2. Protocol: paper vs NeuSymNav paper mode

| Mục | VLFM | ApexNav | NeuSymNav (paper protocol) |
|---|---|---|---|
| Dataset | HM3D val, 2000 tập, 20 scene, 6 lớp (= HM3D **v1**, theo README tải `objectnav_hm3d_v1`) | HM3Dv1: 2000 tập / 20 scene; **HM3Dv2: 1000 tập / 36 scene**, 6 lớp (2023 Habitat Challenge) | **HM3D v2 val, 1000 tập, 36 scene, 6 lớp** |
| Thành công | "stop within 1 m of any instance" (văn bản paper); code dùng config habitat `objectnav_hm3d` | "success distance of 0.2m" | 0,1 m tới view point (config chuẩn habitat `success_distance: 0.1`) |
| Giới hạn bước | 500 | 500 | 500 |
| Hành động | forward 0,25 m, quay 30°, look up/down 30° | giống VLFM | giống (turn 30°, look up/down) |
| Camera | không nêu (theo config habitat) | cao 0,88 m; tầm cảm nhận 0–5 m | cao 0,88 m, HFOV 79°, 640×480, depth [0,5; 5,0] m |
| allow_sliding | không nêu | không nêu | `False` (theo challenge config) |
| Mô hình / phần cứng | YOLOv7 + GroundingDINO + MobileSAM + BLIP-2 + PointNav (RL); GPU | YOLOv7 + GroundingDINO + MobileSAM + BLIP-2 + DeepSeek-V3; RTX 4090 | YOLOE-26m (OpenVINO, iGPU Intel) + SigLIP2; CPU i5-13420H, không GPU rời |

Kết luận protocol:
- **ApexNav HM3Dv2 khớp nhất** với setup của mình (cùng 1000 tập / 36 scene, 500 bước, 0,88 m, quay 30°). Khác duy
  nhất đáng kể: ngưỡng thành công 0,2 m (mình 0,1 m) ⇒ phải chấm lại số của mình ở 0,2 m (mục 4).
- **VLFM gốc không có số HM3D v2.** Số 52,5 / 30,4 là HM3D v1 (2000 tập), không so thẳng được với val v2.

## 3. Số được phép trích (HM3D v2 val, SR / SPL %, từ ApexNav Table I)

| Phương pháp | Zero-shot | HM3Dv2 SR / SPL | Ghi chú nguồn |
|---|---|---|---|
| L3MVN (IROS 2023) | ✓ | 36,3 / 15,7 | ApexNav chạy lại ("re-evaluated several open-source methods under our settings") |
| SG-Nav (NeurIPS 2024) | ✓ | 49,6 / 25,5 | như trên |
| InstructNav (arXiv 2024) | ✓ | 58,0 / 20,9 | số InstructNav tự báo cáo (bài duy nhất có HM3Dv2 trước ApexNav) |
| VLFM (ICRA 2024) | ✓ (gốc dùng PointNav đã train) | 63,6 / 32,5 | **nguồn không rõ**: VLFM gốc không báo cáo v2, ApexNav không chú thích dòng này |
| VLFM* (ICRA 2024) | ✓ | 56,9 / 27,5 | ApexNav chạy lại, thay PointNav bằng shortest-path planner "for fair comparison" |
| ApexNav (RA-L 2025) | ✓ | 76,2 / 38,0 | |

Khuyến nghị khi viết báo cáo:
- Trích **VLFM\*** (56,9 / 27,5) làm số VLFM chính, vì có nguồn rõ là chạy lại dưới cùng setting. Nếu muốn ghi cả
  63,6 / 32,5 thì chú thích "theo ApexNav Table I, không rõ nguồn chạy".
- Mọi số trên chạy với ngưỡng 0,2 m của ApexNav ⇒ so với cột 0,2 m của mình.
- Ghi rõ: số do paper báo cáo, khác phần cứng và mô hình; không chạy lại.

## 4. Số của NeuSymNav chấm lại theo nhiều ngưỡng (HM3D v2 val)

Tính lại từ `runs/objectnav/paper-{b0,b3-v5}-{dev60,devx107,test180,holdout180,rest473}/trajectories+evidence-outcomes.jsonl`:
thành công = gọi STOP và `dtg_end_m` < ngưỡng (khoảng cách geodesic tới view point gần nhất), SPL =
thành công · `dtg_start_m` / max(`dtg_start_m`, `path_length_m`). Công thức tái tạo đúng 100 % SPL của bộ chấm 0,1 m
(0 sai lệch). 6 tập `invalid_episode` tính là thất bại.

| Cấu hình | Tập | 0,1 m (chuẩn habitat) | **0,2 m (= ApexNav)** | 1,0 m |
|---|---|---|---|---|
| B0 | val1000 | 57,4 / 20,0 | **61,4 / 21,5** | 65,3 / 23,0 |
| B3-v5 | val1000 | 64,9 / 25,7 | **66,9 / 26,4** | 70,8 / 27,9 |
| B0 | 833 chưa tinh chỉnh (30 scene) | 57,7 / 19,8 | 62,1 / 21,4 | 65,9 / 22,9 |
| B3-v5 | 833 chưa tinh chỉnh (30 scene) | 64,3 / 25,4 | 66,4 / 26,1 | 70,3 / 27,7 |
| B3-v5 + label_ns v1 | val1000 | *đang chạy (val833)* | | |

Lưu ý: 167 tập DEV (6 scene) nằm trong val1000 và đã dùng để tinh chỉnh; báo cáo nên kèm dòng 833 chưa tinh chỉnh.

## 5. Bảng gợi ý cho báo cáo (HM3D v2 val, 1000 tập, ngưỡng 0,2 m)

| Phương pháp | SR | SPL | Nguồn |
|---|---|---|---|
| L3MVN | 36,3 | 15,7 | ApexNav Table I |
| SG-Nav | 49,6 | 25,5 | ApexNav Table I |
| VLFM* | 56,9 | 27,5 | ApexNav Table I (chạy lại) |
| InstructNav | 58,0 | 20,9 | ApexNav Table I |
| ApexNav | 76,2 | 38,0 | ApexNav Table I |
| B0 (frontier + YOLOE, mình chạy) | 61,4 | 21,5 | NeuSymNav |
| B3-v5 (mình) | 66,9 | 26,4 | NeuSymNav |

Đọc bảng:
- B3-v5 vượt VLFM\*, InstructNav, SG-Nav về SR; SPL thấp hơn VLFM\* 1,1 điểm và kém ApexNav rõ (SR −9,3, SPL −11,6).
- B0 của mình đã cao hơn VLFM\* về SR (61,4 vs 56,9) ⇒ một phần lợi thế đến từ detector / setup, không chỉ policy.
  Báo cáo nên nêu điều này; so sánh nội bộ B0 → B3-v5 (cùng máy, cùng detector) là bằng chứng sạch nhất.

## 6. Giới hạn và việc còn mở

- Chưa đọc code ApexNav để xác nhận 0,2 m là `success_distance` trong config hay chỉ là mô tả; chưa rõ HFOV / sliding
  của ApexNav. Nếu code dùng 0,1 m thì cột 0,1 m mới là cột so.
- Chấm lại ở 0,2 m dùng quỹ đạo chạy với luật dừng hiệu chỉnh cho 0,1 m; nếu tối ưu cho 0,2 m có thể khác chút.
- Không có số HM3D v1 của mình; muốn so VLFM gốc (52,5 / 30,4) phải chạy val v1 2000 tập.
- Chưa tìm được bài gốc của dòng VLFM 63,6 / 32,5.
