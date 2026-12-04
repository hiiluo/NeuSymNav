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

## 30/11/2026 tối: code L3b `in_room` (người dùng: "viết code L3b luôn"; **chưa chạy sim**, chạy sau P2b)

### Trạng thái
- **implemented** và **correctness-verified** trên dữ liệu tổng hợp.
- runtime-validated: **chưa**.
- Thứ tự chạy giữ nguyên: P2b (smoke → dev40 → freeze → test205), rồi mới chạy L3b.

### Thành phần (worktree l3)
- `src/neusymnav/objectnav/l3/room_type_v3.py`: lõi v3 cho runtime, bản sao giá trị frozen của P2a''. Test so với
  `tools/.../room_type_v3_core.py` trên 400 đầu vào ngẫu nhiên: P, quyết định, luật và nhãn trùng hết.
- `src/neusymnav/objectnav/l3/room_scope.py`: tên phòng của lệnh → loại v3, dùng bảng ROOM_MAP. `Tie: A & B` → {A, B}. Tên
  ngoài bảng → không có scope, ghi `scope_dropped`.
- `src/neusymnav/objectnav/l3/in_room.py`:
  - `InRoomPredicate` theo **phương án (d)**: bằng chứng = vật trong 2,5 m quanh ứng viên ∩ cùng phòng HOV-SG; hình dạng
    lấy của cả phòng. Quyết định A/D/R → accept / pending / reject.
  - `RoomSceneView` đọc vật từ cả hai owner hiện có (CandidateMemory, ContextObjects), không tạo owner mới.
- `skill/spec.py`: thêm `RoomScope`, `TargetSpec.scope`. `plain` = không relation **và** không scope.
- `skill/find.py`, chỉ đổi khi spec có scope:
  - `find.scope` trong config. Có scope thì policy sở hữu `IncrementalRooms`: depth stride 4, chia lại mỗi 5 view ngữ nghĩa.
  - STOP: room R → veto `predicate_reject:in_room`, ứng viên **ra khỏi pool hoãn**; room D → hoãn như partial.
  - `_review`: chấm lại ứng viên bị reject; hết R thì về hoãn (`unreject`), rồi revival khi khớp đủ.
  - Settle xếp: accept > pending (theo P) > relation > gần nhất.
  - Hết frontier mà chỉ còn ứng viên bị reject → **dừng ở P cao nhất** (`room_fallback`, một lần), theo lựa chọn của
    người dùng.
  - Bản ghi thêm `find.in_room`.
- `langmap_episodes.py`: `room_name` là phòng của lệnh, input của L3b, không phải nhãn vùng. P2b không đọc trường này.
- `configs/objectnav/find-l3b-v1.json` = `find-iin-v2g.json` + `find.scope` (radius 2,5 m, KB v2, taxonomy-v1, alias-v1).

### Kiểm chứng
- `tests/test_l3b_in_room.py`: 10 test.
  - ánh xạ tên phòng;
  - v3 runtime khớp bản frozen;
  - predicate trên căn nhà 3 phòng: accept bedroom, reject office (luật E1), pending bathroom, Tie, bán kính, chưa có phòng;
  - config;
  - reject → unreject → revival; xếp settle; fallback;
  - episode end-to-end có scope: pending → hoãn → settle.
- Hồi quy, gồm `test_plain_spec_makes_the_b3_decisions` → **114 passed**, exit 0.
- **Ảnh hưởng tới P2b:** `find.py` đã đổi, nhưng đường spec thuần không đổi (test tương đương B3 pass). Danh sách freeze
  của P2b thêm `skill/{spec,predicates,scene_objects}.py`; test của freeze thêm `test_l3b_in_room.py` và
  `test_objectnav_find_skill.py`.

### Chưa làm (cho bản đăng ký L3b sau P2b)
- Script chạy và chấm L3b: thành công theo LangMap (0,25 m tới view point của đích), so cặp A/B với lượt P2b, đếm thắng/thua.
- Báo SPL và số bước (vì hoãn nhiều hơn).
- H3 (khám phá theo phòng): chưa code.

## 30/11/2026 22:55: tạm dừng test840 để chạy P2b rồi L3b trước (người dùng: "dừng test840, chạy P2b")
- Unit `nsnav-test840` dừng **ngay sau khi tập 394/840 ghi xong**, nên không có tập dở. Chạy tiếp sau, bằng đúng lệnh gốc
  (resume), sau khi kiểm code find-v5 không đổi.
- l3 thiếu hai file bị gitignore so với find-v5:
  - `configs/demo-00806.hydra-tour-slm.experimental.local.json`: đã chép, giống từng byte với bản của find-v5;
  - symlink model `local-assets/models/`: đã có sẵn.
  Detector vì vậy giống hệt detector của test840.
- Thứ tự chạy: P2b smoke3 → P2b dev40 → L3b smoke → L3b dev40 (so sánh A/B trên dev) → người dùng duyệt / freeze →
  P2b test205 → L3b test205 → chạy tiếp test840.

## 01/12/2026 03:05: kết quả dev — P2b dev40 và L3b dev40 (so cặp A/B, chỉ để bắt lỗi, không phải cổng)
- Chuỗi `runs/objectnav/l3-dev-chain.sh` (unit `nsnav-l3-dev-chain`) 23:07 → 03:04, mọi bước exit 0.
  Lượt: `l3-p2b-smoke3`, `l3-p2b-dev40`, `l3-l3b-smoke3`, `l3-l3b-dev40`.
- **P2b dev40** (`l3-p2b-dev40/P2B_REPORT_dev.txt`), snapshot cuối, 21/40 tác vụ có đích đã thấy:
  - tầng i M1 0.904, hit 0.952; tầng ii hit 0.762; **tầng iii** cost 0.000, hit-or-defer **0.714**, distractor acc 0.000
    (chỉ 2 distractor), ECE **0.144** → DEV CHECK FAIL (hit-or-defer, ECE); B4 hit-or-defer 0.524, cost 0.190.
  - nguyên nhân chính của tầng iii: target unmatched 0.286 (vật đích không rơi vào phòng agent nào); lỗi phân vùng, không phải bộ phân loại.
- **L3b dev40 vs P2b dev40** (`l3-l3b-dev40/L3B_COMPARE_dev.txt`), 40 cặp:
  - 0.25 m: SR 0.400 vs 0.400 (16/16), wins 2 losses 2 net 0; SPL 0.148 vs 0.184 (−0.036).
  - 0.1 m: SR 0.150 vs 0.125, net +1.
  - in_room: 68 lần chấm (39 pending, 16 accept, 13 reject ở 9 tập), 5 un-reject, 1 fallback, 15 settle;
    số bước B − A trung vị +27, trung bình +104 (B dài hơn ở 21/40).
- Chẩn đoán 13 lần reject: **E1_bed nổi trong 12/13**. Bằng chứng gần như luôn có `bed` cùng sofa/coffee table/dining
  table/kitchen island/oven, và `bench` gần như mọi lần → gộp phòng hoặc detector báo nhầm bed (sofa/bench → bed).
  - 2 thua: LT9Jq6dN3Ea/room_12 (sofa, Living room: E1_bed + office_desk_chair với kitchen island), bCPU9suPUw9/room_19
    (E1_bed + E2 + E3: bed, bathtub, sofa cùng một phòng agent = gộp).
  - 2 thắng: TEEsavR23oF/room_49, bCPU9suPUw9/room_31: reject loại được ứng viên sai.
- Kết luận dev (40 tập, không đủ để kết luận thống kê): L3b chưa cho lợi SR, tốn SPL; điểm yếu là loại trừ cứng E1 dựa trên
  một detection `bed` đơn lẻ trên phòng có thể bị gộp. **Chưa đổi gì**: mọi thay đổi (ví dụ E1 cần ≥ 2 quan sát bed / score
  cao, hoặc bỏ reject cứng thành defer) phải được người dùng duyệt và ghi đăng ký mới trước test205.
- Phân tích "vì sao L3b chưa có lợi" (dev40, xấp xỉ: điểm dừng so với vật GT cùng lớp trong 2 m, nhãn vùng GT; 5/16 tập thành
  công không khớp được vật GT cùng lớp nên phép gán có nhiễu):
  - A thất bại 24: hết ngân sách 6, dừng ở chỗ không có vật cùng lớp (detector báo nhầm) 8, cùng lớp đúng phòng 3,
    **cùng lớp sai phòng 7** = trần lợi ích của L3b (~7/40).
  - L3b sửa 2/7 (bCPU9suPUw9/room_31, qyAac8rV8Zk/room_51). 5 còn lại + 1 mới (bCPU9suPUw9/room_30):
    settle chọn ứng viên pending khi hết ngân sách (Hall: P(hallway) mắc kẹt 0.12–0.28, không bao giờ A) — TEEsavR23oF/room_10, room_3,
    room_11; accept sai P 0.52–0.72 do bằng chứng lẫn phòng kề (open plan/gộp) — wcojb4TFT35/room_45, qyAac8rV8Zk/room_49, bCPU9suPUw9/room_30.
  - Chi phí: 2 reject sai (E1_bed), ngân sách cạn 6 → 8, SPL −0.036.

## 01/12/2026: đo gộp phòng trên snapshot cuối P2b dev40 (mô tả, không phải cổng)
- Lệnh: `PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/seg_merge_diag.py $PWD runs/objectnav/l3-p2b-dev40` → exit 0;
  artifact `runs/objectnav/l3-p2b-dev40/SEG_MERGE_DIAG.txt`. Định nghĩa: phòng agent "giữ" region GT đã thấy nếu phần giao
  ≥ 20% của min(|G|, |A|); gộp = giữ ≥ 2 region.
- Con số 28% trong báo cáo P2b **không phải tỉ lệ gộp**: 0,286 = vật đích không khớp phòng agent nào (IoU < 0,3),
  0,282 = phòng agent không khớp region GT nào.
- Gộp thật: 31/117 phòng agent (26%) giữ ≥ 2 region; vì phòng gộp lớn, **57% region GT đã thấy** và **11/21 region đích**
  nằm trong phòng gộp. 24/31 phòng gộp có chứa loại phòng có vách (bathroom/bedroom/closet/office) → rò qua cửa;
  phần còn lại là open plan (Living/Dining/Kitchen/Hall).
- Hành lang: 28/38 lần quan sát region Hall nằm trong phòng gộp (diện tích 18–66 m², elong 1,0–2,2). Region Hall GT
  chỉ khoảng một nửa có elong ≥ 1,8. Luật G của v3: chỉ elong → P = σ(log 1/7 + 1) = 0,28 (đúng giá trị quan sát),
  cần elong + mật độ thấp mới tới 0,51; `stairs` không có trong từ vựng detector.

## 01/12/2026: S1 (tường lanh tô) + S2 (cắt theo cửa), offline trên dev — **đăng ký trước khi chạy** (người dùng: "S1 + S2 cửa")
Không phải cổng; chỉ chọn cấu hình phân vùng cho các lượt dev sau. Không động tới test.

**Giả thuyết:**
- S1: dải tường 1,5–2,2 m (histogram chỉ tới 2,3 m) gần như không chứa lanh tô cửa (≈ 2,0–2,1 m trở lên), nên ô cửa
  là lỗ hở và flood rò qua. Thêm "tường cao": ô có điểm ở **≥ k mức cao 0,1 m khác nhau** trong [1,9; 3,5) m là mặt
  đứng (lanh tô, tường trên cao); trần phẳng chỉ chiếm 1–2 mức nên không bị tính. Tường = tường cũ ∪ tường cao.
- S2: với mỗi cửa detector thấy (tâm `door` trong scene graph), tìm ô tự do có độ hở nhỏ nhất trong bán kính 1,0 m
  quanh tâm cửa với độ hở ≤ 0,75 m, rồi cắt như Voronoi (từ điểm đó tới vật cản gần nhất ở hai phía).

**Biến thể** (mọi biến thể: hovsg, flood geodesic, như V0):
| | Thay đổi |
|---|---|
| V0 | không đổi (đo lại) |
| S1k3 | tường cao, k = 3 (mặt đứng ≥ 0,3 m) |
| S1k2 | tường cao, k = 2 |
| S2 | V0 + cắt theo cửa |
| S1+S2 | biến thể S1 được chọn (nếu không chọn được thì S1k3) + cắt theo cửa |

**Dữ liệu và độ đo:**
- S1: replay cổng A trên evidence DEV167 (`paper-b3-v5-dev60` + `paper-b3-v1-devx107`), như các biến thể V0–V5, kèm
  phân tách gộp tường / cửa / thông (`merge_breakdown.py`).
- S2 và S1+S2: evidence B3 chỉ ghi detection lớp đích, không có cửa. Nên S2 đo trên evidence của **`l3-p2b-dev40`**
  (40 tập), cửa lấy từ **snapshot cuối** của scene graph P2b. Giới hạn: cửa được biết từ đầu tập (lạc quan hơn runtime,
  nơi cửa chỉ có sau khi được thấy). V0, S1 cũng được đo lại trên cùng 40 tập để so cặp.
- Depth trong evidence là lưới thưa (bước 20 px), thưa hơn runtime (bước 4): mặt đứng cao có thể bị thấy ít hơn runtime.

**Ràng buộc** (như V0–V5): cắt vụn ≤ 1,5; ổn định ID ≥ 0,80; phủ ≥ 0,75; thời gian trung vị ≤ 20 ms, p95 ≤ 50 ms.

**Luật chọn:**
1. S1: trong S1k3, S1k2 đạt ràng buộc trên DEV167, chọn biến thể gộp thấp nhất, **chỉ khi** gộp ≤ gộp(V0) − 0,03.
2. S2: thêm cắt theo cửa **chỉ khi** trên dev40 gộp(S1+S2) ≤ gộp(S1 đã chọn) − 0,03 (nếu bước 1 không chọn được S1 thì
   so S2 với V0), và vẫn đạt ràng buộc.
3. Cấu hình được chọn chỉ dùng cho các lượt dev sau (P2b/L3b dev40 chạy lại cần người dùng duyệt, vì tốn sim). Không
   thử thêm biến thể nếu người dùng chưa đồng ý.

### Kết quả S1 / S2 (offline, dev)
- Code: `src/neusymnav/objectnav/paper/b4/rooms.py` (`high_min_bins`, `door_cut`, mặc định tắt = V0),
  `tests/test_l3_rooms_s1s2.py` (5 test), `tools/objectnav/l3/seg_s1s2_replay.py`. Hồi quy 92 passed + 5 mới.
- Lệnh: `runs/objectnav/l3-seg-s1s2/run.sh dev167|dev40` (unit systemd, `ulimit -v`), exit 0; log `dev167.log`, `dev40.log`,
  JSON `D167-*.json`, `D40-*.json`.

| | Gộp | Cắt vụn | Phủ | Ổn định | ms tv / p95 | Gộp tường / cửa / thông | Ràng buộc |
|---|---|---|---|---|---|---|---|
| D167 V0 | 0,287 | 1,172 | 0,814 | 0,985 | 14,3 / 25,7 | 0,183 / 0,340 / 0,846 | đạt |
| D167 **S1k3** | **0,168** | 1,211 | 0,793 | 0,985 | 12,4 / 21,5 | 0,053 / 0,267 / 0,606 | đạt |
| D167 S1k2 | 0,125 | 1,283 | **0,695** | 0,980 | 11,3 / 18,8 | 0,027 / 0,218 / 0,441 | **trượt phủ** |
| D40 V0 | 0,268 | 1,128 | 0,848 | 0,986 | 15,0 / 22,8 | 0,168 / 0,320 / 0,823 | đạt |
| D40 S1k3 | 0,121 | 1,235 | 0,832 | 0,980 | 18,4 / 29,2 | 0,043 / 0,232 / 0,295 | đạt |
| D40 S1k2 | 0,110 | 1,290 | 0,741 | 0,979 | 14,5 / 27,0 | 0,036 / 0,210 / 0,310 | trượt phủ |
| D40 S2 | 0,269 | 1,126 | 0,847 | 0,985 | 16,3 / 25,1 | 0,171 / 0,319 / 0,823 | đạt |
| D40 S1k3+S2 | 0,121 | 1,233 | 0,831 | 0,980 | 16,6 / 26,4 | 0,043 / 0,230 / 0,295 | đạt |
| D40 S1k2+S2 | 0,109 | 1,290 | 0,740 | 0,979 | 16,8 / 27,7 | 0,036 / 0,206 / 0,310 | trượt phủ |

**Áp luật đã đăng ký:**
1. S1: S1k2 trượt phủ (0,695 < 0,75); S1k3 đạt, gộp 0,168 ≤ 0,287 − 0,03 → **chọn S1k3**.
2. S2: gộp(S1k3+S2) = 0,121 = gộp(S1k3) → **không thêm S2**.
- Ghi chú: S1k3 lần đầu đưa gộp dưới ngưỡng cổng A (≤ 0,20) trên dev. Đây là dev, đã chọn giữa 2 biến thể trên cùng dữ liệu,
  nên con số hơi lạc quan.

**Đọc kết quả (mô tả):**
- S1 giảm cả gộp "thông" (0,846 → 0,606 DEV167; 0,823 → 0,295 dev40): nhiều chỗ GT coi là thông (biên chung > 1,5 m)
  thực ra có dầm / vách trên cao (cửa vòm rộng, bulkhead), S1 thấy được. Gộp "tường" giảm 0,183 → 0,053: tường cao
  được thấy từ xa, khi dải 1,5–2,2 m bị lấy mẫu thưa.
- Vì sao S2 vô tác dụng: 106 cửa trên dev40, 102 có điểm hẹp ≤ 0,75 m trong 1 m (nên có cắt), nhưng **91/106 tâm cửa
  nằm trên ô tường** — cửa detector thấy chủ yếu là cánh cửa nằm trong đường tường (cửa đóng / khung cửa), nơi phòng vốn đã
  tách. Phần rò qua cửa còn lại đi qua lối mở không có cánh cửa được nhận ra.
- Chưa chứng minh: hiệu quả trên runtime (depth bước 4) và tác động lên P2b / L3b; cần chạy lại sim dev40 (chờ người dùng duyệt).

## 01/12/2026: L3b-v2 (S1k3) dev40 — **đăng ký trước khi chạy** (người dùng: "chạy dev40 với S1k3")
- Config `configs/objectnav/find-l3b-v2.json` = `find-l3b-v1` + `find.scope.seg = {"high_min_bins": 3}`; không đổi gì khác.
  Code: `skill/find.py` nhận khóa tùy chọn `find.scope.seg` (override `RoomSegConfig`; thiếu = V0, v1 không đổi);
  `run_l3b.sh` nhận `L3B_CFG`. Test mới `test_scope_seg_overrides_reach_the_room_segmenter`; hồi quy 93 passed.
- Lượt: `L3B_CFG=configs/objectnav/find-l3b-v2.json bash tools/objectnav/l3/run_l3b.sh l3-l3b2-dev40 dev "" l3-p2b-dev40`.
- Mốc A = `l3-p2b-dev40` (giữ nguyên: P2b không dùng phân vùng để điều hướng, nên S1k3 không đổi quỹ đạo của A).
  So thêm với `l3-l3b-dev40` (v1) để thấy riêng tác động của S1k3.
- Báo: SR / SPL ở 0,25 m (chính) và 0,1 m, thắng / thua / ròng so với A và so với v1, dấu vết `in_room`
  (reject, accept sai phòng theo phép gán GT xấp xỉ như phân tích v1), số bước.
- Dev chỉ để bắt lỗi và định hướng, không phải cổng; 40 tập: chênh 1–3 tập không đủ kết luận.

## 01/12/2026: L3b-v2 (S1k3) dev40 — kết quả
- Lượt `runs/objectnav/l3-l3b2-dev40` (07:08–09:15, exit 0, test 74 passed, config `find-l3b-v2` xác nhận trong run.json/diagnostics).
  So với A = P2b: `L3B_COMPARE_dev.vsP2b.txt` (bản sao của `L3B_COMPARE_dev.txt`).

| 0,25 m (chính) | SR | SPL | thắng / thua / ròng vs P2b |
|---|---|---|---|
| P2b (A) | 0,400 (16) | 0,184 | — |
| L3b-v1 (V0) | 0,400 (16) | 0,148 | 2 / 2 / 0 |
| L3b-v2 (S1k3) | 0,425 (17) | 0,154 | 3 / 2 / +1 |

- 0,1 m (tham khảo): A 0,125, v2 0,175 (3 / 1 / +2).
- v2 so với v1: **39/40 tập quỹ đạo y hệt**; chỉ `TEEsavR23oF/room_48` khác (v1 trượt, v2 thành công, 313 so với 387 bước).
- Dấu vết `in_room`: 68 kiểm tra, **0/68 câu trả lời đổi** (vẫn 16 accept / 13 reject / 39 pending, 13 reject ở 9 tập,
  5 un-reject, 1 fallback). Thua vẫn là `LT9Jq6dN3Ea/room_12`, `bCPU9suPUw9/room_19`; các accept sai phòng của v1 vẫn nguyên.
- Phân vùng có đổi thật: số phòng cuối tập trung bình 3,45 → 4,55; ID phòng khác ở 13 tập; bằng chứng giảm ở 7/63 lần
  kiểm tra; luật `g_elong` đổi ở 4 tập. Thời gian phân vùng: trung vị 15,4 ms, p95 lớn nhất 33,2 ms (đạt ≤ 20 / ≤ 50).
- Tập thắng mới room_48: cả hai đều có `predicate_partial` ở bước 311 rồi `settle`. v1 settle vào cid 7 (hallway P 0,17),
  v2 settle vào cid 18 vì phòng mới tách thon → `g_elong` → P 0,28 cao hơn. Đây là đổi thứ tự pending, không phải đổi phán quyết.
- **Đọc:** S1k3 giảm gộp ở mức bản đồ nhưng gần như không chạm tới quyết định `in_room`, vì bằng chứng đã bị giới hạn bởi
  vùng lân cận 2,5 m (giao với phòng). Phòng nhỏ đi chỉ cắt bớt vài vật ở mép, không đủ đẩy P qua ngưỡng 0,10 / 0,5.
  Giới hạn còn lại nằm ở bộ phân loại và vùng bằng chứng (ví dụ hallway tối đa P 0,28 nên không bao giờ accept;
  39/68 câu trả lời là pending), không nằm ở mức gộp phòng. +1 tập là trong nhiễu dev 40 tập.
- Chưa chứng minh: tác động trên DEV167 / test; S1k3 trên P2b (không đổi quỹ đạo P2b vì P2b không dùng phòng).

## 01/12/2026: bộ phân loại v3 với vật detector nhiễu — **đăng ký trước khi chạy phát lại** (người dùng: "làm bộ phân loại trước")
**Chẩn đoán đã làm trước đăng ký** (mô tả, P2b dev40 snapshot cuối, vật graph detector cùng tầng; đúng = có vật GT cùng
loại trong 1,5 m; nhãn GT chỉ ở evaluator): độ chính xác của vật kích hoạt luật loại trừ: bed 0,49 (188 vật), oven 0,15,
fridge 0,29, bathtub 0,57, toilet 0,84. Theo số lần quan sát n: bed n ≥ 3 → 0,74, n ≥ 5 → 0,85; oven n ≥ 5 → 0,46;
fridge n ≥ 5 → 0,62. ⇒ E1/E4 (η = 2) đang loại phòng dựa trên một phát hiện đơn lẻ, đúng khoảng một nửa hoặc ít hơn.
Các ngưỡng dưới đây được chọn **sau khi xem bảng này** (trên dev), nên kết quả phát lại có thiên lệch lạc quan.

**Phát lại offline** (`tools/objectnav/l3/clf_replay.py`), không sim, không GPU:
- Dữ liệu: snapshot 50 % và 100 % của 40 tập `l3-p2b-dev40` (vật detector của graph P2b, có n và điểm; phân vùng V0 lưu
  trong snapshot). **Proxy:** runtime L3b đọc vật từ CandidateMemory / ContextObjects (n = `views`), không phải graph P2b;
  cách gộp vật tương tự nhưng không giống hệt, nên ngưỡng n chuyển sang runtime chỉ gần đúng.
- Ứng viên: mọi vật detector có nhãn đích của Find (chair, bed, sofa, toilet, television, plant) nằm trong một region GT
  có nhãn thuộc 8 loại KB. Bằng chứng như runtime (d): vật trong 2,5 m ∩ cùng phòng agent; hình dạng của phòng agent.
- Truy vấn: mọi loại phòng LangMap (7 loại có trên dev). Dương = loại của region GT chứa ứng viên; âm = các loại còn lại.
- Thước đo: dương → tỉ lệ A / D / R (R dương = loại nhầm, "cost"); âm → tỉ lệ A (chấp nhận nhầm). Báo riêng hallway.

**Biến thể, cố định trước, một vòng** (n của chính ứng viên không bị lọc):
- V0: frozen.
- EX5: luật loại trừ E1–E4 chỉ kích hoạt từ vật có n ≥ 5; trọng số dương không đổi.
- EV3: mọi vật bằng chứng (dương và loại trừ) cần n ≥ 3.
- H2: hallway `g_elong` = +2,0 (thay +1,0); một mình elong cho P = 0,51.

**Luật chọn:**
1. EX5 / EV3 **đạt** nếu: chấp nhận nhầm (âm) ≤ V0 + 0,01 **và** A dương ≥ V0 − 0,02 **và** R dương < V0. Cả hai đạt → chọn
   R dương thấp hơn; hòa → A dương cao hơn.
2. H2 **đạt** nếu A dương của hallway tăng ≥ 0,10 **và** chấp nhận nhầm của truy vấn hallway ≤ 0,10.
3. Ghép các biến thể đạt (tối đa 1 từ bước 1 + H2), chạy một lần để báo số cuối. Không vòng 2 nếu người dùng chưa đồng ý.
4. Chỉ khi có biến thể đạt mới đề xuất sim dev40 (người dùng duyệt). Không đụng test.

