# L3 — Khám phá theo suy luận bố cục (LSP-symbolic): kế hoạch, 03/12/2026

Trạng thái: **kế hoạch**. Chưa code, chưa đo. Mọi cổng bên dưới được chốt **trước khi có số liệu**. Khi bắt đầu từng bước,
chép nguyên văn vào `journal/L3-sequential.md`.

## 0. Phạm vi

- **Chỉ L3** (LangMap mức phòng: "Find the <vật> in the <phòng>"), nền là `l3-nsadj-dev40` (find v2g + NS + RoomAdj8),
  SR 23/40, SPL 0,198.
- Chỉ đổi **cách chọn hướng khám phá**, chủ yếu trước khi vào phòng đích. **Không** đổi:
  - detector, label_ns, sửa 2 (noun);
  - xác nhận vật, in_room, settle, STOP;
  - tìm kiếm bên trong phòng đích.
- Ngoài phạm vi: L1/L2, MP3D, VLM runtime, huấn luyện, tải model/dữ liệu mới.
- Dữ liệu:
  - **dev40** (6 scene) để phát triển và quyết định;
  - **LangMap test205** (29 scene) chỉ chạy **một lần** cho báo cáo cuối, theo quy ước L3.
  - Tổng LangMap mức phòng chỉ có 245 tập (40 + 205), không có tập dev phụ ⇒ mọi lựa chọn tham số phải xong trên dev40
    trước khi chạm test205.
- Invariants (AGENTS.md):
  - GT phòng / vật / navmesh **chỉ** dùng ở công cụ evaluator offline;
  - đồ thị khởi đầu rỗng mỗi episode;
  - unknown khác free;
  - một owner cấp region ID, độc lập nhãn loại phòng;
  - một sim / GPU tại một thời điểm.

## 1. Vấn đề, theo số đo (`L3-spl-breakdown.md`)

- 23 tập thành công của nsadj: **73 % quãng đường là đi thừa**. 51 % phần thừa nằm trước khi vào phòng đích. Trần SPL nếu
  bỏ phần này: +0,27.
- Robot không đi sai hướng tổng thể. Nó **quét kỹ phòng trung chuyển** dù ảnh nhìn đã cho thấy đó không phải phòng yêu cầu
  (pT trung vị 0,02).
- Phát lại lựa chọn frontier:
  - lối ra thật có sẵn ở 98 % quyết định trung chuyển; nsadj chọn lối ra ở 58 %;
  - thưởng "rời phòng" kiểu runtime chỉ giảm regret 1–3 %;
  - **rời phòng hoàn hảo** cũng chỉ giảm 18–30 %.
  - ⇒ Phần còn lại là **chọn nhánh nào, và khi nào quay lui**.

## 2. Bài học từ các lần trước

| Lần | Ý tưởng | Kết quả | Bài học áp dụng |
|---|---|---|---|
| B4 v1–v4 (L1, 22–24/11) | utility = P(mục tiêu \| phòng phía sau) × (1 − phủ); 3DSG đầy đủ | trượt cả 4 (ròng −3 đến −6) | 60 % frontier không gắn được phòng; bằng chứng âm đếm theo bước; ở L1 phòng ít giá trị. Tín hiệu một bước đúng hướng (132:65) không thành SR |
| H3 v1 (L3, 01/12) | thưởng frontier theo phòng | ròng 0 | cùng lỗi gắn frontier |
| RoomAdj8 (L3, 02/12) | value map P(phòng đích) + kề phòng | **giữ** (nằm trong nsadj) | tín hiệu đúng nhưng mờ, chỉ một bước |
| Stay (L3, 02/12) | A ⇒ ở lại, R ⇒ thưởng rời phòng | ròng −1, bỏ | phần trước khi vào T giống hệt nsadj ở 18/21 tập: luật hầu như không đổi đường |

Rút ra ba điều:

