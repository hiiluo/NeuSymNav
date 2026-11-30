# Nhật ký B4-nssearch (lớp tìm kiếm neuro-symbolic, paper mode)

- Thiết kế: [b4-nssearch-design.md](../b4-nssearch-design.md).
- Nền: B3-semsearch bản chốt (v5). Chưa commit; chờ bàn với teammate.

## 22/11/2026 — S1: room segmentation incremental, cổng A

### Thành phần

| Thành phần | File |
|---|---|
| Phân vùng incremental (port HOV-SG, MIT, numpy/scipy) | `src/neusymnav/objectnav/paper/b4/rooms.py` |
| GT phòng HM3D (chỉ evaluator): sàn, thảm, mat theo region_id trong `semantic.glb`/`semantic.txt` | `tools/objectnav/b4/room_gt.py` |
| Cổng A trên evidence đã lưu (depth thưa 24×32) | `tools/objectnav/b4/room_gate_a.py` |
| Cổng A với depth đầy đủ (replay pose trong Habitat, evaluator) | `tools/objectnav/b4/replay_rooms.py` |
| Test (hai phòng có cửa, ID giữ khi bản đồ lớn dần, bỏ điểm của tầng khác) | `tests/test_objectnav_b4_rooms.py` (4 passed) |
| Kết quả | `runs/objectnav/b4-rooms/gate-a/*.json` |

### Các điều chỉnh so với HOV-SG

Mỗi điều chỉnh là một tham số trong `RoomSegConfig`, và có lý do đo được:

1. **Ngưỡng tường.** HOV-SG dùng "0,25 × max của histogram". Khi bản đồ tích luỹ dần, max tăng theo số lần nhìn lại, nên
   gần hết tường bị loại: chỉ còn 292 ô tường ở `TEEsavR23oF/2`, và cổng A cho tỉ lệ gộp 0,77 (6 tập).
   Đổi sang "ô có ≥ 2 điểm trong dải tường" thì tỉ lệ gộp còn 0,16 trên 12 tập (với ngưỡng 1 là 0,19, với 3 là 0,18).
2. **Phân vùng ở 0,10 m** (cộng dồn 2×2 ô). Ở 0,05 m mất 56 ms mỗi lần cập nhật, vượt ngân sách.
3. **Mọi kernel tính theo mét**, đúng kích thước HOV-SG ở 0,05 m. Nếu giữ số ô, bộ lọc mờ ngang 11 ô dài gấp đôi và nối
   hai phòng qua tường (test hai phòng thất bại trước khi sửa).
4. **Morphology vuông tách được** (max/min filter). Bằng đúng 3 lần closing 5×5, nhưng nhanh hơn.
5. **Ghép ID** bằng bảng tần suất. Trước đó lời gọi `np.unique(axis=0)` chiếm phần lớn thời gian.

### GT

- Bản đầu chỉ lấy object "floor". Ở `k1cupFYWXJ6`, sàn được gán nhãn "carpet" hoặc "mat", nên thiếu nhiều mảng.
- Bản 2 (`gtv2`) gồm cả floor, carpet, rug và các loại mat. Cache cũ đã xoá và dựng lại cho 6 scene DEV.

### Kết quả cổng A trên evidence (depth thưa 24×32 mỗi frame; 167 tập; cập nhật mỗi 5 frame; 6316 lần cập nhật)

| Phương án | Gộp (≤ 0,20) | Cắt vụn (≤ 1,5) | Ổn định ID (≥ 0,80) | Phủ | ms trung vị / p95 (≤ 20 / 50) |
|---|---|---|---|---|---|
| HOV-SG incremental (kernel theo mét) | **0,321** | 1,265 | 0,984 | 0,785 | 13,7 / 28,7 |
| Mốc "1 vùng" | 1,000 | 1,000 | 1,000 | 1,000 | 5,1 / 8,4 |
| Hydra (kết quả cũ, [human-regions](../../results/hydra-human-regions-2026-11-07.md)) | 100 % cặp bathroom × hallway bị gộp | — | — | — | khoảng 2600 |

