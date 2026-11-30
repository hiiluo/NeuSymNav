# L3 (lệnh tuần tự nhiều bước): khảo sát, khả thi và kế hoạch

Ngày: **29/11/2026**. Trạng thái: **chỉ có kế hoạch**. Chưa code, chưa chạy sim cho L3.

**Cập nhật 29/11 chiều** (chi tiết ở [journal/L3-sequential.md](journal/L3-sequential.md)):
- Đã tải LangMap; làm việc trên nhánh `kiet/l3` (worktree `.runtime/worktrees/l3`, bản sao đúng của v2g).
- **Sửa so với bảng §2:**
  - thành công của LangMap là **0,25 m** tới viewpoint, không phải 1 m;
  - multi-goal đưa **từng bước một**.
- **Kết quả cổng P1:**
  - B1 **qua** (51 % task room có vật nhiễu; ở 73 % số đó, vật gần nhất là vật nhiễu);
  - D1 **trượt ở mức chặt** (48–55 % task nằm trong taxonomy; 67–70 % nếu gộp theo danh từ chính; chỉ 41/720 chuỗi
    multi-goal nằm trọn trong taxonomy);
  - D3 không đáng kể (2/3 600 bước con khác tầng).
- **PDDL:** hoãn tới sau khi L3 xong, để làm adapter cho L4.
- **P2a (oracle loại phòng từ vật) trượt cổng:** test top-1 0,830, recall đích 0,766 < 0,80. Hall, dining, office,
  laundry trượt. Thiết kế room classifier lai đã chốt ở **§10**.
- **P2a' (oracle v2, đăng ký trước, test một lần) TRƯỢT sát:** G-old qua (top-1 0,875, recall đích 0,868); G-cost trượt
  (chi phí 0,276 > 0,253, giảm 45 % so với yêu cầu 50 %). Chi tiết ở journal.
Đọc trước: [L2-handoff.md](L2-handoff.md) (§7 là phần L3 lấy từ L1/L2), [neuro-symbolic-direction.md](neuro-symbolic-direction.md).

Trong lúc viết, `iin-find-v2g-test840` (báo cáo val1000 của L2) đang chạy nền từ worktree find-v5. Freeze 240 file khớp lúc khởi chạy 11:04.

---

## 1. L3 là gì

Ví dụ trong định hướng: *"Go to the kitchen, then find the sofa in the living room."*

Nhìn từ góc chương trình, L3 có ba thành phần mà L1/L2 chưa có:

| Thành phần | Ý nghĩa | Ví dụ |
|---|---|---|
| **Chuỗi** | nhiều mục tiêu theo thứ tự; STOP chỉ kết thúc bước con; bản đồ và vật đã thấy được giữ qua các bước | "find the bed, then the toilet, then the tv" |
| **Phạm vi phòng** | mục tiêu bị giới hạn trong một loại phòng (hoặc một phòng cụ thể) | "the sofa *in the living room*" |
| **Mục tiêu là vùng** | đích là một phòng, không phải vật | "go to the kitchen" |

Chia L3 thành ba bậc, mỗi bậc là một thí nghiệm có ablation riêng:

| Bậc | Nội dung | Chứng minh được gì | Benchmark |
|---|---|---|---|
| **L3a** chuỗi vật | 3–5 mục tiêu vật nối tiếp, không có phòng | giá trị của **bộ nhớ** qua bước con (SPL, số bước) | ObjNav-seq tự sinh từ ObjectNav v2 val (cùng 6 loại); GOAT-Bench (phần category + language) |
| **L3b** vật trong phòng | `find(spec, scope=room_type)` | giá trị của **ràng buộc phạm vi** (`in_room`) và lớp phòng | LangMap mức Room / Region |
| **L3c** chương trình | `goto(room)` + `find(..., scope)` nối nhau, kiểu câu trong định hướng | **phân rã lệnh** + executor, so với chạy cả câu như một mục tiêu | LangMap multi-goal (5 mục tiêu trộn mức) + bộ lệnh tự sinh từ nhãn phòng của LangMap |

Viết dưới dạng chương trình (bản nháp, chưa duyệt):

```
Program   = [Step]
Step      = Goto(region: RoomSpec) | Find(target: TargetSpec, scope: RoomSpec | None)
RoomSpec  = {room_type: str | None, description: str | None}      # "kitchen", "bedroom with a geometric rug"
StepResult = {status: found | reached | exhausted | budget, object_id | region_id, trace, steps_used}
```

Executor chạy từng `Step`, nhận `StepResult`, chuyển sang bước sau mà **không reset** bản đồ, vật, phòng. Bước hỏng (budget / exhausted) thì ghi nhận và đi tiếp (như GOAT-Bench), để đo được SR từng bước. Rẽ nhánh khi hỏng là việc của L4.

---

## 2. Bối cảnh paper (đã đọc 29/11)

### Benchmark

