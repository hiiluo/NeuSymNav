# L3 — lệnh tuần tự / phạm vi phòng (journal)

Kế hoạch: [../L3-plan.md](../L3-plan.md). Nền L2: [../L2-handoff.md](../L2-handoff.md).

## 29/11/2026 — Nhánh L3 và dữ liệu LangMap (người dùng duyệt)

### Nhánh làm việc
- Worktree `.runtime/worktrees/l3`, nhánh **`kiet/l3`**, tạo từ `eb82aea`, **chưa commit**. Lý do chưa commit: v2g vẫn
  chưa commit, và người dùng sẽ đẩy v2g lên GitHub sau khi bàn.
- Đã chép nguyên trạng v2g từ find-v5: 46 file thay đổi hoặc chưa track (bỏ `kernel.errors.txt`). Các symlink tài nguyên
  (`.venv`, `local-assets/models/*`, `.runtime/{cache,clip-ov,detector26}`) trỏ về main checkout, giống find-v5.
- **Kiểm chứng:**
  - snapshot sha256 theo đúng quy tắc của `l2_v2g_val1000.sh` khớp từng byte với
    `find-v5/runs/objectnav/l2-v2g-val1000.freeze.sha256` (240 file);
  - mọi file thay đổi hoặc chưa track ở hai worktree có sha256 giống nhau.
- Đã chép từ main checkout sang: tài liệu L2, L3-plan, định hướng, thiết kế và journal B4. **Từ nay bản chính của
  L3-plan nằm ở worktree này.**
- find-v5 không bị sửa. `iin-find-v2g-test840` đang chạy từ đó: cổng tương đương qua 12/12 lúc 11:49, test840 bắt đầu
  11:49.

### Dữ liệu LangMap (P0)
| File | Nguồn | Vị trí |
|---|---|---|
| 36 annotation `*.json.gz` (2,8 MB) + README của dataset | HF `bo-miao/LangMap` (CC BY-NC 4.0) | `~/dl/langmap/annotations/`, sha256 ở `~/dl/langmap/SHA256SUMS.txt` (sha256 của chính file này: `714aa24c…`) |
| repo PlaNaVid (clone nông `3f2cd6e3`, MIT), chỉ để **đọc** protocol và kết quả từng task của PlaNaVid trong `tmp/` | github.com/bo-miao/LangMap | `~/dl/langmap/repo/` (không chạy code) |

**Protocol, đọc từ README của dataset và config eval**
(`repo/VLN_CE/habitat_extensions/config/vlnce_task_planavid_langmap_seq.yaml`):
- **Thành công:** dừng **≤ 0,25 m geodesic tới một viewpoint** của vật đích. README ghi rõ dùng 0,25 m, không dùng 1 m.
  Bản tóm tắt paper đọc ngày 29/11 ghi 1 m là sai.
- **Ngân sách:** 500 bước mỗi task, hoặc mỗi bước con trong multi-goal.
- **Action và navmesh:** fwd 0,25 m, quay 30°, STOP, không có look up/down. Navmesh preset `stretch`: r 0,17 m, h 1,41 m,
  max climb 0,10 m. `ALLOW_SLIDING: True`.
- **Cảm biến của PlaNaVid:** RGB 640×480, HFOV 120°, camera 1,25 m. Các baseline khác dùng RGB-D toàn cảnh, nên cảm biến
  là lựa chọn của phương pháp, không phải của benchmark.
- **Multi-goal:** `run_seq.py` sinh **một câu lệnh cho mỗi bước con, lần lượt**. Agent không thấy cả chuỗi từ đầu ⇒ **B2:
  ý tưởng "nhận thức biết trước chương trình" không áp dụng được trên LangMap**, chỉ dùng được ở L3c tự sinh. Bước con
  sau bắt đầu ở vị trí dừng của bước trước.
- **Câu lệnh theo template** (scene / room / region / instance). Nhãn phòng dạng `Tie: A & B` có thêm câu giải thích.
- 106 task bị loại vì lỗi scene; không chuỗi nào dùng tới chúng.

### Thống kê offline (P1) — `tools/objectnav/l3/langmap_stats.py`, `langmap_distractor_stats.py`
Lệnh (chạy với `nice`, exit 0):

```bash
python3 -I tools/objectnav/l3/langmap_stats.py configs/taxonomy-v1.json configs/objectnav/splits/iin_text-val-dev.json
python3 -I tools/objectnav/l3/langmap_distractor_stats.py configs/taxonomy-v1.json
```

Split dev là 6 scene DEV của L1/L2.

**Quy mô** (sau khi loại 106 task):

| Mức | Số task | dev | test |
|---|---|---|---|
| object | 1 460 | 238 | 1 222 |
| room | 2 289 | 374 | 1 915 |
| region | 2 687 | 454 | 2 233 |
| instance | 2 878 | 425 | 2 453 |
| multi-goal | 720 chuỗi × 5 | 120 | 600 |

**D1, độ phủ từ vựng: TRƯỢT ở mức chặt, vừa đủ khi gộp theo danh từ chính.**
- Có 349 loại vật, trong đó 40 loại nằm trong taxonomy 59 lớp.
- Tỉ lệ task có loại đích nằm trong taxonomy:

  | Mức | Khớp chặt | Gộp theo danh từ chính |
  |---|---|---|
  | object | 48,0 % | 66,6 % |
  | room | 52,5 % | 67,2 % |
  | region | 54,7 % | 68,7 % |
  | instance | 53,6 % | 70,3 % |

  Gộp theo danh từ chính nghĩa là "coffee table" → table, "kitchen cabinet" → cabinet. Cách gộp này làm detector chấp
  nhận cả table thường cho "dining table", nên độ chính xác giảm.
- Chỉ **41/720 chuỗi** có cả 5 bước con nằm trong taxonomy.
- Loại phổ biến nhất: cabinet 603, picture 443, table 391, shelf 260, sink 254, bed 246, couch 227, toilet 211, tv 209.
- Task thuộc 6 loại L1 (dùng được profile v5): 1 018.
- ⇒ Muốn báo cáo đủ bộ LangMap thì **cần detector từ vựng mở**. Riêng multi-goal thì gần như bắt buộc.

**B1, benchmark có thưởng ràng buộc phòng không: QUA, rõ ràng.**
- Task room có vật cùng loại nằm ngoài tập đích: **51,5 %** (1 179/2 289). Task region: **71,2 %**.
- Trong các task có vật nhiễu, vật cùng loại **gần điểm xuất phát nhất** (euclid, cùng tầng) là vật nhiễu ở **73,1 %**
  task room, 74,8 % task region và 80,5 % task instance.
- ⇒ Agent bỏ qua phòng mà đi tới vật cùng loại gần nhất sẽ trượt khoảng **38 % số task room**. Đây là ước lượng thô:
  dùng khoảng cách euclid, và robot thực ra thấy vật theo thứ tự khám phá chứ không theo khoảng cách.
- Mức region: scene có ≥ 2 phòng cùng loại ở 1 621/2 687 task. Loại đích còn xuất hiện ở một phòng **khác cùng loại** ở
  1 024/2 687 task (38 %). Đây là phần chỉ mô tả region mới tách được.
- **Ngược với InstanceNav ở L2:** ở đây cấu trúc dữ liệu thưởng cho suy luận phạm vi.

**D3, nhiều tầng: không đáng kể.** Chỉ 2/3 600 bước con multi-goal có mọi vật đích nằm khác tầng (|Δy| > 1 m) với điểm
bắt đầu bước. Task một mục tiêu xuất phát cùng tầng, theo thiết kế của benchmark.

**Nhãn phòng** (mức room, 14 tên): Living room 388, Kitchen 385, Bedroom 367, Bathroom 339, Hall 156, Office 147,
Dining room 124, Tie Kitchen & Living 108, Laundry 82, Rec room 76, Walk-in closet 50, Storage 46,
Tie Dining & Living 16, Garage 5. KB v2 của B4 có 8 loại phòng, nên cần ánh xạ hoặc mở rộng.

### Hệ quả cho plan
1. **Benchmark chính cho L3b là LangMap mức room/region.** B1 qua mạnh và dữ liệu cùng 36 scene. Báo cáo ở 0,25 m.
2. **Từ vựng là nút thắt số 1.** Thứ tự đề xuất:
   - (a) ablation NS trên tập con trong taxonomy: khoảng 1 200 task room, khoảng 1 500 task region;
   - (b) song song, đánh giá YOLOE từ vựng mở: text prompt, export profile 349 lớp, rồi đo recall/precision offline trên
     crop GT trước khi đưa vào sim.
3. **Ý tưởng "biết trước chương trình"** chuyển sang L3c tự sinh, vì multi-goal của LangMap đưa từng bước một.
4. **Nhiều tầng** không chặn L3 trên LangMap. Bỏ khỏi ưu tiên đầu.
5. **Embodiment:** giữ đúng navmesh, action, ngưỡng thành công và ngân sách của LangMap. Cảm biến (RGB-D, chiều cao
   camera) là lựa chọn của phương pháp, phải ghi rõ khi báo cáo. Cần một lượt kiểm L1 với navmesh stretch.
6. **Sliding:** LangMap dùng `ALLOW_SLIDING: True`, paper mode của mình là `false`. Phải chọn một và ghi rõ. Đề xuất
   chạy theo benchmark (`True`) khi so paper.

### Quyết định PDDL (người dùng, 29/11)
Chưa dùng PDDL ở L3. Sau khi L3 xong mới viết bộ dịch / adapter từ chương trình của L3 sang PDDL, phục vụ L4 (kế hoạch có
điều kiện, replan). Ở L3 chỉ giữ một yêu cầu: tên predicate và action của chương trình trung gian phải dịch được sang
PDDL.

### Chưa được chứng minh
- Ước lượng "bỏ qua phòng thì trượt khoảng 38 %" dùng khoảng cách euclid, chưa phải geodesic, và chưa mô phỏng thứ tự
  khám phá.
- Độ đúng của loại phòng trong pipeline B4 (P2) chưa đo.
- Chưa chạy sim nào cho L3.

## 29/11/2026 — P2a: oracle loại phòng từ vật (EVALUATOR-ONLY). Luật chốt TRƯỚC khi chạy

**Câu hỏi.** Giả sử perception hoàn hảo, nghĩa là biết đúng mọi vật GT và region GT của HM3D. Khi đó KB vật–phòng viết
tay của B4 (`nssearch-kb-v2`, 23/11, không sửa) gán loại phòng đúng đến đâu, so với nhãn người gán của LangMap? Đây là
**trần trên** cho phần "vật → loại phòng". Phần SigLIP view và phần phân vùng HOV-SG đo sau, ở P2b, và cần sim.

**Cách tính.** Công thức giống `FullSceneGraph.graph()`:
- logb(type) = Σ trên các vật trong region của llr(label), với llr = log((P(label|type) + 0,05) / (mean + 0,05));
- prior view đều;
- argmax → loại phòng.

**Ánh xạ tên vật HM3D sang nhãn KB** (đặt trước, hai biến thể):
- **O1:** khớp chặt hoặc alias của taxonomy, ví dụ couch→sofa, tv→television, refrigerator→fridge. Gần với cái detector 59
  lớp thấy được.
- **O2:** O1, cộng thêm danh từ chính, ví dụ "kitchen cabinet"→cabinet, "bathroom sink"→sink.

**Ánh xạ loại phòng LangMap sang 8 loại của KB** (đặt trước):

| LangMap | KB |
|---|---|
| Bedroom | bedroom |
| Bathroom | bathroom |
| Kitchen | kitchen |
| Living room | living_room |
| Dining room | dining_room |
| Office | office |
| Hall | hallway |
| Laundry room | utility |

- Rec room, Walk-in closet, Storage room, Garage **không có trong KB**. Các loại này báo cáo riêng, không tính vào độ đúng.
- `Tie: A & B` tính đúng nếu argmax là A hoặc B.

**Phép đo:**
- **M1:** top-1 trên mỗi region có nhãn ánh xạ được và có ít nhất một vật mang nhãn KB. Báo cáo kèm số region không có
  bằng chứng vật nào.
- **M2** (mức task room): **recall đích** là tỉ lệ task có ít nhất một vật đích nằm trong region được gán đúng loại
  `room_name`; **loại nhiễu** là tỉ lệ vật nhiễu nằm trong region có argmax khác `room_name`.
- Tách số theo dev (6 scene) và test.

