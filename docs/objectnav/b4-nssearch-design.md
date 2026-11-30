# B4-nssearch: lớp tìm kiếm Neuro-Symbolic cho ObjectNav (paper mode), thiết kế 22/11/2026

Trạng thái: **đề xuất**, chưa cài đặt.
- Nền: B3-semsearch bản chốt (v5 hoặc v6, chốt sau v6-sub).
- Nhật ký: [journal/B3-semsearch.md](journal/B3-semsearch.md); B4 sẽ có journal riêng khi bắt đầu.
- Quy tắc nhánh: [policy-branch-rules.md](policy-branch-rules.md). Chỉ paper mode (AGENTS.md, D1).

## 1. Vì sao cần, và vì sao lần trước thất bại

B3 hiện có hai lớp:
- **Lớp "tìm":** value map SigLIP2 cho từng ô (neural, dày, không có cấu trúc) và context prior theo vật đã thấy.
- **Lớp "nhận và dừng":** veto SigLIP, low_conf, early_stop.

Phần lớn mức tăng từ v1 tới v5 đến từ lớp "nhận và dừng". Đồ án hướng tới **tìm kiếm neuro-symbolic**: một đồ thị
cảnh có ký hiệu (phòng, vật, frontier) cộng với tri thức và luật suy diễn, trong đó tầng neural chỉ cung cấp quan sát.

Bài học từ [B1-apexref-3DSG](journal/B1-apexref-3DSG.md) (lockstep, 16–17/11):
- Thiết kế đó chấm vùng **chỉ theo vật đã thấy**, đặt trên nền B0 yếu (SR 0,28).
- Kết quả DEV60: net −1, tức không đạt. SPL có tăng nhẹ.
- Hướng sửa đã ghi lại nhưng chưa làm: chấm **phía sau frontier** (phòng kề) và dùng **bằng chứng âm** cấp vùng.

B4 làm đúng hai điểm đó, trên nền mạnh hơn (B3, SR khoảng 0,62).

## 2. Kiến trúc: neural cung cấp quan sát, symbolic quyết định nơi tìm

| Tầng | Thành phần | Nguồn / tái dùng |
|---|---|---|
| Neural | Detector YOLOE (vật), SigLIP2 embedding mỗi view (đã có ở B3) | `paper/b0.py`, `paper/b3/clip_client.py` |
| Neural → ký hiệu | **Loại phòng theo view**: SigLIP so embedding sẵn có với prompt các loại phòng trong `ROOM_LABELS`. Không tốn thêm lượt encode ảnh. | `contracts/room_semantics.py` |
| Symbolic: đồ thị | **Room node** từ phân vùng hình học trên obstacle map của paper mode (distance transform, cắt tại chỗ hẹp như cửa). Region ID độc lập với nhãn loại phòng (invariant). **Object node** = cid của CandidateMemory, chỉ một owner. **Frontier node** gắn với room node mà nó mở ra. Cạnh room–room là liên thông cấu trúc, không phải chứng nhận đi được. | mới: `paper/b4/rooms.py`, `paper/b4/graph.py` |
| Symbolic: tri thức | **KB có version:** P(mục tiêu \| loại phòng) và đồng xuất hiện vật–vật (mở rộng context prior). Viết từ commonsense **trước khi xem kết quả** và không chỉnh theo DEV. | `configs/objectnav/kb/nssearch-kb-v1.json` |
| Symbolic: suy diễn | Ba luật (mục 3), mỗi quyết định ghi ra dấu vết giải thích được. | mới: `paper/b4/reasoner.py` |
| Hành động | Chi phí frontier = path − w_vm·value − w_ns·utility(room phía sau frontier) | `paper/b4/policy.py` (kế thừa B3) |

Đồ thị khởi đầu rỗng mỗi episode. Semantic GT chỉ dùng ở evaluator offline.

## 3. Luật suy diễn

1. **Belief loại phòng:** mỗi room node có phân bố loại phòng, gộp từ các view nhìn vào nó (trọng số theo độ phủ
   pixel) và từ vật đã thấy trong đó (KB đồng xuất hiện). Ví dụ: thấy bồn rửa và gương thì nghiêng về bathroom.