### Kết quả phát lại bộ phân loại
- Code: `room_type_v3.py` thêm tham số `ev_min_views`, `excl_min_views`, `g_elong_w` (mặc định = frozen; runtime L3b chưa
  dùng, config không đổi). Script `tools/objectnav/l3/clf_replay.py`.
- Lệnh: `PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/clf_replay.py --run runs/objectnav/l3-p2b-dev40 --gt runs/objectnav/l3-p2b-gt --out runs/objectnav/l3-clf-replay/REPORT.txt`
  → exit 0, 3 s. Test `test_l3b_in_room.py` + `test_l3_rooms_s1s2.py`: 16 passed (v3 runtime vẫn khớp bản frozen).

| Snapshot cuối (291 ứng viên) | A dương | D dương | R dương | A âm (nhầm) | hallway A dương (n 17) | hallway A âm |
|---|---|---|---|---|---|---|
| V0 | 0,570 | 0,315 | 0,115 | 0,154 | 0,000 | 0,007 |
| EX5 | 0,656 | 0,318 | 0,026 | **0,241** | 0,000 | 0,007 |
| EV3 | **0,503** | 0,401 | 0,096 | 0,091 | 0,000 | 0,018 |
| H2 | 0,589 | 0,297 | 0,115 | 0,176 | 0,412 | **0,142** |

Snapshot 50 % (164 ứng viên) cùng xu hướng: V0 0,519 / 0,074 / 0,138 (A dương / R dương / A âm); EX5 0,606 / 0,023 / 0,206;
EV3 0,444 / 0,130 / 0,076; H2 hallway A dương 0,500, hallway A âm 0,173.

**Áp luật đã đăng ký (cả hai snapshot cho cùng kết quả):**
- EX5: chấp nhận nhầm 0,241 > 0,154 + 0,01 → **trượt**.
- EV3: A dương 0,503 < 0,570 − 0,02 → **trượt** (dù chấp nhận nhầm giảm 0,154 → 0,091).
- H2: hallway A dương +0,41 đạt, nhưng chấp nhận nhầm hallway 0,142 > 0,10 → **trượt**.
- ⇒ Không biến thể nào đạt. **Không đề xuất sim dev40.** Không chạy vòng 2.

**Đọc (mô tả):**
- Luật loại trừ có ích dù nhiễu: bỏ chúng (EX5) giảm loại nhầm 0,115 → 0,026, nhưng chấp nhận nhầm tăng 0,154 → 0,241.
  E1/E4 đang chặn nhiều chấp nhận sai hơn là gây loại sai.
- Lọc vật ít quan sát (EV3) là đánh đổi rõ: chấp nhận nhầm giảm 41 %, loại nhầm giảm nhẹ, nhưng 7 điểm A dương chuyển thành
  D (hoãn), không thành R. Với L3b, chấp nhận sai phòng là kiểu thất bại đã thấy (3/6 tập sai phòng còn lại), còn hoãn chỉ
  tốn bước. Luật chọn đã đăng ký coi giảm A dương là trượt; đổi luật sau khi xem số là việc của người dùng.
- Hallway: chỉ hình dạng (H2) không phân biệt được hành lang thật với phòng gộp thon dài; mẫu hallway dương nhỏ (n 17).
- Chưa chứng minh: tất cả là proxy (vật graph P2b, phân vùng V0, ngưỡng chọn sau chẩn đoán trên dev).

### EV3 theo tác vụ trên dev40 (mô tả, người dùng hỏi "≥ 3 lần mang lại gì", không chạy sim)
- Script `tools/objectnav/l3/clf_task_replay.py` (snapshot cuối P2b dev40, ứng viên = vật detector cùng lớp đích của lệnh,
  quyết định trên các loại phòng của lệnh; đúng phòng = nằm trong region GT của vật đích), exit 0, vài giây.
- Chỉ 6/40 tác vụ có ứng viên detector nằm đúng region đích; 5 tác vụ có ứng viên ngoài region đích.
- V0 → EV3: ứng viên sai phòng được A 14 → 12, nhưng **cả 5 tác vụ vẫn còn ít nhất một ứng viên sai được A**;
  tác vụ có A đúng 6 → 5 (`LT9Jq6dN3Ea/room_47` A → D).
- ⇒ Ước lượng tác động lên SR sim ≈ 0 (có thể −1). Không đáng chạy sim 2 giờ. Mẫu rất nhỏ.
- **Đính chính (cùng ngày):** "6/40 tác vụ có ứng viên đúng region" là giới hạn của proxy, không phải của detector. Vật
  graph P2b khác bộ ứng viên của Find (ví dụ graph chỉ có 2 vật `plant` trên 40 tập, trong khi L3b-v2 thành công cả 2 tập
  plant; SR 16–17/40 cần detector đã thấy đích). Không dùng con số này để kết luận về detector; phân loại lỗi đáng tin hơn
  là bảng 24 thất bại của P2b (ngân sách 6, phát hiện sai 8, đúng phòng 3, sai phòng 7).

## 01/12/2026: phân tích các lần dừng sai của P2b dev40 (người dùng: "phân tích 8 tập phát hiện sai"; mô tả, không sim)
- Lệnh: `python3 -I tools/objectnav/l3/false_det_diag.py runs/objectnav/l3-p2b-dev40` → exit 0; artifact
  `runs/objectnav/l3-p2b-dev40/FAILED_STOPS_DIAG.txt`. Mỗi tập gọi STOP mà không thành công: ứng viên đã dừng
  (views / điểm theo lớp) và vật GT trong 1,5 m quanh tâm ứng viên (GT chỉ ở evaluator).
- 24 thất bại = 6 hết ngân sách + 18 dừng sai. 18 dừng sai chia lại (thay cho phép gán xấp xỉ "phát hiện sai 8 / sai phòng 7"):

| Nhóm | Số tập | Tập |
|---|---|---|
| Đúng lớp, **sai phòng** | **8** | TEEsavR23oF/room_10, room_11, room_3; wcojb4TFT35/room_45; qyAac8rV8Zk/room_49, room_51; bCPU9suPUw9/room_30, room_31 |
| Đúng lớp, đúng loại phòng, sai instance | 1 | wcojb4TFT35/room_2 (giường ở phòng ngủ khác) |
| Detector nhầm lớp | 4 (3 vật) | TEEsavR23oF/room_24 (giường → sofa), room_48 + room_49 (cùng một bình hoa → plant), qyAac8rV8Zk/room_1 (tranh → TV) |
| Dừng fallback trên 1 phát hiện yếu | 1 | qyAac8rV8Zk/room_0 (1 view, điểm 0,33) |
| Không xác định | 2 | k1cupFYWXJ6/room_0, room_1 (GT không có region ở tầng robot) |
| Không có ứng viên, hết frontier | 2 | qyAac8rV8Zk/room_2, room_22 |

- L3b-v2 cứu được 3 trong 18: room_48, room_49 (loại bình hoa nhờ phòng) và bCPU9suPUw9/room_31.
- Sai phòng còn lại 7 rơi vào hai kiểu: **lệnh Hall** (room_10, room_3; cả 2 tập k1cup cũng là lệnh Hall) và **open plan**
  Living / Dining / Kitchen / Office (room_11, wcojb4/room_45, qyAac/room_49, room_51, bCPU/room_30).
- ⇒ Detector nhầm lớp thật chỉ khoảng 4/40 (tối đa 6 nếu tính 2 tập không xác định), và L3b đã sửa 2. **Nhóm lớn nhất vẫn
  là sai phòng.** Con số "phát hiện sai 8" trước đây là phép gán xấp xỉ, đã thay bằng bảng này.

## 01/12/2026: `in_room` cho không gian mở (hướng 2) — **đăng ký trước khi phát lại** (người dùng: "thử hướng 2")
**Vấn đề:** 5/7 tập sai phòng còn lại là open plan (lệnh Living / Dining / Kitchen / Office, robot dừng ở phòng kề):
bằng chứng 2,5 m lẫn vật của cả hai phòng (ví dụ wcojb4TFT35/room_45: chấp nhận living_room P 0,717 với bed, sofa,
dining table, fridge, desk cùng lúc).

**Phát lại** (`tools/objectnav/l3/inroom_replay.py`), không sim:
- Dữ liệu: 68 lần kiểm tra `in_room` của `l3-l3b2-dev40`. Vật runtime lấy từ diagnostics cuối tập: ứng viên memory (tâm,
  nhãn theo lớp đích) và ContextObjects (tâm hộp, views, first_frame). Bằng chứng tại bước s = vật có first_frame ≤ s
  trong 2,5 m quanh ứng viên, rồi lọc theo đúng bảng tên đã log (giữ k vật gần nhất mỗi tên, k = số đã log) để mô phỏng
  phép giao với phòng. Tâm vật lấy ở cuối tập (xấp xỉ).
- Độ trung thực: V0 trên bằng chứng dựng lại phải cho lại đúng quyết định đã log. Báo tỉ lệ khớp; dưới 90 % thì dừng,
  không chấm biến thể.
- Chỉ xét lệnh không phải Hall (hình dạng phòng không có trong replay; các loại không phải hallway không dùng hình dạng).
- Nhãn: loại region GT chứa tâm ứng viên (p2b_gt, chỉ evaluator). Dương = loại đó thuộc phòng của lệnh.
- Thước đo: số lần A trên âm (**chấp nhận sai phòng**), A / D / R trên dương; báo riêng tập con open plan.

**Biến thể, cố định trước, một vòng:**
- R15: bán kính bằng chứng 1,5 m (thay 2,5 m), vẫn giao với phòng.
- DW: giữ 2,5 m nhưng trọng số theo khoảng cách: w(d) = 1 khi d ≤ 1,0 m, giảm tuyến tính về 0 tại 2,5 m. Trọng số dương của
  mỗi nhãn nhân với w lớn nhất của vật mang nhãn đó; η của luật loại trừ nhân với w lớn nhất của vật kích hoạt. Luật quan
  hệ (bàn + ghế, bàn làm việc + ghế) giữ nguyên.

**Luật chọn:**
1. Một biến thể **đạt** nếu trên 68 lần kiểm tra: chấp nhận sai phòng giảm ≥ 2; chấp nhận đúng giảm ≤ 1; loại nhầm dương
   tăng ≤ 1. **Và** trên phát lại theo vùng `clf_replay.py` (291 ứng viên, snapshot cuối): A âm ≤ V0 + 0,01 và R dương ≤ V0 + 0,02.
2. Cả hai đạt → chọn ít chấp nhận sai phòng hơn; hòa → nhiều chấp nhận đúng hơn.
3. Có biến thể đạt mới đề xuất sim dev40 (người dùng duyệt). Không vòng 2 nếu người dùng chưa đồng ý.

### Kết quả phát lại không gian mở
- Code: `room_type_v3.py` nhận trọng số vật `w` (mặc định 1 = frozen; test 16 passed). `clf_replay.py` thêm biến thể phía
  harness `radius`, `dw`. Script mới `tools/objectnav/l3/inroom_replay.py`. Runtime L3b **chưa** đổi.
- Phụ, theo vùng (`runs/objectnav/l3-clf-replay/REPORT_openplan.txt`, snapshot cuối, 291 ứng viên):
  V0 A dương 0,570 / R dương 0,115 / A âm 0,154; R15 0,409 / **0,141** / 0,111 → **trượt** (R dương > 0,135);
  DW 0,526 / 0,104 / 0,130 → đạt.
- Chính, 68 kiểm tra L3b-v2 (`runs/objectnav/l3-l3b2-dev40/INROOM_REPLAY.txt`): 42 kiểm tra không phải Hall, 5 không có
  region GT → 37 chấm. **Độ trung thực V0 = log 38/42 (0,90)**, vừa đạt mức 90 %; 92 tên vật đã log không dựng lại
  được (vật đã gộp / đổi tên sau đó), nên đây là xấp xỉ.

| 37 kiểm tra | A đúng | D đúng | R đúng (loại nhầm) | **A sai phòng** | D sai phòng | R sai phòng |
|---|---|---|---|---|---|---|
| V0 | 11 | 3 | 4 | **3** | 9 | 7 |
| R15 | 10 | 4 | 4 | 2 | 10 | 7 |
| DW | 10 | 4 | 4 | **1** | 12 | 6 |

- Quyết định đổi theo DW: wcojb4TFT35/room_45 bước 50 A → D (sai phòng, tập thất bại); qyAac8rV8Zk/room_49 bước 425 A → D
  (sai phòng, tập thất bại); qyAac8rV8Zk/room_1 bước 255 R → D (sai phòng); **wcojb4TFT35/room_44 bước 137 A → D (đúng
  phòng, tập đang thành công)**.

**Áp luật đã đăng ký:**
- R15: A sai phòng chỉ giảm 1 (< 2) và trượt điều kiện phụ → **trượt**.
- DW: A sai phòng 3 → 1 (giảm 2), A đúng 11 → 10 (giảm 1), R đúng 4 → 4, điều kiện phụ đạt → **đạt. Chọn DW.**
- Theo luật: đề xuất sim dev40 với DW, chờ người dùng duyệt.

**Ước lượng tác động (mô tả):** DW chạm 2 tập thất bại (room_45, qyAac/room_49; chuyển thành hoãn, chưa chắc sau đó tìm
đúng) và 1 tập đang thành công (room_44, chuyển thành hoãn, có thể vẫn thành công qua settle). Kỳ vọng trên dev40 khoảng
−1 đến +2 tập. Mẫu nhỏ; ngưỡng w (1,0 / 2,5 m) cố định trước, không chỉnh.

## 01/12/2026: L3b-v3 (S1k3 + DW) dev40 — **đăng ký trước khi chạy** (người dùng: "chạy sim 40 để xem DW có tiến bộ không")
- Config `configs/objectnav/find-l3b-v3.json` = `find-l3b-v2` + `find.scope.dw = [1.0, 2.5]`; không đổi gì khác.
  Code: `l3/in_room.py` nhận `dw` (bằng chứng có w theo khoảng cách tới tâm ứng viên; ứng viên giữ w = 1);
  `skill/find.py` nhận khóa tùy chọn `find.scope.dw`; `room_type_v3.py` nhận `w` (mặc định frozen).
  Test mới `test_scope_dw_weights_evidence_by_distance`; 42 passed (in_room, rooms S1/S2, find skill).
- Lượt: `L3B_CFG=configs/objectnav/find-l3b-v3.json bash tools/objectnav/l3/run_l3b.sh l3-l3b3-dev40 dev "" l3-p2b-dev40`.
- So cặp: A = `l3-p2b-dev40` (báo chính của script) và A = `l3-l3b2-dev40` (tác động riêng của DW).
- Dự báo từ phát lại (viết trước): DW chạm wcojb4TFT35/room_45, qyAac8rV8Zk/room_49, qyAac8rV8Zk/room_1 (đang thua) và
  wcojb4TFT35/room_44 (đang thắng); kỳ vọng −1 đến +2 tập so với v2. Quỹ đạo có thể đổi ở các tập khác vì thứ tự settle
  theo P thay đổi.
- Dev, không phải cổng; 40 tập: chênh 1–3 tập không đủ kết luận.

## 01/12/2026: trần của lọc phòng hoàn hảo (mô tả, offline, người dùng hỏi vì sao L3b-v1 = baseline)
- Với mỗi tập thất bại: có ứng viên detector cùng lớp đích (views > 0) mà tâm nằm trong region GT của vật đích (≤ 0,5 m)
  hay không; oracle_success = robot từng đi qua trong 0,25 m của đích. Script inline (journal), GT chỉ ở evaluator.
- P2b dev40: 24 thất bại, 9 có ứng viên trong region đích, 6 oracle. **L3b-v2 dev40: 23 thất bại, 16 có ứng viên trong
  region đích, 14 oracle.** ⇒ L3b khám phá đủ để thấy vật đúng ở 16/23 tập thất bại, nhưng không chọn nó (hoãn, bị loại,
  hết ngân sách hoặc chấp nhận vật sai trước). Nút thắt là **quyết định cuối**, không phải khám phá hay detector.
- Giới hạn: "ứng viên trong region đích" có thể là phát hiện sai nằm trong region đó; trần thật thấp hơn 16.

## 01/12/2026: số phận của ứng viên đúng trong 16 tập thất bại của L3b-v2 (mô tả, offline)
- Lệnh: `.venv/bin/python -I tools/objectnav/l3/right_cand_diag.py runs/objectnav/l3-l3b2-dev40` → exit 0; artifact
  `runs/objectnav/l3-l3b2-dev40/RIGHT_CAND_DIAG.txt`. Ứng viên đúng = ứng viên memory có views lớp đích, tâm trong region
  GT của vật đích (≤ 0,5 m). Ghi chú loại gán cho ứng viên được nhắm gần nhất (confirmed / settle / faced).

| Nhóm | Tập | Số |
|---|---|---|
| Chưa từng được nhắm: phát hiện yếu (1–2 views) hoặc thấy quá muộn (bước ≥ 430) | TEEsavR23oF/room_10, room_2; qyAac8rV8Zk/room_1; LT9Jq6dN3Ea/room_0 | 4 |
| Chưa từng được nhắm: phát hiện khá nhưng không qua cổng xác nhận | qyAac8rV8Zk/room_2 (3 views, 0,89), bCPU9suPUw9/room_30 (5 views, 0,69) | 2 |
| Chưa từng được nhắm: đã dừng ở ứng viên sai trước | TEEsavR23oF/room_11, wcojb4TFT35/room_45 | 2 |
| Được nhắm, `in_room` hoãn, rồi mất | TEEsavR23oF/room_3, k1cupFYWXJ6/room_0, room_1 (cả 3 lệnh Hall); qyAac8rV8Zk/room_51 (settle tới nó nhưng `approach_no_path`) | 4 |
| Được nhắm, `in_room` **loại nhầm** | TEEsavR23oF/room_24; bCPU9suPUw9/room_19 (+ no_path); LT9Jq6dN3Ea/room_12 (+ CLIP loại 2) | 3 |
| Được nhắm, CLIP loại | LT9Jq6dN3Ea/room_13 | 1 |

- **Phát hiện: nhãn phụ của chính ứng viên kích hoạt luật loại trừ.** RoomSceneView đưa mọi lớp có views của ứng viên vào
  bằng chứng, nên một sofa từng bị detector gọi là `bed` (ví dụ bed 9 / sofa 17) tự kích hoạt E1. Trong 13 lần reject:
  **10 có nhãn kích hoạt nằm trong nhãn của chính ứng viên**, 4 lần chỉ do ứng viên (TEEsavR23oF/room_24 ×2,
  qyAac8rV8Zk/room_49, bCPU9suPUw9/room_31; lần cuối là reject đúng, tập thắng). Views lấy ở cuối tập, nên đây là xấp xỉ.
- Tóm tắt: lỗi do quyết định phòng 7/16 (hoãn ở Hall 3, hoãn rồi không tới được 1, loại nhầm 3); lỗi phía detector /
  xác nhận / thứ tự (L2) 8/16; CLIP 1/16. k1cupFYWXJ6 không đáng tin (GT thiếu tầng robot).
- Hướng sửa trong L3 rút ra (chưa làm, cần đăng ký): (1) ứng viên chỉ góp nhãn lớp đích vào bằng chứng `in_room`;
  (2) lệnh Hall: hoãn không bao giờ thành chấp nhận, cần cách khác (ví dụ settle sớm hơn vào ứng viên hoãn có P cao nhất).

## 01/12/2026: phân bổ 23 thất bại của L3b-v2 dev40 theo tầng sửa được (mô tả)
- 16 tập có ứng viên đúng: bảng ở mục trước. 7 tập còn lại (không có ứng viên đúng): TEEsavR23oF/room_18 (đi qua đích
  trong 0,1 m nhưng detector không thấy toilet), TEEsavR23oF/room_9, qyAac8rV8Zk/room_22, LT9Jq6dN3Ea/room_1 (không tới gần
  đích: khám phá / ngân sách), qyAac8rV8Zk/room_0 (dừng fallback trên 1 phát hiện yếu), wcojb4TFT35/room_2 (giường ở phòng
  ngủ khác: cùng loại phòng, sai instance), qyAac8rV8Zk/room_49 (đi qua đích nhưng chấp nhận sofa ở phòng sai, open plan).
- **L3 (quyết định phòng), 9:** loại nhầm do nhãn phụ của ứng viên 3 (TEEsavR23oF/room_24, bCPU9suPUw9/room_19,
  LT9Jq6dN3Ea/room_12); Hall hoãn mãi 3 (TEEsavR23oF/room_3, k1cupFYWXJ6/room_0, room_1; k1cup GT không chắc); open plan
  chấp nhận sai 2 (wcojb4TFT35/room_45, qyAac8rV8Zk/room_49; DW đang thử); hoãn văn phòng rồi không tới được 1
  (qyAac8rV8Zk/room_51).
- **L2 / khác, 14:** detector yếu / muộn / bỏ sót 5; cổng xác nhận 2; dừng ở vật sai trước 1 (TEEsavR23oF/room_11);
  CLIP loại vật đúng 1; khám phá không tới gần 3; fallback trên phát hiện yếu 1; cùng loại phòng khác instance 1
  (giới hạn của lệnh theo loại phòng, L3 không phân biệt được).

## 01/12/2026: L3b-v3 (S1k3 + DW) dev40 — kết quả
- Lượt `runs/objectnav/l3-l3b3-dev40` (09:52–12:05, exit 0, test 75 passed). So với P2b: `L3B_COMPARE_dev.txt`
  (= `.vsP2b.txt`); so với v2: `L3B_COMPARE_dev.vsV2.txt`.

| 0,25 m (chính) | SR | SPL | thắng / thua / ròng vs P2b | SR 0,1 m |
|---|---|---|---|---|
| P2b | 0,400 (16) | 0,184 | — | 0,125 |
| L3b-v2 (S1k3) | 0,425 (17) | 0,154 | 3 / 2 / +1 | 0,175 |
| **L3b-v3 (S1k3 + DW)** | **0,425 (17)** | **0,160** | 4 / 3 / +1 | **0,225** |

- v3 so với v2: 34/40 quỹ đạo y hệt; 0,25 m thắng 1 / thua 1, SPL +0,007.
- Đối chiếu dự báo của phát lại:
  - wcojb4TFT35/room_45: dự báo A sai → D; thực tế hoãn, rồi chấp nhận vật đúng ở bước 63 → **thắng** (đúng dự báo).
  - wcojb4TFT35/room_44: dự báo A đúng → D; thực tế hoãn ở bước 137, chấp nhận ở bước 148 → vẫn thành công, +11 bước.
  - qyAac8rV8Zk/room_49: dự báo A sai → D; thực tế không còn chấp nhận sai, nhưng hết ngân sách → vẫn thua.
  - qyAac8rV8Zk/room_1: dự báo R → D; vẫn thua (dừng nơi khác).
  - **Ngoài dự báo:** bCPU9suPUw9/room_4 (tv_monitor, Bedroom) **thua mới**. v2 hoãn ở bước 49 (P 0,38), bước 63 revival vì P
    lên 0,531 khi thấy thêm vật, chấp nhận ở bước 83. v3 không revival (vật mới thấy ở xa bị giảm trọng số nên P không qua
    0,5), robot đi tiếp, cuối cùng dừng fallback ở vật sai bước 311. Đây đúng là cái giá đã thấy offline (A dương 0,570 → 0,526).
    qyAac8rV8Zk/room_51 đổi quỹ đạo, vẫn thua.
- **Đọc:** DW trung tính ở 0,25 m (+1 −1), SPL nhích lên, 0,1 m +2. Cơ chế hoạt động đúng như phát lại (chặn chấp nhận sai ở
  không gian mở), nhưng làm chấp nhận đúng chậm hơn. Dev 40 tập, không đủ kết luận; không phải cổng.

## 01/12/2026: bước 2 — nhãn phụ của ứng viên (SL) và luật Hall (HX) — **đăng ký trước khi phát lại** (người dùng: "giữ DW", thứ tự đã thống nhất)
Nền: v3 (S1k3 + DW). Dữ liệu phát lại: 70 kiểm tra `in_room` của `l3-l3b3-dev40` (dựng lại như `inroom_replay.py`;
hình dạng phòng dựng lại từ cờ luật G đã log, vì lệnh Hall cần hình dạng). Độ trung thực nền (DW) phải ≥ 90 %.

**Biến thể, cố định trước, một vòng:**
- **SL:** trong bằng chứng `in_room`, ứng viên chỉ góp nhãn của lớp đích (bỏ các lớp khác detector từng gán cho nó).
  Vật khác giữ nguyên. Lý do: hỏi "sofa này có ở phòng X" thì giả thuyết đã là sofa; 10/13 reject có nhãn kích hoạt nằm
  trong nhãn của chính ứng viên.
- **HX:** với loại `hallway` trong phạm vi lệnh: chấp nhận nếu P(hallway) ≥ 0,25 (tức có ít nhất một luật hình học G)
  **và** mọi loại phòng kín {bedroom, bathroom, kitchen, office} có quyết định R (P < 0,10) trên cùng bằng chứng.
  Còn lại giữ quyết định v3. Lý do: v3 không bao giờ chấp nhận hallway (P tối đa 0,28).

**Thước đo** như `inroom_replay.py`: A / D / R trên dương (ứng viên trong region GT đúng loại lệnh) và trên âm; báo riêng Hall.

**Luật chọn:**
1. SL **đạt** nếu: loại nhầm dương giảm ≥ 1 **và** chấp nhận sai phòng tăng ≤ 1 **và** trên `clf_replay.py` (291 ứng viên,
   snapshot cuối, có DW): A âm ≤ nền + 0,01.