- Cả bốn lần đều là **thưởng một bước**. Không lần nào có **xác suất cả nhánh** hay **chi phí quay lui**.
- Phải gắn frontier vào **lối thông / nhánh**, không gắn vào phòng gần nhất.
- Phải đo **trần nhiều bước** trước khi code, vì proxy một bước đã từng đánh lừa (B4 v4).

## 3. Thiết kế

### 3.1 Cấu trúc: đồ thị phòng–lối thông–nhánh (một lát 3DSG, runtime)

- **Phòng:** `IncrementalRooms` S1k3 hiện có (HOV-SG port), kèm belief loại phòng NS: v3 trên vật cộng SigLIP view (đã có).
- **Lối thông (portal) p:** đoạn biên giữa một phòng đã phân đoạn và (a) phòng khác hoặc (b) vùng free/unknown ngoài mọi
  phòng, tại chỗ hẹp (bề rộng free ≤ w_p). Lấy từ ranh giới phân đoạn, không cần detector cửa: S2 cho thấy 91/106 cửa
  detector nằm trên ô tường.
- **Nhánh b:** một nơi còn có thể chứa phòng đích. Có hai loại:
  - **nhánh mở:** cụm frontier mà đường đi ngắn nhất từ phòng "hub" phải qua cùng lối thông p. Gắn bằng cách lần đường trên
    DistanceField của planner (nút cuối cùng trên đường là lối thông), không dùng khoảng cách tới phòng;
  - **nhánh đã biết:** phòng đã thấy một phần có belief thuộc loại yêu cầu và độ phủ < 1. Nhờ đó "quay lại phòng đích đã
    lướt qua" nằm trong cùng một khung.
- Danh sách nhánh là **toàn cục**: nhánh mở ở các phòng đã đi qua vẫn được giữ. Nhờ vậy quay lui là một lựa chọn bình
  thường.

### 3.2 Đại lượng của mỗi nhánh

LangMap đảm bảo phòng đích tồn tại, nên chuẩn hóa P_S trên mọi nhánh còn mở là hợp lệ.

- **Diện tích chưa biết A_b:** ô unknown nối với nhánh b. Giới hạn bởi biên nhà ước theo các điểm tường xa nhất đã thấy,
  cộng biên an toàn. Đây là đại lượng khó nhất (rủi ro R1).
- **Hệ số bố cục ψ_b(t)**, với t là loại phòng yêu cầu:
  - prior kề: KB v2 `adjacency` (viết tay 22/11, a priori), lan qua chuỗi phòng. Ví dụ hành lang → phòng ngủ cho trọng số
    cao; nhánh sau một hành lang nhận tổng có trọng số giảm dần theo số bước kề;
  - bằng chứng xuyên lối thông: trung bình pT của các view SigLIP **hướng qua p** (tia giữa ảnh cắt p, độ sâu vượt p).
    v1 dùng embedding cả khung sẵn có, không render lại;
  - vật đã thấy phía sau p: log-LR theo `object_room` của KB;
  - loại trừ: loại phòng đóng (kitchen, office…) đã tìm thấy và khám phá đủ ở nhánh khác ⇒ giảm. bedroom / bathroom /
    hallway được phép có nhiều phòng.
- **P_S(b) = A_b^α · ψ_b / Σ_b' A_b'^α · ψ_b'**.
  - Nhánh đã biết: P_S ∝ P(loại yêu cầu | phòng) × (1 − phủ).
  - α cố định 1 (không chỉnh trên dev, rủi ro R2).
- **Chi phí:**
  - R_E(b) = d(robot, p) + κ · A_b + d(p, hub): khám phá hết rồi quay về;
  - R_S(b) = d(robot, p) + ½ κ · A_b;
  - κ = mét đường đi cho mỗi m² được phủ, đo **một lần** từ log nsadj dev40 (đường đi / diện tích khám phá) và chốt trước
    bước 2.
- **Cập nhật** mỗi lần phân đoạn lại (5 view) hoặc khi một phòng mới có quyết định NS. Bằng chứng âm cấp nhánh đến tự nhiên
  từ hai việc: A_b thu hẹp, và các phòng đã thấy trong nhánh bị loại. Không đếm theo bước (lỗi B4 v1).