**Luật (chốt trước):**
- **Qua** nếu M1 (O1) ≥ 0,70 trên test **và** recall đích M2 ≥ 0,80.
- Trượt ⇒ không đưa `in_room` cứng theo argmax KB vào runtime. Thiết kế lại phần loại phòng: belief mềm, VLM/SigLIP theo
  phòng, hoặc KB mới. **Không sửa KB v2 dựa trên kết quả này rồi đo lại trên cùng dữ liệu.**
- Không có tham số nào để quét.

### P2a kết quả — **cổng TRƯỢT** (`runs/objectnav/l3-room-type-oracle/REPORT.txt`, worktree l3)

Lệnh (chạy với `nice`, exit 0, khoảng 10 s CPU):

```bash
python3 -I tools/objectnav/l3/room_type_oracle.py --kb configs/objectnav/kb/nssearch-kb-v2.json --taxonomy configs/taxonomy-v1.json --dev configs/objectnav/splits/iin_text-val-dev.json --langmap ~/dl/langmap --hm3d-val <Rebuild_3DScene_OccuSG>/artifacts/habitat_data/versioned_data/hm3d-0.2/hm3d/val --out runs/objectnav/l3-room-type-oracle
```

| | dev | test | all |
|---|---|---|---|
| M1 top-1 (O1), trên region có bằng chứng vật | 0,773 (66) | **0,830** (323) | 0,820 (389) |
| M1 nếu tính region không có bằng chứng là sai | 0,567 | 0,678 | 0,658 |
| M2 recall đích (O1) | 0,655 | **0,766** | 0,748 |
| M2 tỉ lệ loại vật nhiễu | 0,950 | 0,959 | 0,957 |
| M2 "sạch" (trúng đích và loại hết nhiễu) | 0,557 | 0,698 | 0,675 |

- O2 (gộp theo danh từ chính) gần như không khác O1: test 0,836 / 0,778.
- **Cổng:** M1 0,830 ≥ 0,70 qua, nhưng **recall đích 0,766 < 0,80**, nên cổng **trượt**.
- 96/485 region (20 %) không có vật nào mang nhãn KB.
- Region có nhãn không nằm trong KB: Walk-in closet 25, Rec room 9, Storage 8, Unknown 4, Garage 2.

**Chẩn đoán** (hậu kiểm, không tính vào cổng; `tools/objectnav/l3/room_type_oracle_diag.py`). Tỉ lệ trượt recall đích
theo `room_name`:

| Loại phòng | Trượt | Ghi chú |
|---|---|---|
| Bedroom | 0/367 | |
| Bathroom | 29/339 | |
| Kitchen | 30/385 | |
| Living room | 47/388 | |
| **Hall** | **156/156** | |
| **Dining room** | **106/124** | |
| **Office** | **92/147** | |
| **Laundry** | **48/82** | |
| Tie Kitchen & Living | 24/108 | |
| Tie Dining & Living | 0/16 | |

- Theo lý do trượt: bị gán thành living_room 190, bedroom 156, kitchen 35, bathroom 29, office 24; region đích không
  có bằng chứng vật 89.
- **Đọc kết quả:**
  - Bốn loại "định nghĩa bằng vật" (bed, toilet, bếp, sofa) gần như đúng hết: recall khoảng 0,93 khi gộp lại (hậu kiểm).
  - Lỗi dồn vào các loại phòng **không có vật đặc trưng riêng**:
    - **hall** được định nghĩa bằng **hình học/topology** (hẹp, nối nhiều phòng). KB chỉ có coat rack và shoe rack;
    - **dining** là một **tổ hợp vật** (bàn + nhiều ghế), không phải một nhãn đơn. Detector có "table", nhưng KB cần
      "dining table";
    - **office** và **laundry** có vật đặc trưng (desk, washing machine) nhưng hay thiếu, hoặc bị lẫn với bedroom.
  - Một bộ log-LR "túi vật" theo kiểu naive Bayes không biểu diễn được các trường hợp trên.

**Hệ quả** (theo luật đã chốt: không sửa KB v2 rồi đo lại trên cùng dữ liệu):
1. **Không dùng `in_room` cứng theo argmax.** Ràng buộc phòng phải là **belief mềm** P(type | room). Khi belief không chắc
   chắn thì **hoãn** ứng viên, dùng lại cơ chế hoãn/revival của L2, và thu thêm bằng chứng (nhìn quanh phòng) trước khi
   chấp nhận. Tỉ lệ loại nhiễu 0,96 cho thấy phần "đúng phòng thì chấp nhận" đã tốt; lỗi chủ yếu là **từ chối oan**
   vật đích ở các loại phòng khó.
2. **Phân loại phòng lai** (đề xuất, chưa code, phải có cổng mới trên dữ liệu khác hoặc trên P2b):
   - bốn loại định nghĩa bằng vật: dùng KB như hiện tại;
   - hall: dùng đặc trưng hình học của mask HOV-SG (độ thon, bề rộng, bậc trong đồ thị kề);
   - dining: dùng luật tổ hợp vật, ví dụ table + ≥ 2 chair, không có giường hay sofa;
   - office, laundry và nhãn ngoài KB: dùng SigLIP / VLM theo view trong phòng (B4 đã có room prompt), đo ở P2b.
3. KB cần mở rộng sang 12 loại của LangMap. Phải viết trước, theo commonsense, như KB v2, rồi đánh giá trên **split
   test**. Dev chỉ dùng để thiết kế.

**Chưa được chứng minh:** phần SigLIP view, phân vùng HOV-SG trên bản đồ dở dang, và detector thật. Các phần này cần
sim (P2b), và chỉ chạy sau khi test840 xong.

## 29/11/2026: thiết kế room classifier lai (bàn với người dùng; **chỉ thiết kế, chưa code**)

Chi tiết nằm ở [L3-plan §10](../L3-plan.md). Tóm tắt các quyết định của người dùng:
1. **Nhiều chức năng trên một region:** mỗi chức năng là một Bernoulli độc lập, không softmax chung, cộng thêm lớp
   other/unknown. Bằng chứng quan hệ được chấm theo cụm vật.
2. **Trọng số:** dùng phương án A, tức viết tay a priori, đăng ký trước, đo test một lần. Phương án dự phòng là MP3D
   (cần duyệt tải). Không cross-validation trên LangMap.
3. **Cổng chi phí** đặt cạnh cổng cũ: số ứng viên đúng bị loại oan trên mỗi task.
4. **Hall:** đọc `semantic.glb` của HM3D để lấy footprint region, mô tả điểm chung của hall trên dev, rồi viết luật.
5. **Ngôn ngữ:** chưa có hướng; tạm dùng bảng ánh xạ viết tay, tên không khớp thì về unknown.
6. **Luật viết tay** để giữ tính symbolic và robust; không dùng mô hình học ở L3.

Đếm đồng xuất hiện trên dev, chỉ là phân tích thiết kế, chạy inline và không lưu script:
- dining 5/5 có table kèm ≥ 3 chair;
- office 2/2 có desk kèm chair, nhưng bedroom cũng 3/16;
- mẫu "washer" khớp nhầm dishwasher ở kitchen (4/5);
- hall 26/29 chỉ có cửa.

Dev quá nhỏ (office n = 2, laundry n = 3) nên **không dùng để chỉnh ngưỡng**.

**Chưa được chứng minh:** toàn bộ thiết kế §10. Chưa có oracle v2, chưa đọc footprint, chưa đăng ký LLR.

## 29/11/2026: R4 footprint region từ `semantic.glb` (EVALUATOR-ONLY, chỉ dev)

### Script
`tools/objectnav/l3/region_footprint.py`, chạy bằng `.venv/bin/python -I` dưới `nice -n 19`. Thời gian khoảng 4 phút CPU,
không cài thêm thư viện (chỉ numpy, PIL, scipy). Sim test840 không bị đụng tới.

Cách làm:
- `semantic.glb` của HM3D mã hoá vật bằng **texture**, không bằng màu đỉnh. Script lấy mẫu texture tại tâm UV của từng tam
  giác, đổi màu sang mã hex trong `semantic.txt`, từ đó ra object và region. Tỉ lệ tam giác khớp là **0,969**. Trục z
  hướng lên (sàn ở z khoảng 0).
- Footprint của một region là các tam giác **floor** của region đó, rasterize lên lưới 5 cm. 492/533 region có footprint;
  ở dev chỉ thiếu 3 hall và 1 unknown.
- Đặc trưng tính được: diện tích, dài/rộng theo PCA, độ thon, bề rộng trung vị, solidity, degree ở khoảng hở 0,3/0,6/1,0 m,
  số cửa, số vật nội thất, mật độ nội thất.
- Đầu ra: `runs/objectnav/l3-region-footprint/{regions.jsonl, REPORT.txt}`. Báo cáo chỉ tính trên dev.
- Lỗi đã sửa trong lúc làm:
  - bản đầu chỉ lấy đỉnh và tâm tam giác nên mask thưa (bedroom chỉ 3 m²). Bản sau rasterize theo lưới barycentric, bedroom
    ra 11 m²;
  - dilation khi tính degree bị cắt ở biên mảng. Đã thêm padding.

### Kết quả mô tả: hall so với phần còn lại (dev, 27 hall, 75 region khác; **dữ liệu thiết kế**)

| Đặc trưng | AUC (hall) | Trung vị hall | Trung vị phần còn lại |
|---|---|---|---|
| độ thon (dài/rộng) | **0,70** | 1,81 | 1,38 |
| mật độ nội thất (vật/m², hall thấp) | **0,70** | 1,65 | 2,65 |
| số vật có trong KB (hall thấp) | **0,76** | 0 | 3 |
| diện tích, bề rộng trung vị, solidity | 0,46–0,52 | | |
| degree (0,3/0,6/1,0 m) | 0,42–0,45 | 1–2 | 2–3 |
| tổ hợp độ thon − mật độ − log(1 + số vật KB) | **0,80** | | |

Đọc kết quả:
- **"Hall" của LangMap rất rộng.** Nhãn này gồm hành lang hẹp, sảnh, chiếu nghỉ, và cả khu lưu thông mở lớn tới 60–73 m²
  (00803). Hình dạng một mình không định nghĩa được hall.
- **Degree đo bằng độ gần của footprint là vô dụng.** Các phòng chung tường thì luôn gần nhau, dù có cửa nối hay không.
  Muốn có liên thông thật qua ô cửa thì phải dùng navmesh. Việc này để sau; `.venv` không có habitat_sim.
- **Tín hiệu mạnh nhất của hall là sự vắng mặt:** không có vật định nghĩa phòng, ít nội thất, cộng thêm hình thon. Tổ hợp ba
  đặc trưng này đạt AUC 0,80 trên dev. Con số này **lạc quan**, vì dev nhỏ và ngưỡng được chọn bằng cách nhìn dev.

## 29/11/2026: **BẢN NHÁP đăng ký trước P2a' (oracle v2). CHỜ NGƯỜI DÙNG DUYỆT; chưa chạy, chưa code**

Mọi giá trị dưới đây được viết a priori theo commonsense. Riêng ngưỡng hall được đọc từ thống kê mô tả trên dev ở trên. Sau
khi duyệt, các giá trị **không được đổi**. Test chạy **một lần**.

**Mô hình.** Với mỗi region r và chức năng t trong 8 loại của KB: `P(t | r) = sigmoid(b + S_obj + S_rel + S_geom)`.
- Mỗi chức năng là một Bernoulli độc lập (R1), không chuẩn hoá chung.
- `b = log(1/7) ≈ −1,95` (prior: một trong 8 loại).
- **unknown** nếu `max_t P < τ`, với `τ = 0,30`.
- Region **chấp nhận** chức năng t nếu `P(t | r) ≥ τ`. Một region có thể chấp nhận nhiều chức năng.
- Nguồn SigLIP bằng 0 ở oracle; `w_cov = 1` vì footprint GT là đầy đủ.

**S_obj (giữ B4):** đúng công thức của P2a, tổng LLR của KB v2 trên các vật GT có nhãn trong KB. KB v2 không sửa.

**S_rel (đơn vị nat; khoảng cách đo giữa tâm bbox vật GT, trong cùng region):**