- **Gộp theo scene:** TEEsavR23oF 0,20; LT9Jq6dN3Ea 0,26; wcojb4TFT35 0,33; qyAac8rV8Zk 0,50; bCPU9suPUw9 0,50; k1cupFYWXJ6 1,00.
- **Đánh giá:** đạt cắt vụn, ổn định ID và thời gian; hơn hẳn cả hai mốc so sánh. **Trượt ngưỡng gộp** (0,32 so với 0,20).
- Đây **chưa phải phán quyết**, vì dữ liệu đầu vào chỉ là depth 24×32 lưu trong evidence. Policy thật sẽ có depth 480×640.
  Phán quyết theo cổng A lấy từ `replay_rooms.py` (depth đầy đủ, stride 4), chạy khi có chỗ GPU trống (tối đa 2 sim).
  Nếu vẫn trượt ngưỡng gộp thì làm theo luật đã chốt: thử Rebuild M4/M5, rồi tìm module khác hoặc bỏ.
- Ngân sách: thêm điểm 0,28 ms mỗi frame; phân vùng mỗi 5 frame khoảng 14 ms. Tổng cộng chưa tới 1 % wall time của episode.

### 22/11 15:45 — Cổng A: phán quyết cho ba module có sẵn

**HOV-SG incremental, depth đầy đủ** (`replay_rooms.py`: replay Habitat, stride 4; 167 tập; 6316 lần cập nhật):

| Gộp | Cắt vụn | Ổn định ID | Phủ | ms trung vị / p95 |
|---|---|---|---|---|
| **0,317** (trượt, ngưỡng ≤ 0,20) | 1,205 | 0,981 | 0,72 | 13,3 / 28,2 |

- Depth dày hầu như không đổi tỉ lệ gộp (thưa 0,321, dày 0,317). Lỗi nằm ở thuật toán, không phải ở dữ liệu.
- Phân theo kiểu tiếp giáp trong GT (`merge_breakdown.py`, trên evidence):
  - hai phòng cách nhau bởi tường: gộp 0,229;
  - nối qua cửa (biên chung ≤ 1,5 m): 0,357;
  - nối thông (biên chung > 1,5 m): 0,812.
  - Bỏ hẳn các cặp nối thông thì vẫn còn 0,278, tức vẫn trượt.

**DuDe** (`replay_navmaps.py` dựng lại obstacle map của policy với depth đầy đủ, rồi `dude_gate_a.py` chạy backend; 9–12 tập DEV60):

| Backend | Gộp | Cắt vụn | Phủ | Cập nhật bị loại | ms trung vị / p95 |
|---|---|---|---|---|---|
| Rebuild M4/M5 (worker pin) | 0,235 | 1,718 | 0,284 | **216/275** | 0,17 / **2445** |
| DuDe của NeuSymNav (`regions/backend.py`) | 0,119 | 1,624 | 0,264 | **320/392** | **227** / **2979** |

- Rebuild: worker native hỏng vì lỗi assert của OpenCV (`shapedescr.cpp:315 npoints >= 0`) rồi kẹt ở trạng thái lỗi.
  Không được sửa source của Rebuild (repo chỉ đọc).
- DuDe của NeuSymNav: polygon bị guard từ chối ("must be simple and nonzero"). Mỗi lần chạy mất 0,2–3 s, gấp 10–100 lần ngân sách.
- Tỉ lệ gộp 0,119 trông đạt, nhưng chỉ tính trên khoảng 26 % ô được gán phòng. Cắt vụn trượt, và thời gian trượt nặng.

**Kết luận theo luật đã chốt:** cả ba module có sẵn (HOV-SG, Rebuild M4/M5, DuDe của NeuSymNav) đều **trượt cổng A**; Hydra
đã trượt từ trước. Bước tiếp theo theo luật là tìm module mới hoặc bỏ room segmentation.

### 22/11 17:30 — Đổi hướng (người dùng): bỏ qua cổng A, đưa HOV-SG vào policy; giữ/bỏ theo cổng B

- **Lý do:** độ đúng của phân vùng chỉ là phép đo gián tiếp. Module được giữ nếu giúp tìm vật. HOV-SG là ứng viên tốt nhất
  trong số các module có sẵn: 13 ms, ID ổn định 98 %, gộp 32 %. Rebuild M4/M5 và DuDe hỏng ở mức kỹ thuật.
  Voronoi đã viết xong (`method='voronoi'`, 2 test) nhưng chưa chấm; tạm dừng.
- **Tiêu chí giữ (người dùng, 22/11, chốt trước khi chạy):** trên DEV167 so với v5, SPL tăng ≥ 0,01 và SR net ≥ −2. Sau đó
  phải lặp lại trên held-out.