### 3.3 Quyết định: chi phí kỳ vọng có quay lui (Stein, Bradley & Roy, CoRL 2018 — LSP)

  Q(b₁, b₂, …) = d(robot, b₁) + P_S(b₁)·R_S(b₁) + (1 − P_S(b₁))·[R_E(b₁) + Q(b₂, …)]

- Chọn thứ tự nhánh có Q nhỏ nhất. Nếu ≤ 6 nhánh thì duyệt mọi hoán vị; nếu nhiều hơn thì sắp theo P_S / chi phí thử.
- Chỉ dùng **nhánh đầu tiên** của thứ tự, cho tới lần lập kế hoạch sau.
- **Thực thi:** frontier score hiện tại (B3 + RoomAdj8) **giữ nguyên bên trong nhánh**, thêm thưởng W cho frontier thuộc
  nhánh được chọn. Cơ chế giống room_pull, chỉ thêm một số hạng.
- **Cam kết:** chỉ đổi nhánh khi Q mới < Q của nhánh hiện tại − m. Chi phí quay về đã nằm trong Q nên robot không dao động
  vô cớ.
- **Khi robot ở trong phòng NS = A thuộc loại yêu cầu:** không áp thưởng. Find hiện tại xử lý như cũ.
- **Giải thích được:** mỗi lần lập kế hoạch ghi dấu vết (các nhánh, A_b, ψ_b, P_S, R_E, Q, nhánh chọn) để phân tích và đưa
  ví dụ định tính vào paper.

### 3.4 Không cần

- 3DSG đầy đủ (Hydra);
- VLM / LLM runtime;
- detector cửa;
- huấn luyện.

Dùng lại:

- `IncrementalRooms` S1k3;
- `RoomTypeV3` + ViewRooms (NS);
- KB v2;
- obstacle map, frontier, DistanceField của paper mode.

Mở rộng sau phạm vi này: sinh KB bằng LLM offline cho MP3D; crop xuyên lối thông (cần render lại RGB, tức GPU).

## 4. Hợp đồng và file

- **Không có đầu vào runtime mới.** Chỉ dùng RGB-D, pose, câu lệnh (tên phòng), như nsadj.
- Khóa cấu hình mới, tùy chọn, mặc định tắt: `find.scope.layout`, với `{weight_m, margin_m, alpha, kappa, max_branches}`.
  Đây là thay đổi schema config của find, **báo người dùng** khi cài (AGENTS: shared contract).
- File:
  - mới: `src/neusymnav/objectnav/l3/layout_plan.py` (nhánh, đại lượng, Q);
  - hook trong `skill/find.py::_frontier_scores`, cạnh room_pull;
  - test: `tests/test_l3_layout_plan.py`;
  - công cụ offline: `tools/objectnav/l3/layout_ceiling.py`, `tools/objectnav/l3/layout_replay.py`.

## 5. Các bước và cổng (chốt trước)