| Chức năng | Luật | LLR |
|---|---|---|
| office | có `desk` và có `chair` cách desk ≤ 1,0 m | +2,0 |
| office | thêm `computer monitor`, `laptop` hoặc `printer` cách desk ≤ 1,5 m | +1,0 |
| office | region có `bed` | −3,0 |
| dining | có `table` hoặc `dining table` (không tính `coffee table`, `kitchen island`) với ≥ 3 `chair` cách tâm bàn ≤ 1,2 m | +3,0 |
| utility (laundry) | có máy giặt khớp **chặt** (`washing machine`, `washer`, không khớp `dishwasher`) và có `dryer` cách ≤ 1,5 m | +1,5 (máy giặt đơn lẻ đã có trong KB v2, không cộng lại) |
| utility | khớp chặt `dryer` mà không có máy giặt | +1,5 |
| utility | region có `toilet` hoặc `bathtub` | −1,0 |

**S_geom (chỉ áp cho hallway):**

| Luật | LLR |
|---|---|
| độ thon ≥ 1,8 | +1,0 |
| mật độ nội thất < 1,5 vật/m² | +1,0 |
| không có vật nào trong KB | +1,0 |
| diện tích > 30 m² và độ thon < 1,3 (khu mở) | −0,5 |

Region không có footprint thì S_geom = 0.

**Cổng (test, cùng phép khớp nhãn như P2a; Tie chấp nhận một trong hai loại):**
- **G-old:**
  - M1 top-1 (argmax P trên các region có bất kỳ bằng chứng nào) ≥ 0,70, **và**
  - M2 recall đích (có ít nhất một vật đích nằm trong region chấp nhận loại phòng của lệnh) ≥ 0,80.
- **G-cost (R3):**
  - "Số ứng viên đúng bị loại oan trên mỗi task" là trung bình, trên các task room, số instance đích nằm trong region **không**
    chấp nhận loại phòng của lệnh.
  - Điều kiện: chi phí của v2 ≤ **0,5 ×** chi phí của P2a trên test, **và** tỉ lệ loại vật nhiễu ≥ **0,85**. Vế sau giới hạn
    đánh đổi khi chấp nhận mềm.
  - Chi phí của P2a được tính lại bằng chính script v2, với ngưỡng chấp nhận argmax như P2a.
- **PASS** khi qua cả G-old và G-cost.

**Báo cáo thêm (chỉ mô tả, không dùng để chỉnh):**
- kết quả theo loại phòng; ECE (10 bin) của P(t | r) với nhãn;
- ablation bỏ S_rel và bỏ S_geom;
- tỉ lệ unknown trên các region có nhãn ngoài KB (walk-in closet, storage, garage, unknown room).

**Nếu trượt:** không chỉnh trên test. Các bước tiếp theo: chẩn đoán, rồi xét MP3D (cần duyệt tải), hoặc dùng liên thông
navmesh cho hall.

## 29/11/2026: P2a' oracle v2, kết quả. Người dùng duyệt bản đăng ký ở trên; **chạy test một lần**

### Cách chạy
- Script: `tools/objectnav/l3/room_type_oracle_v2.py`, giá trị khóa đúng như bản đăng ký.
- Phép khớp tên vật được chốt **trước** khi chạy test, chỉ nhìn danh sách tên trên dev:
  - chair: danh từ chính là `chair`;
  - desk: danh từ chính là `desk`;
  - table: đúng `table` hoặc `dining table`;
  - máy giặt: `washing machine`, `washer`, hoặc `laundry machine` (thêm alias này vì dev có tên đó);
  - dryer: danh từ chính là `dryer`, trừ `hair dryer`.
- Tâm vật là tâm bbox các tam giác của vật trong `semantic.glb`.
- Hash của script và `regions.jsonl` ghi trong `runs/objectnav/l3-room-type-oracle-v2/FROZEN.sha256`.
- Báo cáo: `REPORT_dev.txt` (sanity) và `REPORT_test.txt`.
- Lệnh `--split test`, exit 0, mất 2 phút 48 giây CPU, chạy dưới `nice -n 19`.

### Sanity (dev)
Cột P2a tính lại bằng script mới khớp đúng P2a cũ: top-1 0,773 trên 66 region, recall đích 0,655, loại nhiễu 0,950. Trên
dev, v2 cũng trượt G-cost (0,578 so với ngưỡng 0,466). Giá trị không đổi sau sanity.

### Kết quả test (30 scene; 1 764 task room; 395 region thuộc 8 loại)

| Hệ | M1 top-1 | M2 recall đích | **Chi phí** (ứng viên đúng bị loại oan / task, trên 2,32) | Loại nhiễu | Unknown ở nhãn ngoài KB |
|---|---|---|---|---|---|
| P2a (argmax) | 0,830 (323 region) | 0,766 | 0,506 | 0,959 | 0,47 |
| **v2** | **0,875** (385) | **0,868** | **0,276** | 0,878 | 0,47 |
| v2 bỏ S_rel | 0,860 | 0,817 | 0,348 | 0,878 | 0,47 |
| v2 bỏ S_geom | 0,840 | 0,836 | 0,362 | 0,880 | 0,63 |

ECE của v2 là 0,042.

Recall đích theo loại phòng, P2a so với v2:

| Loại | P2a | v2 |
|---|---|---|
| bedroom | 1,00 | 1,00 |
| bathroom | 0,90 | 0,88 |
| kitchen | 0,87 | 0,93 |
| living | 0,86 | 1,00 |
| **dining** | 0,31 | **0,75** |
| **office** | 0,46 | **0,59** |
| **hall** | 0,00 | **0,48** |
| **laundry** | 0,51 | 0,57 |

**CỔNG (đăng ký trước): TRƯỢT.**
- G-old **QUA**: M1 0,875 ≥ 0,70 và recall đích 0,868 ≥ 0,80.
- G-cost **TRƯỢT**: chi phí 0,276 > 0,5 × 0,506 = 0,253, tức chỉ giảm 45 % so với mức yêu cầu 50 %. Vế loại nhiễu
  0,878 ≥ 0,85 thì qua.

### Đọc kết quả (hậu kiểm, không dùng để chỉnh trên test)
- So với P2a, chi phí giảm 45 % và recall đích tăng 10 điểm. Đổi lại, tỉ lệ loại nhiễu giảm 8 điểm. Đánh đổi này thuộc về
  việc chấp nhận mềm, cùng một mức với mọi biến thể v2 (0,878–0,880).
- Ablation cho thấy **cả hai nguồn mới đều có ích**:
  - S_rel đóng góp phần lớn cho dining (0,20 → 0,75) và office (0,37 → 0,59);
  - S_geom đưa hall từ 0 lên 0,48 và tăng tỉ lệ unknown ở nhãn ngoài KB.
- **Phần còn yếu:** hall 0,48, office 0,59, laundry 0,57.
  - Hall đúng như dev đã báo: hình dạng một mình yếu, và chưa có liên thông navmesh.
  - Laundry: luật máy giặt + máy sấy chỉ kích hoạt ở 7 region; phần lớn laundry không có máy sấy, hoặc bị S_obj kéo về
    bathroom.
- ECE thấp (0,04), tức P(t | r) đủ hiệu chỉnh để dùng làm soft score.

**Chưa được chứng minh:** mọi kết quả trên là oracle với vật GT, footprint GT và region GT. Chưa có detector, phân vùng
HOV-SG trên bản đồ dở dang, hay SigLIP (thuộc P2b, cần sim).

## 29/11/2026: chẩn đoán lỗi còn lại của P2a' (**HẬU KIỂM**, không phải cổng, không chỉnh trên test)

### Cách chạy
- Script: `tools/objectnav/l3/room_type_oracle_v2_diag.py`. Script dùng lại đúng hàm chấm điểm đã khóa của v2.
- Đầu ra: `runs/objectnav/l3-room-type-oracle-v2/{DIAG.txt, diag_regions.jsonl}`. Exit 0.

### Phân rã chi phí theo loại phòng trong lệnh (test, 1 764 task)

| Phòng trong lệnh | Phần chi phí | Task mất mọi đích |
|---|---|---|
| Bathroom | **26,7 %** | 0,12 |
| Hall | **23,5 %** | 0,52 |
| Office | 15,6 % | 0,41 |
| Kitchen | 14,0 % | 0,09 |
| Dining | 11,1 % | 0,30 |
| Laundry | 8,8 % | 0,43 |
| Living, bedroom | khoảng 0 | |

Nhiễu bị chấp nhận oan dồn vào **bedroom ↔ living**: 48,8 % và 31,1 % số lần chấp nhận nhiễu.
- Lệnh "bedroom" chấp nhận 21 region living;
- lệnh "living" chấp nhận 36 region bedroom.

### Nguyên nhân, theo mức ảnh hưởng

1. **Lệch cấu trúc giữa B4 LLR và R1.**
   - LLR của KB v2 là `log(p_t / mean)`, tức thiết kế cho phân loại **một nhãn**. Mỗi vật xuất hiện là bằng chứng *chống* mọi
     loại phòng khác.
   - Khi chuyển sang Bernoulli độc lập (nhiều chức năng trên một region), điều này làm region gộp bị loại oan. Ví dụ:
     - Bathroom: 11 region bị trượt, 7 bị kéo về bedroom, 3 là "Tie: Bathroom & Bedroom". 6 region có toilet nhưng vẫn
       thua pillow, rug, wardrobe;
     - Office: 8 region bị trượt; desk + chair kích hoạt ở 5 nhưng bị pillow, sofa, wardrobe kéo xuống (office kiêm phòng
       khách hoặc phòng ngủ phụ).
   - Cũng chính các vật dùng chung (pillow, sofa, armchair, tv) làm bedroom và living chấp nhận lẫn nhau.
2. **Đếm trùng instance.** S_obj cộng LLR cho **mỗi** instance, ví dụ pillow cộng dồn tới −15,6 nat. Đây là nguyên nhân chính ở
   7/66 region bị trượt trên test, nhưng là các region nặng (nhiều đích).
3. **Hall** (37/66 region bị trượt; 18/27 region đích riêng biệt rơi vào unknown).
   - P trung vị 0,17, tức ngay dưới τ. Một dấu hiệu +1 là không đủ; cần tổng S ≥ 1,10.
   - Ở các hall bị trượt, luật hình học hiếm khi kích hoạt (độ thon 2/23, mật độ 2/23), vì "mật độ nội thất" đang đếm cả
     tranh, đèn, đồ trang trí.
   - Trên **dev** (dữ liệu thiết kế): mật độ **vật KB** / m² có AUC 0,86, cao hơn 0,75 của mật độ mọi vật; **stairs** có ở
     14/30 hall so với 3/60 region khác (AUC 0,72).
   - Dev chấp nhận 19/27 hall, test chỉ 0,48, đúng mức lạc quan đã cảnh báo.
4. **Laundry: lỗi từ vựng, không phải suy luận.** Trong 7 region bị trượt, 3 có `washer-dryer` và 3 có `laundry machine`.
   Taxonomy không có alias cho các tên này, nên S_obj = 0; luật quan hệ cũng không khớp `washer-dryer`.
5. **Định nghĩa cổng chi phí tính unknown là loại bỏ.** Ở runtime theo §10.4, unknown nghĩa là *hoãn và nhìn thêm*, không phải
   loại. Phần lớn chi phí của hall là unknown, nên cổng hiện tại phạt nặng hơn mức hệ thống thật sẽ chịu.

### Hướng sửa cho v3 (chưa làm; cần đăng ký mới **và dữ liệu đánh giá mới**)
- **Bằng chứng dương có bão hoà cho R1.** Mỗi chức năng nhận LLR dương từ vật định nghĩa của nó, đếm một lần mỗi nhãn hoặc
  theo log(1 + n). Bằng chứng âm chỉ đến từ **luật loại trừ viết tay** (như `office_bed`), ví dụ có giường thì trừ living.
  Cách này đúng tinh thần symbolic và dịch được sang PDDL.
- **Hall:** dùng mật độ vật KB / m² thay cho mật độ mọi vật; thêm stairs; liên thông navmesh qua ô cửa (sau).
- **Bảng alias cho thiết bị giặt** (`washer-dryer`, `laundry machine`, `clothes dryer`), viết từ danh sách tên của dev.
- **Quyết định ba nhánh** chấp nhận / hoãn / loại. Chi phí chỉ đếm *loại*; báo riêng tỉ lệ *hoãn*.