2. **Bằng chứng âm, hiệu chỉnh theo recall:** khi một room đã được quan sát đủ (tỉ lệ ô đã thấy ≥ c) mà không có
   detection mục tiêu, P(mục tiêu trong room) giảm theo recall đã đo của detector cho loại đó. Room bị **loại** khi
   P < ε. Không dùng nhị phân, để detector bỏ sót không khóa luôn một phòng đúng.
3. **Utility phía sau frontier:** frontier dẫn vào room R (đã biết một phần) có utility = P(mục tiêu \| belief của R)
   × (1 − độ phủ của R). Frontier dẫn vào vùng chưa biết dùng prior kề nhau: phòng kề của R theo KB, ví dụ bathroom
   thường kề bedroom hoặc hallway.

## 4. Đánh giá: chống overfit ngay từ thiết kế

- **Ablation trên cùng nền:**
  - (a) B3 chốt;
  - (b) B3 chốt + NS (đầy đủ);
  - (c) B3 chốt + NS, tắt value map (NS thay value map);
  - (d) tắt cả hai.
  So sánh (b)/(c)/(d) cho biết phần đóng góp của từng tầng "tìm".
- **Dữ liệu:**
  - Phát triển trên DEV167.
  - Kiểm chứng **một lần cho mỗi bản chốt** trên `hm3d_v2-val-holdout` (180 tập trong 30 scene của TEST, không trùng
    DEV hay TEST180).
  - TEST180 để xác nhận cuối.
- **Chỉ số:** SR là chính. Lớp "tìm" chủ yếu đổi số bước tới mục tiêu, nên báo kèm SPL, số bước khi thành công và
  OSR. Trên DEV167, lỗi khám phá chỉ còn 15/63, nên trần SR của riêng lớp này trên DEV thấp.
- **Giải thích được:** mỗi lựa chọn frontier ghi lại room, belief và luật đã kích hoạt. Phần này là đóng góp
  định tính cho đồ án.

## 5. Room segmentation: tận dụng module có sẵn, không tự thiết kế (22/11, theo yêu cầu người dùng)

Ba nguồn đã có trên máy, xét theo bằng chứng đã ghi:

| Ứng viên | Đầu vào | Bằng chứng trên máy | Đánh giá cho paper mode |
|---|---|---|---|
| **Hydra** (MIT-SPARK, `backends/hydra/`, build pin `2e58a35`) | RGB-D + pose, mesh 3D → place → room | Đã tích hợp, tất định (B1-apexref-3DSG S0). Nhược điểm: khoảng 2,6 s mỗi frame; episode ngắn chỉ ra **1 phòng**; gộp bathroom với hallway ở 100% cặp ([human-regions](../results/hydra-human-regions-2026-11-07.md), [room A/B](../results/hydra-room-ab-2026-11-07.md)); không có cấu hình tham số nào tách được | Không chọn làm vùng cho bước tìm. Vẫn giữ cho runtime/UI |
| **Rebuild M4/M5** (DuDe, `regions/rebuild_backend.py`) | Raster occupancy 2D | Đã có adapter. Từng gặp polygon không hợp lệ và chỉ 1 vùng ở lần chạy sớm; cần worker native | Phương án 2 |
| **HOV-SG room segmentation** (Werby et al., RSS 2024, **MIT**; bản tách ở `../Room-Segmentation-kaggle/segmentation/`, 484 dòng) | Điểm 3D world-frame → histogram lát tường (x, z) → blur, threshold, closing → distance transform → seed Otsu → watershed | Thuật toán đã công bố, chỉ cần numpy/OpenCV, chạy vài ms. Paper mode có đúng depth + pose cần cho nó. Chỉ chạy batch, không giữ room_id qua thời gian | **Phương án 1** |

Kế hoạch S1:
1. Port phần lõi HOV-SG vào `paper/b4/rooms.py`, giữ ghi công và giấy phép MIT.
2. Nguồn điểm: lát tường lấy từ depth mà obstacle map của paper mode đã chiếu, dạng một lớp "wall band" thêm vào.
3. Chạy lại mỗi k bước trên bản đồ tích luỹ. room_id được giữ qua các lần chạy bằng IoU giữa hai lần phân vùng.
   Một owner cấp ID; ID độc lập với nhãn loại phòng.