| Bước | Nội dung | Loại | Cổng / tiêu chí |
|---|---|---|---|
| **L0** | Chốt κ từ log nsadj dev40; công cụ GT evaluator: đồ thị phòng GT (region kề nhau qua navmesh) và "phòng đích nằm sau nhánh b" | offline | — (chỉ đo, ghi số) |
| **L1 — trần nhiều bước** | Mô phỏng vĩ mô trên đồ thị phòng GT của dev40 (không render): robot đi giữa các phòng theo geodesic, "quét" một phòng tốn κ·diện tích. So 3 chiến lược tới khi vào phòng đích: (a) **gần nhất trước** (xấp xỉ hành vi hiện tại); (b) **LSP với P_S oracle** (GT); (c) **LSP với P_S chỉ từ KB + diện tích** (không bằng chứng nhìn). | offline | **Dừng cả hướng nếu (b) giảm quãng đường tới T < 25 % so với (a).** Đồng thời kiểm (a) có khớp nsadj thật không (tương quan quãng đường trước khi vào T theo tập, Spearman ≥ 0,5); nếu không khớp thì mô phỏng không đáng tin, báo người dùng trước khi đi tiếp |
| **L2 — trích nhánh** | Replay (Ctx của explore_replay) trên evidence nsadj: trích lối thông và nhánh từ bản đồ dở dang tại mỗi quyết định | offline | Nhánh mở được gắn đúng phòng GT kề (frontier của nhánh nằm sau đúng lối ra GT) **≥ 80 %** quyết định trung chuyển (so với 69 % của cách gắn theo phòng hiện nay) |
| **L3 — hiệu chỉnh P_S** | Tại mỗi quyết định, P_S(b) ước lượng so với nhãn GT "phòng đích nằm sau b" | offline | AUC ≥ **0,70** **và** Brier tốt hơn P_S chỉ theo diện tích. Báo thêm ablation: bỏ bằng chứng nhìn / bỏ KB / bỏ loại trừ (mô tả, không chọn) |
| **L4 — proxy quyết định** | Replay: nhánh LSP-symbolic chọn so với nhánh tốt nhất GT; regret một bước và **regret nhánh** (khoảng cách tới T của nhánh chọn) | offline | Regret nhánh giảm **≥ 20 %** so với nsadj ở quyết định trung chuyển **và** kéo robot rời phòng đích sai **≤ 2 %** quyết định trong T. W, m chọn từ **tối đa 2 × 2 giá trị** {W 4, 8} × {m 1, 3}, ghi trước |
| **L5 — cài đặt** | `layout_plan.py` + hook + test; kiểm khớp: module runtime chạy trên evidence cho đúng lựa chọn của replay L4 | code | test pass; khớp ≥ 95 % lựa chọn |
| **L6 — sim dev40** | Một lượt `l3-layout-dev40` = nsadj + layout (config chốt ở L4), so cặp với nsadj; sau hàng đợi hiện tại | sim | **Giữ nếu:** SPL ≥ nsadj + **0,02** **và** SR ròng ≥ **0** **và** phần thừa trước khi vào T (spl_breakdown, các tập cùng thành công) giảm ≥ 20 %. Kiểm hợp lệ: thay đổi chỉ bắt đầu từ lần lập kế hoạch đầu tiên khác lựa chọn của nsadj (vị trí trùng tới đó) |
| **L7 — test205** | Một lần, bản chốt cuối của L3 (gộp các module đã giữ), so nsadj trên test205 | sim | Báo cáo, không chỉnh. Kèm ablation cho paper (oracle P_S, không bằng chứng nhìn, một bước = B4-style) nếu ngân sách giờ máy cho phép |

Luật dừng:

- Trượt L1 ⇒ ghi lại và dừng hướng này.
- Trượt L2 / L3 ⇒ sửa **một lần** (đăng ký lại), trượt tiếp thì dừng.
- Trượt L6 ⇒ không giữ; code giữ lại, tắt mặc định.

## 6. Lịch và tài nguyên

- **L0–L4 offline, CPU, chạy được ngay** song song hàng đợi sim (val833 → DEV167 26l → dev40 noun), với `nice`.
  L1 dùng navmesh bằng sim không cảm biến như bộ chấm, không render.
- L5 code: khoảng 1 ngày sau khi qua L4.
- L6: khoảng 1,5–2 giờ sim, sau dev40 noun (sớm nhất trưa 05/12).
- L7: test205, khoảng 8–10 giờ, chạy nền, resume được; chỉ khi L3 đã chốt toàn bộ.

## 7. Rủi ro