**Vấn đề dữ liệu:** test LangMap của oracle đã dùng hai lần (P2a, P2a'). Một v3 đo lại trên cùng test sẽ là chỉnh trên test.
Các nguồn độc lập:
- (a) MP3D, có nhãn region; cần duyệt tải và điều khoản dùng;
- (b) chấp nhận v2 và chuyển sang P2b. P2b vẫn là scene LangMap, nhưng là hệ khác (perception thật), và v3 chỉ được báo cáo
  như hậu kiểm.

## 29/11/2026: tải MP3D `house_segmentations` (người dùng duyệt; ToS Matterport do người dùng chấp nhận)

### Cách tải
- Script: `tools/objectnav/l3/fetch_mp3d_house.sh`, dùng `curl` tới đúng URL của `download_mp.py` chính thức. Script chính thức
  viết bằng Python 2 và chờ phím Enter để chấp nhận ToS; nó đã được đọc nhưng không chạy.
- Chạy detached bằng `setsid nohup`; log ở `~/dl/mp3d/fetch_house.log`; đầu ra ở `~/dl/mp3d/house_segmentations/v1/scans/<id>/`.
- Có thể chạy lại: zip đã qua `unzip -tq` thì bỏ qua. Khi xong, script ghi `SHA256SUMS.txt`.
- Lượng dữ liệu: 90 scan, 80–145 MB mỗi zip, tốc độ khoảng 1 MB/s, nên ước tính **khoảng 2,5–3,5 giờ**.

### Mỗi zip có gì (xem trên scan đầu, 17DRP5sb8fy)
- Các file `.house` (3,8 MB), `.ply` (129 MB), `.fsegs.json`, `.semseg.json`, `panorama_to_region.txt`.
- Trong `.house`:
  - `R`: region, nhãn ký tự, bbox, chiều cao;
  - `S ... F`: mặt sàn của region; các polygon nằm trong bản ghi `V`;
  - `O`: vật, kèm OBB;
  - `C`: category.
- **Lưu ý: header ghi #portals = 0.** Các dòng `P` có trong file là liên kết **panorama → region**, không phải cửa. Nếu mọi
  scan đều như vậy, MP3D v1 **không cho liên thông cửa**, và hall vẫn phải dựa vào hình học hoặc navmesh. Sẽ kiểm tra trên
  cả 90 scan khi tải xong.

**Chưa làm:** parser `.house`, bảng alias MP3D → taxonomy (viết trên train), bản đăng ký trước v3.

**Cập nhật 29/11 23:30:**
- Server TUM hay ngắt kết nối giữa chừng (curl 18) và DNS chập chờn (curl 6). Script đã được sửa để tải tiếp `.part` tối đa
  40 lần mỗi scan, và nhận tham số thứ tự tải (`~/dl/mp3d/order_train_first.txt`: train trước).
- Tốc độ thật khoảng 0,6 MB/s, giới hạn tổng ở phía server: mở thêm kết nối song song không tăng tổng.
- Đủ **61/61 scan train lúc 23:25**. Phần eval vẫn đang tải, **chưa đọc**.

## 29/11/2026: thống kê MP3D train, bảng alias, bản đăng ký trước P2a'' (oracle v3) — **NHÁP, chờ duyệt**

### Thống kê train (chỉ 61 scan train)
- Lệnh: `nice -n 19 .venv/bin/python -I tools/objectnav/l3/mp3d_train_stats.py --split configs/objectnav/splits/mp3d-benchmark.json --zips ~/dl/mp3d/house_segmentations/v1/scans --kb configs/objectnav/kb/nssearch-kb-v2.json --taxonomy configs/taxonomy-v1.json --out runs/objectnav/l3-mp3d-train-stats`
  → exit 0.
- Artifact: `runs/objectnav/l3-mp3d-train-stats/{REPORT.txt,names.tsv,regions.jsonl}`.
- Tổng: 1560 region. **Cả 61 scan đều có 0 portal**, nên MP3D v1 không cho liên thông cửa.

| Chức năng | n | diện tích (m², trung vị) | độ thon | vật KB/m² | desk–chair | bàn + ≥ 3 ghế | máy giặt | máy sấy | cầu thang | giường |
|---|---|---|---|---|---|---|---|---|---|---|
| hallway | 410 | 8,4 | **1,87** | **0,00** | 0,01 | 0,00 | 0,01 | 0,00 | **0,36** | 0,01 |
| other | 398 | 18,5 | 1,45 | 0,00 | 0,02 | 0,06 | 0,02 | 0,01 | 0,10 | 0,04 |
| bathroom | 268 | 5,5 | 1,44 | 0,43 | 0,00 | 0,00 | 0,16 | 0,00 | 0,02 | 0,00 |
| bedroom | 177 | 19,3 | 1,19 | 0,19 | 0,10 | 0,01 | 0,01 | 0,00 | 0,03 | **0,89** |
| living_room | 102 | 32,9 | 1,24 | 0,10 | 0,05 | 0,10 | 0,02 | 0,00 | 0,11 | 0,07 |
| office | 76 | 12,3 | 1,18 | 0,10 | **0,58** | 0,01 | 0,01 | 0,00 | 0,04 | 0,00 |
| kitchen | 54 | 28,8 | 1,25 | 0,14 | 0,07 | 0,13 | 0,09 | 0,02 | 0,11 | 0,06 |
| dining_room | 51 | 23,0 | 1,24 | 0,04 | 0,02 | **0,55** | 0,04 | 0,00 | 0,08 | 0,08 |
| utility | 24 | 7,5 | 1,25 | 0,31 | 0,00 | 0,00 | **0,75** | **0,46** | 0,00 | 0,00 |

Đọc bảng:
- Các luật quan hệ của v2 tách tốt trên dữ liệu độc lập: desk–chair cho office (0,58 so với ≤ 0,10 ở loại khác); bàn + ≥ 3 ghế
  cho dining (0,55 so với ≤ 0,13); máy giặt cho utility (0,75 so với 0,16 ở bathroom).
- Hall: độ thon cao nhất, mật độ vật KB bằng 0, cầu thang 0,36. Lưu ý: mã `s` (stairs) được gộp vào hallway theo bảng ánh xạ,
  nên tỉ lệ cầu thang một phần do định nghĩa nhãn.
- **Vật thưa:** chỉ 11,5 % instance khớp nhãn KB (bảng alias nâng lên 14,0 %, tính cả tường, sàn, trần). Nhiều region sẽ
  không có bằng chứng vật. Đó là lý do quyết định ba nhánh là bắt buộc.

### Bảng alias `configs/objectnav/l3/room-alias-v1.json` (viết tay từ `names.tsv` của train)
- Nguyên tắc: chỉ alias khi tên gốc **cùng loại vật** với nhãn KB, gồm từ đồng nghĩa, số nhiều, biến thể chính tả, và bộ phận
  ngụ ý cả vật (headboard → bed). **Không chọn theo phân bố chức năng của tên.**
- Ví dụ: pillows, cushion → pillow; bedframe, headboard → bed; sofa chair, recliner → armchair; bedside table, night table →
  nightstand; chest of drawers → dresser; monitor → computer monitor; washbasin, basin → sink; commode → toilet;
  countertop → counter; island → kitchen island; stove, range, cooktop → oven; washer, laundry machine, washer-dryer →
  washing machine; ottoman, footstool → stool; mantle, hearth → fireplace.
- Cố ý để trống vì mơ hồ: drawers, vanity, carpet, mat, computer, display, hot tub, bidet, urinal.
- Thêm danh sách tên cho luật (`rule_names`): ghế, bàn làm việc, bàn ăn, máy giặt, máy sấy, cầu thang.

### Bản đăng ký trước P2a'' — oracle v3 trên MP3D eval (NHÁP, **chưa chạy**, chờ người dùng duyệt)

**Mục tiêu:** kiểm tra v3 (§10.6) có giảm chi phí loại nhầm đích mà vẫn giữ độ đúng, trên dữ liệu **chưa từng dùng**.

**Dữ liệu:** 29 scan eval MP3D trong `configs/objectnav/splits/mp3d-benchmark.json`, mỗi scan đọc **một lần**. Region có
nhãn ngoài bảng ánh xạ §10.7 tính là other.

**Công thức (giá trị cố định trước khi chạy):**
- $P(t\mid r)=\sigma(b+S_t(r))$ với $b=\log(1/7)$.
- **Bằng chứng vật** $w^+_{t,o}=\max(0,\log\frac{p_{t,o}+0{,}05}{\bar p_o+0{,}05})$ từ KB v2. Mỗi nhãn KB tính **một lần**
  mỗi region. Nhãn lấy qua taxonomy-v1, rồi room-alias-v1 tra theo tên đầy đủ, rồi theo hai từ cuối, rồi danh từ chính.
- **Luật quan hệ** $R_j$, giữ giá trị v2; mỗi luật chỉ kích hoạt một lần mỗi region; khoảng cách đo theo tâm OBB trên mặt xy:

  | Luật | Điều kiện | Cộng vào |
  |---|---|---|
  | desk–chair | ghế cách bàn làm việc ≤ 1,0 m | office +2,0 |
  | desk–device | màn hình, laptop hoặc máy in cách bàn làm việc ≤ 1,5 m | office +1,0 |
  | table–chairs | bàn ăn có ≥ 3 ghế trong 1,2 m | dining_room +3,0 |
  | washer–dryer | máy giặt và máy sấy cách nhau ≤ 1,5 m | utility +1,5 |
  | dryer | có máy sấy quần áo | utility +1,5 |

- **Hình học** $G_k$, chỉ cộng cho hallway:
  - độ thon polygon ≥ 1,8: +1,0;
  - mật độ nhãn KB riêng biệt / m² < 0,05: +1,0;
  - có cầu thang: +1,5;
  - diện tích > 30 m² và độ thon < 1,3: −0,5. Luật này giữ từ v2; nó là luật loại trừ hình học viết tay.
- **Luật loại trừ** $E_m$, danh sách **đóng**:

  | Luật | Điều kiện | Trừ |
  |---|---|---|
  | E1 | có `bed` | −2,0 cho office, living_room, dining_room, kitchen |
  | E2 | có `toilet` hoặc `bathtub` | −2,0 cho kitchen, dining_room, living_room, office. **Không** trừ bedroom: en-suite là đa chức năng hợp lệ |
  | E3 | có `toilet` hoặc `bathtub` | −1,0 cho utility. Giữ từ v2 (`util_bath`) |
  | E4 | có `fridge`, `oven` hoặc `dishwasher` | −2,0 cho bedroom, bathroom |

- **Quyết định ba nhánh:** chấp nhận nếu $P\ge\tau_a=0{,}50$; hoãn nếu $0{,}10\le P<0{,}50$; loại nếu $P<\tau_r=0{,}10$.
  - Region không có bằng chứng nào có $P=\sigma(b)=0{,}125$, rơi vào **hoãn**: thiếu bằng chứng không phải là loại.
  - Một vật mạnh (khoảng 1,6) cho $P\approx0{,}41$, tức hoãn; hai vật mạnh, hoặc một vật mạnh cộng một luật, thì chấp nhận.
- **D-v3a, cần người dùng chọn:** có thêm luật **E0 "đã rõ là loại khác"** hay không. E0: nếu $S_t(r)=0$ và có
  $t'\neq t$ với $P(t'\mid r)\ge0{,}80$, thì loại $r$ cho $t$.
  - Không có E0: chỉ E1–E4 mới loại được, nên tỉ lệ loại nhiễu sẽ thấp.
  - E0 là luật quyết định, không trừ điểm, và chỉ dùng khi region có bằng chứng mạnh cho chức năng khác mà không có chút
    bằng chứng nào cho $t$.
  - Đề xuất: **có E0**, và báo thêm biến thể không E0 như chẩn đoán.

**Baseline cùng dữ liệu:** oracle v2 (frozen, `room_type_oracle_v2.py`, τ = 0,30, không có nhánh hoãn) chạy trên cùng
29 scan eval, với cùng đầu vào MP3D:
- footprint lấy từ polygon `.house`;
- mật độ vật tính từ các vật không thuộc nhóm cấu trúc;
- tên vật chỉ qua taxonomy-v1, **không** dùng alias của v3, đúng như v2 đã đóng băng.
Ngoài ra báo P2a, chỉ mức vật KB.

**Thước đo:**
- **M1:** top-1 trên các region có chức năng thuộc 8 loại và có ít nhất một bằng chứng (vật KB, luật hoặc G). Báo thêm
  độ phủ: tỉ lệ region có bằng chứng.
