# L2 (instance / relational navigation): tổng kết và bàn giao sang L3

Ngày chốt: **29/11/2026**. Đọc file này đầu tiên khi mở phiên L3.

Chi tiết từng bước nằm ở [journal/L2-instance-relational.md](journal/L2-instance-relational.md); đối chiếu paper ở [l2-related-work.md](l2-related-work.md); định hướng chung L1–L4 ở [neuro-symbolic-direction.md](neuro-symbolic-direction.md).

**Quyết định 29/11 (người dùng):**
- **L2 khóa ở v2g.** Không tinh chỉnh thêm L2 trên InstanceNav.
- `anchor_explore` (v2ga) bị bỏ. dev160 của nó dừng ở 8/160 tập, không chạy tiếp.
- Bước tiếp: chạy v2g trên test840 để có đủ 1000 tập, rồi chuyển sang L3.

---

## 1. Chạy báo cáo val1000 (resume được, tắt máy thoải mái)

```bash
cd /home/kiettran05/Desktop/test_Room_segmentation/NeuSymNav/.runtime/worktrees/find-v5 && bash tools/objectnav/instance/l2_v2g_val1000.sh
```

Thêm baseline naive (NS tắt) trên test840. Phần này cần để so NS bật/tắt trên scene chưa tinh chỉnh, nhưng tốn gấp đôi thời gian:

```bash
cd /home/kiettran05/Desktop/test_Room_segmentation/NeuSymNav/.runtime/worktrees/find-v5 && NSNAV_WITH_NAIVE=1 bash tools/objectnav/instance/l2_v2g_val1000.sh
```

Script [l2_v2g_val1000.sh](../../.runtime/worktrees/find-v5/tools/objectnav/instance/l2_v2g_val1000.sh) chạy lần lượt các bước sau, bước nào đã xong thì bỏ qua:

| Bước | Việc | Ước lượng |
|---|---|---|
| 0 | **Freeze**: sha256 của 240 file code/config/data, đã ghi ngày 29/11 (`runs/objectnav/l2-v2g-val1000.freeze.sha256`). Mỗi lần chạy lại phải khớp, không khớp thì dừng | tức thì |
| 1 | **Cổng tương đương**: v2g chạy từ worktree find-v5 trên smoke12 phải trùng 12/12 quỹ đạo của dev160 v2g, vốn chạy từ find-attr/find-v3 (`l1_gate.py`). Trượt thì dừng | khoảng 40 phút |
| 2 | v2g trên test840 → `runs/objectnav/iin-find-v2g-test840` | **khoảng 44–82 giờ** (190–350 s/tập) |
| 3 | Ghép dev160 với test840 → `runs/objectnav/iin-find-v2g-val1000/REPORT.txt`: SR/SPL ở 0,1 / 0,25 / 1 m cho dev160, test840 và val1000, kèm số tập hết 500 bước mà không STOP | vài phút |
| 4 | (tùy chọn) naive trên test840, val1000 của naive, rồi so cặp `l2_compare` | thêm 44–82 giờ |

- **Resume:** tắt máy lúc nào cũng được. Chạy lại đúng lệnh trên thì tập đã xong được bỏ qua, chỉ tập đang dở bị chạy lại.
- **Log:** `runs/objectnav/l2-v2g-val1000.log` trong worktree find-v5.
- **Đừng sửa worktree find-v5** khi báo cáo chưa xong; freeze sẽ chặn. Làm L3 ở worktree hoặc nhánh khác.
- **Ghi chú khi báo cáo:**
  - phần dev160 là **số ghép** (v2 dev160, thay 22 tập bằng v2g). Sim tất định, 5/5 tập kiểm tra trùng hệt;
  - ngân sách là **500 bước**, trong khi chuẩn 1 m của UniGoal/Context-Nav cho 1000 bước. Chỉ những tập hết 500 bước mới có thể đổi kết quả nếu chạy 1000 bước.