2. HX **đạt** nếu trên kiểm tra lệnh Hall: chấp nhận đúng tăng ≥ 1 **và** chấp nhận sai ≤ 1; **và** trên `clf_replay.py`:
   hallway A âm ≤ 0,10.
3. Gộp các biến thể đạt vào config `find-l3b-v4` và chạy **một** lượt sim dev40 (đã được người dùng đồng ý theo thứ tự).
   Không biến thể nào đạt thì báo lại, không chạy sim. Không vòng 2.

### Kết quả phát lại bước 2
- Lệnh: `.venv/bin/python -I tools/objectnav/l3/inroom_replay.py --run runs/objectnav/l3-l3b3-dev40 --gt runs/objectnav/l3-p2b-gt --round 2`
  → exit 0; artifact `runs/objectnav/l3-l3b3-dev40/INROOM_REPLAY_r2.txt`. 62 kiểm tra (11 không có region GT),
  **độ trung thực DW = log 58/62 (0,94)**.

| 51 kiểm tra có nhãn | A đúng | D đúng | R đúng (loại nhầm) | A sai phòng | D sai | R sai |
|---|---|---|---|---|---|---|
| DW (nền v3) | 12 | 9 | 4 | 1 | 19 | 6 |
| SL | 14 | 9 | **2** | 1 | 24 | 1 |
| HX | = DW | | | | | |

- Hall: 0 thay đổi. Mô tả: chỉ 2/19 kiểm tra Hall có P(hallway) ≥ 0,25, và 16/19 có ít nhất một luật loại trừ kích hoạt
  nhưng không loại hết 4 loại phòng kín.
- SL đổi 16 quyết định; đáng chú ý: wcojb4TFT35/room_45 bước 63 A → D (đúng phòng: nhãn sofa phụ của ghế từng góp cho
  living_room) và bCPU9suPUw9/room_19 bước 57 D → A (sai phòng). Ròng: A đúng +2, R đúng −2, A sai phòng ±0.
- `clf_replay.py` (`runs/objectnav/l3-clf-replay/REPORT_step2.txt`): DW A âm 0,130; SL không đổi gì ở đó vì vật graph P2b
  chỉ có một nhãn.

**Áp luật:** SL: R đúng 4 → 2 (giảm 2 ≥ 1), A sai phòng 1 → 1, điều kiện phụ đạt → **đạt**. HX: chấp nhận đúng Hall
+0 → **trượt**. ⇒ config `find-l3b-v4` = v3 + `find.scope.self_label = true`.

## 01/12/2026: L3b-v4 (S1k3 + DW + SL) dev40 — **đăng ký trước khi chạy**
- Code: `in_room.py` nhận `self_label` (ứng viên chỉ góp nhãn lớp đích) và `hall_rule` (HX, không bật); `find.py` nhận
  `find.scope.self_label`, `find.scope.hall_rule` (bool). Test mới `test_scope_self_label_keeps_only_the_goal_label_of_the_candidate`,
  `test_hall_rule_needs_geometry_and_every_closed_room_ruled_out`; 44 passed.
- Lượt: `L3B_CFG=configs/objectnav/find-l3b-v4.json bash tools/objectnav/l3/run_l3b.sh l3-l3b4-dev40 dev "" l3-p2b-dev40`.
- So với P2b (báo chính) và với v3 (tác động riêng của SL). Dự báo từ phát lại: các tập có loại nhầm ở v3 (TEEsavR23oF/room_24,
  bCPU9suPUw9/room_19, LT9Jq6dN3Ea/room_12) có thể đổi; rủi ro: wcojb4TFT35/room_45 (A đúng → D), bCPU9suPUw9/room_31.
- Dev, không phải cổng.

## 01/12/2026: L3b-v4 (S1k3 + DW + SL) dev40 — kết quả
- Lượt `runs/objectnav/l3-l3b4-dev40` (12:14–14:25, exit 0, test 77 passed). Artifact: `L3B_COMPARE_dev.txt` (= `.vsP2b.txt`),
  `L3B_COMPARE_dev.vsV3.txt` (lệnh `l3b_compare.py --a runs/objectnav/l3-l3b3-dev40 --b runs/objectnav/l3-l3b4-dev40 --split dev`, exit 0).
- So với P2b: SR 0,25 m 0,400 → **0,425** (4 thắng / 3 thua, +1), SPL 0,184 → 0,153; SR 0,1 m 0,125 → 0,175.
- So với v3: SR 0,425 → 0,425 (thắng TEEsavR23oF/room_24, thua wcojb4TFT35/room_45, ròng 0), SPL 0,160 → 0,153,
  SR 0,1 m 0,225 → 0,175 (1 thắng / 3 thua).
- Vết in_room: loại phòng 13 (9 tập) → 5 (5 tập); pending 42 → 53; accept 15 → 15. SL đổi phần lớn R thành D, không thành A.
- Dự báo phát lại so với sim:
  - TEEsavR23oF/room_24: R → D, rồi A ở bước 242 → **thắng** (đúng dự báo).
  - bCPU9suPUw9/room_19: R → D (đúng), nhưng pending đến hết ngân sách (settle bước 300, `predicate_partial`) → vẫn thua.
  - LT9Jq6dN3Ea/room_12: vẫn R; chỉ 1 trong 3 `bed` là nhãn của chính ứng viên → phát lại đã đánh giá quá cao.
  - wcojb4TFT35/room_45 (rủi ro đã nêu) **xảy ra**: cid 4 mất nhãn `television` của chính nó → D thành R; cid 7 A → D
    (sofa 3 → 2) → robot đi tiếp, thua.
  - bCPU9suPUw9/room_31: không đổi (thắng ở cả v3 và v4).
- Kết luận (dev, không phải cổng): SL đúng về cơ chế (bớt loại nhầm 13 → 5), nhưng SR ròng 0 so với v3, còn SPL và SR 0,1 m
  giảm. Chưa chứng minh SL có lợi; quyết định giữ hay bỏ (đóng băng v3 hay v4) để người dùng chọn.

## 01/12/2026: Đóng băng phần chấp nhận L3b = v3 (người dùng duyệt)
- Phần `in_room` (chấp nhận / chờ / loại) đóng băng ở `configs/objectnav/find-l3b-v3.json` (S1k3 + DW). SL (v4) không giữ:
  ròng 0 so với v3, SPL và SR 0,1 m giảm. HX không vào (phát lại 0 thay đổi).

## 01/12/2026: Headroom của H3 — chẩn đoán vào phòng đích (evaluator-only)
- Công cụ `tools/objectnav/l3/room_entry_diag.py` (GT chỉ ở evaluator): ánh xạ đường đi vào region GT, đo lần đầu vào
  region chứa vật đích (T).
- Lệnh: `PYTHONPATH=src .venv/bin/python tools/objectnav/l3/room_entry_diag.py --run runs/objectnav/l3-l3b3-dev40
  --run runs/objectnav/l3-p2b-dev40 --gt runs/objectnav/l3-p2b-gt --split dev --out runs/objectnav/l3-l3b3-dev40/ROOM_ENTRY_DIAG.txt`
  → exit 0.
- v3: 33/40 tập có vào T, 7 tập không bao giờ vào; bước vào đầu tiên trung vị 127 (trung bình 144); trước khi vào đi qua
  trung bình 2,77 phòng khác; tỉ lệ bước ở trong T 0,22.
- 23 tập thua của v3:
  - 7 không vào T. Trong đó 3 tập thăm dò thật sự lạc (TEEsavR23oF/room_10, TEEsavR23oF/room_11, qyAac8rV8Zk/room_0:
    ~300 bước, 4–7 phòng khác); 2 tập k1cup (GT không đáng tin); 2 tập dừng sớm ở vật sai (wcojb4TFT35/room_2, bCPU9suPUw9/room_30).
  - 4 tập vào T muộn (bước 258–379: TEEsavR23oF/room_18, /room_2, /room_9, LT9Jq6dN3Ea/room_13).
  - 12 tập vào T sớm mà vẫn thua → nhận diện / chấp nhận trong phòng, H3 không gỡ được.
- Headroom của H3 ≈ 7 tập (3 lạc + 4 muộn). Kỳ vọng thực tế +2 đến +4.

## 01/12/2026: H3 — thăm dò hướng về phòng được yêu cầu — **đăng ký trước khi cài đặt và chạy**
**Bài học từ B4 (journal B4-nssearch):** cộng điểm phòng vào frontier cho ObjectNav (không có lệnh phòng) trượt 4 vòng
(net −3 đến −6 so với v5). Khác biệt ở L3: phòng đích được cho tường minh trong lệnh, nên tín hiệu mạnh hơn nhiều so với
prior "ghế thường ở phòng nào". Loại phòng lấy từ bộ phân loại v3 bằng vật (không phải SigLIP theo khung hình như B4 v1–v3).

**Công thức** (frontier được chọn = điểm thấp nhất; thêm vào điểm B3 v5 hiện có):

  score(f) = cost(f) − W_v·rel_value(f) − ctx(f) − W_r·U(f)·S_unk(f)

- Thành phần neural (a): điểm khung hình của value map = (1 − a)·sim("a chair") + a·max_{t∈T} sim(prompt phòng t),
  prompt phòng = `room_prompts` của KB v2 (đã có embedding SigLIP). a = 0,3.
- Thành phần symbolic (b):
  - r(f) = phòng HOV-SG (S1k3) dưới frontier, hoặc phòng phổ biến nhất trong 1,0 m;
  - belief b_r(t) = P_v3(t | mọi vật của phòng r, hình dạng r), chuẩn hóa trên 8 loại; phòng không có vật nào thuộc KB
    hoặc r không xác định → belief đều 1/8;
  - own(r) = Σ_{t∈T} b_r(t); behind(r) = Σ_t b_r(t)·Â[t][T] (Â = bảng kề cận KB v2, chuẩn hóa theo hàng; frontier có thể
    mở sang phòng bên cạnh);
  - u(f) = max(own, behind); U(f) = chuẩn hóa min–max của u trên các frontier hiện có, = 0 nếu độ chênh < 0,05.
- Thành phần tò mò theo VL-Nav (Eq. 6–7, arXiv 2502.00931 v5): S_unk(f) = 1 − exp(−k·ratio(f)), ratio = tỉ lệ ô chưa biết
  trong đĩa bán kính ρ quanh frontier (VL-Nav dùng BFS; ở đây dùng đĩa). k = 3, ρ = 1,5 m. Như VL-Nav, tò mò nhân với điểm
  ngữ nghĩa phòng: hướng đúng phòng chỉ có giá trị khi còn vùng chưa thấy.
- W_r = 4,0 m (cùng thang với W_v = 4,0 của value map và w = 4 của B4). Không tinh chỉnh tham số nào.

**Cài đặt:** `src/neusymnav/objectnav/l3/room_explore.py`; `find.scope.explore = {weight_m, unknown_k, unknown_radius_m,
prompt_mix}`; config `configs/objectnav/find-l3b-h3-v1.json` = v3 + explore. Không có khóa thì mọi quyết định như v3.
Phần chấp nhận giữ nguyên v3.

**Đo** (dev40, một lượt sim, so với v3, cặp):
- Chính: SR 0,25 m. Phụ: SPL, SR 1 m.
- Chỉ số gián tiếp (`room_entry_diag.py`): số tập vào T (v3: 33), trung vị bước vào T (v3: 127), tỉ lệ bước trong T (v3: 0,22).
- Vết: số lần chọn frontier, số lần điểm phòng khác phẳng, số lần đổi lựa chọn.

**Luật quyết định:**
- Giữ H3 nếu SR ròng ≥ +2 so với v3 **và** trung vị bước vào T giảm.
- SR ròng 0 hoặc +1 nhưng chỉ số gián tiếp cải thiện → báo người dùng, không tự chỉnh tham số.
- SR ròng < 0 → bỏ phiên bản này; phân tích trước khi đề xuất bản khác.
- Ablation (chỉ neural / chỉ symbolic) chỉ chạy khi bản đầy đủ đạt, và cần người dùng duyệt (mỗi lượt ~2 giờ).

## 01/12/2026: Bước 2–3 sau H3 (người dùng duyệt thứ tự; 2 và 3 chạy offline song song với sim H3) — **đăng ký trước**
**Bước 2 — độ phủ phân đoạn với S1k3** (`tools/objectnav/l3/seg_match_replay.py`, evaluator-only):
- Phát lại khung depth đã ghi của `l3-p2b-dev40` (cùng đầu vào cổng A: depth thu nhỏ stride 20), phân đoạn mỗi 5 khung và ở cuối,
  với V0 và S1k3 (`flood` geodesic). Ở khung cuối đo như `p2b_eval.py`: region GT đã thấy (≥ 30 % ô), ghép tham lam IoU ≥ 0,3,
  tỉ lệ region ghép được, tỉ lệ phòng agent không ghép, tỉ lệ region đích đã thấy mà ghép được.
- Kiểm độ trung thực: V0 phát lại so với số runtime của P2b (153 region, ghép 0,549, agent không ghép 0,282, đích không ghép 0,286).
  Đầu vào phát lại thưa hơn runtime (stride 20 so với 4), nên chỉ so V0 với S1k3 trên cùng phát lại.
- Không có luật giữ/bỏ: đây là phép đo để xếp ưu tiên phân đoạn so với detector.

**Bước 3 — T0.2 lọc nhãn ứng viên** (`inroom_replay.py --round 3`, base DW = v3, run `l3-l3b3-dev40`):
- MAJ: mỗi ứng viên trong bộ nhớ (kể cả ứng viên đang xét) chỉ góp nhãn có nhiều lượt thấy nhất.
- SH30: góp các nhãn chiếm ≥ 30 % lượt thấy của ứng viên đó.
- Vật ngữ cảnh (một nhãn mỗi vật) không đổi.
- Đạt nếu (so với DW, trên các kiểm tra có region GT): số loại nhầm ở phòng đúng (pos R) giảm ≥ 2, chấp nhận sai phòng (neg A)
  không tăng, chấp nhận đúng (pos A) không giảm. Nếu cả hai đạt, chọn biến thể có pos R thấp hơn; hòa thì chọn MAJ (đơn giản hơn).

### 01/12 17:30 — Bước 3 (T0.2) kết quả: **MAJ đạt**, SH30 trượt
- Lệnh: `PYTHONPATH=src .venv/bin/python tools/objectnav/l3/inroom_replay.py --run runs/objectnav/l3-l3b3-dev40 --gt runs/objectnav/l3-p2b-gt --round 3`
  → exit 0; artifact `runs/objectnav/l3-l3b3-dev40/INROOM_REPLAY_r3.txt`. 62 kiểm tra (11 không có region GT), độ trung thực DW 58/62.

| Biến thể | pos A | pos D | pos R (loại nhầm) | neg A (chấp nhận sai phòng) | neg D | neg R |
|---|---|---|---|---|---|---|
| DW (v3) | 12 | 9 | 4 | 1 | 19 | 6 |
| **MAJ** | **15** | 8 | **2** | 1 | 24 | 1 |
| SH30 | 13 | 9 | 3 | 1 | 23 | 2 |