- **M2 mô phỏng**, vì MP3D không có task LangMap:
  - với mỗi scan, mỗi nhãn KB X có instance trong ≥ 2 region, và mỗi chức năng T có ≥ 1 region chứa X, tạo task
    "tìm X trong phòng T";
  - đích = các region chức năng T chứa X; nhiễu = các region khác chứa X;
  - một region đa chức năng (ví dụ "a" + "t" trong cùng nhãn) chỉ có một nhãn MP3D, nên không có đa nhãn thật; ghi rõ là
    hạn chế.
- Các số đo trên M2:
  - **hit:** ≥ 1 đích được chấp nhận;
  - **hit-or-defer:** ≥ 1 đích được chấp nhận hoặc hoãn;
  - **cost:** số đích bị **loại** trung bình mỗi task; hoãn không tính;
  - **tỉ lệ hoãn** của đích và của nhiễu;
  - **chấp nhận nhầm nhiễu:** tỉ lệ nhiễu được chấp nhận;
  - **loại đúng nhiễu.**
- **ECE** trên P của chức năng đúng/sai, 10 bin.

**Cổng, đều đo trên MP3D eval, cùng dữ liệu với baseline v2:**
- **G-cost:** cost(v3) ≤ 0,5 × cost(v2).
- **G-hit:** hit(v3) ≥ hit(v2) − 0,02.
- **G-dist:** chấp nhận nhầm nhiễu(v3) ≤ chấp nhận nhầm nhiễu(v2) + 0,05.
- **G-M1:** M1(v3) ≥ M1(v2) − 0,02.
- **G-ECE:** ECE(v3) ≤ 0,10.

PASS khi cả năm cổng đạt. Trượt bất kỳ cổng nào thì ghi FAIL: không chỉnh lại trên eval, mọi phân tích sau đó chỉ là hậu kiểm.

**Báo thêm (không phải cổng):**
- kết quả theo từng chức năng, theo kích thước scan, và theo biến thể không E0;
- chạy v3 trên HM3D **dev** làm kiểm tra thiết kế;
- **không chạy** trên HM3D test; nếu có chạy sau này thì ghi rõ là hậu kiểm.

**Thứ tự làm sau khi duyệt:**
1. Viết `room_type_oracle_v3.py`.
2. Chạy thử trên MP3D **train** và HM3D dev để bắt lỗi code, không chỉnh giá trị. Nếu phát hiện lỗi code thì sửa và ghi lại;
   nếu thấy cần chỉnh giá trị thì dừng và hỏi lại.
3. Đóng băng bằng SHA256 (`FROZEN.sha256`).
4. Đọc eval một lần.
5. Ghi kết quả.

**Hạn chế đã biết:**
- nhãn MP3D chỉ có một nhãn mỗi region;
- vật thưa;
- không có portal;
- M2 là mô phỏng, không phải task ngôn ngữ thật;
- mã `s` và `e` được gộp vào hallway.

### Quyết định của người dùng (30/11) — bản đăng ký P2a'' được **duyệt**
- **v3 chính không có E0.** E1–E4 giữ nguyên. Không có bằng chứng thì hoãn. Có bằng chứng mạnh cho loại khác **không** tự
  động loại T. Chỉ bằng chứng loại trừ có cơ sở rõ ràng mới được loại ứng viên.
- **E0 là biến thể phụ (ablation) đăng ký trước:** chạy cùng lần, chỉ báo cáo. **Không dùng để chọn phiên bản** trên eval.
  Cấu hình đánh giá và năm cổng chỉ áp dụng cho v3 không E0.
- Định nghĩa E0 cho ablation: loại r cho t nếu phần bằng chứng **dương** cho t (vật + luật + G dương) bằng 0, và tồn tại
  t' ≠ t với P(t'|r) ≥ 0,80.

### Chi tiết cài đặt chốt trước khi chạy eval (không phải giá trị mới)
- **Tập task M2:** định nghĩa một lần, chung cho mọi hệ. Nhãn vật X lấy qua taxonomy-v1 cộng room-alias-v1, để v2 và v3
  được chấm trên **cùng** tập task. Riêng v2 vẫn chỉ nhìn tên qua taxonomy-v1 khi tính điểm.
- **Footprint cho v2 trên MP3D:**
  - diện tích và độ thon lấy từ polygon `.house`, như `mp3d_house.polygon_shape`;
  - `furn_density` = số vật có tên ngoài tập STRUCT của `region_footprint.py`, chia cho max(diện tích, 0,1);
  - thêm hai tên đánh dấu vô hiệu của MP3D (`remove`, `delete`, mpcat40 `void`) vào STRUCT, để không thổi phồng mật độ của v2;
  - region không có polygon sàn thì không có G.
- **Cầu thang** (v3): tên gốc chứa `stair`, hoặc mpcat40 = `stairs`. Đây đúng là định nghĩa đã dùng trong thống kê train.
- **Thiết bị office** (v3): nhãn KB `computer monitor`, `laptop` hoặc `printer`.
- **Ghế** (v3): danh từ chính là `chair`. **Bàn ăn:** danh sách `dining_table_exact`.
- **Mật độ KB** (v3): số nhãn KB riêng biệt chia cho max(diện tích, 1,0).

## 30/11/2026: kết quả P2a'' (oracle v3) trên MP3D eval — **OVERALL FAIL** (trượt G-hit 0,005)

### Trạng thái
- implemented: `tools/objectnav/l3/room_type_oracle_v3.py`.
- correctness-verified: chạy thử trên MP3D train (exit 0) và soi tay từng region. Không phát hiện lỗi code; không giá trị nào
  bị đổi sau khi chạy thử.
- runtime-validated: không áp dụng (oracle offline, đọc GT của evaluator).

### Lệnh và artifact
- Chạy thử, train (không phải cổng):
  `nice -n 19 .venv/bin/python -I tools/objectnav/l3/room_type_oracle_v3.py --split train --splits configs/objectnav/splits/mp3d-benchmark.json --zips ~/dl/mp3d/house_segmentations/v1/scans --kb configs/objectnav/kb/nssearch-kb-v2.json --taxonomy configs/taxonomy-v1.json --alias configs/objectnav/l3/room-alias-v1.json --out runs/objectnav/l3-room-type-oracle-v3`
  → exit 0. Năm cổng đều qua trên train: cost 0,024 so với 0,255; hit 0,826 so với 0,814; ECE 0,089.
- Đóng băng: `runs/objectnav/l3-room-type-oracle-v3/FROZEN.sha256` (8 file, 30/11 05:50), ghi **trước** khi đọc eval.
- Eval, đọc **một lần**: cùng lệnh với `--split eval` → exit 0. Artifact: `REPORT_eval.txt`, `regions_eval.jsonl`.
- Eval cũng có **0 portal** ở cả 29/29 scan, kiểm tra sau lần chạy eval.

### Kết quả eval (29 scan, 471 region có chức năng, 534 task M2 mô phỏng, 1,75 đích mỗi task)

| Hệ | M1 top-1 | hit | hit-or-defer | cost / task | đích hoãn | nhiễu: chấp nhận / loại / hoãn | ECE |
|---|---|---|---|---|---|---|---|
| P2a | 0,780 (300 có bằng chứng) | 0,728 | 0,728 | 0,348 | — | 0,122 / 0,878 / — | — |
| v2 (frozen) | 0,841 | **0,826** | 0,826 | 0,247 | — | 0,226 / 0,774 / — | 0,065 |
| **v3 (chính)** | **0,854** | 0,801 | **0,985** | **0,017** | 0,141 | **0,175** / 0,260 / 0,565 | 0,092 |
| v3 + E0 (ablation) | 0,854 | 0,801 | 0,985 | 0,017 | 0,141 | 0,175 / 0,325 / 0,500 | — |

| Cổng | Kết quả |
|---|---|
| G-cost | 0,017 ≤ 0,5 × 0,247 → **PASS** (giảm 93 %) |
| G-hit | 0,801 ≥ 0,826 − 0,02 = 0,806 → **FAIL** (thiếu 0,005) |
| G-dist | 0,175 ≤ 0,226 + 0,05 → **PASS** (v3 còn chấp nhận nhầm ít hơn v2) |
| G-M1 | 0,854 ≥ 0,841 − 0,02 → **PASS** |
| G-ECE | 0,092 ≤ 0,10 → **PASS** |

Hit theo chức năng, v2 → v3:

| Chức năng | v2 | v3 |
|---|---|---|
| bedroom | 0,92 | 0,97 |
| bathroom | 0,95 | 0,95 |
| kitchen | 0,86 | 0,86 |
| living | 0,95 | 0,86 |
| dining | 0,67 | 0,48 |
| office | 0,41 | 0,59 |
| hall | 0,38 | 0,26 |
| utility | 0,75 | 0,44 (16 task) |

Cost của v3 theo chức năng đều ≤ 0,05, trừ dining 0,15.

**Kết luận theo đăng ký: FAIL.** Không chỉnh lại trên eval. Mọi phân tích dưới đây là hậu kiểm.

### Hậu kiểm (không phải cổng; không được dùng để chọn giá trị trên eval này)
- Mục tiêu chính của v3 đạt rõ:
  - cost loại nhầm đích giảm từ 0,247 xuống 0,017;
  - 98,5 % task còn ít nhất một đích được chấp nhận hoặc hoãn;
  - v3 chấp nhận nhầm ít nhiễu hơn v2;
  - M1 tăng.
- G-hit trượt vì **ngưỡng chấp nhận chặt hơn**: τ_a = 0,50 so với τ = 0,30 của v2. Một vật mạnh chỉ cho P khoảng 0,41, nên
  rơi vào hoãn. Phần hit mất (dining, hall, utility, living) chủ yếu chuyển sang hoãn, không bị loại.
  - Đây là đánh đổi có chủ đích giữa chấp nhận và hoãn.
  - Cổng G-hit so v3 với v2 không có nhánh hoãn, nên nó phạt việc hoãn như thể đó là trượt.
- E0 không đổi hit, cost hay số nhiễu bị chấp nhận. E0 chỉ chuyển 6,5 % nhiễu từ hoãn sang loại.
- Bảng alias không thay đổi tình trạng vật thưa của MP3D: P2a chỉ có bằng chứng ở 300/471 region.
- Hall vẫn yếu, hit 0,26. Không có portal, nên hall chỉ dựa vào hình học.

### Hướng tiếp (cần người dùng quyết; nếu đổi τ_a thì cần đăng ký mới và dữ liệu mới, không dùng lại MP3D eval)
- (a) Chấp nhận v3 như kết quả FAIL có giải thích. Mang cơ chế ba nhánh sang P2b: hoãn nghĩa là Find nhìn thêm. Cổng của P2b
  đo trên hành vi tìm thật, nơi hoãn có giá trị.
- (b) Đăng ký lại cổng hit dưới dạng hit-or-defer. Việc này chỉ hợp lệ trên dữ liệu mới.

## 30/11/2026: người dùng chọn "mang v3 sang P2b"; chuẩn bị không cần sim

### Trạng thái sim
- test840 (worktree find-v5) đang chạy, 322/840 tập lúc 05:56, khoảng 3,5 phút mỗi tập.
- Ước tính xong khoảng **trưa 1/12**. Vì chỉ chạy một sim mỗi lúc, P2b **chưa chạy được**.

### Lõi v3 dùng được cho P2b: `tools/objectnav/l3/room_type_v3_core.py`
- `RoomTypeV3.score(objs, shape)` nhận vào danh sách vật (tên, tâm xy) và hình dạng region (diện tích, độ thon). Nó không phụ
  thuộc nguồn: GT, detector hay HOV-SG đều dùng được.
- Hằng số import thẳng từ bản frozen `room_type_oracle_v3.py`.
- **correctness-verified:** chạy lại trên 1560 region MP3D train, so với `regions_train.jsonl` của bản frozen → **0 lệch**
  (P, quyết định A/D/R và luật kích hoạt). Lệnh kiểm nằm inline trong phiên, exit 0.

### Kiểm tra v3 trên HM3D LangMap **dev** (báo thêm theo bản đăng ký P2a'', không phải cổng; dev đã dùng để thiết kế nên là số trong mẫu)
- Lệnh: `nice -n 19 .venv/bin/python -I tools/objectnav/l3/room_type_v3_hm3d_dev.py ... --out runs/objectnav/l3-room-type-oracle-v3`
  → exit 0. Artifact: `REPORT_hm3d_dev.txt`. Đơn vị là **region** đích/nhiễu duy nhất mỗi task, nên số của v2 khác
  REPORT_dev của P2a' (P2a' đếm theo vật).