### 22/11 17:30 — B4 v1: lớp 3DSG nhẹ trên nền B3 v5 (đã cài, chưa chạy)

| Thành phần | File |
|---|---|
| KB v1: L(mục tiêu, loại phòng) cho 6 mục tiêu × 8 loại phòng, recall cho bằng chứng âm. Viết tay trước mọi lần chạy B4 | `configs/objectnav/kb/nssearch-kb-v1.json` |
| Scene graph: room node từ HOV-SG; belief loại phòng cộng dồn trên lưới 0,2 m (bền khi phân vùng lại); số view không thấy mục tiêu; ba luật suy diễn; dấu vết | `src/neusymnav/objectnav/paper/b4/graph.py` |
| Policy B4 = B3 + `−weight_m · rel(utility)` trong điểm frontier | `src/neusymnav/objectnav/paper/b4/policy.py` |
| B3 (hành vi không đổi): lưu embedding `_last_feat`, tách `_frontier_scores`, factory nhận class | `src/neusymnav/objectnav/paper/b3/policy.py` |
| Đăng ký policy `b4` | `tools/objectnav/run_paper_episodes.py` |
| Prompt loại phòng (28 → 36 text embedding, các dòng cũ giữ nguyên) | `tools/objectnav/b3/export_texts.py` (đọc `nssearch.kb`) |
| Config v1 = v5 + `nssearch {weight_m 4, every 5, depth_stride 4, temperature 0.01, min_spread 0.02}` | `configs/objectnav/paper-b4-v1.json` |
| Test: KB, belief → frontier vào phòng tắm, bằng chứng âm, validate config, policy chạy trọn trong phòng giả | `tests/test_objectnav_b4.py` (5 passed) |

- `weight_m` = 4 m, bằng trọng số value map, chọn trước khi chạy. Không chỉnh theo DEV trước lần chạy đầu.
- **Xếp hàng:** khi `paper-b3-v5-holdout180` xong thì chạy smoke 6 tập (mỗi mục tiêu một tập), rồi `paper-b4-v1-dev60` và
  `paper-b4-v1-devx107`. Cổng so với v5 và so với B0 được tính tự động.

### 23/11 09:50 — B4 v1 DEV167: TRƯỢT cổng giữ; chẩn đoán
- **Chạy:** smoke 6 tập (4/6, bằng v5; chi phí phân vùng khoảng 0,3 s và thêm điểm khoảng 1 s cho mỗi tập 130 bước),
  rồi `paper-b4-v1-dev60` và `paper-b4-v1-devx107`, exit 0.
- **So với v5:** SR 113 → **110**, SPL 0,273 → **0,268**, wins 10, losses 13, net −3. **Trượt** cả hai điều kiện
  (SPL +0,01 và net ≥ −2).
- **So với B0:** 93 → 110, net +17 (phần lớn là phần v5 mang theo).
- **Chẩn đoán** (dấu vết `nssearch.trace`, 2473 lần chọn frontier):
  1. 60 % frontier rơi vào luật 'prior': không gắn được phòng vì frontier nằm ở mép vùng đã thấy, ngoài 0,5 m.
  2. Bằng chứng âm đếm theo **mỗi bước**. 12 lần quay đầu tập đã cộng 12 view cho cùng một phòng, nên trung vị
     P(phòng) = 0,021, trong khi prior = 0,286.
  3. Vì vậy 400/416 lần B4 đổi lựa chọn là "chọn frontier vùng chưa biết thay cho frontier trong phòng đã biết". Đây là
     luật "tránh mọi phòng đã thấy", không phải suy luận theo loại phòng.
  4. Ở 100 tập cả hai cùng thành công, số bước gần như bằng nhau (trung vị 77 so với 76).
- **Quyết định:** đây là lỗi cài đặt luật, không phải bằng chứng rằng ý tưởng sai. Sửa thành v2:
  - bằng chứng âm chỉ tăng khi ô được nhìn từ một vị trí robot mới (lưới 0,5 m);
  - gắn frontier vào phòng gần nhất trong 1,5 m.
  KB, trọng số và nhiệt độ giữ nguyên.

### 23/11 14:50 — B4 v2 DEV167: TRƯỢT; v3 bỏ bằng chứng âm
- **Kết quả v2** (`paper-b4-v2-dev60` + `-devx107`, exit 0):
  - so với v5: SR 113 → **107**, SPL 0,273 → 0,269, wins 6, losses 12, net −6, **trượt**;
  - so với v1: 110 → 107, net −3.