| | Rủi ro | Giảm thiểu |
|---|---|---|
| R1 | A_b (diện tích chưa biết sau nhánh) sai nhiều ở bản đồ dở dang | L3 có ablation "chỉ diện tích"; nếu A_b là nguồn lỗi chính thì thay bằng số frontier / độ dài biên |
| R2 | Tham số (α, κ, W, m) chọn trên dev40 nhỏ ⇒ lạc quan | α cố định; κ đo một lần; W, m tối đa 4 tổ hợp, ghi trước; test205 chạy một lần |
| R3 | Nhà mở ("Tie: Kitchen & Living room") không có lối thông rõ | Nhánh đã biết xử lý phòng mở; báo cáo kết quả theo nhóm nhà mở / nhà kín |
| R4 | Nhiều tầng: cầu thang là lối thông đặc biệt, A_b tầng khác không biết | v1: cầu thang là nhánh mở với A_b = trung vị diện tích một tầng đã thấy; báo cáo riêng tập nhiều tầng |
| R5 | Proxy offline đúng hướng nhưng không thành kết quả sim (như B4 v4) | L1 đo trần nhiều bước, không chỉ một bước; L6 có tiêu chí phần thừa trước khi vào T để biết cơ chế có thật sự chạy |
| R6 | dev40 dao động ±3 tập SR | Tiêu chí chính là SPL và phần thừa; SR chỉ yêu cầu không xấu đi |

## 8. Đóng góp cho paper (nếu qua)

- Khám phá neuro-symbolic **zero-shot**: neural (SigLIP, detector) cho quan sát; symbolic (đồ thị phòng–lối thông, KB bố
  cục, chi phí kỳ vọng có quay lui kiểu LSP) cho quyết định. Không học P_S như LSP gốc.
- Ablation rõ ràng: một bước (B4-style) so với nhiều bước; có và không có bằng chứng nhìn; P_S oracle (trần).
- Mỗi quyết định có dấu vết giải thích được.

## 9. Kết quả

### L0 (03/12)

κ = 0,362 m đường đi / m² khám phá (tổng 40 tập nsadj dev40).

Đồ thị phòng GT: TEE 13 region / 11 cạnh; wcojb 17 / 15; qy 14 / 10; bCPU 15 / 11; LT9 33 / 29. k1cup chỉ có 9 / 1, mesh
hỏng như đã biết.

### L1: trần nhiều bước (03/12, đăng ký trước)

Công cụ `tools/objectnav/l3/layout_ceiling.py` → `runs/objectnav/l3-layout/L1_CEILING.{txt,jsonl}`.

- Mô phỏng 36 tập. Bỏ 4 tập LT9 có T ở tầng khác: đồ thị chỉ nối phòng cùng tầng.
- Quãng đường tới lúc vào phòng đích, tính trên **29 tập** mà nsadj thật có vào T:

| Chiến lược | Trung bình (m) | so với (a) mô hình | so với **nsadj thật** (16,78 m) | Tập tốt hơn / xấu hơn nsadj thật |
|---|---|---|---|---|
| (a) gần nhất trước, quét mọi phòng | 30,44 | — | +81 % | 2 / 24 |
| (e) gần nhất trước, chỉ quét phòng đúng loại | 20,33 | | +21 % | 9 / 16 |
| **(c) LSP-symbolic (KB + diện tích)** | **12,38** | | **−26 %** | 16 / 7 |
| (d) (c) + nhìn qua cửa hoàn hảo | 11,34 | | −32 % | 16 / 6 |
| (b) oracle | 9,67 | | −42 % | 17 / 3 |

Áp luật đăng ký:

- **Cổng L1 ĐẠT.** (b) giảm 68 % so với (a), trên tổng 36 tập; ngưỡng ≥ 25 %.
- **Độ tin cậy đạt.** Spearman giữa (a) và quãng đường thật của nsadj là 0,74, ngưỡng ≥ 0,5.

Đọc kết quả (mô tả, không cổng):

1. Mô hình (a) bi quan về mức tuyệt đối: 30 m so với 17 m thật. nsadj thực tế đã tốt hơn "gần nhất trước" nhờ value map
   RoomAdj8 và việc không quét kín phòng. Vì vậy dùng **nsadj thật làm mốc**, không dùng (a).
2. So với nsadj thật, LSP-symbolic chỉ dùng KB + diện tích giảm khoảng **26 %** quãng đường trước khi vào T. Thêm nhìn qua
   cửa: 32 %. Trần: 42 %.