| Hệ | top-1 | hit | hit-or-defer | cost / task | chấp nhận nhầm nhiễu | ECE |
|---|---|---|---|---|---|---|
| v2 | 0,856 | 0,856 | 0,856 | 0,233 | 0,095 | 0,060 |
| v3 | 0,878 | **0,914** | **1,000** | **0,000** | **0,048** | 0,093 |

- Hit theo phòng của v3 (hit / hit-or-defer):
  - Dining 1,00 / 1,00 (v2: 0,50);
  - Hall 0,51 / 1,00 (v2: 0,41);
  - Laundry 0,68 / 1,00 (v2: 0,79);
  - Living 0,92 / 1,00.
- Ngược với MP3D eval, trên HM3D v3 không mất hit. Một lý do khả dĩ: HM3D có nhiều vật hơn, nên region đủ bằng chứng để vượt
  τ_a = 0,50. Đây là giả thuyết, chưa kiểm.

### Quyết định D-P2b (người dùng, 30/11)
- Dữ liệu: **LangMap dev** để phát triển và kiểm pipeline; **LangMap test** là cổng chính thức, đọc một lần sau khi đóng băng.
- Ngưỡng giữ nguyên theo plan §10.8: cost ≤ 0,10, hit-or-defer ≥ 0,90, chấp nhận nhầm nhiễu ≤ 0,20, ECE ≤ 0,12.
- Báo cáo phải ghi giới hạn nhiễm: nhãn LangMap test đã dùng ở P2a, ở P2a' và trong chẩn đoán dẫn tới thiết kế v3.
- Chưa tải mesh MP3D.

## 30/11/2026: pipeline P2b (code, chưa chạy sim) và bản đăng ký trước P2b

### Trạng thái
- **implemented**, chưa chạy sim; test840 vẫn đang chạy.
- **correctness-verified**, nhưng chỉ trên dữ liệu tổng hợp và một run giả lập:
  - `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_l3_p2b.py tests/test_objectnav_b4_rooms.py` → 14 passed, exit 0;
  - test hồi quy `tests/test_objectnav_{b3,episodes,find_skill,instance_episodes,paper_b0,paper}.py` → 84 passed, exit 0;
  - chạy khô `p2b_eval.py` trên một run giả lập (region agent = region GT, vật = vật GT, dev `TEEsavR23oF/room_2`) → exit 0.
    Đúng như kỳ vọng: tầng (iii) trùng tầng (ii) và cả 10 region được ghép.
- **runtime-validated: chưa.** Cần smoke trên sim.

### Thành phần (đều trong worktree l3)
- `src/neusymnav/objectnav/paper/b0.py`: thêm hook **thụ động** `_on_detection` cho mọi detection của view mới. Mặc định không
  làm gì, nên quyết định của B0/B3/Find không đổi.
- Hai file chép **nguyên văn** từ checkout chính: `src/neusymnav/objectnav/paper/b4/{rooms.py,scene_graph.py}` (B4 v4:
  `IncrementalRooms` HOV-SG, `ObjectLayer`, `FullSceneGraph`). Kèm `tests/test_objectnav_b4_rooms.py`.
- `src/neusymnav/objectnav/langmap_episodes.py`: tập `langmap_room`, split `dev` / `test` theo `iin_text-val-dev.json`, bỏ các
  tập bị README loại.
  - **Ràng buộc:** Find v2g chỉ tìm được 6 lớp mục tiêu, nên chỉ giữ các tập có lớp LangMap quy được về 6 lớp đó (`FIND_GOAL`:
    chair/armchair → chair, couch/sofa → sofa, tv/television → tv_monitor, bed, toilet, plant).
  - Kết quả: **dev 40 tập, test 205 tập** (trong tổng 374 / 1915 tập room-level).
  - Mục tiêu của Find là lớp vật, không phải phòng. Quỹ đạo chỉ là nguồn view cho classifier.
- `src/neusymnav/objectnav/l3/p2b.py` (`--policy find-p2b`): Find v2g giữ nguyên, cộng recorder thụ động dùng `FullSceneGraph`
  của B4 v4 với đúng thiết lập của `paper-b4-v4.json`.
  - Thiết lập: depth stride 4, segment mỗi 5 view, SigLIP temperature 0,01, KB v2.
  - Cứ 25 view và ở cuối tập, lưu một snapshot gồm lưới nhãn phòng 0,10 m, vật, và belief B4 của từng phòng, vào
    `evidence/<tag>.p2b.json.gz`.
- `tools/objectnav/l3/p2b_gt.py` (evaluator-only): footprint sàn của từng region GT trên lưới 0,10 m, độ cao sàn, vật GT và ánh xạ
  vật → region. Đã chạy cho 36 scene LangMap → `runs/objectnav/l3-p2b-gt/` (exit 0).
  - Frame canonical = toạ độ `semantic.glb`, kiểm trên `wardrobe_9`.
- `tools/objectnav/l3/p2b_eval.py`: ba tầng (i)/(ii)/(iii) cộng baseline B4, cổng và báo cáo.
- `tools/objectnav/l3/run_p2b.sh`: chạy test đơn vị, sim, rồi đánh giá; resume được; có kiểm tra freeze trước khi chạy test.

### Bản đăng ký trước P2b (điền chi tiết cho §10.8 đã duyệt; chi tiết mới được chỉnh trên dev, phải ghi lại trước freeze)
- **Hệ:** `--policy find-p2b --policy-config configs/objectnav/find-iin-v2g.json`, giao thức paper. Classifier v3 dùng giá trị
  frozen P2a'' (`room_type_v3_core.py`, khớp bản frozen trên 1560 region).
- **Đơn vị chấm:** task LangMap room-level có ≥ 1 region đích **đã quan sát**. Các khái niệm dùng trong chấm:
  - Trên tầng của robot: |độ cao sàn − z robot| < 0,5 m.
  - Region GT đã quan sát: ≥ 30 % số ô sàn nằm trong một phòng của agent.
  - Ghép phòng agent với region GT: một-một, tham lam theo IoU ô sàn, IoU ≥ 0,3.
  - Gán vật vào phòng: theo ô chứa vật, nếu không có thì lấy nhãn phổ biến nhất trong bán kính 0,5 m.
  - Region đích không ghép được có kết quả **U**: không tính là chấp nhận hay hoãn, và cũng không tính là loại.
- **Ba tầng và baseline:**
  - (i) vật GT, region GT;
  - (ii) vật detector, region GT;
  - (iii) vật detector, phòng HOV-SG;
  - B4: belief SigLIP + KB, chấp nhận argmax; chỉ mô tả.
- **Snapshot** ở 25 %, 50 % và 100 % số view. **Cổng chỉ ở 100 %**.
- **Cổng** (tầng iii, snapshot cuối, LangMap **test**, đọc một lần):
  - cost ≤ 0,10;
  - hit-or-defer ≥ 0,90;
  - chấp nhận nhầm nhiễu ≤ 0,20;
  - ECE ≤ 0,12.
- **Thứ tự:**
  1. `run_p2b.sh l3-p2b-smoke3 dev 3`, để kiểm runtime.
  2. `run_p2b.sh l3-p2b-dev40 dev`, khoảng 2,5 giờ.
  3. Sửa lỗi pipeline nếu có. Nếu thấy cần chỉnh tham số ghép/chấm thì ghi lý do trước.
  4. Đóng băng: `runs/objectnav/l3-p2b-freeze/FROZEN.sha256` gồm `p2b.py`, `langmap_episodes.py`, `b0.py`, `b4/rooms.py`,
     `b4/scene_graph.py`, `p2b_eval.py`, `p2b_gt.py`, `room_type_v3_core.py`, `room_type_oracle_v3.py`,
     `room_type_oracle_v2.py`, `find-iin-v2g.json`, KB, taxonomy, alias, cùng các file GT.
  5. `run_p2b.sh l3-p2b-test205 test`, khoảng 12 giờ, **một lần**.
- **Giới hạn bắt buộc ghi kèm kết quả:**
  - **Nhiễm:** nhãn LangMap test đã dùng ở P2a, ở P2a' và trong chẩn đoán dẫn tới thiết kế v3. Phần perception và HOV-SG chưa
    chạm test.
  - Chỉ 205 / 1915 tập test, giới hạn ở 6 lớp vật của Find.
  - Find dừng khi thấy vật, nên tập region được quan sát phụ thuộc policy.
  - Hình dạng region GT ở tầng (i)/(ii) là của cả region, không chỉ phần đã thấy.
  - Mỗi tập chỉ phân vùng phòng trên một tầng; IncrementalRooms bỏ điểm thấp hơn 0,3 m so với đế.

### Quyết định (người dùng, 30/11): giữ P2b đứng riêng trước L3b
- Phương án đã cân nhắc: gộp P2b vào L3b. Lượt A là Find không có phòng (chính là `find-p2b`, vừa làm baseline vừa cho chẩn
  đoán v3); lượt B là Find có `in_room` dùng v3.
- Người dùng chọn **giữ thứ tự cũ cho an toàn**: smoke3, rồi dev40, rồi freeze, rồi test205 của P2b, xong mới làm L3b.
- Lượt P2b vẫn dùng lại được làm baseline không-phòng cho L3b sau này, vì cùng tập, cùng policy.

## 30/11/2026: B1 trên đúng tập con P2b/L3b, và thiết kế `in_room` trên giấy (trong lúc chờ sim)

### B1 trên tập con 6 lớp
- Script: `tools/objectnav/l3/b1_subset_stats.py`. Chỉ thống kê cấu trúc task, không có mô hình.
- Lệnh: `PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/b1_subset_stats.py --gt runs/objectnav/l3-p2b-gt` → exit 0.

| | dev 40 | test 205 (190 trong 8 loại KB) |
|---|---|---|
| task có vật cùng loại ngoài tập đích | 52,5 % | 50,5 % |
| ... ở phòng khác loại (`in_room` lọc được) | 52,5 % | 50,5 % |
| ... chỉ ở phòng cùng loại | 0 % | 0 % |
| vật gần điểm xuất phát nhất là nhiễu phòng sai | 42,5 % | 33,7 % |

- Có 15 tập test có loại phòng ngoài 8 loại KB (Rec room). Với các tập này, `scope` bị bỏ.
- ⇒ B1 **QUA** trên tập con, khớp với 51,5 % của P1 trên toàn bộ. Tập đích LangMap mức phòng gồm mọi phòng cùng loại, nên
  mọi vật nhiễu đều ở phòng khác loại.

### Thiết kế `in_room`: `docs/objectnav/L3b-inroom-design.md` (chỉ thiết kế, code sau P2b)
- Ánh xạ: v3 A → `accept`, D → `pending` (hoãn, có revival), R → `reject`.
- Ứng viên bị reject ra khỏi settle pool nhưng vẫn được chấm lại (soft).
- Settle xếp hạng: accept trước, rồi pending theo P.
- Owner duy nhất: region ID do `IncrementalRooms` của policy giữ. Vật lấy từ `ContextObjects` cộng `CandidateMemory` qua
  adapter chỉ đọc; `ObjectLayer` của B4 không vào đường quyết định.
- H3 (khám phá theo phòng) là config riêng, làm sau H2.
- **Chờ người dùng quyết:**
  - (1) khi chỉ còn ứng viên bị reject: fallback dừng ở P cao nhất, hay không STOP;
  - (2) cổng H2 báo trên test205 thay vì dev40, vì dev quá nhỏ: +3 tập trên dev ≈ +7,5 điểm SR.
- **Quyết định của người dùng (30/11):**
  - (1) khi chỉ còn ứng viên bị reject: **dừng** ở ứng viên có P cao nhất;
  - (2) cổng H2 báo trên **test205**, kèm số tập thắng/thua theo cặp. Dev chỉ dùng để bắt lỗi.

## 30/11/2026: sửa lỗi bước watershed của phân vùng phòng (trước freeze P2b; người dùng duyệt "sửa")

### Lỗi
- **Phát hiện khi:** vẽ hình minh hoạ pipeline.
- **Nguyên nhân:** bước (B5) trong `paper/b4/rooms.py`, chép nguyên văn từ B4, dùng `scipy.ndimage.watershed_ift`. Hàm này không
  loang đều trên mặt phẳng; mà bản đồ chặn là nhị phân (tường 255 / sàn 0), nên mọi ô sàn cùng độ cao.
  - Hành lang 20 ô, hạt giống ở ô 2 và ô 17: một hạt chiếm 19/20 ô.
  - Căn nhà tổng hợp (phòng ngủ 16 m², phòng khách 24 m², hành lang 15 m²):
    - phòng ngủ chỉ nhận 8,4 m²;
    - vành sát tường của phòng ngủ và phòng khách bị gán cho một vùng 29,6 m² cùng với hành lang.