| Benchmark | Scene | Cấu trúc tập | Thành công / ngân sách | Embodiment | Số tốt nhất đã thấy | Ghi chú cho mình |
|---|---|---|---|---|---|---|
| **LangMap / HieraNav** (arXiv 2602.02220, NeurIPS 2026) | **36 scene HM3D-Sem val**, trùng scene mình có | 4 mức: scene / room / region / instance. ~15K tập một mục tiêu + **720 tập multi-goal, G = 5**, trộn mức, không reset pose | STOP ≤ 1 m tới vật hợp lệ, **500 bước mỗi mục tiêu** (tối đa 2 500); SR, SPL, **SeqSR@k** | Stretch 1,41 m, r 0,17 m, fwd 0,25 m, quay 30° | multi-goal SR / SPL: PlaNaVid-7B 42,8 / 18,1; MTU3D 41,2 / 24,3; Uni-NaVid 34,4 / 15,0. Mức Room: PlaNaVid-3B 36,0; MTU3D 32,5; PSL 16,4. SeqSR@2 chỉ 11–15 | **Nhãn phòng do người gán (12 loại), 926 mô tả region đối chiếu.** Giải được lỗ hổng "HM3D không có nhãn phòng". 349 loại vật (từ vựng mở). Dữ liệu `github.com/bo-miao/LangMap`, CC BY-NC 4.0 |
| **GOAT-Bench** (CVPR 2024) | 36 scene HM3D-Sem val, 10 tập/scene | 5–10 bước con; modality category / language / **image** | ≤ 1 m, 500 bước/bước con; SPL tính từ điểm kết thúc bước trước | Stretch 1,41 m, 360×640 | Modular GOAT 24,9 / 17,2; TANGO 32,1 / 16,5 (training-free); báo cáo mới 59–66 SR (STEGNav, EvoMemNav) nhưng một số chỉ chạy **36 tập** (1 tập/scene) | mô tả có nhắc phòng nhưng không kiểm tính duy nhất; mình không có image-goal → chỉ báo cáo phần category + language |
| **HM3D-MFMON** (LifelongCrossNav, arXiv 2608.07079) | 36 scene nhiều tầng HM3D v0.2 | 927 tập × **3 mục tiêu** nối tiếp, **cùng 6 loại L1**; 288 tập bắt buộc đổi tầng | STOP ≤ 1,5 m, **1 500 bước chung** | fwd 0,25 m, quay 30° | SR chuỗi 36,6 / SPL 12,4 / PR 54,3; theo bước 74,9 → 51,6 → 36,6; tập đổi tầng chỉ 12,5 | **không công bố dữ liệu** nhưng protocol tái tạo được từ ObjectNav v2 val mình đã có. Bỏ bộ nhớ (reset map) chỉ giảm 0,5 SR, tức bộ nhớ thô gần như không giúp ở đó |
| LH-VLN / LHPR-VLN (CVPR 2025) | HM3D | 3 260 tập, ~150 bước, sinh bằng GPT-4 | ISR, CSR, CGT | — | — | gần VLN có hướng dẫn đường đi; ít khớp ObjectNav-style. Chỉ đọc tham khảo metric |
| HM3D-M3 (arXiv 2610.20121) | HM3D | 1 000 tập, nhiều vật **không thứ tự**, đa agent | — | — | — | không dùng |

### Phương pháp gần nhất

| Bài | Ý tưởng | Áp dụng |
|---|---|---|
| **TANGO** (CVPR 2025) | LLM ghép các primitive (PointNav, explore có bộ nhớ, detect) thành chương trình, few-shot; GOAT-Bench 32,1 / 16,5 | **gần nhất về triết lý** (neuro-symbolic, chương trình). Khác: mình có tầng symbolic thật (scene graph, predicate có dấu vết, phạm vi phòng), không chỉ chuỗi gọi hàm |
| **SG-Nav** (NeurIPS 2024), **SayNav**, **SayPlan**, OrionNav | scene graph phân cấp vật–nhóm–phòng; LLM suy luận trên graph; SayNav bỏ qua phòng không hợp loại | phần phòng ↔ `b4/scene_graph.py` đã có |
| **InstructNav** (CoRL 2024) | Dynamic Chain-of-Navigation: LLM chuyển lệnh thành chuỗi hành động-đích cập nhật theo khám phá; nhiều value map | cách nối value map theo bước con |
| **LifelongCrossNav** | voxel map giữ qua mục tiêu; stair frontier; A* theo loại voxel | **xử lý nhiều tầng** — điểm yếu đã biết của mình (L2-handoff §6) |
| **Lang2LTL** (CoRL 2023) | lệnh → LTL qua LLM, grounding landmark | hình thức hóa "then"; hữu ích cho L4 (điều kiện) hơn L3 |
| UniGoal, Context-Nav | goal graph, ghi đè mức phòng | đã dùng ở L2 |

---

## 3. Tận dụng gì từ L1 và L2

| Cơ chế đã có | Nguồn | Vai trò ở L3 |
|---|---|---|
| B3 v5: detector YOLOE, value map SigLIP2, `CandidateMemory`, máy trạng thái, xác nhận STOP, category profile | L1 (`b3v5-best-20261125`) | backend của **mỗi bước con** `Find`. Một bước = một lần gọi skill |
| `find(spec) → FindResult`, `TargetSpec`, predicate có dấu vết, điểm mềm, hoãn/revival, settle, level guard, thuộc tính SigLIP | L2 (v2g, worktree find-v5) | `Find` của L3 chính là skill này, thêm `scope`. Với chương trình một bước không scope, phải tái tạo đúng v2g / v5 |
| `SceneView` mỗi vật một owner (`g<cid>` + `ContextObjects c<n>`) | L2 | **bộ nhớ qua bước con**: vật loại khác đã thấy ở bước trước thành ứng viên ngay khi loại đó là mục tiêu kế. Đây là cơ chế bộ nhớ mà LifelongCrossNav không có (họ chỉ giữ feature, ứng viên phải tìm lại) |
| `IncrementalRooms` (HOV-SG, 13 ms, ID ổn định 98 %), belief loại phòng SigLIP + KB vật–phòng, cạnh kề phòng, `ObjectLayer` | B4 | predicate `in_room`, skill `Goto(room)`, ưu tiên frontier mở vào phòng đúng loại. B4 không giúp L1 vì value map đã mang tín hiệu đó; ở L3 phòng là **ràng buộc tường minh của lệnh**, giống anchor ở L2 |
| Bằng chứng âm, độ phủ phòng (`b4/graph.py`) | B4 | `absent_in_scope` → nền cho L4; ở L3 dùng để quyết định "phòng này đã xét hết, sang phòng cùng loại khác" |
| `l2_compare` (McNemar, phân loại kết cục), `gated_subset`, oracle study với luật đặt trước, script báo cáo freeze + resume | L2 | khung đánh giá L3: mở rộng sang metric theo bước con (SR từng bước, SeqSR@k, PR, PPL) |
| Parser luật của L2 (`text_parse.py`) | L2 | mở rộng thành parser chương trình; mẫu câu LangMap là template → grammar gần như đủ |