3. Ước SPL thô (chỉ cắt quãng pre-entry của 23 tập thành công, không mô phỏng lại): dev40 0,200 → **0,247** (c),
   0,262 (d), 0,285 (b).
4. Ba tập (c) **tệ hơn** (e), cùng một nguyên nhân: prior KB chọn sai nhánh.
   - TEE room_18 (bathroom), qy room_22 (bathroom): bathroom trong KB "thường cạnh hành lang / phòng ngủ", nhưng ở đây
     nằm nhánh khác.
   - wcojb room_2.
   - Nhìn qua cửa (d) sửa được 2/3. Đây là lý do bằng chứng nhìn cần có trong P_S.
5. Giả định lạc quan, cần L2 / L3 kiểm:
   - biết topo GT, tức biết diện tích sau mỗi nhánh;
   - đi giữa các điểm đại diện;
   - nhận loại phòng đúng ngay khi vào.
   Mức thực tế sẽ thấp hơn 26 %.

### L2: trích nhánh (03/12, đăng ký trước) — **TRƯỢT**

Công cụ `tools/objectnav/l3/layout_branches.py` → `runs/objectnav/l3-layout/L2_BRANCHES.{txt,jsonl}`. Có 321 quyết định
trung chuyển có lối ra GT; 5 quyết định không có lối ra GT nên bị bỏ.

| Cách | Quyết định đúng (cả 3 ≥ 0,8) | recall | precision | độ thuần | Có ≥ 1 frontier đánh dấu là lối ra GT |
|---|---|---|---|---|---|
| OLD (room_of frontier, như Stay) | 0,031 | 0,48 | 0,62 | 0,57 | 0,71 |
| BN (chỗ hẹp trên đường) | 0,072 | 0,54 | 0,63 | 0,64 | 0,79 |
| RC (đường ra khỏi phòng HOV-SG) | 0,050 | 0,61 | 0,71 | 0,67 | 0,85 |
| **BN+RC** | **0,106** | 0,79 | 0,76 | 0,68 | **0,94** |

**Áp luật: TRƯỢT** (0,106 < 0,80).

Chẩn đoán (mô tả, sau khi đã thấy kết quả):

1. **Cách trích có tiến bộ thật** so với cách cũ: recall 0,48 → 0,79; "có frontier trúng lối ra" 0,71 → 0,94. Gộp theo
   frontier, precision là 0,78 và recall 0,82.
2. Thước đo đã đăng ký có hai chỗ sai định nghĩa, phát hiện khi soi:
   - **Độ thuần theo phòng ngay sau frontier mâu thuẫn với khái niệm nhánh.** Nhánh là cả vùng sau một lối thông, có thể
     gồm nhiều phòng (hành lang → các phòng ngủ), nên 303/643 nhánh mang > 1 nhãn là bình thường. Nhãn đúng phải là
     **lối ra GT đầu tiên trên đường đi** (phòng GT đầu tiên khác phòng robot), không phải phòng chứa frontier.
   - **171/372 "dương tính giả" có nhãn None.** Điểm phía sau rơi ra ngoài mọi region GT (cầu thang, vùng không nhãn),
     nên bị tính là "không phải lối ra". Đây là nhiễu nhãn GT, không phải lỗi runtime.
3. Tiêu chí "cả 3 ≥ 0,8 trong từng quyết định", với trung vị 6 frontier mỗi quyết định, rất khắt khe: chỉ sai một frontier
   là trượt. Chỉ số gộp theo frontier ổn định hơn.

**Lần sửa duy nhất được phép (đề xuất, CHƯA chạy, cần người dùng duyệt** vì đổi thước đo sau khi thấy kết quả):

- nhãn = lối ra GT đầu tiên trên đường planner robot → điểm phía sau frontier;
- bỏ frontier có nhãn None khỏi mẫu;
- cổng = precision **và** recall gộp ≥ 0,8, **và** độ thuần (theo lối ra GT đầu tiên) gộp ≥ 0,8;
- phương pháp giữ nguyên BN+RC, không chỉnh tham số.

Trượt lần này thì dừng hướng theo kế hoạch.