- Đã chạy thử khô phần chấm điểm (tái tạo đúng naive dev160: 0,231 / 0,287), `l2_compare` và `l1_gate` (bắt đúng 1 tập khác biệt khi đưa vào run v2ga). Script chưa chạy thật lần nào.

---

## 2. L2 là gì, đã làm trên benchmark nào
- **Mục tiêu:** "Find the red chair next to the bed". Grounding thuộc tính cộng quan hệ để chọn đúng **instance** giữa nhiều vật cùng loại.
- **Benchmark chính:** InstanceNav text-goal (PSL, ECCV 2024): HM3D val, 1000 tập, 795 instance, 36 scene, 6 loại (trùng L1). Mô tả do CogVLM sinh từ ảnh của vật, chia phần intrinsic (màu, chất liệu) và extrinsic (vật xung quanh).
- **Split:**

  | Split | Số tập | Ghi chú |
  |---|---|---|
  | `iin_text-val-dev.json` | 160 | 6 scene DEV của ObjectNav, nơi v5 đã tinh chỉnh; mọi lựa chọn L2 làm trên đây |
  | `iin_text-val-test.json` | 840 | chỉ để báo cáo |
  | `iin_text-val-smoke.json` | 12 | lấy từ dev |
  | `iin_text-val-test180.json` | 180 | mẫu từ test, seed 20261127 |

- **Protocol:** paper mode (như VLFM/ApexNav): agent 0,88 m, quay 30°, 500 bước, detector chạy đồng bộ. Chấm ở 0,1 m (chuẩn PSL) và 1 m.
- **Nền L1:** B3 v5 (tag `b3v5-best-20261125`, d1592f7), val1000 ObjectNav SR 0,649 / SPL 0,257.

---

## 3. Kiến trúc đã xây (skill `find`)
Code ở worktree `.runtime/worktrees/find-v5` (nhánh `kiet/find-v5` từ `eb82aea`), **chưa commit**. Đây là trạng thái gộp mới nhất; các worktree find-skill, find-attr, find-v3, find-v4 là các mốc cũ hơn.

| File | Vai trò |
|---|---|
| `src/neusymnav/objectnav/skill/spec.py` | `TargetSpec` (category, relations, attributes, text), `Relation` (hiện chỉ có `near`), `FindResult` (found / exhausted / budget) |
| `skill/text_parse.py` | parser theo luật: anchor = nhãn taxonomy trong phần extrinsic → `near(anchor, 0,5 m)`; họ nhãn (table ⊃ desk…) |
| `skill/scene_objects.py` | **mỗi vật một owner**: loại đích thuộc `CandidateMemory` (`g<cid>`), nhãn khác thuộc `ContextObjects` (`c<n>`, có hộp 3D và tầng); `SceneView` đọc cả hai |
| `skill/predicates.py` | `NearPredicate` → accept / reject / pending |
| `skill/profile.py` | `CategoryProfile`: thiết lập theo loại vật của B3 v5, đọc từ config |
| `skill/find.py` | `FindPolicy(PaperB3Policy)`: điểm mềm (số quan hệ thỏa); hoãn ứng viên khớp một phần rồi xét lại (revival); pha settle (từ bước 300 hoặc khi hết frontier) chọn theo `k + w·z(sim thuộc tính)`; level guard; các khóa đã bỏ (`full_rank`, `explore_text`, `anchor_explore`) vẫn còn trong code, mặc định tắt |
| `src/neusymnav/objectnav/instance_episodes.py`, `episodes.py` | loader InstanceNav (`--set iin_text`) |
| `tools/objectnav/instance/` | `l2_compare.py` (so cặp, phân loại kết cục L2), `gated_subset.py` (chạy tập con có cổng rồi ghép), các nghiên cứu oracle (`anchor_study`, `attribute_study`, `relation_study`, `anchor_explore_study`, `vlm_pair_study`), `hm3d_instances.py` (hộp GT), `export_instance_texts.py`, `l2_v2g_val1000.sh` |
| `tools/objectnav/skill/l1_gate.py` | cổng tái tạo quỹ đạo |
| `configs/objectnav/find-iin-v2g.json` | **config L2 đã khóa** = B3 v5 + `find {parse iin_text, near_m 0.5, settle_step 300, attr {SigLIP texts, weight 1.0}, level_guard_m 0.3}` |
| `local-assets/models/b3/siglip2-base-patch16-224/instance_texts/iin_text-val.npz` | embedding text intrinsic (xuất offline, khóa theo sha256 của text) |