**Phải làm mới** (giữ nguyên danh sách của L2-handoff §7): `scope` + `in_room`; `FindResult` trả về executor; tách reset giữ lại / reset theo bước; `Goto(room)`; parser + executor; runner nhiều bước; **gộp `ContextObjects` với `ObjectLayer` về một owner**; nhiều tầng.

Tách reset theo bước (đề xuất):

| Giữ qua bước | Reset mỗi bước |
|---|---|
| bản đồ chiếm chỗ, explored, phòng + ID, belief loại phòng, mọi vật (mọi lớp) với hộp và tầng, embedding SigLIP theo ô (nếu lưu được) | value map của mục tiêu (tính lại từ embedding đã lưu nếu có), máy trạng thái, blacklist ứng viên, bộ đếm settle |

---

## 4. Vì sao kỳ vọng NS thắng ở L3 (giả thuyết đo được)

| # | Giả thuyết | Phép đo | Luật đặt trước (đề xuất) |
|---|---|---|---|
| H1 | Vật đã thấy ở bước trước được dùng lại → bước sau ngắn hơn | ObjNav-seq3: SPL bước 2–3 và PR, NS-memory so với reset-map | giữ nếu SPL bước ≥ 2 tăng ≥ 0,02 và SR chuỗi không giảm |
| H2 | `in_room` lọc vật nhiễu ở phòng sai | LangMap Room: SR so với bỏ scope (chỉ tìm loại vật) | net SR ≥ +3 trên dev |
| H3 | Lớp phòng định hướng khám phá khi lệnh nêu phòng | LangMap Room/Region: SPL, số bước tới khi vào đúng phòng | SPL ≥ +0,01, SR net ≥ −2 |
| H4 | Phân rã lệnh thành chương trình tốt hơn đưa cả câu vào value map | L3c: chương trình so với "cả câu làm text goal" (giống `explore_text` L2) | net SR ≥ +3 |

Lưu ý từ L2: quan hệ không gian không giúp trên InstanceNav vì mô tả **không được viết để phân biệt**. LangMap ngược lại: mô tả region được gán **theo cách đối chiếu** giữa các phòng cùng loại (kiểm toán người 92,5 % đúng và duy nhất). Đây là nơi tầng symbolic có cơ hội thật.

---

## 5. Đánh giá khả thi

**Kết luận: khả thi, rủi ro trung bình.** Hạ tầng (skill, graph, đánh giá) đã có; chỗ thiếu là hai năng lực perception và chi phí thời gian.

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| **Độ đúng loại phòng chưa từng được đo** (B4 chỉ đo tác động lên L1) | cao | oracle study đầu tiên: phân vùng HOV-SG + belief loại phòng so với nhãn LangMap. Cổng trước khi code `in_room` |
| **Từ vựng mở**: LangMap 349 loại, detector 59 lớp | cao | (a) báo cáo tập con có loại ∈ taxonomy, đo tỉ lệ trước; (b) YOLOE hỗ trợ text prompt: export thêm một profile từ vựng lớn hơn (cố định cho cả benchmark) |
| **Nhiều tầng**: bản đồ một lưới mỗi tầng | trung bình | đo tỉ lệ bước con khác tầng trong LangMap multi-goal và ObjNav-seq; bản đầu loại hoặc báo cáo tách; mượn stair-frontier của LifelongCrossNav sau |
| **Thời gian sim CPU**: 190–350 s / 500 bước → tập 5 mục tiêu có thể ~20–30 phút; 720 tập ≈ 10+ ngày | cao | split dev theo 6 scene DEV, ~100 tập; `gated_subset`; chỉ chạy đủ khi đã khóa |
| **Embodiment khác**: LangMap/GOAT dùng Stretch 1,41 m, paper mode là 0,88 m | trung bình | chạy theo embodiment của benchmark khi báo cáo so paper; profile v5 được tinh chỉnh ở 0,88 m → cần một lượt kiểm L1 ở 1,41 m |
| Parser | thấp ở L3b (template), trung bình ở L3c | grammar trước; đo độ đúng parse bằng tập nhãn tay nhỏ; LLM cục bộ là phương án sau |
| Một owner vật (ContextObjects vs ObjectLayer) | thấp, bắt buộc | refactor có cổng tái tạo v2g |
| Giấy phép CC BY-NC của LangMap | thấp | dùng cho nghiên cứu, không phân phối lại |

---

## 6. Thiết lập thí nghiệm (đề xuất)

**Split.** Dev = 6 scene DEV đã dùng cho L1/L2 (giữ nguyên quy ước "chọn trên dev, test chỉ báo cáo"). Test = 30 scene còn lại. Seed cố định cho mọi tập tự sinh.

**Hệ thống so sánh** (cùng stack, sim tất định, so cặp):

| Tên | Mô tả |
|---|---|
| `chain-naive` | mỗi bước là B3 v5 độc lập, **reset bản đồ** mỗi bước, bỏ qua phòng và mô tả. Đây là mốc "neural không symbolic" |
| `+mem` | giữ bản đồ và vật qua bước |
| `+scope` | thêm `in_room` khi lệnh nêu phòng |
| `+room-explore` | thêm ưu tiên frontier theo loại phòng |
| `full` | + `Goto(room)`, parser chương trình, thuộc tính/quan hệ L2 |
| `full-1shot` (H4) | cả lệnh đưa vào như một text goal, không phân rã |