- MAJ: pos R −2, neg A không tăng, pos A +3 → **đạt**. SH30: pos R −1 → trượt.
- Cái giá của MAJ (không thuộc luật, ghi lại): loại đúng phòng sai giảm 6 → 1 (chuyển thành hoãn), nên ở pha settle cuối tập
  có thể dừng ở phòng sai nhiều hơn. neg A giữ 1 nhưng đổi thành phần: `bCPU9suPUw9/room_19` cid 2 D → A (GT region "Dining
  room", không gian mở với phòng khách; chẩn đoán trước coi cid 2 là ứng viên đúng), `bCPU9suPUw9/room_30` cid 1 A → D.
- Tiếp: đưa MAJ vào runtime (`find.scope.maj_label`) và gộp vào lượt sim của bước 5 sau khi có kết quả H3.

### 01/12 17:45 — H3 v1 dev40 kết quả: **SR ròng 0 so với v3 → không đạt luật giữ**
- Lượt `runs/objectnav/l3-h3v1-dev40` (14:59–17:40, exit 0). `L3B_COMPARE_dev.txt` (= `.vsP2b.txt`), `.vsV3.txt`
  (`l3b_compare.py --a runs/objectnav/l3-l3b3-dev40 --b runs/objectnav/l3-h3v1-dev40 --split dev`, exit 0),
  `ROOM_ENTRY_DIAG.txt` (`room_entry_diag.py`, exit 0).
- So với v3: SR 0,425 → 0,425 (thắng TEEsavR23oF/room_11, TEEsavR23oF/room_3, bCPU9suPUw9/room_30; thua TEEsavR23oF/room_22,
  TEEsavR23oF/room_48, TEEsavR23oF/room_49; ròng 0). SPL 0,160 → 0,166. SR 0,1 m 0,225 → 0,150 (2 thắng / 5 thua).
- So với P2b: 0,400 → 0,425 (5 thắng / 4 thua).
- Chỉ số gián tiếp: vào T 33 → 34 tập; trung vị bước vào T 127 → 120; tỉ lệ bước trong T 0,22 → 0,22. Tập thành công vào T
  sớm hơn (trung vị 124 → 90), tập thua gần như không đổi (131 → 130).
- Vết H3: 1103 lần chọn frontier, 729 (66 %) phẳng, chỉ 46 (4 %) đổi lựa chọn.
- Luật: SR ròng 0 với chỉ số gián tiếp cải thiện nhẹ → báo người dùng, không tự chỉnh tham số. Nguyên nhân chính nhìn thấy:
  điểm phòng phẳng 2/3 thời gian (chưa tách: frontier ngoài phòng đã cắt, cùng phòng, hay phòng không có vật KB).

### 01/12 17:45 — Bước 2 kết quả: độ phủ phân đoạn S1k3
- Lệnh: `PYTHONPATH=src .venv/bin/python tools/objectnav/l3/seg_match_replay.py --run runs/objectnav/l3-p2b-dev40 --gt runs/objectnav/l3-p2b-gt
  --split dev --variants 'V0={};S1k3={"high_min_bins":3}' --out runs/objectnav/l3-seg-s1s2/MATCH_dev40.txt` → exit 0.
- Độ trung thực: V0 phát lại ghép 0,556 (runtime P2b 0,549), đích không ghép 0,238 (runtime 0,286).

| | region GT đã thấy | ghép được | phòng agent không ghép | region đích ghép được |
|---|---|---|---|---|
| V0 | 160 | 0,556 | 0,270 | 0,762 (16/21) |
| **S1k3** | 159 | **0,654** | 0,283 | **0,905 (19/21)** |

- S1k3 tăng độ phủ rõ; region đích không ghép còn ~10 % (chỉ 21 đích được thấy trong các lượt P2b: mẫu nhỏ). Phân đoạn còn là
  giới hạn nhưng nhỏ hơn detector (mất 25 điểm độ đúng loại phòng) → giữ thứ tự: detector T0 trước.
- Runtime: `find.scope.maj_label` (T0.2 MAJ) đã cài trong `l3/in_room.py` + `find.py`, test mới, 43 passed (in_room + find skill).

## 01/12/2026: Bước 4 — detector T0.1 (prompt đồng nghĩa) + T0.4 (ngưỡng), cổng G0 offline — **đăng ký trước khi chạy**
Kế hoạch tổng: `docs/objectnav/detector-v2-plan.md`. Không tải gì; model, encoder giữ nguyên (sha256 như profile).
- Khung: lấy mẫu lại 4.170 khung dev (6 cảnh, `tools/objectnav/detector_eval/sample_views.py`, 17:33–17:50, exit 0) →
  `runs/objectnav/detector_eval-g0/views`.
- Prompt mới: `configs/taxonomy-v2-goalsyn.json` = 59 lớp v1 + couch, sectional sofa, tv, flat screen tv, potted plant,
  houseplant, flower pot, dining chair, office chair (68 lớp; alias couch/tv bỏ vì giờ là lớp). Ánh xạ goal
  `configs/objectnav/goal-categories-v2-goalsyn.json`: chair ← chair, armchair, dining chair, office chair; sofa ← sofa, couch,
  sectional sofa; tv_monitor ← television, tv, flat screen tv; plant ← plant, potted plant, houseplant, flower pot.
- IR OpenVINO có prompt nướng sẵn → so prompt bằng backend Torch CPU (`run_detector.py --backend torch --device cpu
  --taxonomy ...`, thêm tùy chọn ghi đè trong công cụ). Ba lượt:
  - OV-v1: OpenVINO, prompt v1 (runtime) — kiểm độ trung thực với bảng 11/11 (recall khung mỗi lớp lệch ≤ 0,03) và là mốc tốc độ;
  - T-v1: Torch CPU, prompt v1 — đối chứng backend;
  - T-v2: Torch CPU, prompt v2.
- **Luật T0.1 (T-v2 so với T-v1, ngưỡng runtime 0,25, 6 lớp goal):** trung bình recall khung tăng ≥ 0,03; không lớp nào giảm
  > 0,03; tổng dương tính sai / 100 khung của 6 lớp không tăng quá 10 % tương đối.
- **Luật T0.4 (chỉ khi T0.1 đạt):** chọn lại ngưỡng xác nhận theo lớp trên dev bằng bảng xác nhận instance của
  `score_detector.py`, cùng mục tiêu b0-detection-v1 (recall instance cao nhất với vật sai xác nhận / cảnh ≤ mức của v1 cho
  lớp đó). Đạt nếu tổng recall instance (trọng số theo số instance) cao hơn T-v1 với ngưỡng b0 hiện tại và tổng vật sai / cảnh
  không cao hơn.
- Nếu đạt: cần xuất IR OpenVINO với prompt mới (script xuất kèm workaround end2end không còn trong repo: rủi ro), đo tốc độ
  (ngân sách trung vị ≤ 0,35 s/khung), rồi bước 5 (sim dev40 L3, sau đó DEV167 L1).
- 17:55 sửa lỗi có sẵn ở nhánh Torch của `src/neusymnav/perception/yoloe.py`: thiếu `import importlib.util` (nhánh OpenVINO không
  đi qua dòng đó). Không đổi hành vi runtime. Chạy thử 3 khung với prompt v2: chạy được, Torch CPU ~2–4 s/khung khi đang chạy
  song song lượt OV-v1 ⇒ mỗi lượt Torch dự kiến ~2 giờ.

### 01/12 21:25 — Bước 4 G0 kết quả: **T0.1 trượt** (dương tính sai tăng 52 %)
- Lượt: OV-v1 (17:50–18:14), T-v1 (18:14–19:46), T-v2 (19:46–21:22), exit 0 cả ba, chấm exit 0. Artifact
  `runs/objectnav/detector_eval-g0/report-{v1,torch-v1,torch-v2}/report.md`. Tốc độ: OV 0,35 s/khung, Torch CPU 1,30–1,35 s/khung.
- Độ trung thực: OV-v1 trùng bảng 11/11 (recall 0,76 / 0,41 / 0,02 / 0,55 / 0,58 / 0,43). Torch thấp hơn OV 0,02–0,07 recall.

| Lớp (ngưỡng 0,25) | Recall T-v1 | Recall T-v2 | Δ | Dương tính sai /100 T-v1 | T-v2 |
|---|---|---|---|---|---|
| bed | 0,74 | 0,74 | 0 | 3,81 | 3,41 |
| chair | 0,36 | 0,34 | −0,02 | 5,06 | 4,99 |
| plant | 0,02 | 0,28 | **+0,26** | 0,02 | 0,34 |
| sofa | 0,50 | 0,59 | +0,09 | 7,77 | **14,32** |
| toilet | 0,55 | 0,55 | 0 | 0,34 | 0,34 |
| tv_monitor | 0,36 | 0,41 | +0,05 | 2,90 | **6,91** |

- Luật: recall trung bình +0,063 (≥ 0,03, đạt); không lớp nào giảm > 0,03 (chair −0,02, đạt); tổng dương tính sai 19,9 → 30,3
  (+52 %, giới hạn 10 %) → **trượt**. T0.4 không chạy.
- Nguyên nhân: "couch" bắt ghế thật (548 khung ghế bị gọi là couch → sofa), làm sofa sai gấp đôi và recall chair giảm; tv
  synonym tăng dương tính sai TV gấp 2,4. Prompt cây (potted plant, houseplant) tăng recall plant mạnh với ít dương tính sai,
  nhưng runtime đã vá plant bằng vase → plant và worker sàn 0,10, nên phần lợi thật ở runtime chưa rõ.
- Không tự chỉnh thêm biến thể; báo người dùng.

## 01/12/2026 (tối) — Hướng "đến được đúng phòng" (người dùng chọn): chẩn đoán + kế hoạch
- Kế hoạch: `docs/objectnav/L3-room-reach-plan.md` (chẩn đoán D1–D8, ý tưởng HOZ / BRM / ESC / SG-Nav / ApexNav / VoroNav / VL-Nav,
  thiết kế H3b "chọn lối ra theo đồ thị phòng", các bước đo).
- Phân tích mới (offline, snapshot P2b V0, bộ phân loại v3): số phòng đã cắt trong tập 1,7 / 2,2 / 2,9 (25 / 50 / 100 %);
  phòng không có vật KB 0,24 / 0,18 / 0,09; phòng có vật KB mà có loại được chấp nhận 0,69 / 0,68 / 0,75.
  ⇒ Giả thuyết: H3 v1 phẳng vì phần lớn frontier cùng nằm trong phòng robot đang đứng, không phải vì thiếu bằng chứng (chưa đo
  trực tiếp).
- Dừng ở phòng khác: P2b 16/40, v3 11/40 (5 đoán ở pha settle, 4 hết frontier, 1 chấp nhận nhầm, 1 cùng loại khác phòng),
  H3 11/40.
- Bước tiếp chờ người dùng duyệt: vết shadow cho chọn frontier + một lượt sim dev40 (v3 + MAJ + vết).

## 01/12/2026 (tối) — Chỉ thị thường trực của người dùng: liên tục cải tiến nhận phòng đúng + khám phá cho goto(room), giải hành lang
### Hạ tầng phát lại (không đổi policy)
- `tools/objectnav/l3/rerender_embed.py`: render lại RGB-D tại T_world_camera đã ghi của mỗi bước (Habitat, camera ở gốc agent,
  hfov từ K) và lưu embedding SigLIP2 (worker runtime). Kiểm trung thực 1 tập (1/10 khung): sai lệch depth so với depth đã ghi
  trung vị 0,003 m, p90 0,037 m. Chạy toàn bộ `l3-l3b3-dev40` (unit `nsnav-rerender-v3`, 21:54) →
  `runs/objectnav/l3-rerender/l3-l3b3-dev40/`.

### Hành lang: đặc trưng trên GT (6 cảnh dev, region GT; chỉ evaluator)
| | Hall (n 104) | phòng khác |
|---|---|---|
| ≤ 2 nhãn vật KB | 0,97 | 0,08–0,52 (dining 0,79, office 0,52) |
| bề rộng = √(diện tích / độ dãn) ≤ 1,5 m | 0,46 | 0–0,08; bathroom 0,71 |
| độ dãn ≥ 1,8 | 0,43 | 0,01–0,24 |
| kề ≥ 3 region | 0,62 | 0,24–0,60 |
| v3 trên vật + hình GT: P(hall) ≥ 0,5 | 0,45 | ≤ 0,10 |
Hall trong HM3D phần lớn là sảnh / lối đi nhỏ (diện tích trung vị 5,1 m²), không phải hành lang dài: luật độ dãn của v3 bỏ sót.

### Đăng ký trước — mô hình hành lang HL1 (offline trên phòng agent của snapshot P2b, V0)
- logit P(hall) = log(1/7) + 1,4·[≤ 2 nhãn KB] + 1,5·[bề rộng ≤ 1,6 m] + 1,3·[độ dãn ≥ 1,8] − 3·[có vật neo phòng kín:
  bed, toilet, bathtub, fridge, oven, sink, dishwasher, washing machine] (trọng số = log tỉ số khả năng làm tròn từ bảng trên;
  không tinh chỉnh thêm). Chỉ xét phòng diện tích ≥ 1,5 m².
- Đo trên phòng agent ghép được với region GT (IoU ≥ 0,3) ở 50 % và 100 % tập: recall (hall GT được A) và precision (A hall đúng
  là hall), so với v3 (A khi P ≥ 0,5) và v3 + HX.
- Đạt nếu recall ≥ 0,5 và precision ≥ 0,7 ở 100 % tập.
- HL1 kết quả (`tools/objectnav/l3/hall_replay.py`, exit 0): ở 100 % tập, 6 hall + 78 phòng khác ghép được. v3 và v3 + HX
  recall 0/6; **HL1 recall 0,33 (2/6), precision 0,29 (2/7) → trượt** (ngưỡng 0,5 / 0,7). Mẫu hall ghép được quá nhỏ ⇒ đo tiếp
  tỉ lệ ghép theo loại phòng (giả thuyết: hall bị gộp vào phòng kề nên không thành phòng agent riêng).
- Phân đoạn theo nhãn (`seg_match_replay.py`, thêm thống kê theo nhãn, exit 0; `MATCH_dev40_bylabel.txt`): region Hall
  ghép được V0 8/34, **S1k3 12/34 (35 %)**; Bedroom 17/18, Living room 7/7, Bathroom 13/27, Kitchen 10/16.
  ⇒ Hành lang bị gộp vào phòng kề: vấn đề hall nằm nhiều ở phân đoạn, không chỉ ở bộ phân loại. Hướng: đánh giá hall-ness **cục
  bộ quanh ứng viên** (thị giác + hình học), không phụ thuộc phòng đã cắt.

### Hạ tầng: phát lại khám phá offline (`tools/objectnav/l3/explore_replay.py`)
- Dựng lại từng bước: bản đồ vật cản paper (0,1 m, từ depth 24 × 32), frontier, value map đích (SigLIP), value map loại phòng
  (softmax τ = 100 trên 8 prompt phòng của KB, cộng các loại trong phạm vi lệnh), phòng S1k3, vật đã thấy (theo first_frame).
  Mỗi 10 bước, mỗi luật chọn một frontier; chấm bằng khoảng cách tới region đích GT (evaluator-only) và regret.
- Kiểm trung thực: diện tích bản đồ phát lại / runtime, và frontier B3 phát lại có trùng hướng robot thật đi 10 bước sau không.
- Chạy thử 2 tập (61 quyết định, chưa kết luận): H3 v1 phẳng chủ yếu vì "các phòng khác nhau nhưng tiện ích bằng nhau" (34/61),
  "mọi frontier cùng phòng" chỉ 5/61 ⇒ giả thuyết §1 của kế hoạch có vẻ sai một phần. Value map phòng phẳng 3 %.

### Đăng ký trước — vòng phát lại khám phá đầy đủ (40 tập v3)
- Luật so sánh: nearest; B3 (đường thẳng − 4·value đích); H3v1 (B3 − thưởng phòng v1); RoomVM (B3 − 4·value phòng);
  RoomVM8 (B3 − 8·value phòng).
- Chỉ dùng để lọc: biến thể được đưa sang thiết kế sim nếu (so với B3) giảm khoảng cách trung bình tới đích ≥ 0,5 m **và** tăng tỉ lệ
  chọn trong 1 m của đích ≥ 0,03, với độ trung thực B3 chấp nhận được (trùng hướng ≥ 0,5 số quyết định có di chuyển).

### Đăng ký trước — xác nhận phòng neuro-symbolic NS (v3 + bằng chứng thị giác SigLIP), `inroom_replay.py --round 4 --emb ...`
- Với mỗi kiểm tra `in_room` đã ghi (base DW = v3): q(t) = trung bình softmax(τ = 100) trên 8 prompt phòng của tối đa 10 khung gần
  nhất trước kiểm tra mà ứng viên nằm trong ±40° quanh trục camera và trong 4 m (embedding từ `rerender_embed.py`).
  logit P_NS(t) = logit P_v3(t) + β·log(8·q(t)); quyết định A / D / R với cùng ngưỡng 0,5 / 0,1. β ∈ {1,0 (NS1), 0,5 (NS05)};
  thêm MAJ + NS1.
- Đạt nếu (so với DW, kiểm tra có region GT): [pos R giảm ≥ 2 **hoặc** pos A tăng ≥ 3] **và** neg A tăng ≤ 1. Riêng hall
  (5 kiểm tra pos có nhãn): ghi số pos A (v3: 0/5).
- Re-render xong: 40 tập, 11.241 khung; sai lệch depth trung vị 0,003 m, p90 0,020 m (`SUMMARY.txt`).
- **NS kết quả** (`inroom_replay.py --round 4 --emb runs/objectnav/l3-rerender/l3-l3b3-dev40`, exit 0; `INROOM_REPLAY_r4.txt`):

| | pos A | pos D | pos R | neg A | neg D | neg R | hall pos A / D / R |
|---|---|---|---|---|---|---|---|
| DW (v3) | 12 | 9 | 4 | 1 | 19 | 6 | 0 / 5 / 0 |
| NS1 | 16 | 2 | 7 | 1 | 9 | 16 | 0 / 2 / 3 |
| **NS05** | **16** | 2 | 7 | **0** | 11 | **15** | 0 / 2 / 3 |
| MAJ+NS1 | 16 | 2 | 7 | 1 | 11 | 14 | 0 / 2 / 3 |

  - NS05 **đạt** (pos A +4, neg A −1). Bằng chứng thị giác làm quyết định dứt khoát hơn: hoãn giảm (pos 9 → 2, neg 19 → 11),
    loại đúng phòng sai 6 → 15.
  - Cái giá: pos R 4 → 7. Cả 3 loại nhầm mới đều là kiểm tra hall ở region GT "Tie: Hall & Living room" (TEEsavR23oF/room_22
    ×2, TEEsavR23oF/room_3): khung nhìn trông như phòng khách nên P(hall) bị kéo xuống. Hall pos A vẫn 0/5.
  - ⇒ Thị giác giúp các phòng nhiều đồ; **hành lang cần cơ chế riêng**. Biến thể hậu kiểm (chưa đăng ký, đánh dấu): NS05 không áp
    cho hallway sẽ bỏ 3 loại nhầm đó.
- **Hall theo điểm (`hall_point_replay.py`, exit 0; `HALL_POINT.txt`)**: 19 ứng viên trong region hall, 87 ngoài. Không đặc trưng
  cục bộ nào tách được: "≤ 1 nhãn KB trong 1,5 m" hall 0,11 / khác 0,17; "không có vật neo phòng kín" 0,42 / 0,22 (LR 1,9);
  bề rộng (bản đồ 0,1 m) không phân biệt. 17/19 ứng viên hall nằm trong region "Tie: Hall & Living room" của TEEsavR23oF
  (một không gian mở hall + phòng khách có đồ đạc). ⇒ Trên dev40, hall chủ yếu là **nhập nhằng nhãn** của không gian mở, không
  phải hành lang trống. Giả thuyết: với lệnh "Hall", nên chấp nhận khi **mọi loại phòng kín đã bị loại** (hall = không gian chung).

### Đăng ký trước — HX2 (hall bằng loại trừ), `inroom_replay.py --round 5 --emb ...`
- HX2: với lệnh hallway, A khi bedroom, bathroom, kitchen, office đều R (bỏ điều kiện P(hall) ≥ 0,25 của HX).
- NS05h: NS05 nhưng không áp bằng chứng thị giác cho loại hallway. NS05h+HX2.
- Đạt (hall): hall pos A ≥ 2/5 và hall neg A (chấp nhận hall ở region không phải hall) ≤ 1; toàn bộ: neg A tăng ≤ 1 so với DW.
- **HX2 kết quả**: 0 thay đổi (hall pos A 0/5) → trượt. Lý do: ở mọi kiểm tra hall, bằng chứng có nhãn phòng kín (thường là
  "bed" do detector gọi sofa thành bed, hoặc oven / fridge do hall gộp với bếp) nên các loại phòng kín không bao giờ đều R.
  ⇒ Hall trên dev40 bị chặn bởi nhầm nhãn detector + phân đoạn gộp, chưa có cách rẻ; ghi nhận, chuyển sang phần đạt.
- **NS05h** (NS05, không áp thị giác cho hallway): pos A 16 / D 5 / R 4, neg A 0 / D 16 / R 10 — **tốt hơn DW ở mọi cột**
  (DW: 12 / 9 / 4, 1 / 19 / 6). MAJ+NS05h: pos 16 / 6 / 3, neg 1 / 20 / 5 (mất bảo vệ phòng sai) ⇒ chọn **NS05h không kèm MAJ**.
- **Phát lại khám phá 40 tập** (`explore_replay.py`, exit 0; `EXPLORE_REPLAY.txt`), 1066 quyết định:
  - trung thực: diện tích bản đồ phát lại / runtime 1,00; frontier B3 phát lại trùng hướng robot đi 0,41 (ngưỡng 0,5 → **không đạt**;
    thiếu thưởng ngữ cảnh, chi phí đường thẳng, bản đồ 0,1 m).
  - khoảng cách TB tới đích / trong 1 m: nearest 2,33 / 0,456; B3 2,51 / 0,478; H3v1 2,62 / 0,474; RoomVM 2,44 / 0,518;
    **RoomVM8 2,36 / 0,542**. RoomVM8 tăng trong-1-m +0,064 nhưng khoảng cách chỉ −0,15 m (< 0,5) và độ trung thực trượt ⇒
    theo luật **chưa chạy sim khám phá**. H3v1 kém B3 (khớp kết quả sim).
  - Trạng thái điểm H3 v1 trong phát lại: không phẳng 729, phòng khác nhưng tiện ích bằng nhau 227, cùng phòng 88, chưa có phòng 22
    — khác hẳn runtime (66 % phẳng): cần kiểm vết runtime (nghi khác biệt bản đồ / phòng runtime), chưa kết luận.

### Đăng ký trước — sim dev40 `l3-ns-dev40` = v3 + NS05h (runtime `find.scope.ns`)
- Cài như phát lại: mỗi view SigLIP mới → softmax τ 100 trên 8 prompt phòng của KB + tư thế camera; khi kiểm tra ứng viên lấy ≤ 10
  view gần nhất nhìn ứng viên (±40°, ≤ 4 m); logit P(t) += 0,5·log(8·q(t)) cho mọi loại trừ hallway.
- So với v3. Giữ nếu SR ròng ≥ +1 **và** dừng ở phòng khác ≤ 11/40 (v3: 11). Ròng 0 với dừng sai phòng giảm → báo người dùng.
- 22:16 (giờ máy) Lượt `l3-ns-dev40` (config `find-l3b-ns-v1.json`) bắt đầu (unit `nsnav-l3ns-dev40`); test in_room + find skill 45 passed.
- Bộ phát lại khám phá v2: chi phí = đường đi trên bản đồ (DistanceField + phạt gần tường như nav runtime), thêm thưởng ngữ
  cảnh (ContextPrior của config v3, vật ngữ cảnh theo first_frame), thêm biến thể RoomAdj8 (value phòng = p(T) + 0,5·Σ p(t)·Â[t][T]·(1 − p(T)),
  kề cận KB kiểu BRM). Chạy thử 3 tập: trung thực 0,53 (trước 0,41). Luật lọc giữ nguyên như đã đăng ký; chạy lại 40 tập.
- Tập hall (n 6): SR P2b 1/6, v2/v3/v4 2/6, H3 1/6. 4/6 tập nằm trong cùng region "Tie: Hall & Living room" của
  TEEsavR23oF, 2/6 ở k1cup (GT không chắc). ⇒ dev40 **không đủ dữ liệu** để phát triển giải pháp hall đáng tin; mọi luật hall
  tinh chỉnh trên 6 tập này sẽ overfit. Hướng hall về sau: (1) kiểm định trên mức region GT (104 hall / 6 cảnh, nhiều hơn số tập),
  (2) tách hall khỏi phòng kề ở khâu phân đoạn (S2 cắt tại cửa không giúp: D40-S2 gộp 0,269), (3) cần thêm tập dev có hall.
- Ghi chú: các mốc giờ trong mục tối 01/12 trước dòng này đã được bỏ vì ước đoán, không lấy từ đồng hồ; chỉ giữ giờ đo bằng `date`.

### Đăng ký trước — biến thể "ở lại / rời đi" (HOZ / BRM) trong phát lại khám phá v2
- Quyết định NS của **phòng robot đang đứng**: v3 trên vật của phòng đó + 0,5·log(8·q), q = trung bình xác suất phòng của ≤ 10 view
  gần nhất chụp trong phòng đó (không áp cho hallway). A → thưởng 4 m cho frontier trong phòng hiện tại (lục soát trước khi rời);
  R → thưởng 4 m cho frontier ở phòng khác / ngoài phòng (rời đi); D / không phòng → B3.
- Biến thể: NSstay (B3 − thưởng), NSstay+RoomVM8. Cùng luật lọc (so với B3: khoảng cách TB giảm ≥ 0,5 m và trong-1-m tăng ≥ 0,03,
  trung thực ≥ 0,5). Lượt phát lại v2 trước bị dừng giữa chừng (lỗi lệnh dừng); chạy lại toàn bộ với mọi biến thể.
- **Phát lại khám phá v2 kết quả** (`EXPLORE_REPLAY_v2.txt`, exit 0): 920 quyết định, trung thực 0,60 (đạt), diện tích 1,00.
  Khoảng cách TB / trong 1 m: nearest 2,30 / 0,423; B3 2,37 / 0,448; H3v1 2,39 / 0,447; RoomVM 2,32 / 0,478; RoomVM8 2,33 / 0,475;
  RoomAdj8 2,31 / 0,472; NSstay 2,35 / 0,449; NSstay+RoomVM8 2,31 / 0,477. **Không biến thể nào đạt** (khoảng cách giảm ≤ 0,06 m;
  cần 0,5 m). Quyết định NS phòng hiện tại: D 409, R 302, A 197, không phòng 12.
- Đăng ký trước (bổ sung, cùng luật lọc): tính riêng **pha goto(room)** = các quyết định trước khi robot lần đầu đứng trong region
  đích. Đây là pha kỹ năng nhắm tới; sau khi đã vào, hút về phòng không còn tác dụng.
- **Pha goto(room)** (`EXPLORE_REPLAY_v2b.txt`, exit 0; 463 quyết định trước khi vào region đích), khoảng cách TB / trong 1 m:
  nearest 3,20 / 0,274; B3 3,28 / 0,298; H3v1 3,33 / 0,305; RoomVM 3,23 / 0,324; **RoomVM8 3,11 / 0,346**; **RoomAdj8 3,07 / 0,341**;
  NSstay 3,21 / 0,317; NSstay+RoomVM8 3,12 / 0,339.
  - Ở pha goto(room), lực hút thị giác về phòng (RoomVM8 / RoomAdj8) có tín hiệu rõ hơn: trong-1-m +0,043–0,048 (≈ +15 % tương đối),
    khoảng cách −0,17–0,21 m. Nhưng luật đăng ký cần −0,5 m ⇒ **vẫn không đạt**, không chạy sim khám phá. Không nới luật sau khi xem
    kết quả. H3v1 lại kém B3 ở pha này.
- Sim `l3-ns-dev40` chậm (~1,1 s/bước so với 0,7 của v3) do các lượt phát lại chiếm CPU; dừng việc nặng CPU cho tới khi sim xong.

### 02/12 00:37 — `l3-ns-dev40` kết quả: SR 18/40 (cao nhất tới nay) nhưng **không đạt đủ luật giữ** (dừng sai phòng 12 > 11)
- Lượt 22:16 → 00:36 (giờ máy), exit 0, test 83 passed. `L3B_COMPARE_dev.txt` (= `.vsP2b.txt`), `.vsV3.txt` (exit 0),
  `ROOM_ENTRY_DIAG.txt` (exit 0).
- So với v3: SR 0,425 → **0,450** (thắng bCPU9suPUw9/room_30, bCPU9suPUw9/room_4; thua wcojb4TFT35/room_45; ròng +1);
  SPL 0,160 → 0,165; SR 0,1 m 0,225 → 0,175 (1 / 3).
- So với P2b: 0,400 → 0,450 (4 thắng / 2 thua, ròng +2).
- Dừng ở phòng khác: v3 11 → NS 12; không dừng 9 → 8; vào region đích 33 → 33; trung vị bước vào 127 → 129 (NS không đổi khám phá,
  đúng thiết kế).
- Luật: ròng ≥ +1 (đạt) **và** dừng sai phòng ≤ 11 (12: trượt 1 tập) ⇒ **không giữ theo luật**. Chênh 1 tập ở cả hai phía là
  trong nhiễu của 40 tập; báo người dùng, không tự đổi luật.
- 02/12 (giờ máy 00:40) Người dùng đi ngủ: "cứ tiếp tục, cải tiến tốt nhất, không cần hỏi". Quy tắc tự đặt: chỉ chạy sim khi qua
  luật offline đã đăng ký; NS chưa vào bản chốt (trượt luật) nhưng được dùng làm nền thử nghiệm; không tải, không đọc test.
- Dữ liệu: LangMap phủ đủ 36 cảnh HM3D val (6 dev, 30 test); không có cảnh dev bổ sung nếu không đụng test ⇒ dev40 vẫn là giới hạn.

### Đăng ký trước — chọn hướng trước kiểu HOZ (lexicographic), phát lại khám phá v3
- SubGoal(V): ở pha phòng hiện tại chưa phải A (NS), xét các frontier có chi phí đường ≤ chi phí nhỏ nhất + 5 m; chọn frontier có
  giá trị V cao nhất (V = value map phòng RoomVM hoặc RoomAdj); nếu V chênh < 0,05 trong tập đó → B3. Phòng hiện tại A → B3 (lục
  soát tại chỗ). Biến thể: SubGoalVM, SubGoalAdj.
- Cùng luật lọc trên **pha goto(room)** và toàn bộ: so với B3, khoảng cách TB giảm ≥ 0,5 m và trong-1-m tăng ≥ 0,03 (đạt ở pha
  goto(room) là đủ để chạy sim nếu toàn bộ không xấu hơn B3 quá 0,1 m).
- Đăng ký trước: HL1 (trọng số đã đăng ký, không đổi) đo thêm ở **tier ii** = region GT đã thấy ≥ 30 %, vật detector trong region,
  hình dạng GT (gỡ ảnh hưởng phân đoạn). Đạt nếu recall ≥ 0,5 và precision ≥ 0,7 ở 100 % tập. Nếu đạt ⇒ giới hạn hall là phân đoạn.
- **HL1 tier ii** (`hall_replay.py`, exit 0), 100 % tập: 38 hall + 115 region khác đã thấy. v3: recall 0,05 (2/38), precision 0,29;
  **HL1: recall 0,37 (14/38), precision 0,58 (14/24) → trượt** (0,5 / 0,7). Gỡ phân đoạn ra thì HL1 nhận được ~1/3 hall (v3 gần 0),
  nhưng vẫn nhầm nhiều. Trọng số HL1 lấy từ thống kê region GT của chính 6 cảnh dev ⇒ không tinh chỉnh thêm trên dev (vòng tròn).
  Kết luận hall: cần cả phân đoạn tách hall và dữ liệu ngoài dev; tạm dừng hướng hall, ghi lại cho sau.
- **SubGoal kết quả** (`EXPLORE_REPLAY_v3.txt`, exit 0): pha goto(room) SubGoalVM 3,12 / 0,302; SubGoalAdj 3,16 / 0,311 (B3 3,28 / 0,298;
  RoomAdj8 3,07 / 0,341) → **trượt**, kém cả cộng điểm. Tổng kết khám phá offline: không luật nào đạt; regret TB của B3 ~1,5 m nên
  dư địa lớn, nhưng tín hiệu "giống phòng đích" chỉ mang ít thông tin về vị trí region đích. Dừng hướng khám phá bằng điểm phòng.

### Đăng ký trước — làm sạch nhãn ứng viên bằng ảnh cắt SigLIP (CL), phục vụ bằng chứng phòng
- Lý do: nhầm sofa / giường / ghế của detector làm hỏng bằng chứng phòng (vd. sofa mang nhãn "bed" → E1 loại phòng khách; hall
  luôn dính "bed"). MAJ chỉ lọc theo số lượt; CL hỏi trực tiếp ảnh.
- `tools/objectnav/l3/crop_embed.py`: với mỗi ứng viên của lượt v3, ≤ 5 khung có phát hiện điểm cao nhất của nó (bbox đã ghi),
  render lại RGB tại tư thế đó, cắt bbox + 15 %, embedding SigLIP2, lấy trung bình.
- Nhãn CL = argmax cos với {a sofa, a bed, a chair, an armchair→chair, a television, a toilet, a potted plant}.
- Đo 1 (nhận dạng): nhãn GT của ứng viên = vật GT gần nhất thuộc nhóm goal trong 0,75 m (couch/sofa→sofa, chair/armchair→chair,
  bed, tv/led tv→tv, plant/flower→plant, toilet; không có → none). So độ đúng: nhãn đa số detector vs nhãn CL, trên ứng viên có GT.
- Đo 2 (`inroom_replay.py --round 6`): mỗi ứng viên trong bằng chứng chỉ góp nhãn CL; biến thể CL (nền DW) và CL+NS05h.
  Đạt nếu (so với NS05h) loại nhầm phòng đúng giảm ≥ 1 hoặc chấp nhận đúng tăng ≥ 2, và chấp nhận sai phòng không tăng.
- 02/12 (giờ máy 01:05) Render thêm xong: `l3-p2b-dev40` 6.975 khung, `l3-h3v1-dev40` 11.601 khung (sai lệch depth trung vị 0,003 m);
  ảnh cắt ứng viên v3 (`l3-l3b3-dev40-crops`, 40 tập).
- **CL đo 1** (`cl_eval.py`, exit 0): độ đúng nhãn trên 284 ứng viên có vật goal GT: nhãn đa số detector **0,606** → CL **0,722**.
  Ghế: đúng 60 → 87 / 118 (ghế gọi thành sofa 37 → 11). 145 ứng viên không có vật goal GT trong 0,75 m (dương tính sai của detector).
- **CL đo 2** (`inroom_replay.py --round 6`, exit 0; `INROOM_REPLAY_r6.txt`):

| | pos A | pos D | pos R | neg A | neg D | neg R |
|---|---|---|---|---|---|---|
| DW | 12 | 9 | 4 | 1 | 19 | 6 |
| NS05h | 16 | 5 | 4 | 0 | 16 | 10 |
| CL | 14 | 11 | **0** | 1 | 23 | 2 |
| CL+NS05h | 15 | 7 | 3 | 1 | 19 | 6 |

  So với NS05h: CL pos R −4 nhưng neg A +1; CL+NS05h pos R −1 nhưng neg A +1 ⇒ **cả hai trượt** (neg A không được tăng).
  Bỏ nhãn "bed" giả trên sofa xóa hết loại nhầm, nhưng cũng làm yếu loại đúng phòng sai (neg R 10 → 2 / 6). Không đưa CL vào.
- Đăng ký trước (kiểm độ vững, không phải cổng mới): chạy lại phát lại khám phá v3 trên quỹ đạo P2b và H3; ghi lại RoomAdj8 /
  RoomVM8 ở pha goto(room) so với B3. Luật lọc giữ nguyên.
- **Độ vững khám phá** (`EXPLORE_REPLAY_v3.txt` trong `l3-p2b-dev40`, `l3-h3v1-dev40`, exit 0; trung thực 0,59 / 0,57), pha goto(room),
  B3 → RoomAdj8 (trong 1 m; khoảng cách): v3 0,298 → 0,341 (−0,21 m); P2b 0,261 → 0,309 (−0,21 m); H3 0,310 → 0,339 (−0,14 m).
  Lợi ích nhỏ nhưng lặp lại trên 3 bộ quỹ đạo (1.257 quyết định); vẫn trượt ngưỡng 0,5 m. "nearest" luôn gần region đích hơn B3
  (value map vật kéo ra khỏi hướng phòng).

### Đăng ký trước — RoomCtx: thưởng frontier gần vật đặc trưng của phòng đích (ESC: ràng buộc mềm vật–phòng gần frontier)
- Trọng số vật o cho phạm vi T: w(o) = clip(max_{t∈T} wpos_KB[o][t] / 2, 0, 1) (log-LR dương của bảng object_room KB v2, như v3).
- thưởng(f) = 4 m · max_o w(o)·exp(−d(f, o) / 1,5 m), d ≤ 4 m (cùng dạng và tham số với ContextPrior của B1).
- Biến thể: RoomCtx (B3 − thưởng), RoomCtx+RoomAdj8. Chạy trên 3 bộ quỹ đạo; cùng luật lọc (pha goto(room), so với B3, đủ ở
  cả 3 bộ: khoảng cách giảm ≥ 0,5 m và trong 1 m tăng ≥ 0,03).
- **RoomCtx kết quả** (`EXPLORE_REPLAY_v4.txt` ×3, exit 0), pha goto(room), trong 1 m: v3 B3 0,298 / RoomCtx 0,302 / +Adj8 0,341;
  P2b 0,261 / 0,261 / 0,307; H3 0,310 / 0,308 / 0,344 → **trượt**: vật đặc trưng của phòng đích thường chỉ thấy khi đã ở trong / sát
  phòng đó, nên không giúp pha đi tìm phòng. RoomCtx+RoomAdj8 ≈ RoomAdj8.

## 02/12/2026 — Người dùng quyết: **giữ NS**
- Phần chấp nhận L3b mới = NS v1 (`configs/objectnav/find-l3b-ns-v1.json`; v3 + bằng chứng thị giác SigLIP β 0,5, k 10, ±40°, ≤ 4 m,
  τ 100, không áp cho hallway). Ghi rõ: NS trượt luật giữ đã đăng ký đúng 1 tập dừng sai phòng (12 > 11); người dùng chọn giữ
  dựa trên SR 18/40 (cao nhất) và ròng +1 so với v3. Nền so sánh cho các bước sau: `l3-ns-dev40`.

## 02/12/2026 — Người dùng: chạy sim gộp NS + RoomAdj8 — **đăng ký trước**
- Ghi rõ: RoomAdj8 trượt ngưỡng lọc offline đã đăng ký (khoảng cách −0,14…−0,21 m < 0,5 m); sim chạy theo quyết định của người dùng
  dựa trên tín hiệu nhỏ nhưng lặp lại trên 3 bộ quỹ đạo.
- Runtime `find.scope.room_pull = {weight_m: 8, adj_mix: 0,5}` (cần `ns`): mỗi view SigLIP → p = softmax τ 100 trên 8 prompt phòng;
  giá trị view = p(T) + 0,5·Σ_t p(t)·Â[t][T]·(1 − p(T)) (Â = kề cận KB v2 chuẩn hóa hàng); ghi vào value map phòng riêng (ValueMap
  VLFM như B3); điểm frontier −= 8 m·rel (min–max trên các frontier, 0 nếu chênh < min_spread của B3). Như phát lại RoomAdj8.
- Config `find-l3b-nsadj-v1.json` = NS v1 + room_pull. Lượt `l3-nsadj-dev40`, so với `l3-ns-dev40`.
- Giữ nếu SR ròng ≥ +1 so với NS **và** trung vị bước vào region đích giảm (NS: 129). Ròng 0 với bước vào giảm → báo người dùng.
- 01:28 (giờ máy) Lượt `l3-nsadj-dev40` bắt đầu (unit `nsnav-l3nsadj-dev40`); test in_room + find skill 46 passed.

### 02/12 03:28 (giờ máy) — `l3-nsadj-dev40` (NS + RoomAdj8) kết quả: **SR 23/40 = 0,575; đạt luật giữ**
- Lượt 01:28 → 03:27, exit 0, test 84 passed. `L3B_COMPARE_dev.txt` (= `.vsP2b.txt`), `.vsNS.txt`
  (`l3b_compare.py --a runs/objectnav/l3-ns-dev40 --b runs/objectnav/l3-nsadj-dev40 --split dev`, exit 0), `ROOM_ENTRY_DIAG.txt` (exit 0).
- So với NS: SR 0,450 → **0,575** (thắng LT9Jq6dN3Ea/room_12, TEEsavR23oF/room_18, TEEsavR23oF/room_3, qyAac8rV8Zk/room_2,
  qyAac8rV8Zk/room_51; **thua 0**; ròng +5; kiểm định dấu hai phía p = 0,0625); SPL 0,165 → **0,198**; SR 0,1 m 0,175 → 0,225.
- So với P2b: 0,400 → 0,575 (8 thắng / 1 thua, ròng +7); SPL 0,184 → 0,198.
- Đến phòng: vào region đích 33 → 34; trung vị bước vào 129 → **122**, trung bình 147 → **121**; số phòng khác đi qua trước khi vào
  2,77 → 2,45. Dừng ở phòng khác 12 → **9**; không dừng 8 → 5.
- Theo loại phòng (NS → NS+Adj): Bathroom 0,60 → 0,80; Dining 0,50 → 0,75; Hall 0,33 → 0,50; Living 0,50 → 0,58; Office 0 → 0,50;
  Bedroom 0,56 → 0,56; Kitchen 0 → 0.
- Vết room_pull: 896 lần chọn frontier, 421 phẳng, **247 (28 %) đổi lựa chọn** (H3 v1 chỉ 4 %).
- Luật: ròng ≥ +1 (đạt, +5) và trung vị bước vào giảm (đạt, 129 → 122) ⇒ **giữ**. Lưu ý: bộ lọc offline đánh giá tín hiệu này nhỏ
  (khoảng cách −0,14…−0,21 m); sim cho lợi ích lớn hơn nhiều so với phép đo một bước — tác dụng tích lũy qua nhiều quyết định mà
  phép đo một bước không thấy. 40 tập, p = 0,0625: cần kiểm lại trên tập lớn hơn (test205, một lần, sau khi đóng băng).

## 02/12/2026 — Người dùng: "cải tiến thêm trên dev" (nền mới: `l3-nsadj-dev40`, 23/40)
- 17 tập thua: hết bước không dừng 5 (TEEsavR23oF/room_2 tv, room_24 sofa, room_9 chair, LT9Jq6dN3Ea/room_1 tv, room_13 sofa);
  đoán ở pha settle 5 (TEEsavR23oF/room_10, k1cup ×2, qyAac8rV8Zk/room_0, room_1); hết frontier 3 (qyAac8rV8Zk/room_22,
  room_49, bCPU9suPUw9/room_19); chấp nhận nhầm 3 (TEEsavR23oF/room_11, wcojb4TFT35/room_45 ghế khu ăn; wcojb4TFT35/room_2 giường
  phòng ngủ khác); fallback 1 (LT9Jq6dN3Ea/room_0). Theo lớp: tv 5, sofa 5, chair 4.
- **4/5 tập hết bước đã vào region đích rồi rời đi** (room_24 bước 47, room_9 bước 85 / chỉ 7 % thời gian trong T, LT9 room_1 bước 126,
  room_13 bước 299) ⇒ thiếu "lục soát phòng hiện tại trước khi rời" (HOZ).
- Đăng ký trước — phân tích cơ hội Stay: render lại `l3-nsadj-dev40`, phát lại quyết định NS của phòng hiện tại theo từng bước
  (`explore_replay.Ctx.current_room_decision`). Cài Stay (thưởng frontier trong phòng hiện tại khi NS = A) nếu ở **≥ 3 tập thua**
  robot rời region đích trong lúc NS đã quyết A cho phòng đang đứng (tức Stay đã có thể giữ nó lại).
- Xác minh SigLIP cho tv / chair (T0.3): đã thử ở L1 (journal B3: loại 9/11 vật sai nhưng loại nhầm tv thật) ⇒ để sau.
- **Stay — phân tích** (`stay_diag.py`, exit 0; `STAY_DIAG.txt`; render lại `l3-nsadj-dev40` 10.230 khung, sai lệch depth 0,003 m):
  tập thua có lần rời region đích trong lúc NS nói A: **8** (tập thành công: 1) ⇒ **đạt điều kiện đăng ký (≥ 3)**.
  Rủi ro (ghi lại): NS nói A cho phòng hiện tại khi robot ở trong region đích 221 / 646 mẫu (0,34); nói A khi ở ngoài 282 mẫu ⇒
  độ chính xác của A cho "đang ở trong phòng đích" chỉ 0,44 (phòng kề cùng loại, không gian mở, phân đoạn gộp).
- Đăng ký trước — sim `l3-nsadjstay-dev40` = NS + RoomAdj8 + Stay (như NSstay của phát lại: phòng hiện tại A → thưởng 4 m frontier
  trong phòng; R → thưởng 4 m frontier rời phòng; quyết định = v3 trên vật của phòng + 0,5·log(8q), q = ≤ 10 view chụp trong phòng
  đó, không áp thị giác cho hallway). So với `l3-nsadj-dev40`. Giữ nếu SR ròng ≥ +1 **và** dừng ở phòng khác không tăng (≤ 9).
- 08:11 (giờ máy) Stay đã cài (`in_room.current_room_decision`, `find.scope.stay`), test 48 passed; lượt `l3-nsadjstay-dev40` bắt đầu (unit `nsnav-l3stay-dev40`).

### 02/12 10:24 (giờ máy) — `l3-nsadjstay-dev40` (NS + RoomAdj8 + Stay) kết quả: **SR 22/40; không đạt luật giữ ⇒ bỏ Stay**
- Lượt 08:11 → 10:24, exit 0. `L3B_COMPARE_dev.txt` (= `.vsP2b.txt`), `.vsNSADJ.txt`
  (`l3b_compare.py --a runs/objectnav/l3-nsadj-dev40 --b runs/objectnav/l3-nsadjstay-dev40 --split dev`, exit 0),
  `ROOM_ENTRY_DIAG.txt` (`room_entry_diag.py --run l3-nsadj-dev40 --run l3-nsadjstay-dev40`, exit 0).
- So với nsadj: SR 0,575 → 0,550 (thắng TEEsavR23oF/room_24; thua LT9Jq6dN3Ea/room_12, bCPU9suPUw9/room_18; ròng −1); SPL 0,198 → 0,199;
  SR 0,1 m 0,225 → 0,175.
- Vết Stay (cộng 40 tập): quyết định phòng hiện tại A 86, D 319, R 521, chưa có phòng 166; đổi lựa chọn frontier 145 lần.
- Hết bước không dừng vẫn 5 → 5: Stay không giữ được robot trong phòng đích ở các tập đó (đúng rủi ro đã ghi: A chỉ chính xác 0,44).
- Dừng ở phòng khác: đếm lại bằng một định nghĩa thống nhất cho cả hai lượt — tập thua, có STOP, vị trí cuối không thuộc region đích
  (`room_entry_diag.py` thêm `called_stop`, `end_in_T`): nsadj **11**, Stay **11** (không tăng). Con số 9 ghi ở mục nsadj dùng cách đếm
  khác (không lưu lại script) ⇒ không so trực tiếp; từ nay dùng định nghĩa này.
- Luật: ròng ≥ +1 (**không đạt**, −1) ⇒ **bỏ Stay**. Nền vẫn là `l3-nsadj-dev40` (23/40). Code Stay giữ lại, tắt mặc định (không có trong config nsadj).

### 02/12 — phân tích 17 tập thua của nsadj theo vật đích (evaluator-only: vị trí vật đích GT, chỉ đọc offline)
- **12/17 tập robot đã đi tới sát vật đích** (dtg_min ≤ 0,3 m) mà vẫn thua ⇒ điều hướng/đến phòng không còn là nút thắt chính;
  lỗi nằm ở nhận diện / chấp nhận vật.
- Ứng viên của detector trong bán kính 1,5 m quanh vật đích GT:
  - bị `in_room` loại sai dù đã xác nhận: TEEsavR23oF/room_24 (GT "Office" nhưng phòng có sofa, giường, TV), qyAac8rV8Zk/room_49
    (GT "Kitchen", sofa trong không gian mở) — nhãn phòng GT mơ hồ, sửa bằng bộ phân loại dễ overfit;
  - loại vì di chuyển (`approach_no_path`): qyAac8rV8Zk/room_1 (tv đã xác nhận, cách vật 0,09 m; settle chọn đúng rồi không có
    đường, sau đó room_fallback chọn tv sai);
  - nhầm nhãn sofa / ghế / giường của detector: TEEsavR23oF/room_9 (ghế bị gắn bed/sofa), LT9Jq6dN3Ea/room_13 (sofa: chair 27 /
    sofa 19, không xác nhận), TEEsavR23oF/room_10 (chair 7 / sofa 29); tv chỉ 1–3 view, không xác nhận: TEEsavR23oF/room_2, LT9 room_1.
- Endgame của B3 (v3: 30 lần kích hoạt, 0 thành công trên ObjectNav) — bản giới hạn cho ứng viên đã xác nhận mà chỉ bị loại vì
  phòng sẽ cứu tối đa 1 tập (room_24); `revisit` B0 (chưa bật ở paper mode) tối đa 1 (qy room_1). Ước lượng ≤ +2 với rủi ro ⇒
  chưa đáng một lượt sim 2 giờ.
- Kết luận: phần còn lại chủ yếu là **chất lượng detector** (nhầm sofa/ghế/giường, tv ít view) — đúng hướng T1 của
  `detector-v2-plan.md`. Đề xuất người dùng: (a) đóng băng L3b = nsadj và đọc test205 một lần, hoặc (b) bắt đầu detector T1.

## 02/12/2026 — Người dùng: "Chốt nsadj làm baseline" + giao toàn quyền cải tiến khâu detector (neuro-symbolic); tải phải hỏi
- **Baseline đóng băng:** `find-l3b-nsadj-v1.json`, lượt `l3-nsadj-dev40` (23/40, SPL 0,198). Snapshot code:
  `runs/objectnav/_baselines/l3b-nsadj-20261202/` (HEAD 78f569b + `tracked.diff` + `untracked.tgz`, `SHA256SUMS`). Mọi thay đổi
  detector so cặp với lượt này.
- **Hạ tầng GT theo phát hiện (evaluator-only, chỉ offline):** `det_gt.py` — render depth tại pose, chiếu ngược pixel mask, tra đỉnh
  gần nhất (≤ 0,15 m) của `semantic.glb` (cảm biến semantic của Habitat trả về toàn 0 trên máy này). `l3-nsadj-dev40`: 7.265 phát
  hiện, 29 không gán được, trung vị độ thuần instance 0,90. `cand_geom.py` — dựng lại điểm 3D của ứng viên (voxel 5 cm, depth ≤ 5 m)
  và đo dài/rộng theo PCA, chiều cao. `crop_embed.py` giờ lưu thêm embedding từng ảnh cắt.
- **Ma trận nhầm (mức phát hiện, nhãn goal → lớp GT):** precision bed 0,47 (chair 209, sofa 280, khác 343), chair 0,90, **sofa 0,39**
  (chair/armchair 1.116, sofa 766), **tv 0,59** (khác 161, chủ yếu tranh), toilet 0,79, **plant 0,13** (hoa / bình hoa).
- **Mức ứng viên (có view của lớp đích):** sofa xác nhận 22, đúng 11 (10 là ghế/armchair); tv xác nhận 7 đúng 6, nhưng 4/10 tv thật
  không bao giờ được xác nhận; plant xác nhận 5, đúng 0; chair 16/17; bed 4/4; toilet 4/4.
- **Phát hiện quan trọng về nhãn đích:** trong LangMap dev, vật đích của tập "chair" là **armchair** 18/19 lần; "sofa" là couch/sofa 21,
  armchair 2. Detector gọi armchair là "sofa" (627 / 1.116 phát hiện "sofa" trên ghế) ⇒ lớp chair ở L3 SR 0,29. Bảng GT_CLASS
  (`cand_gt.py`) thêm flower / flower vase → plant, toilet seat → toilet (tên vật đích thật của tập plant / toilet).
- **Dữ liệu offline mở rộng (chỉ cảnh dev):** chạy `det_gt` / `cand_geom` / `crop_embed` trên L1 `paper-b3-v5-dev60` + `-devx107`
  (DEV167, đúng 6 cảnh dev, không cảnh test) và L3 `l3-nsadj-dev40`, `l3-ns-dev40`; bảng ứng viên `cand_table.py`.
- **Đánh giá hậu nghiệm nhãn** (`label_posterior_eval.py`, leave-one-scene-out cho bảng nhầm lẫn): SigLIP2 trên trung bình ≤ 8 ảnh
  cắt phân biệt lớp thật với lớp nhầm: AUC sofa 0,88, tv 0,91, bed 1,00, chair 0,83; sofa vs armchair 0,91 (175 ứng viên); kích
  thước (dài PCA) yếu hơn (0,70) vì ứng viên gộp nhiều vật. Trọng số detector w_det > 0 làm xấu đi (tv nhận thêm tranh) ⇒ w_det = 0.
  Phép đo mức tập ("ứng viên được chấp nhận sớm nhất đúng lớp"), min 2 ảnh cắt, NS cho bed/chair/sofa/tv:
  - L1 DEV167: đúng 94 → 106 (θ 0,5) / 105 (θ 0,6); nhầm 47 → 24 / 23.
  - L3 (nsadj + ns, 80 tập): đúng 51 → 55 / 57; nhầm 12 → 10 / 6.
  - Theo lớp (gộp, θ 0,5; chấp nhận/đúng): sofa 98/44 → 65/50, chair 70/62 → 91/80, tv 27/18 → 39/27, bed 29/25 → 38/32;
    plant chỉ SigLIP kém hơn (45/34 → 17/17) và toilet không cần ⇒ để luật detector cho plant / toilet.
- **KB hình học (đã thử, không dùng ở v1):** "TV dài ≥ 0,6 m" loại 80/140 vật nhầm nhưng mất 4/26 TV đích (chỉ thấy một phần);
  "đồ nội thất chạm sàn (đáy ≤ 0,4 m)" loại cửa sổ bị gọi là ghế nhưng mất 5/73 ghế đích (chân bị che) ⇒ để sau.
- **Cài đặt:** `objectnav/l3/label_ns.py` (LabelPosterior), hook `_on_goal_detection` trong `paper/b0.py` (mặc định không làm gì),
  `label_ns` trong `PaperB3Config` (tắt mặc định; L1/L2 không đổi); bảng `configs/objectnav/l3/label-confusion-v1.json` (dựng bởi
  `label_confusion_build.py` từ dữ liệu dev; w_det = 0 nên v1 chưa dùng tới). Test: `tests/test_l3_label_ns.py` 6 passed; hồi quy
  b3 + paper_b0 + find_skill + in_room 64 passed.
- **Đăng ký trước — sim `l3-lns-dev40`** = `find-l3b-lns-v1.json` = nsadj (đóng băng) + label_ns {bed, chair, sofa, tv_monitor;
  w_det 0; τ 0,01; θ 0,6 (chọn offline: tốt hơn 0,5 ở cả L1 lẫn L3); ≤ 8 ảnh cắt; ≥ 2 ảnh cắt}; bỏ clip_verify (một ảnh cắt,
  sofa/bed) vì label_ns thay thế. So cặp với `l3-nsadj-dev40`. **Giữ nếu SR ròng ≥ +2**; ròng +1 hoặc 0 với số lần dừng
  ở vật sai lớp giảm ⇒ báo người dùng, không tự chỉnh. Chi phí: thời gian nhúng ảnh cắt ≤ 20 s/tập (đo từ vết `label_ns.embed_s`).
  Dự kiến offline (proxy nsadj): thắng TEEsavR23oF/room_9 (armchair đích nay là chair); rủi ro: tv nhận vent (qyAac8rV8Zk/room_1).
- 12:06 (giờ máy) Smoke 2 tập (`l3-lns-smoke2`): TEEsavR23oF/room_2 (nsadj thua) thành công nhờ tv g18 (2 ảnh cắt, P 0,995), room_3 thành công; nhúng ảnh cắt 0,4–0,5 s/tập. Lượt `l3-lns-dev40` bắt đầu (unit `nsnav-l3lns-dev40`).
- (trong lúc lượt chạy) **v2 offline — KB kích thước có điều kiện** (chỉ xét khi P(T) < 0,9): tv dài ≥ 0,6 m; chair rộng ≥ 0,15 m
  và đáy ≤ 0,5 m. Dữ liệu gộp (L1 DEV167 + L3 2 lượt, θ 0,6): tv — chấp nhận 31 → 27 (đúng 26 giữ nguyên, **không mất vật
  đích**: 22 → 22), tập nhầm 5 → 1, tập đúng 19 → 22; chair — tập nhầm 2 → 0, vật đích 50 → 50; sofa / bed không đổi. Cài
  `geometry` (tùy chọn, mặc định tắt) trong `label_ns.py`, test 7 passed; config `find-l3b-lns-v2.json`. Chỉ chạy sau khi có
  kết quả v1. Ghi chú: code `label_ns.py` / `b3/policy.py` được sửa trong lúc `l3-lns-dev40` chạy; tiến trình đã nạp module lúc
  khởi động và nhánh mới tắt khi không có `geometry` ⇒ không đổi hành vi lượt đang chạy.
- **Kết quả `l3-lns-dev40`** (exit 0; `L3B_COMPARE_dev.vsNSADJ.txt`): SR 0,25 m 23/40 = nsadj (thắng 3 / thua 3, **ròng 0**),
  SPL 0,198 → 0,207; 0,1 m 9 → 9. Thắng: TEEsavR23oF/room_2 (tv, g18 P 0,995), qyAac8rV8Zk/room_1 (tv), wcojb4TFT35/room_45
  (chair; nsadj dừng ở cửa sổ). Thua: LT9Jq6dN3Ea/room_12 (sofa, hết bước; couch g9 P 0,82 bị in_room loại), bCPU9suPUw9/room_30
  (chair đúng lớp, khác phòng), wcojb4TFT35/room_47 (tv: dừng ở thùng máy tính g8 P 0,60 trước TV g13 P 0,94).
  Dừng ở vật sai lớp (GT từng phát hiện, `l3-detdata/l3-lns-dev40/DET_GT.jsonl`): nsadj 8 → lns 8 (3 trong đó thành công vì
  đích LangMap là armchair/couch). Nhúng ảnh cắt ≤ 0,5 s/tập (đạt chi phí).
  **Theo luật đăng ký: không giữ v1** (ròng 0, số dừng sai lớp không giảm). Ghi nhận:
  (1) 2/5 lần dừng sai lớp còn lại là `fallback_target` (vật tốt nhất chưa xác nhận khi hết frontier / room_fallback), đi
  vòng qua label_ns (qyAac8rV8Zk/room_0 tranh P 0,005; LT9Jq6dN3Ea/room_0 cửa P 0,37);
  (2) dev40 dao động ±3 tập giữa các lượt (Stay cũng thua LT9 room_12) ⇒ không đủ cỡ mẫu cho hiệu ứng detector dự kiến
  (+6 tập đúng lớp / 80 offline). Bước tiếp: đo cùng module trên ObjectNav DEV167 (167 tập, proxy offline +11), sau khi
  kiểm code worktree l3 tái tạo B3-v5 (lượt 4 tập `l1-v5repro4`).
- **Kiểm tái tạo** (`l1-v5repro4`, exit 0): `paper-b3-v5.json` chạy bằng code worktree l3 cho 4 tập DEV60 (chair/sofa/tv) **trùng
  từng vị trí** với `paper-b3-v5-dev60` (22/11) ⇒ dùng lượt 22/11 làm A, không chạy lại.
- **Đăng ký trước — sim DEV167 `l1-lns-dev60` + `l1-lns-devx107`** = `configs/objectnav/paper-b3-v5-lns.json` = B3-v5 + label_ns
  (khối y hệt find-l3b-lns-v1), clip_verify bỏ. So cặp với `paper-b3-v5-dev60,paper-b3-v5-devx107`
  (`tools/objectnav/paper/dev167_gate.py --ref ...`). **Giữ module label_ns nếu thắng − thua ≥ +3** (cổng DEV167); ròng
  +1..+2 ⇒ báo người dùng; ≤ 0 ⇒ bỏ v1. Phụ: số dừng ở vật sai lớp (det_gt) và SPL. Dự kiến offline: tập đúng lớp 94 → 105.
- **Phân tích offline trong lúc DEV167 chạy (chỉ CPU, bảng ứng viên L1 DEV167 + L3 2 lượt, 261 tập bed/chair/sofa/tv):**
  - Cách gộp ảnh cắt: luật "đếm ≥ k ảnh có P(T) ≥ θ" ≈ trung bình (tốt nhất 116 đúng / 17 nhầm vs 115 / 20) ⇒ giữ trung bình.
  - Prompt (mã hóa bằng tháp chữ SigLIP2 cục bộ, `tools/objectnav/l3/encode_prompts.py`, không sửa bank dùng chung; kiểm
    "a bed"… trùng cos 1,0): thêm phủ định (printer, computer tower, air vent, door, shelf, framed picture, ottoman,
    footrest, radiator, whiteboard) 115/20 → 117/18; thêm đồng nghĩa dương 114/22; cả hai + θ 0,7 119/10. KB kích thước
    (v2) S0 θ 0,6: 118/14. ⇒ khâu xác nhận nhãn gần trần (115–120 / 261); chênh lệch nhỏ, không chạy sim riêng cho prompt.
  - Plant: 13/14 tập plant thua không bao giờ có ứng viên là vật đích ⇒ vấn đề recall detector, không phải xác nhận.
  - Thua gần đích (lns dev40, 9 tập phát hiện đích mà không nhận): 3 bị in_room loại (TEE room_24, qy room_49, LT9 room_12,
    P nhãn ≥ 0,82), 4 armchair/sofa mơ hồ hoặc ứng viên gộp (TEE room_9/10, bCPU room_19, LT9 room_13), 1 sofa-giường (k1cup
    room_0), 1 approach_no_path.
  - Bằng chứng ghi lại chỉ có nhãn goal ≥ 0,25 ⇒ dựng công cụ phát lại detector (`det_replay.py` render / detect / label,
    `det_replay_eval.py`): đo recall khi (B) hạ sàn 0,10 cho nhãn goal, (C) thêm nhãn gần đúng (bench/stool → chair, bench →
    sofa, computer monitor/mirror/painting → tv) và để label_ns quyết định. Chạy sau DEV167 (một GPU một lúc).
- 21:47 (02/12) Máy hết pin lúc `l1-lns-devx107` đã xong 48/107 tập (48 dòng hợp lệ); chạy lại cùng lệnh (tiếp tục từ tập 49,
  unit `nsnav-l1lns-devx107`). `l1-lns-dev60` đã xong trước đó (exit 0): SR 42/60 = v5 (thắng 1 / thua 1, ròng 0), SPL 0,298.
- **Kết quả DEV167 label_ns** (`l1-lns-dev60` + `l1-lns-devx107`, exit 0, xong 23:59 02/12; `dev167_gate.py --ref
  paper-b3-v5-dev60,paper-b3-v5-devx107`): n 167, SR 113 → **120**, SPL 0,273 → **0,297**, thắng 12 / thua 5, **ròng +7**
  (p 0,143) ⇒ **theo luật đăng ký: GIỮ module label_ns** (cổng DEV167 đạt). DEV60 ròng 0, devx107 ròng +7.
  Thắng: chair 6 (3 trong đó v5 dừng sai vật), tv 4, bed 1. Thua: sofa 4, tv 1 (dừng ở thùng máy tính, P 0,6 sát ngưỡng).
  Dừng theo lớp (đúng / sai vật, evidence): chair 29/3 → 34/1, tv 7/6 → 10/5, bed 17/4 → 18/5, **sofa 19/7 → 14/10**;
  tổng dừng sai vật 23 → 24 (lượt chạy thắng chủ yếu nhờ recall: tìm ra vật đúng thay vì hết bước).
  Sofa đi lùi: 2 lần dừng ở armchair (TEEsavR23oF/2#5, 3#3), SigLIP cho armchair P(sofa) 0,87–0,98. Kiểm offline (bảng ứng
  viên 4 lượt, 59 ứng viên được nhận cho sofa): 9 là armchair, **4/9 armchair là instance đích của tập sofa** trong HM3D
  ObjectNav, chiều dài L của armchair (0,92–1,71 m) chồng lên sofa (0,3–4,4 m) ⇒ không có luật kích thước hay prompt tách
  được; đây là nhập nhằng nhãn của tập dữ liệu, không sửa riêng.
- **Offline theo lớp** (bảng ứng viên 4 lượt, 180 tập bed/chair/sofa/tv, proxy đúng / sai / không nhận): v1 θ 0,6 = 115/20/45;
  prompt phủ định + θ 0,6 = 117/18/45; phủ định + tv θ 0,7 + bed θ 0,7 = 118/16/46; phủ định + θ 0,7 chung = 117/15/48.
  Mọi biến thể chỉ đổi tv / bed / chair ±1–2 tập; sofa 30/8/21 không đổi. Phần lớn chênh nằm ở cột "không nhận"
  (sofa 21, tv 14) ⇒ recall là nút thắt; chờ phát lại detector (`l1-detreplay`) trước khi chốt gói v2.
- **Phát lại detector xong** (`runs/objectnav/l1-detreplay/`, 01:28 03/12; khung dựng lại của các lượt B3-v5 DEV167, 114
  tập bed/chair/sofa/tv, YOLOE sàn 0,10; `EVAL.txt`, proxy đúng / sai / không nhận): A (hiện tại) 80/15/19; **B (sàn 0,10
  cho nhãn goal) 79/21/14 — hại** (thêm 6 tập nhầm); C (nhãn gần đúng) 82/14/18; D (B + C) 81/18/15 ⇒ bỏ hạ sàn.
  Tập không nhận còn lại: 9/19 là sofa của cảnh k1cupFYWXJ6 — xem ảnh dựng lại: mesh sofa thủng lỗ / méo, detector không ra
  nhãn nào trên sofa kể cả ở 0,10 ⇒ giới hạn chất lượng cảnh, không phải ngưỡng. LT9Jq6dN3Ea/1#2: TV bị gọi "mirror" 20 lần.
  Gói kết hợp (C bỏ bench → sofa; prompt phủ định; θ tv / bed 0,7): **83/13/18** (+3 đúng / −2 nhầm so với A).
- **Code v2 label_ns** (tùy chọn, mặc định tắt ⇒ v1 giữ nguyên hành vi): `prompt_bank` (npz prompt mã hóa offline, gộp vào
  bank chữ), `theta_class` (θ riêng theo lớp), `veto_fallback` (lượt dừng dự phòng `best_unconfirmed` / endgame bỏ qua ứng
  viên label_ns đã bác khi đủ ≥ min_crops — cần vì nhãn gần đúng mirror / painting đi vào bộ nhớ như ứng viên tv). Bảng
  `configs/objectnav/l3/label-confusion-v1-neg.json` + `label-prompts-v1-neg.npz` (log-likelihood như v1). Test 25 passed.
  Config `configs/objectnav/paper-b3-v5-lns2.json` = lns + target_labels bench / stool → chair, computer monitor / mirror /
  painting → tv (score ≥ 0,25) + 3 tùy chọn trên (θ tv 0,7, bed 0,7).
- Smoke `l1-lns2-smoke3` (3 tập, exit 0): 3/3 thành công; LT9Jq6dN3Ea/1#2 (lns hết bước) nay dừng đúng TV (cid 7, P 0,88,
  từ nhãn mirror); wcojb4TFT35/3#3 (lns dừng ở thùng máy tính) nay dừng đúng TV.