### L2 lần sửa duy nhất (03/12, người dùng duyệt) — **ĐẠT**

`runs/objectnav/l3-layout/L2_BRANCHES_FIX.txt`.

- Nhãn = lối ra GT đầu tiên trên đường đi; bỏ nhãn None. Còn 1 962 frontier, 643 nhánh. Phương pháp BN+RC không đổi.
- Kết quả gộp: **precision 0,853, recall 0,829, độ thuần 0,892**. Cả ba ≥ 0,8 ⇒ **cổng L2 ĐẠT**.
- Số của bước trước khi sửa chạy lại vẫn giữ nguyên, nên phần trích nhánh không đổi.

Lưu ý khi đọc:

- Thước đo được đổi **sau** khi thấy kết quả. Lý do đã ghi; người dùng đã duyệt. Đây là lần sửa duy nhất.
- Nhãn mới và cách RC cùng dựa trên đường đi của planner. Hai bên dùng phân đoạn khác nhau (GT so với HOV-SG runtime),
  nhưng chung đường đi nên có thể hơi ưu ái cách dựa trên đường đi.
- Bản đồ replay dựng từ depth thưa; runtime dày hơn.

### L3: hiệu chỉnh P_S (03/12, đăng ký trước) — **TRƯỢT**

Công cụ `tools/objectnav/l3/layout_ps.py` (đồ thị GT từ `gt_room_graph.py`) → `runs/objectnav/l3-layout/L3_PS.{txt,jsonl}`.
Có 314 quyết định và 650 nhánh được đánh dấu, 51 % là dương.

| Biến thể | AUC gộp | Brier | top-1 (172 quyết định) |
|---|---|---|---|
| **đầy đủ** (diện tích × KB × nhìn × vật) | **0,564** | 0,2615 | 0,645 |
| chỉ diện tích | 0,545 | 0,2359 | 0,581 |
| bỏ nhìn | 0,582 | 0,2388 | 0,634 |
| bỏ KB | 0,545 | 0,3097 | 0,645 |
| bỏ vật | 0,538 | 0,2411 | 0,605 |

**Áp luật: TRƯỢT.** AUC 0,564 < 0,70, và Brier của bản đầy đủ còn kém bản chỉ diện tích.

Chẩn đoán (mô tả):

1. **Gần như ngang ngẫu nhiên.** Top-1 ngẫu nhiên là 0,620. Trên 121 quyết định có cả nhánh dương lẫn âm: bản đầy đủ 0,496,
   ngẫu nhiên 0,460.
2. Từng nguồn bằng chứng, trên các quyết định có nhãn lẫn:
   - **Ảnh nhìn cả khung** gần như vô ích, kém cả ngẫu nhiên: AUC trong quyết định 0,458, top-1 0,438. View hướng về lối
     thông chủ yếu chứa phòng hiện tại.
   - **Diện tích chưa biết còn gây hại**: top-1 0,405. Nhánh có nhiều vùng chưa biết không phải nhánh đúng. Trong L1, đại
     lượng này lấy từ topo GT, ở đây ước từ bản đồ dở dang.
   - **KB kề phòng** như nhau cho mọi nhánh mở của một quyết định, nên không phân biệt được các nhánh mở.
   - **Vật thấy phía sau lối thông** là nguồn duy nhất có tín hiệu: top-1 0,661 trên quyết định có nhãn lẫn. Nhưng chỉ
     57 % nhánh có vật.
3. Nhãn yếu: 30 % quyết định có **mọi** nhánh đều dương, vì nhà có vòng nên đi đường nào cũng tới được T.
4. Hệ quả cho L1: mức −26 % ở L1 giả định biết topo/diện tích GT. Với P_S runtime như hiện tại, mức đó **không đạt được**.

**Lần sửa duy nhất được phép (đề xuất, CHƯA chạy, cần người dùng duyệt):**

- Bằng chứng nhìn **xuyên lối thông** thật: SigLIP trên phần ảnh có độ sâu vượt điểm lối thông. Cần render lại RGB của các
  bước có lối thông trong khung nhìn, tức là tác vụ GPU, phải chờ hàng đợi hiện tại.