**Metric.** SR và SPL mỗi bước con (SPL tính từ điểm kết thúc bước trước, như GOAT), SeqSR@k, PR / PPL (MultiON), số bước, tỉ lệ parse đúng, số lần `exhausted`. Thành công ở 1 m (chuẩn LangMap/GOAT); thêm 0,25 m để khớp L2.

**Thành công của `Goto(room)`** (chỉ evaluator, GT): vị trí cuối nằm trong footprint của region có nhãn đúng (footprint = điểm navmesh gần các vật của region đó, theo nhãn LangMap). Cần duyệt định nghĩa.

**So paper.** LangMap: chạy đúng embodiment và ngân sách của họ, báo cáo cả bộ và tập con trong taxonomy. GOAT-Bench: phần category + language, chạy đủ val unseen (không chỉ 36 tập).

---

## 7. Lộ trình (có cổng, chưa duyệt)

| Pha | Việc | Cổng | Cần sim? |
|---|---|---|---|
| P0 | Tải LangMap (annotation + task JSON, nhỏ). Tùy chọn: GOAT-Bench val | **cần người dùng duyệt tải** | không |
| P1 | Thống kê offline: % task trong taxonomy 59 lớp, % bước con khác tầng, phân bố 12 loại phòng, số phòng cùng loại / scene | — | không |
| P2 | Oracle study loại phòng: từ vật GT của region + KB v2 → loại phòng, so nhãn LangMap (trần trên); rồi trên quỹ đạo thật | đặt ngưỡng trước (ví dụ ≥ 0,7 top-1 trên loại phòng có trong lệnh) | P2b có |
| P3 | Refactor: một owner vật; `Program`/executor; runner nhiều bước; tách reset | chương trình một bước tái tạo v2g/v5 trên smoke12 (`l1_gate`) | có (ngắn) |
| P4 | L3a ObjNav-seq3 (tự sinh từ ObjectNav v2 val, giống HM3D-MFMON) → H1 | luật H1 | có |
| P5 | L3b LangMap Room/Region → H2, H3 | luật H2, H3 | có |
| P6 | L3c LangMap multi-goal + lệnh tự sinh `Goto`+`Find` → H4 | luật H4 | có |
| P7 | Báo cáo test, so paper | — | có (dài, chạy nền resume được) |

P0–P2 làm được trong lúc test840 đang chạy, trừ P2b (cần sim). Offline study nặng CPU sẽ làm chậm sim một chút; ưu tiên việc nhẹ.

---

## 8. Quyết định chờ người dùng

1. **Benchmark chính:** đề xuất LangMap (L3b, L3c) + ObjNav-seq3 tự sinh (L3a). GOAT-Bench là phụ.
2. **Duyệt tải:** LangMap repo (annotation, task); GOAT-Bench val (tùy chọn).
3. **Từ vựng:** tập con trong taxonomy trước, hay export YOLOE từ vựng lớn ngay.
4. **Embodiment khi so paper:** Stretch 1,41 m theo benchmark, hay giữ 0,88 m và chỉ so nội bộ.
5. **Parser:** grammar cho bản đầu (đề xuất), LLM sau.
6. **Định nghĩa thành công của `Goto(room)`** ở §6.

---

## 9. Phân tích phản biện (29/11, trước khi duyệt)

Số đo thời gian: v2g dev160 chạy **0,74 s/bước**, trung bình 274 bước và 203 s mỗi tập.