4. **Bake-off offline** trước khi dùng cho policy: HOV-SG so với Rebuild M4/M5 trên bản đồ tái tạo từ các run paper
   đã có (tất định). Đo với phân vùng phòng GT của HM3D (chỉ evaluator):
   - số phòng thật bị gộp;
   - số phòng bị cắt vụn;
   - thời gian chạy.
   Chọn bản thắng. Nếu cả hai kém thì mới cân nhắc tự sửa.

### 5.1 Ba yêu cầu bắt buộc (người dùng, 22/11) và tiêu chí đo, chốt trước khi có kết quả

1. **Incremental.** Phân vùng cập nhật trong lúc robot đi, mỗi k bước (mặc định k = 5), trên bản đồ tích luỹ tới
   thời điểm đó. Nếu có thể, chỉ tính lại vùng bản đồ vừa đổi (dirty bounding box) và giữ nguyên phần còn lại.
   - room_id ổn định qua các lần cập nhật nhờ ghép IoU, do một owner duy nhất cấp.
   - Chất lượng được chấm **tại mọi lần cập nhật trên bản đồ dở dang**, rồi lấy trung bình theo thời gian, chứ không
     chỉ chấm bản đồ cuối, vì policy dùng phân vùng ngay giữa episode.
2. **Nhẹ.** Ngân sách mỗi lần cập nhật trên CPU của máy này:
   - trung vị ≤ 20 ms, p95 ≤ 50 ms;
   - tổng chi phí phân vùng ≤ 5 % wall time của episode.
   Không thêm worker GPU. Phương án nào vượt ngân sách bị loại, bất kể chất lượng.
3. **Bỏ nếu không có kết quả.** Có hai cổng, đều dựa trên số đo:
   - **Cổng A (offline, trước khi gắn vào policy)**, đo trên bản đồ tái tạo từ các run DEV, so với GT phòng của
     HM3D (chỉ evaluator):
     - tỉ lệ cặp phòng GT bị gộp ≤ 20 %;
     - số vùng dự đoán trên mỗi phòng GT ≤ 1,5;
     - ≥ 80 % phòng đã ghép giữ nguyên ID giữa hai lần cập nhật liên tiếp;
     - và phải tốt hơn hai mốc so sánh: "1 vùng cho cả bản đồ" và Hydra.
     Ứng viên trượt cổng A thì bị loại. Nếu cả HOV-SG và Rebuild M4/M5 cùng trượt, tìm module khác (ví dụ
     phân vùng Voronoi theo khảo sát của Bormann et al. 2016) hoặc bỏ room segmentation.
   - **Cổng B (policy, sau S4):** so B4 dùng room với B4 thay room bằng lân cận bán kính cố định (cùng luật và KB,
     chỉ khác cách chia vùng), chạy trên DEV167. Nếu room không cho lợi ích theo tiêu chí giữ đã chốt, **bỏ module
     room**; phần KB và reasoner chạy trên lân cận.
   - Các ngưỡng trên được chốt ở đây, trước mọi số đo, và không chỉnh lại sau khi thấy kết quả.
   - Nguồn GT phòng (chỉ evaluator): `*.semantic.txt` của HM3D v2 có cột region_id cho mỗi object. Đã kiểm tra:
     có đủ file cho 6 scene DEV, dưới `../Rebuild_3DScene_OccuSG/artifacts/habitat_data/.../hm3d/val/`. Vùng của mỗi
     phòng GT = các đỉnh semantic mesh thuộc object có cùng region_id, chiếu xuống mặt sàn.

## 6. Các bước

| Bước | Nội dung | Kiểm chứng |
|---|---|---|
| S1 | Room segmentation incremental theo mục 5: port HOV-SG, bake-off với Rebuild M4/M5 và Hydra, room node, gắn frontier/vật vào room | Unit test; **cổng A** (chất lượng theo thời gian, ngân sách ms, ổn định ID); ảnh debug 3 tập |
| S2 | Loại phòng theo view (SigLIP) và belief room | Offline: so với nhãn region GT của HM3D (chỉ evaluator) |
| S3 | KB v1 + reasoner (luật 1–3) + dấu vết | Unit test các luật |
| S4 | Tích hợp chi phí frontier; chạy DEV167 (b), (c) và bản room → lân cận | Cổng so với B3 chốt; **cổng B** cho module room |
| S5 | Held-out và TEST180 cho bản chốt B4 | Báo cáo cuối |