- Bỏ diện tích khỏi tích, chỉ giữ làm tiêu chí phá hòa.
- Giữ vật và KB, KB lan theo loại phòng thấy qua lối thông.
- Nhãn không đổi.

Trượt lần này thì dừng hướng bố cục theo kế hoạch.

### L3 lần sửa duy nhất (03/12 tối, crop xuyên lối thông) — **TRƯỢT ⇒ DỪNG HƯỚNG theo luật**

`runs/objectnav/l3-rerender/l3-nsadj-dev40-portals/` → `runs/objectnav/l3-layout/L3_PS_FIX.txt`.

Có 2 453 việc crop: 2 206 crop thành công, 247 bị bỏ vì quá nhỏ. 598/650 nhánh có ít nhất một crop.

| | AUC gộp | Brier | top-1 trên 121 quyết định nhãn lẫn |
|---|---|---|---|
| crop q(S) đứng riêng (598 nhánh) | 0,574 | — | — |
| **bản sửa** (ψ từ crop × vật) | **0,586** | 0,2425 | 0,504 |
| chỉ diện tích | 0,545 | 0,2359 | 0,405 |
| ngẫu nhiên | 0,5 | — | 0,460 |

**Áp luật: TRƯỢT** (AUC 0,586 < 0,70; Brier 0,2425 không tốt hơn 0,2359). Theo kế hoạch, đây là lần sửa duy nhất nên
**dừng hướng bố cục**. Không làm L4–L7. Code giữ lại, không đưa vào runtime.

Ghi chú vận hành: lần chạy crop đầu lỗi "output array is read-only". Bộ chấm khi đó vẫn chạy trên dữ liệu không có crop và
ghi ra một file không hợp lệ; file đó đã bị xóa. Script đã sửa để chỉ chấm khi crop thành công. Kết quả trên là của lần
chạy lại.

## 10. Kết luận hướng bố cục (để viết báo cáo)

1. **Có dư địa thật, đo được.** Trần nhiều bước (L1): nếu biết topo / diện tích và chọn nhánh theo chi phí kỳ vọng có quay
   lui, quãng đường trước khi vào phòng đích giảm 26 % (KB + diện tích), 32 % (thêm nhìn qua cửa), 42 % (oracle) so với
   nsadj thật.
2. **Cấu trúc runtime làm được.** Trích lối thông / nhánh từ bản đồ (BN+RC) đạt precision 0,85, recall 0,83, độ thuần 0,89
   (L2, sau một lần sửa thước đo), so với recall 0,48 của cách gán theo phòng cũ.
3. **Nút thắt là nhận biết "phía sau lối thông có gì".** Với cảm nhận zero-shot hiện có, P_S chỉ hơn ngẫu nhiên chút ít:
   AUC 0,56–0,59, top-1 0,50 so với 0,46 ngẫu nhiên.
   - SigLIP trên ảnh cả khung không giúp.
   - SigLIP trên crop xuyên lối thông chỉ đạt AUC 0,57.
   - Diện tích chưa biết ước từ bản đồ dở dang còn gây hại.
   - Vật thấy phía sau lối thông là nguồn tốt nhất (top-1 0,66) nhưng chỉ có ở 57 % nhánh.
4. Diễn giải: khoảng cách giữa trần L1 và mức runtime nằm ở **cảm nhận** (perception), không ở **lập kế hoạch**. Đây là
   một kết quả âm có giá trị cho paper, kèm ablation rõ: kế hoạch có quay lui chỉ phát huy khi P_S đủ tốt.
5. Nếu sau này quay lại hướng này, cần một nguồn P_S mạnh hơn hẳn, ví dụ:
   - VLM hỏi "phía sau cửa là phòng gì" (đã nằm ngoài phạm vi L3 hiện tại);
   - prior bố cục học từ dữ liệu (trái với zero-shot).
   Cả hai cần người dùng quyết định.