| # | Vấn đề trong plan §1–7 | Hệ quả | Sửa đề xuất |
|---|---|---|---|
| A1 | `chain-naive` reset bản đồ mỗi bước là **mốc rơm**: LifelongCrossNav cho thấy reset map chỉ mất 0,5 SR | thắng `chain-naive` không chứng minh được symbolic | thêm mốc `chain-persist`: giữ occupancy và value map, không có graph. Mọi H so với `chain-persist` |
| A2 | Không chạy được baseline end-to-end trên protocol của mình (cần CUDA) | luận điểm "NS > neural" chỉ dựa vào số paper với embodiment khác | ghi rõ: so trực tiếp chỉ bằng ablation NS bật/tắt; số paper chỉ là đặt cạnh |
| B1 | Bài học L2: benchmark có thể **không thưởng suy luận**. Ở mức Room của LangMap, nếu loại vật hiếm khi có ở phòng khác thì `in_room` không thay đổi gì | H2 có thể = 0 vì cấu trúc dữ liệu, không vì phương pháp | **cổng P1:** đo tỉ lệ task Room/Region có instance cùng loại ở phòng không hợp lệ. Dưới khoảng 30 % thì H2 không đo được trên LangMap, phải dùng bộ tự sinh có điều khiển |
| B2 | Ý tưởng "biết trước chương trình" cần toàn bộ lệnh từ đầu. Multi-goal của LangMap (giống GOAT) có thể cho mục tiêu lần lượt | ý tưởng này có thể chỉ đo được trên bộ tự sinh L3c | kiểm format episode LangMap ngay khi tải |
| B3 | LangMap không có mục tiêu thuần phòng: mức Room là "vật trong phòng", thành công ≤ 1 m tới vật | `Goto(room)` không có benchmark công khai; định nghĩa thành công tự đặt sẽ bị phản biện | `Goto` chỉ là bước trung gian trong L3c tự sinh. Thành công của bước cuối vẫn là vật ≤ 1 m |
| C1 | Trần của H1 chưa biết: bao nhiêu lần vật của bước k+1 đã được thấy (và xác nhận đúng) trong các bước trước | có thể bỏ công refactor bộ nhớ cho lợi ích nhỏ | oracle offline trên ObjNav-seq3 sinh từ ObjectNav v2 val: chạy B3 v5 từng bước rồi đếm từ evidence. Cổng: ≥ 20 % bước k ≥ 2 có ứng viên đúng trong bộ nhớ |
| C2 | Độ đúng loại phòng chưa đo; HOV-SG trên bản đồ dở dang tách/gộp phòng; phòng mở (bếp + khách) | `in_room` sai nhãn = veto oan, đúng lỗi L2 đã thấy | belief mềm (§7 ý 3); oracle 2 tầng: (a) vật GT của region → loại phòng (trần trên của KB); (b) trên quỹ đạo thật |
| C3 | Region của agent (HOV-SG) khác region GT của HM3D, dùng khi chấm | lỗi biên phòng tính thành lỗi suy luận | báo cáo riêng loại lỗi "phòng đúng loại nhưng sai biên" trong `l2_compare` mở rộng |
| D1 | Từ vựng mở: LangMap có 349 loại, profile v5 chỉ tinh chỉnh 6 loại; loại khác dùng profile mặc định chưa từng kiểm | trên LangMap, đây thực chất là ObjectNav từ vựng mở; điểm mạnh 6 loại của mình mất | báo cáo **hai** tập: (i) task có loại ∈ 59 lớp (đo % trước); (ii) đủ bộ khi có YOLOE từ vựng lớn. Không so tập (i) với số đủ bộ của paper |
| D2 | Embodiment Stretch 1,41 m, camera 1,31 m, fwd 0,25 m; v5 tinh chỉnh ở 0,88 m | L1 có thể tụt khi đổi chiều cao, làm lẫn với lợi ích NS | lượt kiểm L1 ở embodiment Stretch trên DEV trước khi làm L3 trên LangMap |
| D3 | Nhiều tầng: HM3D-MFMON có 31 % tập bắt buộc đổi tầng, SR chỉ 12,5 ở nhóm đó | lỗi tầng chiếm phần lớn thất bại ở bước sau | đo % bước con khác tầng; bản đầu báo cáo tách nhóm cùng tầng / khác tầng |
| E1 | Chi phí: tập 5 mục tiêu khoảng 1 000–2 500 bước, tức 12–30 phút; dev (6 scene, khoảng 120 tập) mất 25–60 giờ mỗi config. `gated_subset` ít tác dụng vì thay đổi ở L3 chạm mọi tập | tối đa 1–2 config mỗi 2 ngày; không quét được | (1) ablation chính trên task **một mục tiêu** mức Room/Region (khoảng 200 s/tập); (2) multi-goal chỉ để xác nhận bản khóa; (3) đặt trước số vòng tối đa trên dev |
| E2 | Lực thống kê: L2 dev160 có p 0,075 với net +10 | khó qua ngưỡng ở n khoảng 100 | so cặp theo **bước con** (n gấp 3–5 lần), McNemar; đặt cỡ mẫu trước |
| F1 | Lệnh LangMap và L3c tự sinh đều theo template, nên grammar gần như luôn đúng | "parser symbolic" không phải đóng góp; dễ bị phản biện là thắng nhờ input sạch | thêm tập diễn đạt lại (LLM sinh, người kiểm khoảng 100 câu) và báo cáo độ bền của parser |
| G1 | Gộp `ContextObjects` với `ObjectLayer` có luật gộp khác nhau (merge 0,6 m, min_score 0,35) | dễ làm lệch quỹ đạo v2g | owner mới giữ luật của `ContextObjects`; cổng = tái tạo v2g smoke12 (`l1_gate`) và một phần ObjectNav DEV60 |
| G2 | Tách "giữ / reset" (§3): value map phụ thuộc prompt mục tiêu; muốn tính lại cho mục tiêu mới thì phải lưu embedding theo ô | bộ nhớ RAM và thời gian mỗi lần đổi mục tiêu | đo kích thước embedding theo ô; nếu lớn thì chỉ giữ vật + phòng + occupancy, value map tính lại từ đầu |

**Thứ tự sửa lại:**
1. P0: tải LangMap.
2. P1, các cổng dữ liệu (B1, B2, D1, D3), chỉ offline:
   - nếu B1 trượt, chuyển trọng tâm H2 sang bộ tự sinh;
   - nếu D1 cho phần trong taxonomy < 30 %, đưa YOLOE từ vựng lớn lên trước.
3. P2: oracle loại phòng (C2), trần bộ nhớ (C1).
4. P3: refactor có cổng tái tạo (G1).
5. L1 ở embodiment Stretch (D2).
6. Ablation một mục tiêu, so với `chain-persist` (A1).
7. Multi-goal và L3c xác nhận.

---

## 10. Thiết kế room classifier (chốt với người dùng 29/11, sau P2a trượt; **chỉ là thiết kế, chưa code**)

Bối cảnh: P2a (journal L3, mục "P2a") cho thấy một bộ log-LR túi vật dùng KB v2 phân loại tốt bốn loại phòng định
nghĩa bằng vật. Nó trượt hall, dining, office, laundry và không nói gì về 20 % region không có vật KB.

Đếm đồng xuất hiện **chỉ trên dev** (6 scene, chỉ để thiết kế, không chỉnh ngưỡng):
- Dining: 5/5 có table kèm ≥ 3 chair.
- Office: 2/2 có desk kèm chair.
- **Bedroom: 3/16 cũng có desk kèm chair.** Luật cứng "desk + chair thì là office" sẽ sai.
- Kitchen: 4/5 khớp mẫu "washer", nhưng thực ra là **dishwasher**. Khớp nhãn phải chặt.
- Hall: 26/29 chỉ có cửa, gần như không có nội thất.

### 10.1 Kiến trúc: các nguồn bằng chứng gộp bằng log-odds mềm

```
logit P(region/khu có chức năng t) = prior_t
    + LLR_obj,t   (KB v2 của B4, giữ nguyên)        # bedroom, bathroom, kitchen, living
    + LLR_rel,t   (quan hệ / tổ hợp vật, viết tay)  # office, dining, laundry
    + w_cov · LLR_geom,t (hình học + topology)      # hallway
    + w_v · LLR_siglip,t (view, trọng số nhỏ)       # nền: region không có vật, nhãn ngoài KB
```