- **Hệ quả nếu không sửa:**
  - diện tích và độ thon sai, nên luật hall sai;
  - vật kê sát tường bị gán nhầm phòng.
  - Tầng (iii) của P2b sẽ đo lỗi này thay vì đo v3.
- **Kết quả B4 cũ** (checkout chính) chạy với lỗi này. Mức ảnh hưởng tới B4 **chưa đo**.

### Sửa (chỉ trong worktree l3)
- Thêm `RoomSegConfig.flood`, mặc định `'geodesic'`:
  - mỗi hạt lan thêm một vòng 4 láng giềng mỗi lượt, trên ô sàn;
  - sau đó lan qua tường và vùng ngoài cho các ô không hạt nào tới được;
  - về bản chất tương đương `cv2.watershed` của HOV-SG trên bản đồ nhị phân;
  - khi hai hạt tới cùng lúc, nhãn lớn hơn thắng (tất định).
- `flood='ift'` giữ lại hành vi của B4 để chạy lại khi cần.
- **Hiệu ứng còn lại, có sẵn trong HOV-SG:** mặt nạ "đã thấy" ở bước 2 bị làm mờ và closing, nên phình khoảng 0,3 m qua tường
  ngoài. Phòng giáp tường ngoài vì vậy rộng hơn một chút (phòng ngủ 17,6 m² so với 16 m² thật).
- **Thời gian chia phòng:** khoảng 31 ms so với 11 ms trên căn nhà mẫu.

### Kiểm chứng
- `tests/test_l3_rooms_flood.py` gồm 4 test: hành lang, tường chắn, nhà 3 phòng, và tuỳ chọn `ift` tái hiện lỗi.
- Lệnh: `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_l3_rooms_flood.py tests/test_objectnav_b4_rooms.py tests/test_l3_p2b.py`
  → **18 passed**, exit 0.
- Chưa kiểm trên nhà HM3D thật. Smoke P2b sẽ là lần đầu.
- Danh sách freeze của P2b đã gồm `b4/rooms.py`, và bản sửa đã nằm trong file đó.

### Chạy lại cổng A của B4 với bản sửa (người dùng yêu cầu, 30/11)

**Cách chạy:**
- Dùng tool của checkout chính, `tools/objectnav/b4/room_gate_a.py`, không sửa. Wrapper
  `runs/objectnav/l3-gate-a-recheck/gate_a_l3.py` nạp `rooms.py` của l3 và đặt `flood`.
- Dữ liệu: evidence của `paper-b3-v5-dev60` cộng `paper-b3-v1-devx107`; 167 tập, 6316 lần cập nhật, GT gtv2.
- Python hệ thống, như lần chạy gốc; nice 19.
- Lệnh: `python3 gate_a_l3.py <l3> tools/objectnav/b4/room_gate_a.py <ift|geodesic> --runs paper-b3-v5-dev60,paper-b3-v1-devx107 --out ...`
  → exit 0.
- Artifact: `runs/objectnav/l3-gate-a-recheck/hovsg-dev167-gtv2-{ift,geodesic}.json`.

| | gộp (≤ 0,20) | cắt vụn (≤ 1,5) | phủ | ổn định ID (≥ 0,80) | ms trung vị / p95 (≤ 20 / 50) |
|---|---|---|---|---|---|
| B4 gốc (journal 22/11, `hovsg-dev167-gtv2-kmetre`) | 0,321 | 1,265 | 0,785 | 0,984 | 13,7 / 28,7 |
| l3, `ift` (tái hiện) | **0,321** | **1,265** | **0,785** | **0,984** | 12,9 / 29,1 |
| l3, `geodesic` (đã sửa) | **0,287** | **1,172** | **0,814** | **0,985** | **54,7 / 140,5** |

**Đọc kết quả:**
- **Harness đúng:** chế độ `ift` tái hiện chính xác mọi số đo chất lượng của B4.
- **Lỗi chỉ giải thích một phần thất bại của cổng A:**
  - gộp giảm 0,321 → 0,287 (−11 %), **vẫn trượt** ngưỡng 0,20;
  - cắt vụn và độ phủ đều tốt hơn; ổn định ID giữ nguyên.
  - Kết luận "HOV-SG incremental trượt ngưỡng gộp" của B4 **vẫn đúng** sau khi sửa. Phần lớn lỗi gộp là do thuật toán
    (phòng nối thông, cửa rộng), không phải do lỗi loang.
- **Vấn đề mới: thời gian.** Bản sửa chậm gấp khoảng 4 lần: trung vị 55 ms, p95 140 ms, nên **trượt ngưỡng thời gian của
  cổng A**. Nguyên nhân: số vòng loang tỉ lệ với đường kính nhà.
  - Với recorder thụ động của P2b, mức này chấp nhận được: mỗi 5 view, trung bình khoảng 11 ms mỗi view.
  - Với L3b online, cần tối ưu. Hướng khả dĩ: watershed trên bề mặt không phẳng (âm distance transform) thay vì loang từng
    vòng. **Chưa làm.**
- **Kết luận B4 v1–v4 (DEV167):** chưa chạy lại vì cần sim. Phân vùng sau khi sửa chỉ tốt hơn vừa phải, nên khó đảo được
  kết luận; nhưng chưa kiểm.

### Tối ưu tốc độ bước loang (người dùng: "tối ưu ngay", 30/11 tối)
- **`_flood` mới, BFS theo frontier:** mỗi vòng chỉ xét các ô vừa được gán ở vòng trước, thay vì quét lại cả lưới. Khi hai
  nhãn tới cùng lúc, nhãn lớn thắng, giữ y quy tắc cũ. Bản tham chiếu giữ lại dưới tên `_flood_dilate`, chỉ dùng cho test.
- **Vòng 2** (loang qua tường) **chỉ chạy khi có ô sàn mà không hạt nào tới được**, và dừng ngay khi các ô đó có nhãn.
  Kết quả cuối không đổi, vì mọi ô khác bị xoá về 0 sau đó.
- **Test:** `tests/test_l3_rooms_flood.py` có 5 test, thêm phép so khớp với bản tham chiếu trên 200 bản đồ ngẫu nhiên.
  - `pytest tests/test_l3_rooms_flood.py` → 5 passed;
  - cùng `test_objectnav_b4_rooms.py` và `test_l3_p2b.py` → pass.
- **Cổng A, 167 tập** (`hovsg-dev167-gtv2-geodesic-fast.json`), đo trong lúc test840 vẫn chạy song song:
  - chất lượng **giống hệt** bản sửa chậm: gộp 0,287, cắt vụn 1,172, phủ 0,814, ổn định ID 0,985;
  - thời gian: trung vị **17,8 ms**, p95 **38,6 ms** (bản chậm: 54,7 / 140,5; B4 gốc: 13,7 / 28,7). **Đạt** ngưỡng thời
    gian 20 / 50 ms.
  - Cổng A vẫn trượt duy nhất ở ngưỡng gộp (0,287 so với 0,20).
- **Sự cố khi thử nghiệm:**
  - Một biến thể thử nghiệm (frontier có trùng lặp) ăn khoảng 10 GB RAM. OOM killer dọn cả scope của ứng dụng Claude, và
    **test840 bị dừng ở tập 364**.
  - Đã chạy lại test840 trong unit systemd riêng `nsnav-test840` (`systemd-run --user`); code đã kiểm là không đổi.
    Không mất tập nào đã xong.
  - Từ nay mọi thử nghiệm của tôi đặt trần bộ nhớ (`ulimit -v`).

## 30/11/2026 tối: giảm tỉ lệ gộp phòng trên dev (người dùng chọn), **đăng ký trước khi chạy biến thể**

**Dữ liệu:**
- Evidence cổng A của B4: `paper-b3-v5-dev60` cộng `paper-b3-v1-devx107`, 167 tập, 6316 lần cập nhật.
- 6 scene của dữ liệu này (TEEsavR23oF, LT9Jq6dN3Ea, wcojb4TFT35, qyAac8rV8Zk, bCPU9suPUw9, k1cupFYWXJ6) **trùng đúng 6 scene dev
  LangMap**, nên không chạm test P2b.
- Mọi thay đổi chọn ở đây phải ghi lại trước khi freeze P2b.

**Sửa kèm:** đường `method='voronoi'` cũng dùng `watershed_ift` ở bước lấp; nay dùng `_flood` theo `cfg.flood`.
Test `test_l3_rooms_flood.py` và `test_objectnav_b4_rooms.py` → 11 passed.

**Danh sách biến thể, cố định trước, chỉ một vòng:**

| | Phương án | Thay đổi so với mặc định (hovsg, flood geodesic) |
|---|---|---|
| V0 | baseline | — |
| V1 | Voronoi (Bormann 2016) | `method='voronoi'`, tham số mặc định |
| V2 | tường nhạy hơn | `wall_min_hits=1` |
| V3 | lưới mịn | `downsample=1` (5 cm) |
| V4 | dải tường dày hơn | `wall_band_m=(1.2, 2.2)` |
| V5 | Voronoi, cửa rộng | `method='voronoi'`, `vor_door_max_m=0.9` (cửa tới 1,8 m) |

**Ràng buộc**, mọi biến thể đều phải đạt:
- cắt vụn ≤ 1,5;
- ổn định ID ≥ 0,80;
- phủ ≥ 0,75;
- thời gian trung vị ≤ 20 ms và p95 ≤ 50 ms (đo khi test840 chạy song song).

**Luật chọn:** trong các biến thể đạt ràng buộc, chọn biến thể có tỉ lệ gộp thấp nhất, **chỉ khi** gộp ≤ gộp(V0) − 0,02.
Nếu không biến thể nào thoả, giữ V0. Báo thêm phân tách gộp theo loại tiếp giáp (tường / cửa / thông) cho V0 và biến
thể được chọn. Không thử tổ hợp hay vòng 2 nếu người dùng chưa đồng ý.

### Kết quả 6 biến thể (167 tập dev; thời gian đo khi test840 chạy song song)
- Lệnh: `bash runs/objectnav/l3-merge-dev/run_variants.sh` → exit 0.
- Artifact: `runs/objectnav/l3-merge-dev/{V0..V5}.json`, `run_variants.log`.

| | Gộp | Cắt vụn | Phủ | Ổn định ID | ms trung vị / p95 | Gộp: tường / cửa / thông | Ràng buộc |
|---|---|---|---|---|---|---|---|
| V0 hovsg | 0,287 | 1,172 | 0,814 | 0,985 | 17,6 / 38,2 | 0,183 / 0,340 / 0,846 | đạt |
| V1 voronoi | 0,267 | 1,193 | 0,814 | 0,987 | 31,9 / 76,6 | 0,170 / 0,302 / 0,863 | **trượt thời gian** |
| V2 wall_min_hits 1 | 0,269 | 1,148 | 0,793 | 0,988 | 17,4 / 39,4 | 0,172 / 0,295 / 0,850 | đạt |
| V3 lưới 5 cm | 0,288 | 1,206 | 0,828 | 0,980 | 39,3 / 92,7 | 0,192 / 0,339 / 0,796 | **trượt thời gian** |
| V4 dải tường 1,2–2,2 m | 0,311 | 1,154 | 0,797 | 0,988 | 16,2 / 37,4 | 0,206 / 0,357 / 0,854 | đạt |
| V5 voronoi, cửa 1,8 m | 0,267 | 1,205 | 0,814 | 0,986 | 28,9 / 72,6 | 0,170 / 0,301 / 0,861 | **trượt thời gian** |

**Áp luật đã đăng ký:**
- Các biến thể đạt ràng buộc là V0, V2 và V4. Gộp thấp nhất là V2 = 0,269.
- Ngưỡng để được chọn là ≤ 0,287 − 0,02 = 0,267, nên V2 **không** đạt (thiếu 0,002).
- ⇒ **Giữ V0** (hovsg, flood geodesic). Không đổi cấu hình phân vùng của P2b.

**Đọc kết quả (mô tả, không dùng để chọn thêm):**
- Mọi biến thể chỉ giảm gộp được tối đa khoảng 0,02.
- Phần gộp chủ yếu nằm ở **phòng nối qua cửa (≈ 0,30–0,36)** và **phòng nối thông (≈ 0,80–0,86)**. Không núm chỉnh nào của
  thuật toán chia phòng tách được hai loại này: phòng nối thông không có vách, còn cửa thì bị bản đồ dở dang làm mờ.