- **Cổng L1:** `find` với spec trơn tái tạo đúng B3 v5. Trên smoke12, quỹ đạo trùng 12/12 (runtime-validated); chưa chạy DEV60 đầy đủ.
- **Test:** 97 test qua trên 11 file (find_skill, b3, paper, paper_b0, b1_ctx, b1_plant, b1_vlm, gated_subset, l2_compare, instance_episodes, episodes).

---

## 4. Kết quả L2 (dev160, so cặp, sim tất định)

| Phiên bản | Thay đổi | SR@0,1 m | SR@1 m | SPL@0,1 m | Nhầm instance | Quyết định |
|---|---|---|---|---|---|---|
| naive | B3 v5, bỏ qua text | 37 (0,231) | 46 (0,288) | 0,101 | 86 | mốc dưới |
| v1 | `near` 0,5 m, điểm mềm, hoãn/revival, settle 300 | 44 | 57 | 0,078 | 61 | giữ |
| v2 | + thuộc tính SigLIP khi settle | 46 | 58 | 0,080 | 61 | giữ |
| **v2g** | + level guard 0,3 m (số ghép) | **47 (0,294)** | **60 (0,375)** | 0,081 (SPL@1 m 0,100) | 65 | **KHÓA** |
| v2gs400 | settle_step 400 | 44 | 55 | 0,077 | 59 | bỏ (net −3) |
| v2gr | full_rank khi khớp đủ | 46 | 60 | — | 65 | bỏ (net −1) |
| v2gt | explore_text 0,5 (mô tả vào value map) | 42 | 57 | 0,077 | 65 | bỏ (net −5) |
| v2ga | anchor_explore (thưởng frontier gần anchor) | smoke12: không đổi tập nào | — | — | — | bỏ (chỉ đổi lựa chọn frontier 2/333 lần) |

- **v2g so với naive:** SR@0,1 m net +10 (thắng 18, thua 8, p 0,075); **SR@1 m net +14 (thắng 22, thua 8, p 0,016)**.
- **Kết cục của v2g:** ok 47, near_ok 13, nhầm instance 65, dừng chỗ khác 13, đi qua đích 9, không tới 13.
- **Ước lượng cho scene chưa tinh chỉnh** (chưa chứng minh): cân lại theo phân bố test840 (loại vật × số instance) cho 27,5 % ở 0,1 m và 35,7 % ở 1 m. Ở L1, v5 trên scene đã tinh chỉnh cao hơn khoảng 3 điểm so với scene mới.
- **Ablation phụ:** bỏ `context_prior` trên holdout180 L1 thì trung tính (114 = 114), vẫn giữ.

### Các nghiên cứu oracle (EVALUATOR-ONLY, hộp GT; frame hộp đã sửa 29/11)
P(chọn đúng instance), DEV / TEST:

| Phép đo | Kết quả |
|---|---|
| naive 1/n | 0,159–0,174 / 0,165–0,168 |
| Đếm anchor ở 0,5 m | 0,311 / 0,309 (veto cứng chỉ giữ vật đích ở 26–30 % số goal, nên dùng điểm mềm) |
| Thuộc tính SigLIP | 0,357 / 0,316 |
| Đếm anchor + 1·z(thuộc tính) | 0,393 / 0,359 |
| Quan hệ có kiểu (on/above/below), theo hướng theo điểm nhìn, cùng region | **không hơn** đếm anchor (V0 0,291 / 0,296; tốt nhất trong V2–V4 là 0,246 / 0,265). Cổng đặt trước **trượt** |
| VLM Qwen3-VL-2B so cặp (logprob) | 0,73 so với SigLIP 0,71, không đạt +0,10. Khi độ tin ≥ 0,7 thì đúng khoảng 90 %, nhưng chưa kiểm trên tập mới |
| Anchor-guided exploration (offline trên v2g) | 43 % tập "vật đích chưa từng là ứng viên" có anchor trong 2 m quanh đích, nhưng chỉ khoảng 6 % số anchor thấy được nằm gần đích. Trần 5–13 tập |