- **Đăng ký trước — sim DEV167 `l1-lns2-dev60` + `l1-lns2-devx107`** = `paper-b3-v5-lns2.json`, so cặp với `l1-lns-dev60,
  l1-lns-devx107` (`dev167_gate.py --ref`). **Giữ v2 nếu thắng − thua ≥ +3**; +1..+2 ⇒ báo người dùng, không đổi baseline;
  ≤ 0 ⇒ bỏ v2. Phụ: dừng sai vật theo lớp, SPL. Dự kiến offline +3 tập đúng / 114 (≈ +4 / 167) ⇒ có thể dưới ngưỡng.
- **Kết quả DEV167 v2** (`l1-lns2-dev60` + `l1-lns2-devx107`, exit 0, xong 07:50 03/12; `runs/objectnav/l1-lns2-GATE.txt`):
  SR 120 → **116**, SPL 0,297 → 0,283, thắng 4 / thua 8, **ròng −4** (p 0,388) ⇒ **theo luật: bỏ v2**, baseline giữ
  `paper-b3-v5-lns` (label_ns v1). Thắng: LT9 1#2 và wcojb4 3#3 (tv, như smoke), k1cup 0 và 7 (sofa). Thua: tv 3, chair 4,
  sofa 1. Nguyên nhân thấy được: (1) nhãn gần đúng tạo nhiều ứng viên rác — LT9Jq6dN3Ea/4 có 29 ứng viên tv (gương / tranh)
  và hết bước; LT9 3#3 dừng ở tranh (P tv 0,78 ≥ 0,7); (2) bench / stool → chair: k1cup 1#2, 3#2 dừng dự phòng ở cầu thang /
  lan can (veto không chặn vì ứng viên đó chưa đủ 2 ảnh cắt); (3) θ tv 0,7 bỏ lỡ TV thật P 0,50 (TEE 3#4).
  Dừng sai vật giảm (wrong_object_stop 11 → 8) nhưng hết bước tăng (10 → 12) và dừng xa tăng (7 → 10).
  Bài học: proxy offline "ứng viên được nhận sớm nhất" không mô hình hóa chi phí bước khi đi kiểm các ứng viên rác ⇒ đánh
  giá quá cao nhãn gần đúng. Code tùy chọn (prompt_bank / theta_class / veto_fallback) giữ lại, mặc định tắt.

### 03/12 — xác nhận label_ns v1 trên val1000 (người dùng duyệt "làm theo đề xuất")
- **Đăng ký trước — sim `l1-lns-{holdout180,test180,rest473}`** = `configs/objectnav/paper-b3-v5-lns.json` (không đổi gì so
  với DEV167), manifest y hệt `paper-b3-v5-{holdout180,test180,rest473}` (833 tập không dùng để tinh chỉnh). Ghép với
  `l1-lns-dev60/devx107` = val1000. Thứ tự holdout180 → test180 → rest473 (một GPU, unit `nsnav-l1lns-val833`, tiếp tục
  được). TEST180 chỉ đọc để xác nhận, không chỉnh gì theo nó.
  **Luật chính (833 tập không tinh chỉnh, so cặp với B3-v5):** ròng > 0 và ΔSPL ≥ 0 ⇒ label_ns thành baseline ObjectNav mới;
  "hơn rõ" khi thêm McNemar p < 0,05. Ròng ≤ 0 ⇒ giữ B3-v5, mức +7 DEV167 coi là khớp riêng với cảnh dev. Số val1000 chỉ để
  báo cáo. Số giữa chừng (sau holdout180, test180) chỉ báo, không dừng sớm.
- 08:04 (03/12) `l1-lns-holdout180` dừng ngay: `detector python checksum differs from the profile pin`. Nguyên nhân: Ubuntu
  tự cập nhật `python3.12-minimal` 3.12.3-1ubuntu0.17 → 0.18 lúc 06:06 (dpkg.log); `.runtime/detector26/bin/python` →
  /usr/bin/python3.12. Lượt DEV167 v2 không ảnh hưởng (worker đã khởi động trước). Đổi pin sha256 trong bản profile
  untracked của worktree l3 (`configs/demo-00806.hydra-tour-slm.experimental.local.json`, 3 chỗ; bản cũ lưu ở
  `runs/objectnav/l3-rerender/profile-before-pin-20261203.json`). Gói site-packages / OpenVINO / model không đổi. Kiểm tái
  tạo `l1-lns-pinrepro4` (4 tập đầu `l1-lns-dev60`) trước khi chạy tiếp. Máy khởi động lại lúc ~12:35 làm gián đoạn lượt
  kiểm (chưa xong tập nào), chạy lại 12:37: **4/4 tập trùng từng vị trí** với `l1-lns-dev60` ⇒ đổi pin không đổi hành vi; khởi chạy lại `nsnav-l1lns-val833`. Lưu ý: worktree find-v5 (test840 tạm dừng) sẽ gặp cùng lỗi pin.
- **Offline mục 2 — nới in_room khi label_ns chắc** (`l3-lns-dev40`, 13 ứng viên bị in_room loại). **Sửa (cùng ngày):**
  bản đầu chấm bằng vùng GT p2b (tâm ứng viên rơi vào vùng nào) và kết luận 11/13 nằm ngoài phòng; đối chiếu lại bằng id
  vật đích LangMap (DET_GT gt_id) thì 5/13 **là vật đích** (TEE room_24 g4, qy room_49 g9, bCPU room_31 g11 / g13, LT9
  room_12 g9) — vùng p2b lệch ở biên phòng / không gian mở. Ghi đè khi P ≥ 0,9: 4 ứng viên, 2 là đích (TEE room_24 → có thể
  cứu; qy room_49 tùy thứ tự vì g1 không phải đích cũng được ghi đè), 2 không phải đích (trong đó bCPU room_31 g7 P 0,97 có
  thể làm hỏng tập đang thành công). Ước lượng ròng −1..+1 trên dev40 ⇒ vẫn **bỏ**, lý do là lợi không rõ chứ không phải
  in_room luôn đúng. Ghi nhận: vùng p2b không đủ tin để làm nhãn "trong phòng" ở biên phòng.
- **Offline mục 3 — lọc ứng viên trước khi đi kiểm** (bước APPROACH / FACE tới ứng viên không phải điểm dừng cuối,
  DEV167): B3-v5 783 bước / 28 802 (39 tập); lns 440 / 26 825 (1,6 %, 32 tập); lns2 438. label_ns đã giảm một nửa bước
  lãng phí; trần lợi của bộ lọc còn ≤ 440 bước rải trên 32 tập ⇒ **không làm** (lợi quá nhỏ so với nhiễu).
- **Phân loại 17 tập thua của baseline L3 nsadj** (`l3-nsadj-dev40`, CAND_GT + điểm dừng + ROOM_ENTRY_DIAG):
  B dừng sai loại vật 4 (cửa, 2 tranh thay tv, cửa sổ thay chair); C dừng đúng loại nhưng sai instance / sai phòng 5 (TEE
  room_10/11, k1cup room_0/1 — mesh hỏng, wcojb4 room_2); D vật đích đã phát hiện nhưng không nhận 5 (3 chưa đủ xác nhận
  đến hết bước, 2 bị in_room loại); F vào phòng đích mà detector không phát hiện vật đích 3 (LT9 room_1 tv, TEE room_9
  chair, bCPU room_19 sofa). Không tập nào thua vì không tìm được phòng mà không có lý do khác.
  ⇒ Phần nhận / xác nhận (B + D = 9/17) vẫn lớn nhất ở L3; recall detector thuần (F) 3/17; chọn đúng instance / phòng (C) 5/17.
- **Số liệu báo cáo:** `docs/objectnav/report-numbers-20261203.md` (ObjectNav DEV167 / val1000, bảng L3, phân loại lỗi,
  thử nghiệm đã bỏ).
- **Detector lớn hơn (người dùng duyệt tải 03/12 "Tải cả hai"):** `yoloe-26l-seg.pt` (79 MB, sha256 a612d2d5…) và
  `yoloe-26x-seg.pt` (172 MB, d08d390a…) từ `github.com/ultralytics/assets/releases/download/v8.4.0/`, lưu
  `local-assets/models/yoloe26-lx/`. LVIS minival AP prompt chữ (Ultralytics docs / arXiv 2606.03748): 26m 35,4, 26l 37,8,
  26x 40,6. Xuất OpenVINO IR end-to-end như IR 26m (cùng taxonomy-v1, prompt 59, imgsz 640, cùng workaround exporter) bằng
  `tools/objectnav/l3/export_yoloe_ov.py` → `.runtime/hydra_ws/artifacts/l3-yoloe26lx-20261203/{26l,26x}`, profile ghim
  sha `runs/objectnav/l1-detreplay/profile-26{l,x}.json`.
- **Đăng ký trước — chấm 26l / 26x trên khung phát lại** (`l1-detreplay`, 114 tập bed/chair/sofa/tv của B3-v5 DEV167, cùng
  khung, sàn 0,10, cùng bước label / eval): so với 26m ở pool A (nhãn goal ≥ 0,25, label_ns θ 0,6, proxy tập đúng / sai /
  không nhận; 26m = 80 / 15 / 19) và recall phát hiện vật đích theo tập. **Model được đưa vào sim DEV167 nếu đúng ≥ 83
  (+3) và sai ≤ 16, và thời gian detector ≤ 2 × 26m** (26m ≈ 0,28 s / khung). Hạn chế đã biết: khung là quỹ đạo của 26m (không
  đo được khám phá khác đi). GPU: tạm dừng `nsnav-l1lns-val833` trong lúc chấm, chạy tiếp sau (tiếp tục được).

### 03/12 15:30 — Kết quả chấm offline YOLOE-26l (pool A, 114 tập phát lại)

- 26l: ok 83 / sai 14 / none 17 (26m: 80 / 15 / 19). Theo lớp so với 26m: tv_monitor 16/0/2 (12/3/3), bed 19/5/1 (19/4/2), chair 28/4/4 (29/3/4), sofa 20/5/10 (không đổi).
- Thời gian: ~309 ms/khung (26m ~267) = 1,16×.
- Luật đăng ký trước (ok ≥ 83, sai ≤ 16, ≤ 2× thời gian): **đạt, nhưng vừa sát ngưỡng** (+3 ok, chủ yếu do tv_monitor). Đủ điều kiện chạy sim DEV167; chưa chạy.
- 26x: đang chấm (dev60 xong, devx107 đang chạy ~530–550 ms/khung ≈ 2,0× 26m, sát giới hạn tốc độ).

### 03/12 — Baseline ngoài cho L3: PlaNaVid (log từng tập do tác giả LangMap công bố)

- Nguồn: `~/dl/langmap/repo/tmp/planavid_single_{3b,7b}/log/stats_*.json` (đã có sẵn, không tải thêm). Ghép theo `<scene>_room_<k>` với 40 tập dev40; khớp 40/40.
- Cùng tiêu chí 0,25 m, giới hạn 500 bước (EARLY_STOP_STEPS). Khác: PlaNaVid dùng RGB, policy học (VLN-CE, quay 15°), VLM Qwen trên GPU; mô tả "concise".
- dev40 (0,25 m): PlaNaVid-3B 25/40, SPL 0,370; PlaNaVid-7B 22/40, SPL 0,290; nsadj 23/40, SPL 0,198. nsadj vs 3B thắng 8 / thua 10; vs 7B thắng 10 / thua 9.
- Kết luận tạm: SR ngang baseline học có giám sát, **SPL kém rõ** (đường đi dài hơn ~1,5–1,9×).

### 03/12 17:15 — Kết quả chấm offline YOLOE-26x (pool A, 114 tập phát lại)

- 26x: ok 81 / sai 16 / none 17 (26m 80/15/19; 26l 83/14/17). tv_monitor 12/2/4, chair 30/5/1, bed 18/5/2, sofa 21/4/10.
  Pool B/C/D đều kém 26m (78/78/77 ok).
- Thời gian ~530–550 ms/khung ≈ 2,0× 26m.
- Luật đăng ký trước: **không đạt** (ok 81 < 83). Bỏ 26x. Model to hơn không cải thiện đơn điệu (26l > 26x).
- Chỉ 26l đủ điều kiện sim DEV167; chưa chạy (val833 đang dùng máy, đã tự chạy lại 17:13).

### 03/12 17:30 — Đăng ký trước: DEV167 với YOLOE-26l (người dùng chọn chạy sau val833)

- Config `configs/objectnav/paper-b3-v5-lns-26l.json` = `paper-b3-v5-lns.json`, chỉ đổi `detector_profile` →
  `runs/objectnav/l1-detreplay/profile-26l.json` (IR 26l, sha256 xml effe8b4f…; ngưỡng 0,25 như 26m).
- Runs `l1-lns26l-dev60`, `l1-lns26l-devx107`; ref `l1-lns-dev60`, `l1-lns-devx107` (120/167, SPL 0,297).
- Script `runs/objectnav/l3-rerender/lns26l_dev167.sh`, unit `nsnav-l1lns26l-dev167`; chờ `nsnav-l1lns-val833` kết thúc
  rồi mới chạy (một workload một lúc). Gate → `runs/objectnav/l1-lns26l-GATE.txt`.
- **Luật giữ:** ròng ≥ +3 trên DEV167 và ΔSPL ≥ 0 so với lns-26m ⇒ chạy tiếp trên 833 tập chưa tinh chỉnh; ngược lại
  bỏ 26l và đóng hướng "model detector lớn hơn". Ròng +3 là mức dao động sim đã thấy, nên dưới +3 coi là không khác.

### 03/12 — So từng tập nsadj với PlaNaVid (dev40, offline)

- Chi tiết: `docs/objectnav/L3-vs-planavid-dev40.md`. d_opt hai bên trùng (tỉ số trung vị 1,000) ⇒ SPL so trực tiếp.
- **11/17 tập thua của nsadj đã đi qua trong 0,25 m của goal view point** (SR oracle 34/40 > PlaNaVid-3B 25/40);
  2 trong số đó là k1cup mesh hỏng ⇒ dư địa tới 9 tập ở bước nhận/chốt vật khi đã ở cạnh.
- Tập cùng thành công: đường đi của mình 1,56–2,44 × PlaNaVid (SPL 0,36–0,37 vs 0,55–0,62); thừa ở giai đoạn tìm, tiếp
  cận thì nhanh (trung vị 7 bước sau điểm gần nhất).
- Hợp nsadj ∪ PlaNaVid 32–33/40: hỏng ở tập khác nhau; mình hơn khi đích xa / nhiều phòng.
- Hướng ưu tiên đề xuất: (1) chốt vật khi đã ở cạnh; (2) rút ngắn giai đoạn tìm (SPL); (3) VLM kiểm chứng.

### 03/12 — Soi 9 tập "đã ở cạnh đích mà không chốt" (nsadj dev40, offline, evaluator-only)

- Công cụ mới `tools/objectnav/l3/near_goal_diag.py` → `runs/objectnav/l3-nsadj-dev40/NEAR_GOAL_DIAG.txt`; tổng hợp
  `docs/objectnav/L3-near-goal-failures.md`.
- A cổng in_room chặn vật đích **đã xác nhận đúng** 4 (TEE room_10 pending → settle chọn ghế khác; TEE room_24 reject;
  qy room_1 pending → đổi tầng, không đường → room_fallback chọn tranh; qy room_49 reject, bếp-khách mở); B thấy nhưng
  không đủ xác nhận 2 (TEE room_2 tv 3 khung; LT9 room_13 sofa/ghế); C không thành ứng viên 3 (qy room_0, LT9 room_1 tv;
  bCPU room_19 couch).
- 5/9 kết thúc không STOP dù bộ nhớ có ứng viên đúng lớp ở 4 tập.
- Đề xuất (chưa code, chưa đăng ký): fallback theo ngân sách bước + settle xếp hạng có P(phòng); trần ≈ 2–5 tập dev40.

### 03/12 — Sửa 2 (người dùng: "Code sửa 2. và đăng kí cho tôi"): tách hạng settle bằng danh từ trong câu lệnh

- **Phát hiện khi code:** `_ranked` đã xếp hạng settle theo lớp in_room rồi P(phòng) (L3b). Ở TEE room_10, ghế đích (cid 12)
  và ghế sai (cid 10) **cùng một phòng** (room 2, P 0,28) ⇒ đồng hạng, quyết định bằng khoảng cách. Thứ phân biệt được
  là danh từ câu lệnh ("armchair" cho lớp chair).
- **Kiểm offline trước khi code** (crop SigLIP đã lưu `runs/objectnav/l3-rerender/l3-nsadj-dev40-crops`, CAND_GT):
  ứng viên đích xếp trên ứng viên không phải đích cùng nhãn 67/84 cặp (0,80) với "a photo of a <noun>." (0,79 không
  tiền tố). Các lần settle thực của nsadj dev40: room_10 → chọn cid 12 (đích; 0,132 vs 0,119); room_22, bCPU room_18
  vẫn chọn đích; k1cup (mesh hỏng) không đổi kết cục; bCPU room_31 (đang thắng) thứ tự hai ứng viên không đích đổi ⇒
  rủi ro nhỏ. Kỳ vọng: **+1 tập** (room_10), dưới mức nhiễu nếu sim không tất định.
- **Code:** `find.noun_attr: {texts, prompt}` (tuỳ chọn, cần `find.attr`, mặc định tắt ⇒ quyết định không đổi): khi spec không
  có attribute, text `prompt.format(noun)` là text của bộ chấm attribute ⇒ chỉ đổi thứ tự trong cùng hạng phòng (in_room
  class, P), trước khoảng cách. Trường runtime mới `LangMapEpisode.instruction_noun` (= danh từ câu lệnh; câu lệnh mức
  phòng LangMap là "Find the <object_category> in the <room_name>", log PlaNaVid); `langmap_category` vẫn chỉ cho
  evaluator. **Đây là thay đổi hợp đồng dữ liệu** (danh từ câu lệnh thành đầu vào, như `room_name`). Embedding:
  `tools/objectnav/l3/export_noun_texts.py` → `configs/objectnav/l3/langmap-noun-texts-v1.npz` (6 danh từ, sha256
  0e3fb120…). Test: `test_noun_attr_config_and_text`, `test_noun_breaks_settle_ties_only_inside_a_room_tier`; find + L3
  suites 67 passed.
- **Config:** `configs/objectnav/find-l3b-nsadj-noun-v1.json` = nsadj v1 + `find.noun_attr` (texts trên, prompt
  "a photo of a {}.").
- **Đăng ký trước — lượt `l3-nsadjnoun-dev40`** (so cặp với `l3-nsadj-dev40`, 0,25 m): chạy sau val833 và DEV167 26l
  (`runs/objectnav/l3-rerender/noun_dev40.sh`, unit `nsnav-l3noun-dev40`).
  - Kiểm tính hợp lệ: các tập không có settle với ≥ 2 ứng viên cùng hạng phòng phải trùng vị trí với nsadj (sim tất định,
    như pinrepro 4/4); nếu không trùng ⇒ ghi nhận nhiễu, không kết luận từ một lượt.
  - **Giữ** nếu ròng ≥ +1, không thua tập nào, và mọi tập đổi kết cục đều là tập có settle bị đổi thứ tự. Ngược lại bỏ.
  - dev40 là tập đã tinh chỉnh; kết luận cuối chỉ sau tập ngoài dev40.

## 03/12/2026 (tối) — Phân tích SPL của nsadj dev40 (người dùng: "tập trung phân tích SPL", bỏ sửa 1 "áng chừng đủ bước"; mô tả, offline)

- Người dùng không chọn sửa 1 (fallback theo ngân sách bước): muốn robot hiểu không gian, không dùng luật cứng ⇒ sửa 1 không code.
- Công cụ `tools/objectnav/l3/spl_breakdown.py` (evaluator-only, geodesic từng bước trên navmesh bằng sim không cảm biến như
  bộ chấm, phòng GT `l3-p2b-gt`) → `runs/objectnav/l3-nsadj-dev40/SPL_BREAKDOWN.{txt,jsonl}`; tóm tắt `docs/objectnav/L3-spl-breakdown.md`.
- 23 tập thành công: đường đi 626,9 m, thừa 456,2 m (73 %). Trước khi vào phòng đích 51 % (trong đó phòng xuất phát 106 m,
  phòng khác trên đường 84 m, phòng ngoài đường 40 m), trong phòng đích 28 %, sau điểm gần đích nhất 20 %; EXPLORE 76 %.
  dtg hầu như không vượt dtg xuất phát (trung vị 0,0 m) ⇒ không đi sai hướng, mà quét kỹ từng phòng trên đường.
  Trần SPL (L − W, không mô phỏng lại): bỏ phần trước khi vào T +0,270; trong T +0,087; sau điểm gần nhất +0,059.
- Bước kế (chưa làm, chờ người dùng): kiểm xem lúc quét phòng trung chuyển bộ phân loại phòng đã biết phòng khác loại chưa,
  trước khi thiết kế ưu tiên frontier dẫn ra khỏi phòng trung chuyển.
- **Kiểm nhận phòng lúc quét phòng trung chuyển** (người dùng: "Kiểm nhận phòng"; offline, evaluator-only): `tools/objectnav/l3/transit_room_diag.py`
  → `runs/objectnav/l3-nsadj-dev40/TRANSIT_ROOM_DIAG.txt` (exit 0; lần chạy đầu đếm sai quyết định NS ở bảng cuối, đã sửa và chạy lại).
  pT ảnh nhìn (trung bình 5 view) ở phòng GT khác loại: trung vị 0,02, ≥ 0,5 ở 7 % bước; ở phòng cùng loại (ngoài T) 0,68; trong T
  chỉ 0,27. Quyết định NS ở phòng khác loại: R 37 %, D 43 %, A 18 %. Phần thừa trước khi vào T ở phòng khác loại (thành công 164 m):
  trước khi NS ra R 73 m, sau khi đã R 87 m. ⇒ nhận phòng bằng ảnh nhìn đủ để biết "không phải phòng này"; nút thắt là chuyển hiểu
  biết thành lựa chọn frontier. Rủi ro: pT thấp cả trong T ⇒ không dùng pT ngắn hạn làm luật rời phòng. Chi tiết `docs/objectnav/L3-spl-breakdown.md`.
- **Đăng ký trước — phát lại "phòng trung chuyển"** (người dùng: "ok làm cho tôi đi"; offline, evaluator-only, không sim):
  `tools/objectnav/l3/transit_replay.py` trên `l3-nsadj-dev40` (Ctx của explore_replay, mỗi 10 bước). Nền = RoomAdj8 (b3 − 8·va, như nsadj).
  Biến thể: thưởng W ∈ {4, 8} m cho frontier ngoài phòng HOV-SG hiện tại khi (TR) NS = R; (TP) pT tích lũy của cả phòng
  (mọi view chụp trong phòng) < 0,1 với ≥ 10 view và NS ≠ A; (TRP) TR hoặc TP. Đo: ở phòng GT khác loại trước khi vào T —
  khoảng cách frontier được chọn tới T và regret; tỉ lệ có lối ra (frontier ngoài phòng hiện tại); trong T — tỉ lệ quyết định
  mà biến thể kích hoạt "rời phòng" (rời sai). **Đáng mang sang sim nếu**: regret ở phòng trung chuyển giảm ≥ 20 % so với nền
  **và** rời sai trong T ≤ 2 % số quyết định trong T. Proxy một bước (bài học B4: cần, không đủ). Đồng thời chạy
  `spl_breakdown.py` trên `l3-nsadjstay-dev40` để xem Stay-R có giảm phần thừa ở phòng trung chuyển không.
- **Kết quả phát lại "phòng trung chuyển"** (exit 0; `runs/objectnav/l3-nsadj-dev40/TRANSIT_REPLAY.txt`, `runs/objectnav/l3-nsadjstay-dev40/SPL_BREAKDOWN.txt`):
  Stay so với nsadj, 21 tập cùng thành công: phần thừa trước khi vào T giống hệt ở 18/21 (227 → 211 m) ⇒ luật R của Stay hầu như không
  đổi đường đi lúc trung chuyển. Phát lại 326 quyết định trung chuyển, 207 trong T: có lối ra GT 98 %; nền đã chọn lối ra 58 %;
  runtime đánh dấu frontier ngoài phòng 73 %, trúng lối ra GT 69 %. Regret: nền 1,71 m; TR/TP/TRP W4–W8 −1 đến −3 %
  (W8 rời T sai 2,4–3,9 %); ORACLE4/8 −18 / −30 %. **Theo luật: không đạt, không chạy sim.** Diễn giải: rời phòng một mình
  không đủ (trần −30 % kể cả hoàn hảo); thiếu chọn đúng lối ra (bố cục / phòng phía sau lối ra). Chi tiết `docs/objectnav/L3-spl-breakdown.md`.
- **Kế hoạch suy luận bố cục (LSP-symbolic)** (người dùng: "viết bản kế hoạch hoàn chỉnh", phạm vi L3): `docs/objectnav/L3-layout-plan.md`.
  Bước L0–L7 với cổng chốt trước. Then chốt: L1 trần nhiều bước (dừng hướng nếu LSP-oracle giảm < 25 % quãng đường tới T so với
  "gần nhất trước"); L6 giữ nếu SPL ≥ +0,02, SR ròng ≥ 0, phần thừa trước khi vào T giảm ≥ 20 %. test205 chỉ chạy một lần ở L7.
  Chưa bắt đầu bước nào.

## 03/12/2026 (khuya) — L0–L1 kế hoạch bố cục — **đăng ký trước khi chạy** (người dùng: "Bắt đầu L0–L1")
- **L0 (đo, không cổng):** κ = Σ path_m / Σ explored_m2 của 40 tập nsadj dev40 = **0,362 m/m²** (trung vị theo tập 0,307; dùng
  tổng, chốt). Đồ thị phòng GT (evaluator): region cùng tầng, khung cách ≤ 0,5 m, kề nếu đường geodesic giữa hai điểm đại diện
  (điểm navmesh trong region gần tâm) đi thẳng A → B (bỏ đoạn None ≤ 0,5 m, không qua region thứ ba).
- **L1 mô phỏng vĩ mô** (`tools/objectnav/l3/layout_ceiling.py`, không render): nút = region GT; di chuyển = geodesic giữa điểm
  đại diện; vào phòng thuộc T ⇒ kết thúc (đo quãng đường tới lúc vào T, khớp giai đoạn pre_entry). Quét một phòng tốn κ·diện tích.
  **Biết topo GT, không biết loại phòng** của phòng chưa vào (trừ (d)); đây là giả định lạc quan về A_b, L2/L3 kiểm riêng.
  Chiến lược:
  (a) gần nhất trước, quét mọi phòng vào (xấp xỉ nsadj);
  (b) LSP oracle: P_S = 1 cho nhánh chứa T (= đường ngắn nhất theo phòng; cận dưới lỏng);
  (c) LSP-symbolic: P_S ∝ Σ_{phòng r trong nhánh} diện tích(r)·p_t(r), p_t(r) = KB adjacency từ loại GT của phòng đã vào kề r
      (chuẩn hóa theo hàng), không kề phòng đã biết ⇒ 1/8; quét chỉ phòng đã vào có loại GT = loại yêu cầu (robot nhận phòng khi vào);
  (d) = (c) + biết loại GT của phòng kề phòng đã vào (nhìn qua cửa hoàn hảo);
  (e) gần nhất trước nhưng không quét phòng khác loại (chỉ hiệu ứng "rời phòng").
  R_E = 2·d + κ·A_b, R_S = d + 0,5·κ·A_b; hoán vị nếu ≤ 6 nhánh, không thì sắp P_S/(2d + κA_b). Nhánh = thành phần liên thông
  của các phòng chưa vào, kề tập đã vào.
- **Cổng (như kế hoạch):** dừng hướng nếu (b) giảm quãng đường tới T < 25 % so với (a). Kiểm tin cậy: Spearman giữa (a) và
  quãng đường pre_entry thật của nsadj theo tập ≥ 0,5, không đạt ⇒ báo người dùng trước khi đi tiếp. (c), (d), (e) chỉ mô tả,
  không cổng; ghi trước rằng (b) là cận lỏng nên (c)/(d) là chỉ báo thực tế cho L3/L4.
- **Kết quả L0–L1** (exit 0; `runs/objectnav/l3-layout/L1_CEILING.txt`): 36/40 tập mô phỏng (bỏ 4 tập LT9 có T ở tầng khác).
  (b) giảm 68 % so với (a) ⇒ **cổng L1 ĐẠT**; Spearman (a) với nsadj thật 0,74 ⇒ **độ tin cậy đạt**. Mô hình (a) bi quan
  (30,4 so với 16,8 m thật) ⇒ dùng nsadj thật làm mốc: (c) −26 %, (d) −32 %, (b) −42 % quãng đường trước khi vào T (29 tập).
  Ước SPL thô dev40 0,200 → 0,247 (c). (c) kém (e) ở 3 tập do prior KB chọn sai nhánh; (d) sửa 2/3. Giả định lạc quan (topo
  GT, nhận phòng ngay) ⇒ mức thật thấp hơn. Tiếp theo theo kế hoạch: L2 (trích nhánh từ bản đồ runtime), chưa bắt đầu.

## 03/12/2026 (khuya) — L2 kế hoạch bố cục: trích nhánh — **đăng ký trước khi chạy** (người dùng: "Làm L2")
- Công cụ `tools/objectnav/l3/layout_branches.py`, replay evidence `l3-nsadj-dev40` (Ctx của explore_replay, bản đồ 0,1 m, mỗi
  10 bước), các quyết định trung chuyển như transit_replay (robot ở phòng GT khác loại, trước khi vào T).
- Nhãn GT của frontier f (evaluator): region GT tại điểm "phía sau" = ô frontier + 0,6 m theo hướng tới tâm các ô unknown trong
  1 m (không có thì chính ô frontier). f là **lối ra GT** nếu nhãn ≠ region GT của robot và ≠ None.
- Ba cách trích "frontier nằm sau một lối thông" (runtime, không GT), mỗi cách gom frontier thành nhánh theo điểm lối thông (gộp trong 1 m):
  BN: lần đường DistanceField robot → f; độ hở = khoảng cách tới ô vật cản (unknown coi là trống); lối thông = điểm đầu tiên có
      độ hở ≤ 0,5 m sau một đoạn ≥ 0,65 m (rộng → hẹp); bỏ đoạn hẹp ngay đầu đường (robot đang trong hành lang);
  RC: điểm đầu tiên trên đường có room_of(·, 0,5) ≠ phòng HOV-SG hiện tại (kể cả 0);
  BN+RC: điểm sớm hơn trong hai cách.
  Mốc cũ: room_of(frontier, 1,0) ≠ phòng hiện tại (cách Stay / transit_replay).
- Một quyết định **đúng** nếu (i) recall ≥ 0,8 (lối ra GT được đánh dấu "sau lối thông"), (ii) precision ≥ 0,8, (iii) độ thuần của
  nhánh ≥ 0,8 (tỉ lệ frontier mang nhãn đa số của nhánh, gộp theo frontier). Quyết định không có lối ra GT nào ⇒ bỏ khỏi mẫu.
- **Cổng L2:** chọn cách tốt nhất trong {BN, RC, BN+RC} theo tỉ lệ quyết định đúng (chọn trên dev, đã khai trước); đạt nếu
  ≥ **80 %**. Báo kèm mốc cũ theo cùng thước đo, và số "có ít nhất một frontier đánh dấu là lối ra GT" (thước đo 0,69 cũ).
  Trượt ⇒ sửa một lần (đăng ký lại), trượt tiếp thì dừng hướng. Lưu ý độ trung thực: bản đồ replay dựng từ depth thưa 24×32,
  runtime dày hơn (bước 4) ⇒ độ hở replay có thể kém hơn runtime.
- **Kết quả L2** (exit 0; `runs/objectnav/l3-layout/L2_BRANCHES.txt`; lần chạy thứ hai chỉ thêm file chi tiết `.jsonl`, số giữ
  nguyên; lần đầu của bản có dump lỗi JSON int64, đã sửa): 321 quyết định. Quyết định đúng: OLD 0,031, BN 0,072, RC 0,050,
  **BN+RC 0,106** ⇒ **TRƯỢT cổng L2** (< 0,80). BN+RC so với OLD: recall 0,48 → 0,79, có frontier trúng lối ra 0,71 → 0,94;
  gộp theo frontier P 0,78 / R 0,82. Chẩn đoán: độ thuần theo phòng ngay sau frontier mâu thuẫn với nhánh nhiều phòng (303/643
  nhánh > 1 nhãn); 171/372 dương tính giả có nhãn None (nhiễu GT). Đề xuất lần sửa duy nhất (đổi thước đo, chờ người dùng duyệt,
  chưa chạy): nhãn = lối ra GT đầu tiên trên đường, bỏ nhãn None, cổng P và R gộp ≥ 0,8 và độ thuần gộp ≥ 0,8, giữ BN+RC.
- **L2 lần sửa duy nhất — đăng ký trước** (người dùng: "Duyệt, chạy lại"; đổi thước đo sau khi thấy kết quả, đã báo): nhãn frontier =
  region GT đầu tiên ≠ region robot dọc đường planner robot → f rồi tới điểm phía sau (0,6 m); không có ⇒ = region robot
  (không phải lối ra); chỉ gặp None ⇒ nhãn None, bỏ khỏi mẫu. Phương pháp giữ BN+RC, không đổi tham số. **Cổng:** precision gộp
  ≥ 0,8 **và** recall gộp ≥ 0,8 (đánh dấu "sau lối thông" so với lối ra GT, gộp theo frontier) **và** độ thuần gộp ≥ 0,8 (frontier
  đánh dấu trong một nhánh mang cùng lối ra GT đầu tiên). Trượt ⇒ dừng hướng bố cục theo kế hoạch.
- **Kết quả L2 sửa** (exit 0; `runs/objectnav/l3-layout/L2_BRANCHES_FIX.txt`; số cũ chạy lại không đổi): BN+RC gộp precision
  0,853, recall 0,829, độ thuần 0,892 (1 962 frontier, 643 nhánh) ⇒ **cổng L2 ĐẠT** (thước đo đổi sau khi thấy kết quả, người
  dùng duyệt; nhãn và RC cùng dựa trên đường planner — có thể hơi ưu ái). Tiếp: L3 (hiệu chỉnh P_S), chưa bắt đầu.

## 03/12/2026 (khuya) — L3 kế hoạch bố cục: hiệu chỉnh P_S — **đăng ký trước khi chạy** (người dùng: "Làm L3")
- Công cụ `tools/objectnav/l3/layout_ps.py`; cùng quyết định trung chuyển và nhánh BN+RC của L2 (không đổi tham số). Nhánh "tại
  chỗ" = frontier không đánh dấu. GT (evaluator): đồ thị phòng GT `runs/objectnav/l3-layout/gt_room_graph_dev.json`
  (`gt_room_graph.py`); nhánh b **dương** nếu từ lối ra GT đa số của b (nhãn L2-sửa) đi được tới một region của T mà không qua
  region robot đang đứng.
- Ước lượng runtime (không GT), chốt trước:
  A_b = số ô unknown trong khung nhà (bbox ô vật cản đã thấy + 1 m) gán cho frontier gần nhất (Euclid, tâm frontier), cộng theo
        nhánh, × 0,01 m²;
  KB: q = trung bình xác suất phòng (softmax SigLIP 8 prompt) của các view chụp trong phòng HOV-SG hiện tại (không có ⇒ 10 view
        gần nhất); prior_b = Σ_t0 q(t0)·Σ_{t∈scope} Â[t0][t] (Â = adjacency KB v2 chuẩn hóa hàng) — như nhau cho mọi nhánh mở;
        nhánh tại chỗ: Σ_{t∈scope} q(t);
  nhìn: LR_v = (trung bình pT của view có điểm lối thông trong ±39,5° và cách 1–5 m) / (|scope|/8), kẹp [0,25; 4]; không có ⇒ 1;
  vật: LR_o = Π_{vật đã thấy có nhãn KB, frontier gần nhất thuộc b, room_of ≠ phòng hiện tại} P(l|scope)/mean_t P(l|t), kẹp [0,25; 4];
  P_S(b) ∝ A_b · prior_b · LR_v · LR_o, chuẩn hóa trên mọi nhánh (gồm tại chỗ). Loại trừ: **chưa cài** ở L3 (ghi rõ).
- **Cổng L3:** AUC gộp (nhánh đánh dấu, P_S so với nhãn dương) ≥ **0,70** **và** Brier của P_S đầy đủ < Brier của P_S chỉ theo
  diện tích (A_b chuẩn hóa). Mô tả kèm: top-1 (nhánh P_S cao nhất là dương) ở quyết định có ≥ 2 nhánh đánh dấu và ≥ 1 dương; ablation
  bỏ nhìn / bỏ KB / bỏ vật. Trượt ⇒ sửa một lần (đăng ký lại), trượt tiếp thì dừng hướng.
- **Kết quả L3** (exit 0; `runs/objectnav/l3-layout/L3_PS.txt`, đồ thị `gt_room_graph_dev.json` exit 0): 314 quyết định, 650
  nhánh (51 % dương). Đầy đủ AUC **0,564**, Brier 0,2615 (chỉ diện tích 0,2359) ⇒ **TRƯỢT cổng L3**. Chẩn đoán: top-1 0,496 so
  với ngẫu nhiên 0,460 ở 121 quyết định nhãn lẫn; ảnh cả khung AUC trong quyết định 0,458; diện tích top-1 0,405 (hại); KB như nhau
  giữa các nhánh mở; vật phía sau lối thông top-1 0,661 (có ở 57 % nhánh); 30 % quyết định mọi nhánh dương (nhà có vòng). ⇒ mức −26 %
  của L1 không đạt được với P_S runtime hiện tại. Đề xuất lần sửa duy nhất (chờ người dùng duyệt, cần render lại RGB = GPU sau hàng
  đợi): SigLIP trên phần ảnh xuyên lối thông, bỏ diện tích khỏi tích (phá hòa), giữ vật + KB lan theo loại thấy qua lối thông.
- **L3 lần sửa duy nhất — đăng ký trước** (người dùng: "Duyệt sửa"): cùng quyết định, nhánh, nhãn và LR_o của `L3_PS.jsonl`
  (layout_ps chạy lại chỉ để ghi thêm view/lối thông, số phải giữ nguyên).
  (1) **Crop xuyên lối thông** (`tools/objectnav/l3/portal_crop_embed.py`, render lại RGB-D ở tư thế đã ghi + SigLIP worker = GPU,
  xếp hàng sau `nsnav-l3noun-dev40`): mỗi nhánh đánh dấu lấy ≤ 5 view gần nhất trước quyết định có lối thông trong ±39,5° và cách
  1–5 m; chiếu lối thông vào ảnh (cột u); vùng = các cột trong u ± góc của 1,2 m tại khoảng cách lối thông, hàng có độ sâu render
  > khoảng cách lối thông + 0,3 m; crop = bbox của các pixel đó; < 2 % ảnh ⇒ không dùng view đó. q_b = trung bình softmax(100·cos)
  trên 8 prompt phòng của các crop.
  (2) ψ_b = q_b(S) + (1 − q_b(S))·0,5·Σ_{t0∉S} q̃_b(t0)·Σ_{t∈S} Â[t0][t] (q̃ = q_b chuẩn hóa ngoài S; S = loại phòng yêu cầu);
  nhánh không có crop dùng prior cũ (q phòng hiện tại qua Â). Nhánh tại chỗ: Σ_S q phòng hiện tại (như cũ).
  P_S ∝ ψ_b · LR_o + 1e-3 · A_b chuẩn hóa (diện tích chỉ phá hòa), chuẩn hóa trên mọi nhánh.
  **Cổng (như cũ):** AUC gộp ≥ 0,70 **và** Brier < Brier chỉ diện tích. Trượt ⇒ **dừng hướng bố cục**.
- L3 sửa: code `portal_crop_embed.py` (chạy khô: 2 453 việc, 0 lối thông sau camera, 2 453 rơi trong ảnh), `layout_ps_fix.py`
  (chạy thử không crop ⇒ rơi về prior cũ, AUC 0,558 — chỉ kiểm code, không phải kết quả); `layout_ps.py` chạy lại để ghi view /
  lối thông: số giữ nguyên. Hàng đợi: unit `nsnav-l3portal-crops` (`runs/objectnav/l3-rerender/portal_crops.sh`) chờ val833 →
  26l DEV167 → noun dev40, rồi render + chấm ⇒ `runs/objectnav/l3-layout/L3_PS_FIX.txt`.
- 03/12 tối: theo người dùng, đổi thứ tự hàng đợi: crop lối thông lên đầu; val833 (tạm dừng ở holdout180 124/180, resume) → 26l
  DEV167 → noun dev40 qua unit `nsnav-chain-after-crops` (`chain_after_crops.sh`). Lần crop đầu lỗi read-only; bộ chấm khi đó ghi
  file không hợp lệ (đã xóa), chuỗi đã khởi động lại val833 vài giây rồi dừng (không thêm tập nào: vẫn 124). Sửa, thêm chặn "chỉ
  chấm khi crop exit 0", chạy lại.
- **Kết quả L3 sửa** (crop exit 0: 2 453 việc, 2 206 crop, 247 quá nhỏ; chấm exit 0; `runs/objectnav/l3-layout/L3_PS_FIX.txt`):
  598/650 nhánh có crop; crop q(S) riêng AUC 0,574; bản sửa AUC **0,586**, Brier 0,2425 (chỉ diện tích 0,2359), top-1 nhãn lẫn
  0,504 (ngẫu nhiên 0,460) ⇒ **TRƯỢT lần sửa duy nhất ⇒ DỪNG HƯỚNG BỐ CỤC** theo luật. Không làm L4–L7. Kết luận ghi ở
  `docs/objectnav/L3-layout-plan.md` mục 10 (trần L1 có thật; trích nhánh làm được; nút thắt là cảm nhận phía sau lối thông).
- **Đóng gói kết quả âm L3** (người dùng): `docs/objectnav/L3-layout-negative-result.md`. Bootstrap theo tập (`layout_ps_bootstrap.py`,
  2 000 lần, seed 0, exit 0; `L3_PS_BOOTSTRAP.txt`): 34 tập, 314 quyết định, 650 nhánh; 121 quyết định nhãn lẫn từ 26 tập.
  L3 ban đầu AUC 0,564 [0,507; 0,622]; chỉ diện tích 0,545 [0,470; 0,616]; L3 sửa 0,586 [0,521; 0,660]; chênh sửa − ban đầu
  +0,024 [−0,033; +0,081]. top-1 nhãn lẫn: 0,496 / 0,405 / 0,504 (ngẫu nhiên 0,460). `layout_ps_fix.py` thêm xuất jsonl, chạy
  lại số y hệt.

## 03/12/2026 (đêm) — Ba hướng sau kết quả âm L3 — **đăng ký trước khi chạy** (người dùng cho phép thử chuyên sâu tối nay; tạm dừng val833 ở holdout180 137/180; VLM chạy CPU, 1 crop/nhánh)
Cùng nhãn, quyết định, nhánh và mốc của L3 (`L3_PS.jsonl`). Không đổi tham số của L2/L3. GT chỉ để chấm.
- **H1 — độ nhạy P_S** (`tools/objectnav/l3/layout_sensitivity.py`, bộ mô phỏng L1, mô tả, không cổng): chiến lược "n": như (c)
  nhưng P_S = softmax(s_b), s_b = μ·y_b + N(0,1) (y_b = T thuộc thành phần nhánh), μ = √2·Φ⁻¹(AUC), nhiễu mới mỗi quyết định;
  AUC ∈ {0,50; 0,55; …; 0,95; 0,99}, 30 seed. Báo quãng đường trước khi vào T trên 29 tập so với nsadj thật (16,78 m), và AUC
  nhỏ nhất cho −10 % / −20 %. Kiểm: AUC thực nghiệm của s khớp mục tiêu ±0,03.
- **H2 — ngó qua cửa** (`tools/objectnav/l3/peek_render.py`, render GPU): mỗi nhánh đánh dấu, tư thế ngó = điểm cách lối thông
  0,5 m về phía robot trên đoạn robot → lối thông (robot gần hơn 0,5 m ⇒ vị trí robot), độ cao camera của khung quyết định, 3 hướng
  (về lối thông, ±30°). Bằng chứng: (i) SigLIP: softmax 8 prompt của crop xuyên lối thông (luật crop của L3 sửa) trên 3 view, không
  có crop hợp lệ ⇒ cả khung; (ii) detector runtime (YOLOE, profile mặc định, ngưỡng 0,25) trên 3 view, vật có độ sâu trung vị trong
  mask > độ sâu lối thông + 0,3 m ⇒ LR_o_peek theo KB (công thức L3, kẹp [0,25; 4]). ψ theo công thức L3 sửa với q_peek;
  P_S ∝ ψ·LR_o·LR_o_peek + 1e-3·A chuẩn hóa. **Cổng:** AUC ≥ 0,70 và Brier < chỉ diện tích. Báo kèm chi phí: 2·|robot → điểm ngó|.
- **H3 — VLM** (`tools/objectnav/l3/vlm_portal.py`): Qwen3-VL-2B-Instruct Q4_K_M + mmproj F16 (local, rev 52d6c8f, SHA theo
  local-assets.md), llama-server CPU, nhiệt độ 0, prompt cố định: "This image shows a view through a doorway or opening. Which
  type of room is beyond it? Answer with exactly one of: bedroom, bathroom, kitchen, living room, dining room, office, hallway,
  laundry room, unknown." Ảnh = crop xuyên lối thông có tỉ lệ lớn nhất của nhánh (render lại, JPEG). q_vlm = 0,7 cho nhãn trả lời,
  0,3 chia đều 7 nhãn còn lại; unknown / không parse ⇒ đều. ψ, P_S như L3 sửa với q_vlm. **Cổng:** như H2. Mô tả kèm: độ đúng của
  nhãn VLM so với loại phòng GT của lối ra đầu tiên.
- Tổng hợp: AUC đạt được tốt nhất ⇒ tra đường cong H1 để ước lợi ích. Hướng nào qua cổng mới được đề xuất sang L4 (cần người dùng).
- **Kết quả ba hướng** (tổng hợp `docs/objectnav/L3-layout-directions.md`):
  H1 (exit 0, `H1_SENSITIVITY.txt`): AUC P_S 0,50 → +21 %, 0,70 → +4 %, 0,75 → −3 %, 0,85 → −15 %, 0,90 → −21 %, 0,99 → −32 % so với
  nsadj thật (29 tập); AUC thực nghiệm khớp mục tiêu. Hòa / −10 % / −20 %: AUC 0,75 / 0,85 / 0,90.
  H2 (render exit 0: 598 crop VLM, 1 950 view ngó; detector exit 0, 1 950 khung; chấm exit 0, `H2_PEEK.txt`): AUC 0,622
  [0,549; 0,707], Brier 0,2869 (chỉ diện tích 0,2359), top-1 nhãn lẫn 0,645 [0,537; 0,772]; vật sau lối thông ở 520/650 nhánh;
  chi phí ngó trung vị 3,24 m ⇒ **TRƯỢT**.
  H3 (VLM exit 0, 598 câu, khoảng 6,5 giây/ảnh CPU; `H3_VLM.txt`): AUC 0,602 [0,539; 0,674], Brier 0,2443, top-1 0,562; unknown 37 %;
  đúng 45 % khi trả lời (so với loại GT lối ra đầu tiên, `L3_PS_EXIT.jsonl` = layout_ps chạy lại có ghi lối ra, số y hệt) ⇒ **TRƯỢT**.
  Kết luận: nguồn tốt nhất thiếu khoảng 0,13 AUC so với mức hòa ⇒ dừng hẳn nhánh lập kế hoạch bố cục cho L3. 23:19 nối lại hàng đợi
  (val833 resume từ holdout180 137/180 → 26l DEV167 → noun dev40).

## 03/12/2026 (đêm) — Phần thừa trong phòng đích và sau điểm gần nhất (người dùng: "làm 1 sau đó 2", mô tả, offline, không cổng)
- `tools/objectnav/l3/in_target_waste_diag.py --run runs/objectnav/l3-nsadj-dev40 --out runs/objectnav/l3-nsadj-dev40/IN_TARGET_WASTE`
  (exit 0). 23 tập thành công; trong T 129,3 m, sau điểm gần nhất 92,1 m. **after_reject** (ứng viên cuối bị in_room hoãn/loại, robot
  bỏ đi rồi quay lại) 50,9 + 48,3 = **99,2 m (45 %)**, 5 tập (LT9 room_12 34,8; TEE room_22 27,0; bCPU room_31 13,6; bCPU room_18 13,5;
  TEE room_3 10,3), trần SPL +0,030; pursue_final 44,9 m (+0,048, rải 14 tập); search_unseen 13,2 m; seen_idle 32,9 m; other_cand 31,1 m.
- Bảng cổng in_room (find.result.rejected × CAND_GT, mỗi (tập, cid, loại) một lần, script ghi nhanh trong phiên — logic: is_goal ⇒ vật
  đích; gt cùng lớp đích ⇒ khác instance; còn lại sai lớp): hoãn 8 đích / 7 khác instance / 7 sai lớp / 5 chưa ghép; loại 5 / 3 / 4 / 0
  ⇒ **13/34 (38 %) lần chặn là chính vật đích**, rơi vào 10 tập (6 thành công nhưng đi thừa; TEE room_10 settle sai; TEE room_24,
  qy room_49, qy room_1 thất bại). Tài liệu: `docs/objectnav/L3-in-target-waste.md`. Hướng tiếp đề xuất (chưa code): thu thêm bằng
  chứng phòng tại chỗ khi ứng viên đúng lớp bị hoãn, thay vì bỏ đi ngay.
- **Hình cho paper** (người dùng: "sau đó 2"): `tools/objectnav/l3/paper_fig_layout.py` (`/usr/bin/python3`, matplotlib 3.6.3; chỉ đọc file
  kết quả, không tính lại), exit 0 → `docs/objectnav/figures/fig_layout_ps_requirement.{png,pdf}` (đường cong H1, vùng nguồn zero-shot
  0,55–0,62, mức hòa nội suy AUC 0,721), `fig_layout_ps_sources.{png,pdf}` (AUC + khoảng 95 % bootstrap theo tập của 5 nguồn, mốc ngẫu
  nhiên / cổng 0,70 / hòa 0,72 / −15 % 0,85), số liệu vẽ `fig_layout_ps_data.csv`. Ghi chú: mức hòa 0,75 = điểm lưới đầu tiên có lợi;
  0,72 = nội suy tuyến tính (đã ghi cả hai trong `L3-layout-directions.md`).

### TRA CỨU CHO PAPER — L3 khám phá theo bố cục và phần thừa SPL (chốt 03/12/2026 đêm; mọi số trên dev40, evaluator-only, offline)
| Kết luận | Số chính | Nguồn (tài liệu → file kết quả) |
|---|---|---|
| SPL thấp chủ yếu do đi thừa: 73 % quãng đường của 23 tập thành công | trước khi vào T 51 %, trong T 28 %, sau điểm gần nhất 20 %; trần SPL bỏ phần trước-T +0,27 | `L3-spl-breakdown.md` → `runs/objectnav/l3-nsadj-dev40/SPL_BREAKDOWN.txt` |
| Robot biết phòng trung chuyển sai loại (ảnh) nhưng vẫn quét | pT trung vị 0,02 ở phòng khác loại; NS ra R chỉ 37 %; thừa sau khi đã R 87 m | `L3-spl-breakdown.md` → `TRANSIT_ROOM_DIAG.txt` |
| "Rời phòng" một bước không đủ | runtime −1…−3 % regret; rời hoàn hảo −18…−30 % | `L3-spl-breakdown.md` → `TRANSIT_REPLAY.txt` |
| Trần lập kế hoạch bố cục nhiều bước (LSP) | so với nsadj thật: KB+diện tích −26 %, + nhìn qua cửa −32 %, oracle −42 % (29 tập); Spearman mô hình 0,74 | `L3-layout-plan.md` §9 → `runs/objectnav/l3-layout/L1_CEILING.txt` |
| Trích lối thông / nhánh ở runtime làm được | BN+RC precision 0,853, recall 0,829, độ thuần 0,892 (sau một lần sửa thước đo) | `L3-layout-plan.md` §9 → `L2_BRANCHES_FIX.txt` |
| Ước lượng P_S zero-shot gần ngẫu nhiên | AUC 0,545–0,622 (5 nguồn, khoảng 95 % theo tập), top-1 0,41–0,65 vs ngẫu nhiên 0,46 | `L3-layout-negative-result.md`, `L3-layout-directions.md` → `L3_PS*.txt`, `L3_PS_BOOTSTRAP.txt`, `H2_PEEK.txt`, `H3_VLM.txt` |
| Mức P_S cần thiết | hòa AUC ≈ 0,72 (nội suy; lưới 0,75); −15 % ở 0,85; −21 % ở 0,90 | `L3-layout-directions.md` → `H1_SENSITIVITY.txt`; hình `figures/fig_layout_ps_*` |
| Ngó qua cửa là tín hiệu tốt nhất nhưng chưa đủ | AUC 0,622 [0,549; 0,707], top-1 0,645 [0,537; 0,772]; vật sau cửa 520/650 nhánh; chi phí 3,2 m/nhánh | `L3-layout-directions.md` → `H2_PEEK.txt` |
| VLM 2B trên crop không đủ | AUC 0,602; unknown 37 %; đúng 45 % khi trả lời | `L3-layout-directions.md` → `H3_VLM.txt`, `H3_VLM_ANSWERS.jsonl` |
| Trong phòng đích: cổng in_room là nguồn thừa lớn nhất | after_reject 99 m (45 % phần thừa trong T + sau điểm gần nhất, 5 tập), trần +0,030; 13/34 lần cổng chặn là chính vật đích | `L3-in-target-waste.md` → `IN_TARGET_WASTE.txt` |
| So với PlaNaVid (baseline L3) | nsadj 23/40, SPL 0,198; PlaNaVid-3B 25/40, 0,370; oracle nsadj 34/40; đường đi dài 1,6–2,4× | `L3-vs-planavid-dev40.md` |
Giới hạn chung cần nêu trong paper: dev40 (6 scene) đã tinh chỉnh, test205 chưa chạm; quyết định trong một tập không độc lập (dùng
bootstrap theo tập); bản đồ replay depth thưa; mô phỏng vĩ mô biết topo GT (lạc quan); sự cố crop lần đầu đã loại (journal 03/12 tối).

## 04/12/2026 (khuya) — Cổng in_room giữ nhầm vật đích: thiết kế "thu thêm bằng chứng" + đo offline (người dùng: "Thiết kế + đo offline")
- **Quy trình:** đo A và A2 là mô tả, chạy trước khi ghi mục này, không áp cổng nào (ghi rõ để không nhầm là kiểm định). Bước B (render
  nhìn quanh tại chỗ, có cổng ≥ 7/13 vật đích → A và ≤ 2/21 chặn đúng → A) **không chạy** vì A/A2 bác bỏ giả thuyết.
- **A** (`inroom_hold_followup.py`, exit 0, `INROOM_HOLD_A.txt`): 40 ứng viên bị giữ; vật đích 13: được chấp nhận về sau **0**, P(phòng)
  sau đó ≥ 0,5: 0, 0,1–0,5: 3, < 0,1: 10. Khác instance 10 (0 chấp nhận), sai lớp 12 (1). ⇒ thêm bằng chứng cùng loại không lật quyết định.
- **A2** (`inroom_contamination.py`, exit 0, `INROOM_HOLD_A2.txt`): vật phản bác của 13 lần chặn vật đích: 36/48 (75 %) cùng phòng GT,
  2 (4 %) phòng khác, 10 chưa gán ⇒ bác bỏ "lẫn từ phòng bên cạnh". Nguyên nhân: nhãn phòng câu lệnh khác chức năng nhìn thấy (Hall có
  sofa/bàn trà/lò sưởi; Office có giường; Dining room mở có giường, đảo bếp; region GT có cả bồn cầu).
- Tài liệu: `docs/objectnav/L3-inroom-hold-study.md`. Hướng đề xuất (chưa code, chờ người dùng): (1) quyết định so sánh (STOP ở ứng viên
  đúng lớp có P(phòng) cao nhất khi lân cận đã khám phá đủ) thay ngưỡng tuyệt đối; (2) mô hình phòng đa chức năng (Bernoulli mỗi chức năng,
  L3-plan R1). Cả hai cần kiểm ngoài dev40.
- Tra cứu paper (bổ sung bảng 03/12): "Cổng phòng đúng chức năng nhưng nhãn câu lệnh mơ hồ" — 13/34 lần chặn là vật đích; 0/13 được
  lật bởi bằng chứng sau đó; 75 % vật phản bác cùng phòng GT → `L3-inroom-hold-study.md`, `INROOM_HOLD_A{,2}.txt`.

## 03/12/2026 (khuya) — Hệ thống end-to-end chung (người dùng: "ta đang tìm một giải pháp để có một end-end tốt nhất"; "Có, lên kế hoạch")
- Đổi nguyên tắc: một hệ thống (một code, một config, `--policy find`) cho L1/L2/L3; module được giữ khi đạt cổng ở cấp nó nhắm tới
  **và** không làm xấu các cấp khác trong lượt chạy chung. Kế hoạch: `docs/objectnav/unified-e2e-plan.md` (U0–U6, cổng ở §4).
- Kiểm config 03/12: L2 v2g (worktree l3) trùng hệt find-v5; L3 noun = v2g + `find.scope` + `find.noun_attr`; L1 lns = nền B3 v5 + `label_ns`,
  không có `clip_verify`/`find`; cùng detector profile. U dự kiến = `find-l3b-nsadj-noun-v1` + `label_ns` (+ 26l nếu đạt).
- L2 test840 cũ (v2g, worktree find-v5) dừng ở 394/840. Chờ người dùng: mở lại L2 để kiểm, ngân sách held-out, 26l cho L2/L3.
- Sửa kế hoạch (người dùng hỏi "tưởng L1 → L2 → L3 chồng lên nhau"): đúng, các cấp chồng lên nhau (B3 v5 → v2g → nsadj → noun). B3 v5 có
  `clip_verify`; L1 lns **thay** clip_verify bằng label_ns (02/12, sau khi L2/L3 tách) ⇒ U = nsadj-noun với label_ns thay clip_verify
  (= `find-l3b-lns-v1` + noun_attr), không phải cộng cả hai. Đã sửa `unified-e2e-plan.md` §1–§2.

## 04/12/2026 — "Quay nhìn thay vì đi" (spin khi vào phòng mới) — **đăng ký trước proxy offline** (người dùng: "Quay nhìn thay đi")
- Ý tưởng: SPL chỉ tính quãng đường; quay 360° (12 bước, 0 m) khi vừa vào một phòng HOV-SG mới sẽ thấy các góc chưa thấy, thay vì đi
  vào từng góc. Hiện chỉ quay lúc đầu tập.
- Proxy (`tools/objectnav/l3/spin_proxy.py`, replay `l3-nsadj-dev40` bằng Ctx của explore_replay, bản đồ 0,1 m, evaluator-only):
  sự kiện **vào phòng mới** = room_of(rooms, robot, 0,5) đổi sang một id ≠ 0 chưa từng đứng trước đó (runtime quan sát được).
  Tại điểm vào: V = ô thấy được bằng tia 360° (1°) trong 5 m (max_range của bản đồ), dừng ở ô vật cản, unknown không chặn (lạc quan).
  Mỗi bước sau đó cho tới sự kiện vào phòng kế tiếp: ô explored mới thêm; bước "tiết lộ" nếu ≥ 1 ô mới; gom các bước liên tiếp thành
  chuyến kết thúc ở một bước tiết lộ; chuyến **tránh được** nếu ≥ 80 % ô mới của bước tiết lộ cuối thuộc V và trạng thái là EXPLORE.
  Báo: quãng đường tránh được (tập thành công / thất bại), theo pha (trước khi vào T / trong T), trần SPL (L − tránh được, không
  mô phỏng lại), số lần vào phòng và số bước quay thêm (12 / lần), số tập thành công sẽ vượt 500 bước nếu cộng bước quay.
- **Tiêu chí lọc (đi tiếp sang thiết kế + sim):** trần SPL tập thành công ≥ +0,03 **và** số tập thành công vượt 500 bước ≤ 1. Ghi trước:
  proxy chỉ để lọc; RoomAdj8 cho thấy proxy offline có thể đánh giá thấp lợi ích tích lũy.
- **Kết quả proxy "quay nhìn"** (`spin_proxy.py`, exit 0, `SPIN_PROXY.txt`): tránh được 18,8 m / 626,9 m (3 %) trên 23 tập thành công
  (trước T 12,3, trong T 3,5, sau điểm gần nhất 3,0); thất bại 28,3 m (3 %); 65 + 82 lần vào phòng; 0 tập thành công vượt 500 bước;
  trần SPL 0,348 → 0,357 (+0,009) ⇒ **TRƯỢT tiêu chí lọc** (+0,03). Kiểm độ bền mô tả (ngưỡng 50 %, bản tạm đã xóa, kết quả
  `SPIN_PROXY_F05.txt`): 33,5 m (5 %), +0,015 — kết luận không đổi. Diễn giải: robot đi tới chỗ > 5 m hoặc bị che, không phải chỗ một
  vòng quay từ cửa thấy được. Giới hạn: không đo hiệu ứng tích lũy lên value map. Ghi trong `L3-spl-breakdown.md`.
  Tra cứu paper: "Quay 360° khi vào phòng chỉ thay được 3–5 % quãng đường (SPL +0,009 / +0,015)" → `SPIN_PROXY*.txt`.

## 04/12/2026 — "Cam kết frontier" — **đăng ký trước proxy offline** (người dùng: "Đo cam kết")
- Log không ghi frontier đích từng bước ⇒ proxy theo chuyển động (`tools/objectnav/l3/commit_proxy.py`, replay `l3-nsadj-dev40` để có
  diện tích explored từng bước, evaluator-only): **chuyến vòng** = đoạn [t, u] mà robot ở trạng thái EXPLORE suốt đoạn, đi ≥ 2 m, và tại u
  quay về cách vị trí t < 0,5 m, với 6 < u − t ≤ 60; chọn tham lam các chuyến dài nhất không chồng nhau. Chuyến **vô ích** nếu diện tích
  explored mới trong [t, u] < 1,0 m² (đi rồi quay lại mà gần như không thấy gì mới) — loại lãng phí mà cam kết / trễ quyết định nhắm tới.
  Báo: quãng đường chuyến vô ích (thành công / thất bại, theo pha), số chuyến, trần SPL (L − quãng chuyến vô ích), và phân bố diện tích
  mới của mọi chuyến vòng.
- **Tiêu chí lọc:** trần SPL tập thành công ≥ +0,03. Proxy chỉ để lọc (có thể đánh giá thấp lợi ích tích lũy).
- **Kết quả proxy "cam kết"** (`commit_proxy.py`, exit 0, `COMMIT_PROXY.txt`): thành công: 30 chuyến vòng 173,4 m (28 %), vô ích 3 chuyến
  13,0 m (2 %); thất bại: 59 chuyến 365,8 m (42 %), vô ích 9 chuyến 50,1 m (6 %); diện tích mới mỗi chuyến trung vị 6,9 m². Trần SPL bỏ
  chuyến vô ích +0,003 ⇒ **TRƯỢT** (+0,03); bỏ mọi chuyến vòng +0,099 nhưng đó là thăm dò ngõ cụt (có thấy thêm), cần đoán trước ngõ rỗng
  = cùng nút thắt cảm nhận P_S. Tổng kết các hướng hành vi trong `L3-spl-breakdown.md` (cuối file).
  Tra cứu paper: "Đi thừa không do hành vi (do dự 2 %, quay nhìn 3–5 %) mà do thăm dò ngõ cụt (28 %) và chọn nhánh — đều cần đoán vùng
  chưa thấy" → `COMMIT_PROXY.txt`, `SPIN_PROXY.txt`, `L3-spl-breakdown.md`.

## 04/12/2026 — Hiểu phòng theo câu lệnh (grounding tên phòng mở) — **đăng ký trước phép thử offline** (người dùng: "Hiểu phòng theo câu lệnh")
- Câu hỏi: chấm trực tiếp "khu này **có thể gọi là** <tên phòng trong câu lệnh>" (đa nhãn, không ép 1/8 loại) có tách đúng/sai phòng
  tốt hơn cổng hiện tại không? Bối cảnh: 13/34 lần cổng chặn là vật đích (`L3-inroom-hold-study.md`); test205 còn có tên ngoài KB
  (Rec room 13, Walk-in closet, Storage room, Tie: …).
- Dữ liệu: mọi lần kiểm in_room đã log của `l3-nsadj-dev40` (như `inroom_replay.py`); nhãn dương = loại phòng của region GT chứa ứng
  viên giao với loại của câu lệnh (evaluator-only). View = ≤ 10 view gần nhất (tính tới bước kiểm) nhìn về ứng viên (±40°, ≤ 4 m), embedding
  cả khung đã có (`runs/objectnav/l3-rerender/l3-nsadj-dev40`). Text: SigLIP2 (cùng model) mã hóa offline, `tools/objectnav/l3/export_room_name_texts.py`.
- Biến thể (chốt trước, không chỉnh): **G0** = P của cổng đã log (max theo loại của câu lệnh); **S_sig** = trung bình theo view và theo 3
  khuôn mẫu ("a photo of a {}.", "a {}.", "the inside of a {}.") của sigmoid(scale·cos + bias) SigLIP với **tên phòng câu lệnh** (Tie:
  max theo các phần), không có tập đối chứng; **S_soft** = softmax(100·cos) trên {8 prompt KB + prompt tên câu lệnh}, lấy P(tên câu lệnh);
  **S_comb** = trung bình hạng phần trăm của G0 và S_sig.
- **Cổng (đi tiếp sang thiết kế + sim):** biến thể tốt nhất trong {S_sig, S_comb} có AUC trên mọi lần kiểm ≥ AUC(G0) + 0,05 **và** AUC ≥ 0,70
  trên tập 34 lần chặn (13 vật đích vs 21 chặn đúng). Mô tả kèm: tại cùng số lần chấp nhận sai phòng như G0, số lần chấp nhận đúng phòng.
- **Kết quả grounding tên phòng mở** (export text exit 0: 10 tên, 38 text, scale 112,669, bias −16,772; chấm exit 0,
  `ROOM_NAME_GROUNDING.txt`): 48 lần kiểm (27 đúng / 21 sai phòng), 24/34 lần chặn khớp. AUC mọi lần kiểm: G0 **0,787**, S_sig 0,686,
  S_soft 0,668, S_comb 0,727; AUC lần chặn: 0,420 / 0,227 / 0,227 / 0,286 ⇒ **TRƯỢT** (cần ≥ G0 + 0,05 và ≥ 0,70). Hall: S_sig 0,09
  (ảnh của "Hall" trông như phòng khách) ⇒ tên phòng mơ hồ không cứu được bằng grounding ảnh mở; nếu có, phải từ vai trò trong bố cục.
  Kiểm nhanh bậc region Hall trên đồ thị GT: không rõ (đồ thị thưa, không kết luận). Ghi `L3-inroom-hold-study.md` §7.
  Tra cứu paper: "Tên phòng trong LangMap không dựa trên ngoại hình: SigLIP mở AUC 0,686 < cổng đóng 0,787; Hall 0,09" → `ROOM_NAME_GROUNDING.txt`.

## 04/12/2026 — "Ngữ pháp ngôi nhà": hình học lối thông để đoán nhánh — **đăng ký trước** (người dùng: "Thử ngữ pháp nhà")
- Mới so với trước: hình học trước đây chỉ dùng để phân loại phòng đang đứng (luật G của v3; HL1 hành lang trượt 02/12); chưa từng dùng
  để đoán **phía sau lối thông**. Cùng 314 quyết định / 650 nhánh / nhãn của L3 (`L3_PS.jsonl`), ghép theo (tập, bước, nhánh).
- Đặc trưng runtime (`tools/objectnav/l3/layout_grammar.py`, replay như layout_ps, không GT): độ rộng lối thông w = 2 × khoảng cách tới
  ô vật cản tại điểm lối thông; phòng hiện tại dạng hành lang = room_shape HOV-SG có elong ≥ 2 và bề ngang ≤ 1,6 m; độ mở phía sau =
  tỉ lệ ô unknown trong đĩa 2 m tâm cách lối thông 1,5 m theo hướng robot → lối thông.
- **Luật a priori (viết trước, không chỉnh):** loại "riêng tư" {bedroom, bathroom, utility, office}: +1 nếu w ≤ 1,1 m (cửa), +1 nếu phòng
  hiện tại dạng hành lang (cửa mở ra từ hành lang). Loại "chung" {living_room, dining_room, kitchen}: +1 nếu w > 1,1 m (lối mở rộng),
  +1 nếu độ mở phía sau ≥ 0,5. hallway: 0 (trung tính). Câu lệnh nhiều loại: max. Điểm ngữ pháp g_b ∈ {0, 1, 2}; phá hòa bằng −khoảng cách
  ×1e-3.
- Báo: AUC gộp và top-1 trên quyết định nhãn lẫn của g; AUC từng đặc trưng theo nhóm loại; kết hợp với ngó qua cửa (H2 `P_alt`) bằng
  trung bình hạng phần trăm; bootstrap theo tập.
- **Cổng:** g một mình AUC ≥ 0,60 (tín hiệu độc lập có nghĩa) **và** g + ngó AUC ≥ **0,72** (mức hòa nsadj theo H1) ⇒ mới đề xuất đi tiếp.
- **Kết quả ngữ pháp ngôi nhà** (`layout_ps.py` thêm trường `gram`, chạy lại exit 0, số L3 y hệt → `L3_PS_GRAMMAR.jsonl`;
  `layout_grammar.py` exit 0, `GRAMMAR.txt`): g AUC **0,510** [0,441; 0,576], top-1 0,463; g + ngó 0,583; ngó 0,622 ⇒ **TRƯỢT**
  (≥ 0,60 và ≥ 0,72). Đặc trưng: cửa hẹp 0,50/0,53, hành lang 0,52/0,48 (bật chỉ 3 %), độ mở phía sau 0,64/0,65 (chung, không theo loại);
  độ rộng trải 0,60–1,34 m. Ghi chú: tên công cụ trong đăng ký là `layout_grammar.py` cho cả trích đặc trưng; thực tế đặc trưng tính trong
  `layout_ps.py`, `layout_grammar.py` chỉ chấm. Lần thử đo lẫn luật và chất lượng trích đặc trưng (bản đồ thưa, HOV-SG hiếm tách hành lang).
  Ghi `L3-layout-directions.md` (bổ sung 04/12). Tra cứu paper: "Luật ngữ pháp nhà trên bản đồ runtime không có tín hiệu (AUC 0,51)".