- ⇒ Phải xử lý gộp **ở tầng suy luận chứ không ở tầng phân vùng**:
  - v3 đa nhãn và nhánh hoãn (đã có);
  - về sau, chấm `in_room` theo **cụm vật quanh ứng viên** thay vì cả vùng phòng (ý R1 đã bàn).
- Không chạy vòng 2: chưa có đồng ý của người dùng, và dư địa nhỏ.

## 30/11/2026 tối: đo trước thiệt hại do gộp phòng lên v3, offline trên dev — **đăng ký trước khi chạy**

**Câu hỏi:**
- Phân vùng HOV-SG online (gộp 0,287) làm v3 mất bao nhiêu khi đã cố định vật là GT?
- `in_room` theo **vùng lân cận ứng viên** có lấy lại được phần đó không?

Không phải cổng: kết quả chỉ mô tả, dùng để định hướng thiết kế L3b.

**Dữ liệu:**
- Quỹ đạo và depth: evidence của `paper-b3-v5-dev60` cộng `paper-b3-v1-devx107` (167 tập ObjectNav B3) trên 6 scene dev LangMap.
- Phân vùng: `IncrementalRooms` của l3, cấu hình V0 (hovsg, flood geodesic), cập nhật mỗi 5 frame, như cổng A.
- Vật và region: GT của `runs/objectnav/l3-p2b-gt`; tâm vật lấy từ `l3-room-type-oracle-v2/object_centres.json`.
- Task: **mọi** task LangMap mức phòng của scene đó (bỏ tập bị README loại và phòng ngoài 8 loại KB), chấm trên phần nhà mà
  quỹ đạo đã thấy. Báo thêm tập con 6 lớp của Find.
- **Giới hạn:** quỹ đạo ObjectNav không phải quỹ đạo của tập LangMap, nên các phòng được thấy khác với P2b. Đơn vị là cặp
  (tập quỹ đạo, task LangMap); cùng một task lặp lại trên nhiều quỹ đạo của cùng scene.

**Snapshot:** frame đầu tiên đạt 25 %, 50 % và 100 % số frame của quỹ đạo.

**Đơn vị chấm là vật:**
- Đích = các instance trong `target_object_ids`; nhiễu = các instance cùng loại khác.
- Chỉ xét vật **đã quan sát**: cùng tầng (|z vật − z đế| < 1,5 m, z vật lấy từ tâm GT), và tâm nằm trong ô của một phòng agent
  hoặc trong bán kính 0,5 m của ô đó.
- Task có ít nhất một đích đã quan sát thì mới được chấm.

**Ba cấu hình v3**, cùng giá trị frozen P2a'' và `room_type_v3_core.py`:
- **(a) region GT:** v3 trên vật GT và hình dạng GT của region chứa vật. Đây là trần trên.
- **(b) phòng agent:** v3 trên vật GT nằm trong phòng agent chứa vật (gán theo ô, nếu không thì bán kính 0,5 m) và hình dạng
  của phòng đó. Vật không thuộc phòng nào → U.
- **(c) lân cận 2,5 m:** v3 trên vật GT đã quan sát trong bán kính **2,5 m** quanh vật, cùng tầng, **không có hình dạng**, nên
  các luật hình học G tắt trừ cầu thang. Bán kính cố định trước, không chỉnh.

**Quyết định của task**, như P2b: với mỗi vật, lấy quyết định tốt nhất trên các loại chấp nhận được, thứ tự R < U < D < A.

**Thước đo:**
- hit (có đích được A), hit-or-defer;
- cost = số đích bị R trên mỗi task;
- chấp nhận nhầm nhiễu = tỉ lệ nhiễu được A;
- tất cả theo phòng của lệnh.

**Luật đọc, viết trước:**
- Nếu (b) kém (a) ≥ 0,05 ở chấp nhận nhầm nhiễu hoặc ở hit-or-defer, thì gộp được coi là nút thắt.
- Nếu (c) lấy lại ≥ 50 % khoảng chênh đó mà không tệ hơn (a) quá 0,05 ở thước đo kia, thì đề xuất `in_room` theo vùng lân cận
  cho L3b.
- Quyết định thiết kế L3b vẫn do người dùng chốt.

### Kết quả (167 quỹ đạo dev, vật GT)
- Lệnh: `python3 -I tools/objectnav/l3/merge_impact_dev.py --main-runs <main>/runs/objectnav --runs paper-b3-v5-dev60,paper-b3-v1-devx107 --hm3d-val <hm3d/val> --out runs/objectnav/l3-merge-impact`
  → exit 0, khoảng 3 phút.
- Artifact: `runs/objectnav/l3-merge-impact/REPORT.txt`.

| Mọi task phòng, snapshot cuối (3554 cặp) | hit | hit-or-defer | cost / task | chấp nhận nhầm nhiễu |
|---|---|---|---|---|
| (a) region GT | 0,880 | 1,000 | 0,000 | **0,016** |
| (b) phòng agent (HOV-SG) | 0,727 | 0,958 | 0,086 | **0,290** |
| (c) lân cận 2,5 m | 0,619 | 0,983 | 0,047 | **0,118** |

- Ở snapshot 25 % và 50 %, xu hướng giống hệt: chấp nhận nhầm nhiễu là (a) 0,010 / 0,009, (b) 0,361 / 0,332, (c) 0,112 / 0,118.
- Tập con 6 lớp của Find (502 cặp, chỉ 86 nhiễu): (a) 0,000, (b) 0,163, (c) 0,047.
- Theo phòng của lệnh, chấp nhận nhầm nhiễu (a | b | c):
  - Bathroom 0,00 | 0,40 | 0,31;
  - Bedroom 0,00 | 0,36 | 0,09;
  - Dining 0,00 | 0,35 | 0,03;
  - Living 0,01 | 0,24 | 0,07;
  - Office 0,00 | 0,46 | 0,08;
  - Kitchen 0,08 | 0,20 | 0,10;
  - Hall 0,00 | 0,13 | 0,00.

**Áp luật đọc đã đăng ký:**
- (b) kém (a) **0,274** ở chấp nhận nhầm nhiễu, vượt mức 0,05. ⇒ **gộp phòng là nút thắt.** Ở hit-or-defer, (b) chỉ kém (a)
  0,042.
- (c) lấy lại (0,290 − 0,118) / 0,274 = **63 %** khoảng chênh, vượt mức 50 %. Ở hit-or-defer, (c) kém (a) 0,017, tức
  không quá 0,05.
- ⇒ Theo luật: **đề xuất `in_room` theo vùng lân cận cho L3b.** Người dùng chốt.

**Ghi chú, ngoài luật:**
- (c) chấp nhận ít hơn (hit 0,62 so với 0,73 của b), tức hoãn nhiều hơn, nên L3b sẽ tốn bước nhìn thêm. Cần theo dõi SPL.
- (c) không có hình dạng, nên mất luật hall. Hall vẫn hit-or-defer 1,00 nhờ hoãn.
- Bathroom còn chấp nhận nhầm nhiễu 0,31 ở (c): vật nhiễu nằm sát phòng tắm, ví dụ phòng tắm riêng cạnh giường. Bán kính
  2,5 m vẫn lẫn sang phòng bên.
- **Hệ quả cho P2b:** ngay cả với vật GT, phòng agent (b) cho chấp nhận nhầm nhiễu 0,29, vượt cổng P2b ≤ 0,20. Tầng (iii) của
  P2b, dùng vật detector, **rất có thể trượt cổng này**. P2b vẫn chạy như đã đăng ký; đây là dự báo, không phải kết quả.
- Một phương án kết hợp (b) và (c), ví dụ chỉ chấp nhận khi cả hai đều chấp nhận, **chưa thử**. Thử nó là một bước thiết kế mới
  trên dev, cần người dùng đồng ý và đăng ký trước.

### Vòng 2 (người dùng đồng ý 30/11): kết hợp phòng agent + vùng lân cận — **đăng ký trước khi chạy**

Cùng dữ liệu, snapshot, đơn vị và thước đo với vòng 1; chạy lại cả (a), (b), (c) trong cùng lần.

**Hai cấu hình mới, cố định trước, một vòng:**
- **(d) giao vật:** vật GT đã quan sát trong bán kính 2,5 m của ứng viên **và** cùng phòng agent với ứng viên. Hình dạng lấy
  của phòng agent đó. Ứng viên không thuộc phòng agent nào → U.
- **(e) giao quyết định:** với mỗi loại t, A nếu (b) = A **và** (c) = A; R nếu (b) = R **và** (c) = R; còn lại D. Nếu (b) là U
  thì lấy quyết định của (c).

**Luật chọn**, trên mọi task phòng, snapshot cuối:
1. Một cấu hình **đạt** nếu chấp nhận nhầm nhiễu ≤ (c) − 0,02 **và** hit-or-defer ≥ (a) − 0,05.
2. Nếu cả (d) và (e) đều đạt, chọn cái có **hit cao hơn**.
3. Nếu không cấu hình nào đạt, **giữ (c)**.

Không có vòng 3 nếu người dùng chưa đồng ý.

### Kết quả vòng 2
- Lệnh như vòng 1 → exit 0.
- Artifact: `runs/objectnav/l3-merge-impact/REPORT.txt`; bản vòng 1 lưu ở `REPORT_round1.txt`.
- **Kiểm code:** các dòng (a), (b), (c) trùng từng chữ với vòng 1 (`diff` rỗng).

| Mọi task phòng, snapshot cuối (3554 cặp) | hit | hit-or-defer | cost / task | chấp nhận nhầm nhiễu |
|---|---|---|---|---|
| (a) region GT | 0,880 | 1,000 | 0,000 | 0,016 |
| (b) phòng agent | 0,727 | 0,958 | 0,086 | 0,290 |
| (c) lân cận 2,5 m | 0,619 | 0,983 | 0,047 | 0,118 |
| **(d) lân cận ∩ cùng phòng agent** | **0,613** | 0,985 | 0,048 | **0,088** |
| (e) AND quyết định (b) và (c) | 0,554 | 0,991 | 0,032 | 0,078 |

- Snapshot 25 % / 50 %, chấp nhận nhầm nhiễu: (d) 0,106 / 0,103; (e) 0,084 / 0,086.
- Tập con 6 lớp, snapshot cuối: (d) hit 0,584, nhầm 0,047; (e) hit 0,502, nhầm 0,000.
- Theo phòng, chấp nhận nhầm nhiễu (c → d):
  - Bathroom 0,31 → 0,20;
  - Kitchen 0,10 → 0,04;
  - Living 0,07 → 0,05;
  - Hall 0,00 → 0,09 (luật hình học hall quay lại cùng hình dạng phòng).

**Áp luật đã đăng ký:**
- Ngưỡng: chấp nhận nhầm nhiễu ≤ 0,118 − 0,02 = 0,098, và hit-or-defer ≥ 1,000 − 0,05 = 0,95.
- (d): 0,088 và 0,985 → **đạt**. (e): 0,078 và 0,991 → **đạt**.
- Cả hai đạt, nên chọn hit cao hơn: **(d), hit 0,613 > 0,554.**
- ⇒ **Đề xuất cho L3b: `in_room` = v3 trên vật trong bán kính 2,5 m quanh ứng viên VÀ cùng phòng HOV-SG với nó, dùng hình dạng
  của phòng đó.** Người dùng chốt.

**Ghi chú:**
- (d) gần như giữ nguyên hit của (c) (0,613 so với 0,619), mà nhầm giảm 25 % (0,118 → 0,088).
- So với chấm theo cả phòng (b): nhầm giảm từ 0,290 xuống 0,088, nhưng hit giảm từ 0,727 xuống 0,613 (hoãn nhiều hơn).
- Vẫn là vật GT; P2b với detector thật mới cho số thật.
- Không chạy vòng 3.
- **Người dùng chốt (d), 30/11.** Đã ghi vào `docs/objectnav/L3b-inroom-design.md` §3: bằng chứng của `in_room` = vật trong
  2,5 m quanh ứng viên ∩ cùng phòng HOV-SG; hình dạng lấy của cả phòng. Code L3b vẫn đợi kết quả P2b, theo thứ tự đã chốt.
- **P2b không đổi:** tầng (iii) vẫn chấm theo cả phòng agent, đúng như bản đăng ký. Kết quả P2b sẽ được đọc cùng con số
  offline này.