### Đặt cạnh paper (chưa so trực tiếp được)
InstanceNav, 1 m / 1000 bước, đủ 1000 tập:
- Context-Nav 26,2 / 9,1
- PSL chạy lại 26,0 / 10,2
- UniGoal 20,2 / 11,4
- GOAT 17,0 / 8,8
- VLFM 14,9 / 9,3

Ở 0,25 m / 500 bước: Context-Nav 21,2 / 7,9; PSL 18,0 / 7,2.

v2g trên dev160 ở 1 m / 500 bước là 37,5 / 10,0. Chưa so được vì dev160 là scene đã tinh chỉnh, chỉ có 160 tập, số ghép, và ngân sách 500 bước. Báo cáo val1000 ở mục 1 sẽ trả lời câu này.

---

## 5. Đã đạt được gì
1. **Một skill `find` neuro-symbolic** dùng lại được cho L1 đến L4: spec có cấu trúc, mỗi vật một owner, predicate cho kết quả có dấu vết, điểm mềm, hoãn và xét lại ứng viên, pha settle. Với spec trơn thì đúng là B3 v5 (cổng L1 qua trên smoke12).
2. **Chuỗi ablation NS** trên cùng skill:
   - nhầm instance giảm từ 86 xuống 65 (−24 %);
   - SR@1 m +14 tập so với naive (p 0,016);
   - SR@0,1 m +10 (p 0,075, chưa có ý nghĩa thống kê).
3. **Bằng chứng có kiểm soát về cái gì giúp, cái gì không:**
   - điểm mềm tốt hơn veto cứng;
   - thuộc tính giúp nhiều hơn quan hệ;
   - quan hệ tinh (on, left…) không giúp trên InstanceNav;
   - năm hướng thử thêm đều bỏ, có luật đặt trước và lý do ghi lại.
4. **Hạ tầng đánh giá:**
   - so cặp có McNemar, phân loại kết cục L2;
   - chạy tập con có cổng rồi ghép (tiết kiệm khoảng 5 lần thời gian sim);
   - các nghiên cứu oracle với hộp GT;
   - script báo cáo resume được, có freeze.
5. **Chạy hoàn toàn trên CPU/iGPU** (SigLIP2 OpenVINO, YOLOE). Các paper so sánh dùng A100/4090 với VLM 7B và LLM 20B / GPT-4o.

## 6. Vấn đề còn mở của L2 (không chặn L3)

| Vấn đề | Trạng thái |
|---|---|
| Chưa có số trên scene chưa tinh chỉnh | script val1000 đã sẵn (mục 1); naive test840 là tùy chọn |
| SR@0,1 m chưa có ý nghĩa thống kê (p 0,075) | chờ val1000 |
| SPL giảm so với naive (0,101 → 0,081 @0,1 m) vì đi thêm để kiểm anchor | chưa xử lý; ở L3 sẽ nặng hơn vì sai số cộng dồn qua các bước |
| Nhầm instance vẫn 65/160. Ở v1: 32/61 vật đích **chưa từng là ứng viên** (nút thắt là khám phá); 27 có trong pool nhưng thua (anchor không được detect); 12 khớp đủ nhưng sai vật; 11 mô tả không có anchor | các hướng xếp hạng đã cạn; khám phá thì anchor_explore không tác động |
| Detector cố định 59 lớp: anchor ngoài taxonomy, dresser không được detect; 137/795 goal không có anchor | cần detector từ vựng mở (cũng cần cho CoIN-Bench) |
| Bản đồ một lưới mỗi tầng, không lập đường đi qua tầng; level guard chỉ tránh được lỗi | **quan trọng cho L3** |
| Parser theo luật, chưa đo độ đúng bằng nhãn tay; chỉ có quan hệ `near` | L3 cần parser lệnh nhiều bước (chưa chọn giữa LLM và grammar) |
| VLM chỉ có bản 2B; VLM lớn hơn cần duyệt tải và chạy CPU rất chậm | để mở |
| CoIN-Bench chưa chạy | cần từ vựng mở |
| InstanceNav **không đo được** suy luận không gian (mô tả là chú thích ảnh, không viết để phân biệt instance) | để chứng minh suy luận không gian, cần **probe L2-spatial tự sinh từ GT** (§7) |
| Code chưa commit, rải trên 5 worktree | chờ lệnh của người dùng (quy tắc: không commit trước khi được bảo) |
| `anchor_explore` dev160 dừng ở 8/160 | bỏ, không chạy tiếp |
| Lỗi frame của hộp GT (`hm3d_instances.py`, z-up đọc như y-up) | **đã sửa** 29/11; chỉ ảnh hưởng số oracle; kết luận cũ vẫn đúng |