- **Dấu vết:** hai bản sửa có tác dụng. Frontier gắn được phòng 64 % (trước 40 %); P(phòng) trung vị 0,10 (trước 0,021).
  Nhưng 304 lần đổi lựa chọn vẫn chủ yếu là "rời phòng đã biết để vào vùng chưa biết":
  - bed: rời living_room 48 lần;
  - tv: rời living_room 29 lần;
  - sofa: rời hallway 24 lần;
  - …
- **Nguyên nhân gốc (thiết kế):** phòng đã biết luôn bị bằng chứng âm trừ điểm, còn vùng chưa biết giữ nguyên prior của KB.
  Phép so sánh nghiêng hẳn một phía. Khám phá theo frontier vốn đã loại phần không gian đã tìm, nên bằng chứng âm vừa thừa
  vừa gây lệch.
- **v3** (`configs/objectnav/paper-b4-v3.json`): `negative_evidence: false`, giữ hai bản sửa của v2. Frontier chỉ được xếp
  theo P(mục tiêu | loại phòng nó mở ra) so với prior của KB.
  - Test: 8 passed, gồm `test_v3_without_negative_evidence_*`.
  - Đang chạy DEV167.
- **Giới hạn số vòng:** đây là vòng thứ ba trên DEV. Nếu v3 vẫn trượt cổng (SPL +0,01 và net ≥ −2 so với v5), lớp phòng sẽ
  không đưa vào bản chốt. Khi đó B4 chỉ giữ scene graph ở chế độ ghi nhận và giải thích (`weight_m` 0), không ảnh hưởng
  quyết định.

### 23/11 19:30 — B4 v3 DEV167: TRƯỢT. **Kết luận: lớp phòng không vào bản chốt**
- **Kết quả v3** (`paper-b4-v3-dev60` + `-devx107`, exit 0):
  - so với v5: SR 113 → **107**, SPL 0,273 → **0,261**, wins 5, losses 11, net −6, **trượt**;
  - so với v2: 107 → 107.
- **v3 suy luận đúng ý đồ.** Trong 259 lần đổi lựa chọn:
  - room → room: 123 lần, ví dụ toilet: bathroom thay cho living_room 51 lần;
  - vùng chưa biết → room: 113 lần;
  - room → vùng chưa biết: 23 lần.
  Nhưng ở 85 tập có ít nhất một lựa chọn khác v5, số tập thành công giảm từ 54 (v5) xuống 48.
- **Tổng kết ba vòng** (v1 −3, v2 −6, v3 −6; SPL không lần nào tăng):
  - Trên nền v5, nơi value map đã mang tín hiệu ngữ nghĩa theo từng ô (held-out: +4 SR, +0,024 SPL), lớp phòng HOV-SG +
    loại phòng SigLIP + KB **không cải thiện** việc chọn frontier trên DEV167.
  - **Lưu ý về độ công bằng:** v5 được tinh chỉnh trên chính DEV167, nên trên tập này mọi thay đổi chuỗi frontier đều
    chịu bất lợi. Chưa loại trừ khả năng lớp phòng trung tính trên held-out. Tuy vậy, theo luật đã chốt thì dừng ở đây.