Các nguồn không có ngưỡng cứng, không có veto, và không có luật if-then. Một nguồn mạnh tự lấn át nguồn yếu: giường
(LLR lớn cho bedroom) lấn át desk kèm chair.

### 10.2 Quyết định đã chốt

| # | Vấn đề | Quyết định |
|---|---|---|
| R1 | Một region mang nhiều loại phòng (phòng mở: bếp + ăn + khách; LangMap có nhãn "Tie: A & B"). HOV-SG ở runtime dễ gộp các khu này | **Mỗi chức năng là một biến Bernoulli độc lập** `P(region có chức năng t)`, không softmax chung. Thêm **lớp other/unknown**. Bằng chứng quan hệ chấm theo **cụm vật** (bàn kèm ghế), không theo cả region, để một region gộp vẫn có "khu dining" |
| R2 | Lấy dữ liệu ở đâu để đặt trọng số (dev quá nhỏ: office n = 2, laundry n = 3) | **Phương án A trước:** viết LLR và luật bằng tay, a priori theo commonsense, **đăng ký trước** trong journal, rồi đo trên test **một lần**. Nếu trượt thì cân nhắc hiệu chỉnh trên MP3D (có nhãn region riêng; cần duyệt tải). **Không** cross-validation trên LangMap, vì làm bẩn benchmark chính |
| R3 | Classifier chỉ là phương tiện; thứ hỏng SR là **loại oan ứng viên đúng** | Thêm **cổng "chi phí"**: số ứng viên đúng bị loại oan trên mỗi task, cùng tỉ lệ task mất mọi vật đích. Định nghĩa chính xác và ngưỡng ghi ở mục đăng ký trước, cạnh cổng cũ (top-1 ≥ 0,70, recall đích ≥ 0,80) |
| R4 | Hình học cho hall: oracle P2a chưa có footprint region | Đọc `*.semantic.glb` của HM3D (offline, evaluator-only) để lấy footprint từng region, rồi **mô tả điểm chung của hall**: tỉ lệ dài/rộng, bề rộng trung vị, diện tích, bậc kề. Chỉ thống kê mô tả trên dev, rồi viết luật a priori. Ở runtime, đặc trưng hình học nhân với độ phủ (`w_cov`), vì region dở dang trông hẹp dài. **Kết quả dev (29/11):** hình dạng một mình yếu (độ thon AUC 0,70); degree đo bằng độ gần footprint vô dụng (chung tường thì luôn gần); tín hiệu mạnh nhất là **vắng mặt** (không có vật KB, ít nội thất), tổ hợp đạt AUC 0,80. Liên thông thật qua ô cửa cần navmesh |
| R5 | Phía ngôn ngữ: tên phòng ngoài tập 8 loại ("study", "master bedroom", "foyer", "mudroom") | **Chưa có hướng.** Tạm thời: ánh xạ bằng bảng viết tay (như ROOM_MAP), tên không khớp thì về unknown. Mở lại khi làm parser (P3/P5) |
| R6 | Luật viết tay hay mô hình học | **Viết tay**, đảm bảo symbolic và kỳ vọng robust hơn với dữ liệu ít. Luật còn dịch được sang PDDL cho L4. Không dùng logistic regression ở L3 |

### 10.3 Luật quan hệ (dạng dự kiến, giá trị LLR viết khi đăng ký trước)
- **office:** có desk; chair ≤ 1 m quanh desk; thêm monitor/laptop/printer thì càng chắc; **có giường thì trừ mạnh**.
- **dining:** có table (hoặc dining table) với ≥ 3 chair bao quanh ≤ 1 m; trừ nếu table là coffee table cạnh sofa.
- **laundry:** có washing machine (khớp chặt, **không** khớp "dishwasher"); thêm dryer cạnh hoặc chồng lên thì càng chắc;
  không có bồn cầu hay bồn tắm (bathroom có máy giặt thì có thể là Tie).
- Ở oracle: quan hệ khoảng cách dùng tâm bbox vật GT. Ở runtime: dùng vị trí 3D trong ObjectLayer, tái dùng `near` của L2.

### 10.4 Đầu ra và cách dùng
- Đầu ra là vector xác suất từng chức năng cùng unknown cho mỗi region/khu. Phải đo **ECE** cùng top-1 và recall.
- Find dùng `P(chức năng đích)` làm soft score. Nếu ở vùng không chắc thì **hoãn** và nhìn thêm (cơ chế defer/revival
  của L2), không loại.