## 7. Những gì L3 lấy từ L1 và L2

L3 = lệnh tuần tự nhiều bước ("Go to the kitchen, then find the sofa in the living room"): tách lệnh thành chương trình, chạy từng bước, giữ bộ nhớ qua các bước, STOP chỉ kết thúc bước con.

**Dùng lại được:**
- `find(spec) → FindResult`, `TargetSpec`, `SceneView` (mỗi vật một owner), predicate có dấu vết, điểm mềm, hoãn/revival, settle, level guard;
- `l2_compare` / `gated_subset` / mô hình nghiên cứu oracle với luật đặt trước;
- 3DSG nhẹ của B4 (`src/neusymnav/objectnav/paper/b4/`): phòng HOV-SG incremental (13 ms, ID ổn định 98 %), lớp vật 59 nhãn, niềm tin loại phòng (SigLIP + KB vật–phòng), cạnh kề. B4 v1–v4 không giúp L1 (−3…−6), nhưng ở L3 thì cần.

**Phải làm mới:**
- `scope` và predicate `in_room` / `same_room`;
- `FindResult` trả về executor mà không kết thúc episode;
- tách phần reset: phần giữ lại (bản đồ, vật, phòng) và phần reset theo bước (value map, máy trạng thái);
- skill `goto(region)`;
- parser lệnh và executor;
- runner cho episode nhiều bước;
- **gộp `ContextObjects` với `ObjectLayer` của B4** về một owner (invariant);
- xử lý nhiều tầng.

**Benchmark, cần quyết định:**
- GOAT-Bench: chuỗi mục tiêu là vật, từ vựng mở, không có bước theo phòng;
- probe tự sinh từ GT HM3D: có region nhưng **không có nhãn loại phòng**, phải suy từ vật rồi kiểm tay, hoặc dùng MP3D (chưa tải);
- dùng chung một bộ sinh cho L2-spatial / L3 / L4.

**Quyết định đang chờ người dùng:**
1. Benchmark L3 (GOAT, tự sinh, hay kết hợp).
2. Parser: grammar hay LLM.
3. Nhãn phòng: suy từ vật + kiểm tay, hay bản đầu chỉ dùng chuỗi mục tiêu là vật.
4. Duyệt spec benchmark L2-spatial / L3 trước khi code.
5. Tải dữ liệu nào (GOAT-Bench val, MP3D).

## 8. Quy tắc làm việc mang sang phiên sau
- Mỗi thay đổi: so cặp với mốc, luật giữ/bỏ đặt trước khi xem số, ghi journal (lệnh, exit code, artifact, phần chưa chứng minh).
- Một sim mỗi lúc. Run dài thì chạy nền hoặc để người dùng chạy, và phải resume được.
- Semantic GT chỉ dùng cho evaluator offline; graph bắt đầu rỗng mỗi episode.
- Không commit hay mở PR khi người dùng chưa ra lệnh; không thêm co-author Claude.