- **Quyết định (mốc ngày 4):**
  - Bản chốt là **B3 v5** (PR #7).
  - Code B4 được giữ để ghi nhận và giải thích (`weight_m` 0 thì scene graph vẫn dựng và ghi dấu vết mà không ảnh hưởng
    quyết định). Không đưa vào PR cho tới khi có hướng mới.
- **Hướng có thể thử sau chiến dịch** (chưa làm):
  - đưa vật vào belief loại phòng;
  - dùng lớp phòng để chọn thứ tự thăm phòng (kiểu TSP như ApexNav) thay cho cộng điểm vào từng frontier;
  - đánh giá trên held-out thay cho DEV.

### 23–24/11 — B4 v4: 3DSG đầy đủ (người dùng chọn đề xuất mới)
**Thành phần (đo riêng từng phần):**

| Thành phần | File |
|---|---|
| KB v2: P(vật \| loại phòng) cho 32 lớp, kề nhau giữa các loại phòng (8 × 8). Viết tay trước khi chạy | `configs/objectnav/kb/nssearch-kb-v2.json` |
| Graph đầy đủ: nút vật (mọi lớp detector, gộp theo nhãn và khoảng cách); loại phòng = SigLIP + log-LR của vật; cạnh phòng–phòng; utility = max(phòng này, phòng phía sau theo cạnh kề) × (1 + vật đi kèm); ngữ cảnh ứng viên | `src/neusymnav/objectnav/paper/b4/scene_graph.py` |
| Hook `_on_detection` trong B0 (không đổi hành vi) | `src/neusymnav/objectnav/paper/b0.py` |
| B4: `graph: full`, `verify: log`; ghi mọi frontier (path, điểm B3, u) | `src/neusymnav/objectnav/paper/b4/policy.py` |
| Phân tích shadow (evaluator-side) | `tools/objectnav/b4/shadow_analysis.py` |
| Test: loại phòng từ vật, cạnh kề + "phía sau", ngữ cảnh ứng viên, shadow giữ nguyên lựa chọn v5 | `tests/test_objectnav_b4.py` (12 passed) |

**Shadow DEV167** (`paper-b4-v4-shadow-*`, `weight_m` 0): 113/167, wins 0, losses 0 so với v5. Graph không can thiệp,
đúng như mong đợi.

**Phân tích chọn frontier** (1913 lần chọn; phép đo một bước, theo khoảng cách Euclid tới goal gần nhất):

| | v5 chọn frontier gần goal nhất | Đổi lựa chọn | Gần hơn / xa hơn (> 0,5 m) | Khoảng cách trung bình |
|---|---|---|---|---|
| v5 | 26,5 % | — | — | 3,86 m |
| + graph, w = 2 | 27,4 % | 115 | 56 / 39 | 3,86 m |
| + graph, w = 4 | **28,6 %** | 234 | **132 / 65** | 3,81 m |
| + graph, w = 8 | 27,6 % | 362 | 189 / 120 | 3,79 m |
| argmax u | 28,3 % | — | — | **3,68 m** |

Graph có tín hiệu đúng hướng (khoảng 2:1 ở w = 4), nhưng yếu.

**Phân tích ngữ cảnh trước STOP** (136 lần dừng: 112 đúng, 12 sai vật):
- Không tách được dừng đúng và dừng sai: AUC của room support 0,49, của vật đi kèm 0,63. Các ca dừng sai đều hợp ngữ cảnh
  (sofa hoặc armchair ở phòng khách cạnh bàn trà; ghế cạnh bàn làm việc).
- Luật veto ở mọi ngưỡng đều chặn số dừng đúng ≥ số dừng sai. **Bỏ phần xác minh bằng ngữ cảnh.**

**B4 v4 tác động** (`configs/objectnav/paper-b4-v4.json`: `weight_m` 4, `verify` off) đang chạy DEV167.
- w = 4 được chọn từ shadow trên DEV, nên bắt buộc kiểm lại trên held-out.
- Sau đó chạy tiếp các mốc đã tạm dừng: v5 TEST180 (18/180) và rest473 (B0 14/473).

### 24/11 13:10 — B4 v4 DEV167: TRƯỢT. Không bản B4 nào được chọn
- **Kết quả** (`paper-b4-v4-dev60` + `-devx107`):
  - so với v5: SR 113 → **109**, SPL 0,273 → **0,262**, wins 4, losses 8, net −4, **trượt**;
  - so với B0: +16.
- Tín hiệu "gần goal hơn" trong phân tích một bước (132 lần gần hơn so với 65 lần xa hơn) không chuyển thành SR hay SPL
  ở cấp episode.
- **Tổng kết B4 trên DEV167, so với v5:**

| Bản | Nội dung | Net SR | SPL |
|---|---|---|---|
| v1 | Phòng + loại phòng (SigLIP) + bằng chứng âm | −3 | 0,268 |
| v2 | v1 + bằng chứng âm theo vị trí + gắn frontier 1,5 m | −6 | 0,269 |
| v3 | v2 bỏ bằng chứng âm | −6 | 0,261 |
| v4 | 3DSG đầy đủ (vật, loại phòng từ vật, cạnh kề, phía sau frontier), w = 4 | −4 | 0,262 |

  Mốc v5: 113/167, SPL 0,273.
- **Kết luận:** trên nền v5 (value map đã có), lớp 3DSG nhẹ không cải thiện SR hay SPL ở bốn biến thể. Không bản nào được
  chọn. Code giữ lại để ghi nhận và giải thích. Lưu ý về độ công bằng: v5 được tinh chỉnh trên DEV167.