### 10.5 Thứ tự làm (khi người dùng cho code)
1. Đọc footprint region từ `semantic.glb`; thống kê mô tả hall trên dev (R4).
2. Viết luật và LLR a priori (R1, R3, R6), đăng ký trước trong journal: cổng cũ, cổng chi phí, cách đếm.
3. Oracle v2 (P2a'), offline: đo test **một lần**; báo cáo theo loại phòng, ECE, ablation bỏ từng nguồn (chỉ mô tả).
4. P2b trên quỹ đạo thật (cần sim, sau test840): SigLIP view, HOV-SG dở dang, detector thật.

Chưa quyết: ràng buộc toàn nhà (một bếp, hall kề nhiều phòng). Chỉ làm nếu oracle v2 vẫn trượt.

### 10.6 Room classifier v3 (đề xuất của người dùng 29/11, sau chẩn đoán P2a'; **chỉ thiết kế**)

$$S_t(r)=\sum_{o\in O_{\text{unique}}(r)} w^+_{t,o}+\sum_j \lambda_j R_j(r)+\sum_k \gamma_k G_k(r)-\sum_m \eta_m E_m(r),\qquad P(t\mid r)=\sigma(b+S_t(r))$$

| Thành phần | Ý nghĩa | Quy tắc |
|---|---|---|
| $O_{\text{unique}}(r)$ | các **nhãn** vật có trong region | **mỗi nhãn tính một lần**: 8 pillow trong office chỉ tính như 1 pillow, không kéo bedroom lên 8 lần (lỗi 2 của chẩn đoán P2a') |
| $w^+_{t,o} \ge 0$ | bằng chứng vật **dương** | không vật nào thành bằng chứng âm chỉ vì "không đặc trưng". Đề xuất lấy từ KB v2 đã viết tay: $w^+ = \max(0, \text{LLR}_{\text{KB v2}})$, kèm bảng alias (ví dụ `washer-dryer`, `laundry machine`) |
| $R_j$ | quan hệ vật | như v2 (desk–chair, table + ≥ 3 chair, máy giặt–máy sấy), bỏ các vế âm vào $E_m$ |
| $G_k$ | hình học | mật độ **vật KB**/m² (không đếm tranh, đèn), stairs, độ thon; liên thông navmesh để sau |
| $E_m$ | **luật loại trừ có cơ sở rõ ràng**, viết tay, liệt kê đóng | ví dụ: có `bed` thì trừ office, living, dining. Không trừ bathroom khi có toilet trong region bedroom (en-suite gộp là đa chức năng hợp lệ) |

**Quyết định ba nhánh:** chấp nhận nếu $P \ge \tau_a$; **hoãn** nếu $\tau_r \le P < \tau_a$ (Find nhìn thêm); loại nếu
$P < \tau_r$. Cổng chi phí chỉ đếm **loại**; tỉ lệ hoãn báo riêng. Giá trị $\tau$, $\lambda$, $\gamma$, $\eta$ đăng ký trước.

### 10.7 Dữ liệu đánh giá v3: MP3D (người dùng đã được Matterport chấp thuận ToS, 29/11)

Test LangMap của oracle đã dùng hai lần (P2a, P2a'), nên v3 **không** đo lại trên đó, trừ khi báo như hậu kiểm.

**Dữ liệu cần:** chỉ `house_segmentations` của 90 scan. Mỗi scan có một file zip 80–145 MB, tổng khoảng **8–13 GB**.
Trong file `.house` có:
- `R`: region, nhãn ký tự do người gán, bbox, chiều cao;
- `S`/`V`: polygon mặt cắt ngang của region;
- `O`: vật, category, OBB;
- `C`: category, tên mapping và mpcat40;
- `P`: portal, tức cửa nối hai region. Đây là liên thông thật cho hall.

**Split:** theo split MP3D của Habitat (61 train / 11 val / 18 test), file `configs/objectnav/splits/mp3d-benchmark.json`.

**Đã kiểm (29/11):** cả 61 scan train có **0 portal**, nên MP3D v1 không cho liên thông cửa. Thống kê train và bảng alias
`configs/objectnav/l3/room-alias-v1.json` ở journal L3-sequential. Bản đăng ký trước P2a'' (v3) được duyệt 30/11, không có E0. **Kết quả trên MP3D eval: FAIL** (trượt G-hit 0,005), dù cost giảm từ 0,247 xuống 0,017, M1 tăng từ 0,841 lên 0,854 và tỉ lệ chấp nhận nhầm nhiễu giảm. Eval cũng có 0 portal ở 29/29 scan. Chi tiết ở journal.
- **Train** chỉ dùng để thiết kế: thống kê mô tả, bảng alias tên vật MP3D → taxonomy, giá trị luật.
- **Val + test (29 scene)** dùng để đánh giá **một lần** theo bản đăng ký.

**Ánh xạ nhãn MP3D → chức năng.** Phải đăng ký trước; nhãn ngoài bảng thì tính là other/unknown.

| Mã MP3D | Chức năng |
|---|---|
| a bathroom, t toilet | bathroom |
| b | bedroom |
| k | kitchen |
| l living, f family room, v tv room | living_room |
| d dining, D dining booth | dining_room |
| o | office |
| h hallway, e entryway/foyer, s stairs | hallway (LangMap "Hall" gồm cả sảnh, chiếu nghỉ) |
| j laundryroom/mudroom | utility |
| còn lại | other |

**Lệch miền cần ghi rõ:**
- tên vật MP3D khác HM3D, nên cần bảng alias riêng, viết trên train;
- nhãn MP3D có định nghĩa riêng (ví dụ "a" phải có toilet và sink);
- MP3D không có task LangMap. Vì vậy chỉ đo được M1, ECE, và một **M2 mô phỏng**: với mỗi loại vật có instance ở ≥ 2 region,
  đặt "tìm vật loại X trong phòng loại T" rồi đếm đích và nhiễu như LangMap.


### 10.8 P2b: v3 trên quỹ đạo thật (**duyệt 30/11**; cần sim, sau test840)

**Câu hỏi:** khi vật đến từ detector thật và region đến từ HOV-SG trên bản đồ dở dang, v3 còn giữ được cost thấp và
hit-or-defer cao không? Lỗi mất đi nằm ở perception hay ở phân vùng?

**Hệ thống (runtime, không dùng GT):**
- Quỹ đạo: skill Find v2g (L2), chạy trên các tập LangMap room-level.
- Mỗi bước ghi lại:
  - detection YOLOE kèm tâm 3D chiếu từ depth;
  - `IncrementalRooms` của B4 (HOV-SG), gồm ID region và các ô sàn.
- Mã B4 hiện nằm ở checkout chính (`src/neusymnav/objectnav/paper/b4/`) và sẽ được **chép** sang l3.
- Offline, sau mỗi tập: với mỗi region của agent tại các mốc thời gian (25 %, 50 %, 100 % số bước), chạy
  `RoomTypeV3.score(vật đã thấy trong region, hình dạng từ ô sàn)`.

**Chấm điểm (chỉ evaluator):**
- Ghép region của agent với region GT LangMap theo IoU ô sàn trên mặt xy, cùng tầng, ngưỡng IoU 0,3.
- Region không ghép được thì báo riêng, theo lỗi "sai biên" (C3).
- Thước đo như P2a'': M1, hit, hit-or-defer, cost (chỉ đếm loại), chấp nhận nhầm nhiễu, ECE. Thêm hai thước đo:
  - số bước đến lần chấp nhận đúng đầu tiên;
  - tỉ lệ region không ghép được.

**Phân rã lỗi** trên cùng tập task, ba tầng:
- (i) v3 với vật GT và region GT, tức trần trên P2a'';
- (ii) v3 với vật detector và region GT, tức lỗi perception;
- (iii) v3 với vật detector và region HOV-SG, tức hệ đầy đủ.

So thêm với belief của B4 (SigLIP + KB) trên cùng quỹ đạo.

**Cổng (đề xuất, đăng ký trước, chỉ cho hệ (iii)):**
- cost ≤ 0,10;
- hit-or-defer ≥ 0,90;
- chấp nhận nhầm nhiễu ≤ 0,20;
- ECE ≤ 0,12.
Không có cổng hit thuần, vì ở runtime hoãn nghĩa là nhìn thêm.

**Đã chốt (người dùng, 30/11):**
- **LangMap dev** dùng để phát triển và kiểm tra pipeline. Ngưỡng có thể chỉnh trên dev, nhưng mọi thay đổi phải ghi lại trước
  khi đọc test.
- **LangMap test** là **cổng đánh giá chính thức**, đọc một lần sau khi đóng băng bằng SHA256.
- Bốn cổng giữ nguyên như trên: cost ≤ 0,10, hit-or-defer ≥ 0,90, chấp nhận nhầm nhiễu ≤ 0,20, ECE ≤ 0,12; chỉ áp cho hệ (iii).
- **Giới hạn bắt buộc ghi trong báo cáo:** nhãn region của LangMap test đã được dùng ở P2a, ở P2a' và trong chẩn đoán hậu kiểm
  để thiết kế v3. Vì vậy kết quả test của P2b **bị nhiễm** ở tầng thiết kế classifier. Phần perception và phân vùng HOV-SG thì
  chưa từng chạm test.
- Chưa tải mesh MP3D.

**Trạng thái (30/11):** pipeline đã viết và test đơn vị pass; chưa chạy sim. Chi tiết bản đăng ký đầy đủ (đơn vị chấm,
tham số ghép, snapshot, danh sách freeze, thứ tự chạy) và ràng buộc 6 lớp của Find (dev 40, test 205 tập) nằm ở journal
L3-sequential. Lệnh: `bash tools/objectnav/l3/run_p2b.sh <name> dev|test [limit]`.

**Phương án đã cân nhắc (D-P2b, giữ để tham khảo):**
1. Dữ liệu cho cổng.
   - (a) LangMap **test**: là hệ khác (perception thật), nhưng nhãn test đã dùng hai lần ở P2a/P2a' và cho chẩn đoán thiết kế
     v3, nên phải ghi rõ là đã nhiễm.
   - (b) LangMap **dev**: chỉ để phát triển, không làm cổng.
   - (c) Tải mesh MP3D cho Habitat (`mp3d` scene glb, vài chục GB) và tự sinh task trên 29 scan eval. Dữ liệu sạch nhất, nhưng
     cần duyệt tải, và eval MP3D đã dùng một lần ở P2a''.
   - Đề xuất: **(b) để phát triển và (a) để báo cổng kèm ghi chú nhiễm.**
2. Ngưỡng của bốn cổng trên.
3. Số tập: khoảng 100 tập room-level của dev trước, ước tính 6 giờ sim.

### 10.9 Bằng chứng của `in_room` (chốt 30/11)
Phân vùng HOV-SG online gộp khoảng 29 % cặp phòng, và chỉnh thuật toán không cứu được (6 biến thể, giảm ≤ 0,02). Đo trên
dev với vật GT: chấm v3 theo cả phòng agent cho chấp nhận nhầm nhiễu 0,290. **Chốt phương án (d):** v3 chấm trên vật trong
2,5 m quanh ứng viên ∩ cùng phòng agent, cho 0,088 (trần 0,016). Chi tiết ở journal L3-sequential và
`L3b-inroom-design.md` §3.

---

## Nguồn
- LangMap: https://arxiv.org/html/2602.02220 , https://github.com/bo-miao/LangMap , https://bo-miao.github.io/LangMap
- GOAT-Bench: https://arxiv.org/abs/2404.06609
- LifelongCrossNav / HM3D-MFMON: https://arxiv.org/html/2608.07079
- TANGO: https://arxiv.org/abs/2412.10402
- InstructNav: https://arxiv.org/abs/2406.04882
- LH-VLN: https://arxiv.org/abs/2412.09082
- Lang2LTL: https://arxiv.org/abs/2302.11649
- SayNav: https://arxiv.org/abs/2309.04077 ; SayPlan: https://proceedings.mlr.press/v229/rana23a/rana23a.pdf ; OrionNav: https://arxiv.org/abs/2410.06239
- HM3D-Sem (không có nhãn loại phòng): https://arxiv.org/abs/2210.05633 , habitat-sim issue #2346
- Các số GOAT-Bench 59–66 SR (STEGNav 2608.28279, EvoMemNav 2606.03509, AstraNav-Memory 2512.21627) lấy từ bản tóm tắt tìm kiếm, **chưa đối chiếu bảng gốc**; nhiều bài chỉ chạy 36 tập.
- Số của LangMap ngoài Table 2 và số theo mức lấy từ bản tóm tắt phần sau của trang, **chưa đối chiếu PDF**.
