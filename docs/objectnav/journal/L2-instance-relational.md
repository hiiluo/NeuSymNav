# L2 — Instance / relational navigation (journal)

Mục tiêu: chuyển từ "Find a chair" (L1) sang "Find the red chair next to the bed" (L2). Thiết kế phải mở rộng được sang
L3 (tuần tự) và L4 (điều kiện), xem [neuro-symbolic-direction.md](../neuro-symbolic-direction.md).
Nền L1 là B3v5: tag `b3v5-best-20261125` (d1592f7), val1000 SR 0,649 / SPL 0,257.

Trạng thái 26/11: chỉ có **khảo sát và thiết kế**. Chưa có code, chưa chạy sim, chưa tải dữ liệu.

## 26/11/2026 — Khảo sát: B3v5 → skill `find`, và chọn benchmark L2

### 1. Code B3v5 đang chạy là gì

- **So với tag** (working tree trên `kiet/B1-lastmile-plant`, so từng file theo `git ls-tree` của tag):
  - `paper/b3/policy.py` chỉ khác comment.
  - `paper/b0.py` thêm hook `_on_detection` cho B4. Hook này rỗng và được gọi cho mọi detection.
  - Hành vi của v5 không đổi.
- **Luồng một bước** (`PaperB0Policy.act`): `nav.observe` → `_perceive`, gồm detector YOLOE, chiếu 3D, `CandidateMemory`,
  SigLIP value map và context prior. Sau đó là state machine SPIN → EXPLORE → APPROACH → FACE → VERIFY → STOP.
- **Bộ nhớ:** `CandidateMemory` chỉ giữ detection có nhãn map được sang **loại đích**
  (`goal-categories-v1`; `if goal is None: continue` trong `_perceive`). Vật khác chỉ vào context prior, hoặc vào
  `ObjectLayer` của B4 qua `_on_detection`.
- **Từ vựng detector:** cố định 59 lớp (`configs/taxonomy-v1.json`, YOLOE-26m export OpenVINO). Muốn thêm từ phải
  export lại profile.

### 2. Các phần "theo loại vật" của v5 và bằng chứng đóng góp

Tập không tinh chỉnh = holdout180 + TEST180 + rest473 (833 tập). Các số trong bảng đo trên tập này nếu không ghi khác.

| Thành phần | Dạng | Phạm vi | Bằng chứng | Đã ablation? |
|---|---|---|---|---|
| Value map SigLIP2 (`semantic`) | chung, prompt "a <x>" | mọi loại | holdout: +4 SR, +0,024 SPL so với v5-novmap | có (holdout) |
| `early_stop` | chung | mọi loại | DEV167 v4→v5: thắng 9, thua 0 | có (DEV) |
| `clip_verify` | bảng prompt nhầm | sofa, bed | **bed:** giữ 118/119 vật thật, loại 11/16 vật sai. **sofa:** giữ 99/112, loại 28/40 vật sai, nhưng **loại oan 13 sofa thật** | chỉ DEV (v1–v4) |
| `low_conf` + `vase→plant` | sàn detector 0,10 | plant | 20 lần dừng ở ứng viên có điểm < 0,25 (chỉ có thể nhờ sàn thấp), 14 thành công. Plant SR 51/123, B0 45/123 | chỉ DEV (v2–v4) |
| `context_prior` | bảng đồng xuất hiện viết tay | 6 loại | B1-ctx đứng riêng trên B0: DEV167 net −2. **Trong v5 chưa từng đo riêng** | **chưa** |
| Luật xác nhận `b0-detection-v1` | threshold/min_views/vote theo loại, chọn trên DEV | 6 loại | là nền của B0 | không áp dụng |
| Mapping `goal-categories-v1` | chair ⊇ armchair, tv = television | 6 loại | đóng băng 11/11, trước khi có kết quả | không áp dụng |

Lệnh đo:
- `clip_verify`: `.venv/bin/python tools/objectnav/b3/clip_gap_diag.py paper-b3-v5-holdout180 paper-b3-v5-test180 paper-b3-v5-rest473`,
  exit 0. Ngưỡng "true" là ≤ 1 m tới goal, "wrong" là ≥ 2 m.
- `low_conf`: script đọc `trajectories.jsonl` và `*-outcomes.jsonl` của ba run, chạy inline, exit 0.

Lỗi ghi nhận (chỉ ảnh hưởng chẩn đoán, không ảnh hưởng hành vi): bản ghi `context_prior.choices/changed` của B3 luôn
bằng 0. Hai bộ đếm này chỉ tăng trong `ContextPrior.choose`, mà B3 cộng bonus thẳng trong `_frontier_scores` nên không
bao giờ gọi hàm đó. Vì vậy không thể suy offline context prior đã đổi bao nhiêu lựa chọn frontier.

### 3. Bỏ `context_prior`, `clip_verify`, `low_conf` có an toàn không?

**Với L1: không an toàn nếu xóa.**
- Xóa `low_conf` mất trực tiếp tới 14 lần dừng thành công trên các tập plant không tinh chỉnh. Plant là loại yếu nhất
  (SR 0,45).
- Xóa `clip_verify` thì 11 giường sai và 28 sofa sai sẽ được chấp nhận. Bù lại, 1 giường thật và 13 sofa thật không
  còn bị loại oan. Cán cân nghiêng về giữ veto, nhưng tác động lên SR chưa được lượng hóa trên tập không tinh chỉnh.
- `context_prior` thì chưa biết: nó có thể đang có lợi, trung tính hoặc có hại.

**Cách làm đúng: không xóa, mà chuyển chỗ.** Mọi thứ phụ thuộc loại vật chuyển vào một **category profile** có version,
lấy theo loại vật:
- luật xác nhận;
- prompt veto và prompt nhầm;
- sàn detector;
- nhãn phụ (vase→plant);
- trọng số đồng xuất hiện.

Loại vật không có trong profile thì dùng **profile mặc định chung**: không veto, ngưỡng cơ sở, sàn 0,25, prior chỉ lấy từ
KB nếu có. Với 6 loại L1, profile chứa đúng giá trị v5.

Cổng: quỹ đạo phải **trùng từng action** với v5. Sim tất định nên kiểm được chính xác, trên smoke12 và một phần DEV60.

**Với L2 trở lên:** từng phần cần thay đổi về bản chất.
- **`clip_verify`** đang trả lời "đây có phải sofa không?" (mức loại). L2 cần hỏi "đây có phải *đúng* chiếc ghế được mô
  tả không?" (mức instance). Veto loại vẫn là điều kiện cần. Nhưng ở L2 một lần loại oan đắt hơn nhiều: đích là duy nhất,
  nên loại oan nó là mất đích. Mức loại oan 13/112 của sofa phải được đo lại trong bối cảnh này.
  Hướng: gộp vào một **bộ kiểm predicate**, trong đó `is_category`, `has_attribute` (SigLIP trên crop) và `relation`
  (hình học) là các predicate do tầng symbolic gọi.
- **`context_prior`** ở L1 là prior commonsense yếu (B1-ctx −2). Ở L2, câu lệnh cho sẵn **anchor tường minh** ("next to
  the bed"), nên cùng cơ chế bonus quanh vật đã thấy có thể nhận trọng số từ câu lệnh (anchor = 1,0), với KB làm dự
  phòng. Đây là giả thuyết, phải đo (anchor-guided so với không anchor).
- **`low_conf`** hạ sàn làm tăng false positive. Khi có vật gây nhiễu cùng loại, điều này làm tăng số ứng viên phải kiểm
  predicate. Giữ trong profile của plant, và đo riêng trên tập có distractor.
- **Bộ nhớ:** L2 cần anchor của mọi lớp có điểm 3D. B4 `ObjectLayer` đã gom như vậy, nhưng hiện có **hai nơi giữ vật**
  (CandidateMemory cho loại đích, ObjectLayer cho vật khác). Nếu anchor cũng là loại đích (ví dụ bed) thì vi phạm
  invariant một owner. Phải hợp nhất trước khi làm L2.

### 4. Thiết kế skill `find` (mở rộng được tới L3/L4)

```
find(spec: TargetSpec, scope: Region | None = None, budget_steps: int) -> FindResult
TargetSpec  = {category, attributes: [text], relations: [(rel, TargetSpec)], room: text | None}
FindResult  = {status: found | absent_in_scope | budget | exhausted,
               object_id, predicate_trace, scope_coverage, steps_used}
```

| Nhu cầu | L1 (v5) | L2 | L3 | L4 |
|---|---|---|---|---|
| Hướng khám phá | value map "a <cat>" + prior | + text thuộc tính, + bonus quanh anchor | + `scope` (phòng) | như L3 |
| Chấp nhận ứng viên | luật xác nhận + veto loại | + predicate thuộc tính/quan hệ; ứng viên "chờ" khi chưa thấy anchor | + đúng phòng | như L3 |
| Kết quả | dừng | dừng | trả về executor, **không** kết thúc episode | cần `absent_in_scope` có bằng chứng âm |
| Bộ nhớ | theo episode | theo episode | **giữ qua các subtask** | giữ, cộng độ phủ theo vùng |

- L1 = `find(TargetSpec(category))` không predicate và không scope. Phải tái tạo đúng v5.
- `absent_in_scope` cần độ phủ phòng và bằng chứng âm hiệu chỉnh theo recall. B4 đã có code (`b4/graph.py`). Phần này
  bị loại ở L1 nhưng là điều kiện cần ở L4.
- Nhãn loại phòng (L3/L4) dựa vào `b4/rooms.py` và SigLIP room-type. B4 v1–v4 không giúp L1, nhưng đó là câu hỏi khác.

### 5. Benchmark L2 (đã kiểm từ bài gốc và repo; mục ghi "chưa kiểm" là chưa xác nhận)

| | InstanceNav text-goal (PSL, ECCV 2024) | CoIN-Bench (ICCV 2025) | GOAT-Bench language (CVPR 2024) | Bộ probe tự sinh |
|---|---|---|---|---|
| Scene | HM3D, 36 scene val (bài PSL có chỗ ghi 20, chưa giải thích) | HM3DSem (GOAT), số scene chưa kiểm | HM3DSem, 36 val | 36 scene HM3D-Sem val có sẵn |
| Quy mô | 1000 tập, 795 instance | 1649 (831 / 359 / 459) | 5–10 subtask mỗi tập, 10 tập mỗi scene | tùy chọn |
| Loại vật | **6 loại, trùng L1** | mở (từ GOAT) | mở (52 / 31 / 36 loại theo split) | 59 lớp detector |
| Mô tả | CogVLM: thuộc tính nội tại (màu, chất liệu) + ngoại cảnh (vật xung quanh) | BLIP-2 + GPT-3.5, một câu gộp | BLIP-2 + GPT-3.5, có quan hệ không gian và phòng | template từ GT, kiểm chứng được |
| Distractor cùng loại | không đảm bảo | **đảm bảo ≥ 2**, trung bình khoảng 5 | không kiểm tính duy nhất | điều khiển được |
| Thành công | 0,1 m tới view point (PSL); 1 m và 1000 bước (Context-Nav/UniGoal) | 0,25 m tới view point, 500 action | 1 m, 500 action mỗi subtask | tự chọn (0,1 m như paper mode) |
| Action | fwd/turn/look, agent 0,88 m (như paper mode) | fwd 0,25 m, turn **15°**, thêm action Ask | fwd 0,25 m, turn 30°, Stretch 1,41 m, 360×640 | paper mode |
| SOTA (SR/SPL) | PSL 16,5/7,5 (0,1 m); Context-Nav 26,2/9,1 và VLFM 14,9/9,3 (1 m) | Context-Nav 13,5 / 20,3 / 11,3 SR theo split | Modular GOAT 24,9/17,2 cả 3 modal (theo tóm tắt, chưa kiểm bảng gốc) | — |
| Dữ liệu | IIN `instance_imagenav_hm3d_v3.zip` (dl.fbaipublicfiles) + text json (Google Drive) | HF `ftaioli/CoIN-Bench` (viewer báo rỗng, chưa kiểm) | Google Drive + HF `axel81/goat-bench` | sinh tại chỗ |
| Độ khớp stack | **cao nhất**: cùng scene, cùng 6 loại, cùng tiêu chí 0,1 m | trung bình: cần từ vựng mở | trung bình, nhưng là **cầu nối sang L3** | cao: dùng cho ablation |

**Đề xuất thứ tự:**
1. **InstanceNav text-goal là L2 chính.**
   - Sáu loại trùng L1, nên phần profile v5 vẫn đúng. Mọi chênh lệch so với "v5 bỏ qua mô tả" đến từ lớp
     instance/relational.
   - Báo cáo cả hai tiêu chí (0,1 m và 1 m/1000 bước) để so được với PSL và Context-Nav.
2. **CoIN-Bench làm bài kiểm áp lực distractor.** Đây là nơi suy luận quan hệ phải thắng rõ nhất. Cần từ vựng mở
   (export lại YOLOE, hoặc thêm open-vocab detector).
3. **GOAT-Bench language làm cầu nối L2→L3:** nhiều mục tiêu nối tiếp, bộ nhớ giữ qua subtask.
4. **Probe tự sinh từ HM3D-Sem GT** để chẩn đoán có kiểm soát (số distractor, loại quan hệ). Generator của probe sẽ là
   khung để sinh L3/L4. GT chỉ dùng ở evaluator.

**Không chọn:** REVERIE và SOON. Cả hai là MP3D với nav graph rời rạc (thành công trong vòng 3 m), không khớp stack
continuous. Chưa tìm thấy bản continuous hay bản HM3D của hai benchmark này.

**Kiểm dữ liệu cục bộ (26/11):**
- `Rebuild_3DScene_OccuSG/artifacts/habitat_data/versioned_data/hm3d-0.2/hm3d/val`: 36 scene có `semantic.txt`,
  822 tên vật dạng tự do, 24 182 vật, 568 region (khoảng 16 mỗi scene).
- **Không có nhãn loại phòng, không có thuộc tính màu.** Probe giai đoạn đầu vì vậy chỉ dùng quan hệ (gần, cùng region).
  Nhãn phòng cho L3/L4 phải suy từ vật (cần kiểm tay) hoặc lấy từ MP3D.
- MP3D: chỉ có episode ObjectNav (`~/dl/episodes/objectnav_mp3d_v1`), chưa có scene (`~/dl/mp3d` khoảng 16 KB).
- Chưa có dữ liệu IIN, InstanceNav-text, CoIN hay GOAT trên máy.

### 6. Việc tiếp theo (có cổng)

0. **Cần người dùng duyệt việc tải dữ liệu:** IIN v3 val episodes, InstanceNav text json, CoIN-Bench, GOAT-Bench val.
   Chỉ tải episode/JSON; scene HM3D val đã có.
1. **Ablation `v5 − context_prior` trên holdout180** (khoảng 9 h). Quyết định giữ prior trong profile hay để KB thay.
   Sửa luôn bộ đếm chẩn đoán.
2. **Refactor:** category profile, hợp nhất owner vật, API `find`. Cổng: quỹ đạo trùng v5 trên smoke12 và DEV60.
3. **Adapter InstanceNav và baseline "v5-naive"** (bỏ qua mô tả, dừng ở instance đúng loại đầu tiên). Đây là mốc dưới.
4. **NS v1:** parser (mô tả → TargetSpec), predicate thuộc tính/quan hệ, anchor-guided search. Ablation bật/tắt từng
   predicate.

### 7. Skill L1: dùng B3v5 hay lấy nguyên VLFM/ApexNav? (đề xuất, chờ duyệt)

**Đề xuất: B3v5 làm skill `find`.** VLFM và ApexNav đóng vai baseline tham chiếu và nguồn ý tưởng, không dùng làm
submodule.

- **Phần cứng:** cả hai stack cần CUDA (BLIP-2, GroundingDINO, Mobile-SAM; ApexNav còn chạy ROS và C++). Máy này không
  có CUDA ([b1-apexnavref-research.md](../b1-apexnavref-research.md) §4). Port sang OpenVINO tức là viết lại, không
  còn là "lấy sẵn".
- **Đã có ý tưởng cốt lõi:** value map của B3 là VLFM eq. 1–2 (SigLIP2 thay cho BLIP-2). Fusion theo vật của ApexNav đã
  được port ở B1-ApexNavRef: DEV60 net +2, không qua cổng, nhánh bị bỏ 20/11.
- **Kiểm soát:** skill L2–L4 cần các hook mà stack ngoài không có: predicate trước STOP, `scope`, `absent_in_scope`,
  bộ nhớ giữ qua subtask, một owner cho vật. B3/B0 đã có sẵn các điểm hook (`_stop_veto`, `_frontier_scores`,
  `_exhausted_hook`, `_on_detection`).
- **Đo được:** v5 có số liệu so cặp tất định trên val1000. Một stack ngoài phải chạy lại trên đúng protocol thì mới so
  được.
- **Giá phải trả:** L1 thấp hơn ApexNav (64,9/25,7 so với 76,2/38,0, là số paper báo cáo). Luận văn phải nói rõ đóng góp
  nằm ở **chênh lệch NS bật/tắt trên cùng một skill**, không ở SOTA L1.
- **Giữ cửa mở:** viết `find` thành interface có thể thay backend. Nếu sau này có GPU CUDA, có thể chạy "NS + backend
  VLFM" như một thí nghiệm tổng quát hóa.

## 26/11/2026 19:57 — Giai đoạn 0 bắt đầu

- **Ablation context prior:**
  - Config `configs/objectnav/paper-b3-v5-noctx.json`, sha256 `bf49706c…`. Đây là v5 bỏ khối `context_prior`. Các trường
    khác trùng v5 (sha256 `240c77a4…`), đã kiểm bằng so JSON.
  - Run `paper-b3-v5noctx-holdout180`: manifest giống hệt `paper-b3-v5-holdout180`, chạy nền từ main checkout, tham
    chiếu v5 holdout.
  - **Luật quyết định (chốt trước khi có kết quả):**
    - giữ prior trong profile nếu v5 hơn noctx với net SR ≥ +3, hoặc SPL hơn ≥ 0,010;
    - bỏ prior (thay bằng KB) nếu noctx ≥ v5 cả về SR lẫn SPL;
    - các trường hợp còn lại là trung tính: giữ như hiện tại để L1 tái tạo đúng v5, và ghi rõ là không có lợi đo được.
- **PR #7:** commit cục bộ `eb82aea` trên `kiet/b3-semsearch-v5` (worktree `.runtime/worktrees/pr-b3-v5`), chỉ có docs:
  - kết quả holdout, TEST180, val 1000 vào handoff và journal B3;
  - thêm split `hm3d_v2-val-rest.json`.
  
  Chưa push.

## 26/11/2026 ~21:00 — Dữ liệu InstanceNav (người dùng duyệt tải)

| File | Nguồn | sha256 | Vị trí |
|---|---|---|---|
| `instance_imagenav_hm3d_v3.zip` (539 MB, 193 file; chỉ giải nén `val/`) | dl.fbaipublicfiles.com/habitat/data/datasets/imagenav/hm3d/v3/ | `813df090…` | `~/dl/instancenav/iin_v3/` |
| `val_text.json.gz` (73 KB) | Google Drive id `1KNdv6isX1FDZi4KCVPiECYDxijg9cZ3L` (README của PSL-InstanceNav) | `db377dec…` | `~/dl/instancenav/text/` |

**Phân tích** (offline; đọc JSON bằng `python3 -I`; GT instance lấy từ `goals_by_category` của ObjectNav v2 val; chỉ dùng
ở phía evaluator):
- **Quy mô:**
  - 1000 tập IIN val, 36 scene hm3d v0.2 val (trùng với scene ObjectNav v2 val).
  - 795 vật đích. Cả 795 đều có mô tả, khớp 1–1 theo `scene_goalObjectId`.
  - Theo loại: chair 510, plant 155, bed 113, tv 85, sofa 80, toilet 57.
  - Geodesic trung bình 8,1 m (max 24,9).
  - Mỗi goal có `view_points`, nên chấm được tiêu chí 0,1 m của paper mode.
- **Trùng scene tinh chỉnh:** 160/1000 tập nằm trong 6 scene DEV167 của B3. Phải báo cáo tách riêng 840 tập còn lại.
- **Vật gây nhiễu:** 791/795 vật đích khớp với danh sách instance của ObjectNav.
  - Số instance cùng loại trong scene: trung bình 13,4, trung vị 11.
  - 98% số tập có ≥ 1 distractor, 81% có ≥ 3 (tính trên mọi tầng).
  - E[1/n] = 0,165, tức xác suất trúng nếu chọn ngẫu nhiên một instance đúng loại. Theo loại: chair 0,07, plant 0,11,
    bed 0,25, tv 0,33, sofa 0,38, toilet 0,42.
  - ⇒ "v5-naive" (bỏ qua mô tả) dự kiến rất thấp. L2 có nhiều chỗ để lớp instance/quan hệ chứng minh giá trị.
- **Mô tả** (CogVLM sinh từ ảnh goal; trung bình 66 từ):
  - nội tại: màu (white 323, black 247, brown 233…) và chất liệu (metal, leather, fabric, wooden);
  - ngoại cảnh: văn xuôi tự do, kiểu "placed on a white table, background is a white wall and a door".
  - Từ quan hệ: left 261, right 233, next to 217, above 151, corner 138, behind 111, in front of 95, below 80,
    on top of 76.
    **Cảnh báo:** left/right/behind tính theo khung ảnh goal, không phải quan hệ 3-D cố định. Chúng không kiểm được
    nếu không biết hướng nhìn đó.
  - Anchor: 784/795 mô tả nhắc ít nhất một lớp trong 59 lớp detector (chair 432, table 319, window 171, plant 163,
    sofa 138, cabinet 109, bed 104…). Có nhiễu kiểu "white wall", "brown ceiling" (không có trong từ vựng).
- **Hệ quả cho thiết kế:**
  - Predicate `near` (đối xứng, theo mặt bằng) dùng được ngay.
  - Quan hệ phụ thuộc hướng nhìn không nên đưa vào predicate. Nên dùng chúng như văn bản cho kiểm SigLIP trên crop
    rộng, hoặc bỏ qua.
  - Thuộc tính màu và chất liệu là predicate SigLIP trên crop. Đây là phần neural của predicate.

## 26/11/2026 ~21:30 — Giai đoạn 1: skill `find` (worktree `.runtime/worktrees/find-skill`, nhánh `kiet/find-skill`, từ `eb82aea`, chưa commit)

| File | Nội dung |
|---|---|
| `src/neusymnav/objectnav/skill/spec.py` | `TargetSpec` (category, relations, attributes, text), `Relation` (hiện chỉ có `near`), `FindResult` (found / exhausted / budget, id vật, các lần veto) |
| `skill/profile.py` | `CategoryProfile`: **đọc** mọi thiết lập theo loại vật từ config B3 (luật xác nhận, veto, low_conf, vase, context weights). Config vẫn là nguồn duy nhất. `tuned` liệt kê cơ chế đã tinh chỉnh trên DEV. Loại ngoài luật thì báo `KeyError`, không tự bịa mặc định (chốt ở giai đoạn 3). |
| `skill/scene_objects.py` | **Một owner cho mỗi vật**, chia theo nhãn: loại đích thuộc `CandidateMemory` (id `g<cid>`), nhãn khác thuộc `ContextObjects` (id `c<n>`, gộp theo nhãn, tầng và hộp nới 0,6 m). `SceneView` đọc cả hai. |
| `skill/predicates.py` | `NearPredicate`: khoảng cách mặt bằng từ footprint ứng viên tới hộp anchor ≤ `max_m`. Trả về accept, reject, hoặc pending (chưa thấy anchor). |
| `skill/find.py` | `FindPolicy(PaperB3Policy)`: spec lấy từ `episode.target_spec`, mặc định là category; predicate chạy sau veto của B3; ghi `rec['find']`. |
| `paper/b0.py` | hook rỗng `_on_other_detection` cho detection mà memory không sở hữu; đưa `projected.get` lên đầu vòng lặp (cùng giá trị) |
| `paper/b3/policy.py` | sửa bộ đếm `context_prior.choices/changed` trên đường của B3 (chỉ ghi, không đổi quyết định) |
| `tools/objectnav/run_paper_episodes.py`, `paper/run_dev60.sh` | thêm `--policy find` |
| `tests/test_objectnav_find_skill.py` | 9 test, trong đó có test "spec trơn ra đúng quyết định của B3" (positions, events, end_reason trùng nhau) |

- **Kiểm chứng:** `PYTHONPATH=src:tests .venv/bin/python -m pytest -q tests/test_objectnav_paper.py tests/test_objectnav_paper_b0.py tests/test_objectnav_b3.py tests/test_objectnav_b1_ctx.py tests/test_objectnav_b1_plant.py tests/test_objectnav_b1_vlm.py tests/test_objectnav_find_skill.py`
  → 66 passed, exit 0.
- **Giới hạn v0** (đã ghi trong code):
  - Ứng viên bị `pending` sẽ bị B0 loại vĩnh viễn, không xét lại khi anchor xuất hiện sau. Việc này để giai đoạn 2.
  - Chưa có predicate thuộc tính và chưa có `scope` theo phòng.
- **Trạng thái:**
  - implemented và correctness-verified bằng unit test.
  - **Chưa runtime-validated.** Cổng L1 (quỹ đạo `--policy find` + config v5 trùng v5 trên smoke12 và DEV60) cần sim,
    nên chạy sau khi ablation `noctx` xong (một sim một lúc).


## 26/11/2026 ~23:00 — Giai đoạn 2a: adapter InstanceNav, revival, nghiên cứu oracle anchor (worktree `kiet/find-skill`, chưa commit)

Trong lúc ablation `noctx` chạy (52/180 tập, khoảng 165 s/tập), làm các việc chỉ cần CPU.

### Adapter episode InstanceNav
| File | Nội dung |
|---|---|
| `src/neusymnav/objectnav/instance_episodes.py` | `InstanceEpisode(Episode)` có thêm `goal_key`, `intrinsic`, `extrinsic`, `target_spec=None`. `goals` chỉ chứa **một** instance đích, nên scorer ObjectNav, view point và `failure_evidence` (`ep.goals`) chạy nguyên trạng và hiểu theo instance. Loader từ chối nguồn không nhất quán (thiếu goal, thiếu text, lệch loại, không có view point, trùng uid). Gốc dữ liệu: `NEUSYMNAV_INSTANCENAV`, mặc định `~/dl/instancenav`. |
| `episodes.py` | `load_episode_set('iin_text', ...)` chuyển sang loader trên, nên runner, scorer và các tool cũ nhận `--set iin_text` mà không phải sửa. Đã kiểm trên Python 3.9 của Habitat. |
| `tools/objectnav/make_instance_splits.py` → `configs/objectnav/splits/iin_text-val-{dev,smoke,test,test180}.json` | **dev** = 160 tập trong 6 scene DEV của ObjectNav (nơi v5 đã tinh chỉnh) dùng làm L2 DEV. **test** = 840 tập còn lại, chỉ để báo cáo. **smoke** = 12 tập (2 mỗi loại, lấy từ dev). **test180** = mẫu có seed 20261127 từ test. |
| `tools/objectnav/score_trajectories.py` | thêm `--success-m` (mặc định 0,1; dùng 1,0 khi báo tiêu chí InstanceNav/GOAT kèm theo) |
| `tools/objectnav/paper/run_dev60.sh` | `NSNAV_SET=iin_text` chạy InstanceNav, manifest mặc định `<set>-val-dev.json`, chấm thêm `trajectories-1m-*` |

Baseline **v5-naive** = `NSNAV_SET=iin_text bash tools/objectnav/paper/run_dev60.sh <name> find configs/objectnav/paper-b3-v5.json`
(`target_spec=None` nên tìm theo loại vật trơn). Chưa chạy vì đang có sim khác.

### Revival cho ứng viên bị predicate veto
Khi spec có relation, `FindPolicy._act_explore` kiểm lại mọi ứng viên mang lý do `predicate_pending:*` hoặc `predicate_reject:*`.
Thấy thêm anchor chỉ có thể làm anchor gần nhất gần hơn, nên reject cũng có thể chuyển thành accept.
Ứng viên được accept quay lại pool đã xác nhận, và veto CLIP sẽ chạy lại ở lần STOP sau.
Spec trơn không đi qua nhánh này (giữ cổng L1). Test: anchor chỉ xuất hiện sau bước veto → có sự kiện `revive`, tập kết thúc ở `confirmed_target`.

### Nghiên cứu oracle: anchor trong mô tả có tách được vật đích không? (`tools/objectnav/instance/anchor_study.py`, chỉ phía evaluator)
- **Hộp GT:**
  - HM3D để `aabb`/`obb` của semantic object bằng 0, nên hộp được tính từ `<scene>.semantic.glb`: màu đỉnh tuyến tính (ushort), mã hex trong annotation là bản sRGB của màu đó (508/509 màu khớp chính xác).
  - Không có transform node. Hộp của chair_8 chứa đúng vị trí goal của IIN.
  - Tool: `tools/objectnav/instance/hm3d_instances.py`, chỉ cần numpy.
- **Cách làm:**
  - Anchor = nhãn taxonomy-v1 (tên + alias) xuất hiện trong phần extrinsic, bỏ nhãn của chính loại đích.
  - Vật gây nhiễu = các instance cùng loại trong scene (lấy từ goals của ObjectNav v2).
  - `near` = khoảng cách hộp mặt bằng ≤ r, với chiều cao anchor trong [đáy − 0,3, đỉnh + 1,5] m.
  - Có họ nhãn: text "carpet" ứng với HM3D "rug"; "table" ứng với mọi loại bàn; anchor cụ thể ứng với chính nó và tên chung.
  - Chọn đều ngẫu nhiên trong các instance có điểm cao nhất; nếu không instance nào > 0 thì chọn đều trên tất cả.
- **Kết quả** (`runs/objectnav/l2-anchor-study/summary.json`; chọn r trên DEV, TEST chỉ để xác nhận):

| P(chọn đúng vật đích) | naive (1/n) | AND cứng | OR | **count** (nhiều anchor gần nhất) |
|---|---|---|---|---|
| DEV r=0,5 m (110 goal có anchor) | 0,174 | 0,226 | 0,216 | **0,288** |
| TEST r=0,5 m (548 goal) | 0,168 | 0,240 | 0,218 | **0,305** |
| TEST r=1,0 m | 0,168 | 0,239 | 0,207 | 0,286 |

  - Với AND cứng, vật đích có mọi anchor gần chỉ chiếm 32–37% (TEST, r 0,5–1 m). Nghĩa là **veto cứng như predicate v0 làm mất vật đích ở khoảng 2/3 số tập.**
  - Chỉ dùng mô tả bản nháp, chưa có họ nhãn: AND cứng (khi không instance nào qua thì không chọn) còn **thấp hơn** naive (0,116 so với 0,168).
  - Tỷ lệ vật đích có anchor trong vòng 1 m, theo từng anchor: table 169/209, pillow 86/101, lamp 60/66, dining table 69/74, carpet 74/103; window 90/171, vase 20/82, painting 26/74, bottle 2/25.
  - 137/795 goal không có anchor nào thuộc taxonomy. Mô tả hay nhắc tường, sàn, trần, và những thứ này không phải anchor.
- **Kết luận cho thiết kế:**
  1. Predicate phải cho **điểm mềm** để xếp hạng ứng viên (`count`), không phải veto. `accept/reject/pending` giữ lại làm dấu vết, còn quyết định STOP dùng điểm.
  2. Quan hệ `near` một mình có trần khoảng 0,30 ngay cả với perception hoàn hảo. Để tiến xa hơn cần **thuộc tính** từ phần intrinsic (màu, chất liệu: SigLIP trên crop ứng viên). Cả L2 lẫn L3/L4 đều cần cơ chế "chấm điểm, rồi khám phá tiếp hay dừng".
  3. Luật dừng đề xuất: dừng ngay khi có ứng viên đạt điểm tối đa (mọi anchor gần, thuộc tính khớp); nếu không, khám phá tiếp tới hạn bước rồi đến ứng viên điểm cao nhất. Ngưỡng và hạn bước chọn trên L2 DEV.
- **Chưa được chứng minh:**
  - Con số oracle giả định đã thấy hết instance và perception hoàn hảo. Khi chạy thật sẽ thấp hơn, chưa đo.
  - Cũng chưa đo được phần đóng góp của thuộc tính.


## 27/11/2026 ~00:30 — Giai đoạn 2b: điểm mềm, parser text, hàng đợi sim (worktree `kiet/find-skill`, chưa commit)

Thiết kế đổi theo kết quả nghiên cứu oracle: veto cứng làm mất vật đích ở khoảng 2/3 số tập.

| File | Nội dung |
|---|---|
| `skill/text_parse.py` | Parser theo luật, không dùng model. Anchor = nhãn taxonomy trong phần extrinsic, bỏ nhãn của chính loại đích (gồm cả `target_labels`, ví dụ vase của plant). Mỗi anchor thành `near(anchor, near_m)`; phần intrinsic giữ làm thuộc tính dạng text. **Họ nhãn** (table ⊃ dining/coffee table, desk; carpet ↔ rug; lamp ↔ floor lamp; shelf ↔ bookcase) có một nguồn duy nhất ở đây, dùng chung cho predicate và `anchor_study.py` (kết quả nghiên cứu trùng từng byte sau khi gộp). |
| `skill/scene_objects.py` | `SceneView.objects(labels)` nhận tập nhãn. Nhãn detector được ánh xạ sang loại đích cho memory, ví dụ anchor `television` tìm thấy ứng viên `tv_monitor`. |
| `skill/find.py` | `FindConfig(PaperB3Config)` thêm khối `find {parse, near_m, settle_step}`. **Điểm = số relation thỏa.** Luật dừng hai pha: (1) trước `settle_step` chỉ dừng khi khớp đủ; khớp một phần thì hoãn (`predicate_partial:k/n`), được chấm lại khi khám phá và quay lại pool khi khớp đủ; (2) từ `settle_step`, hoặc khi hết frontier, đi tới ứng viên hoãn có điểm cao nhất (hòa thì chọn gần nhất), và dừng ở ứng viên nào có điểm ≥ cao nhất đã biết. Spec trơn không đi qua nhánh nào trong số này. |
| `configs/objectnav/find-iin-v1.json` | v5 giữ nguyên + `find {parse: iin_text, near_m: 0.5, settle_step: 300}`. `near_m` chọn từ oracle trên L2 DEV; `settle_step` là giá trị đặt trước, chưa tinh chỉnh. |
| `tools/objectnav/skill/l1_gate.py` | So hai run theo từng tập (positions, steps, called_stop, end_reason); exit 0 chỉ khi trùng hết. |

- Parser trên L2 DEV (160 tập) cho số relation: 0 relation ở 20 tập, 1: 32, 2: 40, 3: 29, 4: 18, 5: 13, ≥ 6: 8.
- **Kiểm chứng:** 9 file test (paper, paper_b0, b3, b1_ctx, b1_plant, b1_vlm, find_skill 13, instance_episodes 6, episodes 6) → **82 passed**, exit 0.
- **Cổng L1 đổi cách so:**
  - Run tham chiếu `paper-b3-v5-dev60` được chạy với `b3/policy.py` cũ hơn (sha `47f7a97e`, khác bản trong PR).
  - Vì vậy cổng giờ chạy `b3` và `find` với config v5 trên smoke12 **từ cùng worktree** và đòi hai bên trùng nhau.
  - Phép so `b3` của worktree với dev60 cũ chỉ in ra để tham khảo.
- **Môi trường chạy từ worktree:**
  - Symlink `.venv`, `local-assets`, `configs/demo-00806…local.json` về checkout chính; cả ba đều đã bị ignore.
  - Đã thêm dòng `/local-assets` vào `.git/info/exclude` (file local, không commit).
- **Hàng đợi sim** (nền, mỗi lúc một sim; chờ `run_dev60.sh` ablation kết thúc hẳn, kể cả bước chấm điểm và evidence):
  1. `b3-v5-gate-smoke12`, rồi `find-v5-gate-smoke12`, rồi cổng L1. Trượt thì dừng.
  2. `iin-naive-smoke12`, `iin-find-v1-smoke12`.
  3. `iin-naive-dev160`, `iin-find-v1-dev160` (so cặp với naive).
  - Log: `.runtime/worktrees/find-skill/runs/objectnav/l2-queue.log`.
  - Ước tính khoảng 165 s/tập, tổng cộng khoảng 17 giờ sau ablation.
- **Chưa được chứng minh:**
  - Chưa có số runtime nào cho L2.
  - `settle_step=300` có thể làm SPL giảm mạnh, vì phần lớn tập sẽ khớp một phần.
  - Chưa có bộ chấm thuộc tính (SigLIP trên crop với text intrinsic).

### Chưa được chứng minh
- Tác động lên SR của `clip_verify` và `low_conf` trên tập không tinh chỉnh (chỉ có số đếm quyết định, chưa ablation).
- Đóng góp của `context_prior` trong v5.
- Các số SOTA của GOAT-Bench lấy từ bản tóm tắt, chưa đối chiếu bảng gốc. Nội dung thật của CoIN-Bench trên HF chưa kiểm.
- Tính khả thi export YOLOE với từ vựng mở hơn trên iGPU.

## 27/11 04:15 — Kết quả ablation `context_prior` (holdout180, luật ghi trước)

Run `runs/objectnav/paper-b3-v5noctx-holdout180` (config `paper-b3-v5-noctx.json`, @ a8d7ba6), so cặp với `paper-b3-v5-holdout180`:

| | SR (n=180) | SPL | OSR |
|---|---|---|---|
| v5 | 114/180 (0,633) | 0,244 | 145/180 |
| v5 bỏ context_prior | 114/180 (0,633) | 0,242 | 145/180 |

Thắng 3, thua 3, net 0 (McNemar p = 1,0); SPL chênh +0,002 cho v5.
Luật: giữ nếu v5 hơn net SR ≥ +3 hoặc SPL ≥ +0,010 → không; bỏ nếu noctx ≥ v5 cả SR lẫn SPL → không (SPL thấp hơn).
**Kết luận: trung tính → giữ `context_prior`** (không có bằng chứng nó giúp L1; giữ vì skill `find` dùng chung bộ đếm vật ngữ cảnh). Không thử lại trên tập này.

## 27/11 06:15 — Hàng đợi L2: hai lỗi môi trường worktree, bước render crop thuộc tính

- Hàng đợi hỏng 2 lần trước tập đầu tiên: (1) `local-assets/` trong worktree là thư mục thật (có `.gitkeep` được track), nên symlink tạo thành `local-assets/local-assets` → nay link từng mục con của `models/` và `datasets/`; (2) thiếu `.runtime/clip-ov` (worker SigLIP) → link `clip-ov`, `detector26`, `cache` vào `.runtime/` của worktree (bị ignore). `run_dev60.sh` trả rc=0 dù bước run hỏng, nên hàng đợi giờ kiểm tra `== run exit 0` trong REPORT; cổng L1 cũng trượt đúng khi 0 tập được so.
- Thêm nghiên cứu oracle thuộc tính (EVALUATOR-ONLY): `tools/objectnav/instance/attribute_crops.py` render crop mỗi vật cùng loại từ view point ObjectNav (camera paper, mask GT), `attribute_study.py` chấm SigLIP2 (cos crop × mô tả intrinsic, CPU) và so với anchor count. Thử 1 scene (4 giường, 3 goal): attr chọn đúng 3/3, prompt chỉ có tên loại 1/3 — chưa có ý nghĩa thống kê. Render dev+test được chèn vào hàng đợi ngay sau cổng L1.

## 27/11 07:01 — Cổng L1 QUA; crop thuộc tính đã render

- **Cổng L1 (runtime):** `find` + config v5 so với `b3` + config v5, cùng worktree @ eb82aea (chưa commit), hm3d_v2 smoke12: **12/12 tập trùng** (position, steps, called_stop, end_reason). Thông tin thêm: b3 worktree so với run cũ `paper-b3-v5-dev60` cũng 12/12 trùng. → skill `find` với spec trơn = v5: implemented, correctness-verified, **runtime-validated trên smoke12** (chưa chạy DEV60 đầy đủ).
- Crop oracle: dev 186 vật, test 959 vật (`runs/objectnav/l2-attr-crops/`, ~6 phút GPU). Chấm SigLIP chạy CPU song song với sim InstanceNav smoke12 (bắt đầu 07:01).

## 27/11 ~07:30 — Nghiên cứu oracle thuộc tính: SigLIP trên crop tách được vật đích (EVALUATOR-ONLY)

`tools/objectnav/instance/attribute_study.py`, kết quả `runs/objectnav/l2-attr-study/summary.json`. Crop từ mask GT tại view point ObjectNav (≤ 3 crop/vật, chọn theo số pixel), điểm = trung bình cos(crop, text intrinsic) với SigLIP2-base (mô hình của B3, CPU, text cắt 64 token). Chỉ tính goal mà mọi vật cùng loại đều có crop (bỏ 132 goal thiếu crop, 16 goal chỉ có 1 vật).

P(chọn đúng vật đích):

| | naive 1/n | cat (đối chứng: prompt chỉ tên loại) | anchor count (0,5 m) | **attr** | count + 1·z(attr) | count + 2·z(attr) |
|---|---|---|---|---|---|---|
| DEV (112 goal) | 0,159 | 0,188 | 0,264 | **0,357** | 0,420 | 0,411 |
| TEST (535 goal) | 0,165 | 0,166 | 0,268 | **0,316** | 0,355 | 0,359 |

- Đối chứng `cat` ≈ naive → phần tăng đến từ nội dung mô tả, không phải do crop vật đích đẹp hơn.
- Thuộc tính một mình (×1,9 so với naive trên TEST) tốt hơn anchor count; kết hợp tốt nhất (≈0,36, ×2,2). Trọng số w ∈ [1, 2] ổn định trên cả hai tập; chọn w = 1 theo DEV.
- Theo loại (TEST, attr vs naive): bed 0,53/0,24, sofa 0,57/0,36, plant 0,35/0,16, chair 0,21/0,08, tv 0,29/0,25, toilet 0,39/0,38 (toilet trắng giống nhau — thuộc tính gần vô dụng).
- **Giới hạn:** đây là trần với perception hoàn hảo và crop gần, rõ; crop lúc runtime (bbox detector, xa, che khuất) sẽ kém hơn. Quyết định: **làm bộ chấm thuộc tính runtime** (điểm = số quan hệ + w·z(attr) trong các ứng viên đã thấy), cổng bằng dev160 so với `find-iin-v1`.

## 27/11 ~08:00 — `find-iin-v2`: thuộc tính SigLIP vào lựa chọn settle (worktree sandbox `kiet/find-attr`, chưa commit)

- **Vì sao sandbox:** hàng đợi sim đang chạy code của `find-skill`; sửa `src/` ở đó sẽ đổi code của các run kế tiếp. `kiet/find-attr` (`.runtime/worktrees/find-attr`, từ eb82aea) = bản sao trạng thái chưa commit của `find-skill` (tracked diff giống hệt, đã `diff`) + phần thuộc tính. Gộp lại vào `find-skill` sau khi hàng đợi xong.
- **Phân bố điểm (oracle):** không có ngưỡng tuyệt đối dùng được — trung vị cos của vật đích 0,120 (TEST) so với trung vị vật nhiễu 0,102 nhưng p75 vật nhiễu 0,119; τ = 0,10 giữ 79 % goal và 53 % vật nhiễu. → thuộc tính **chỉ dùng để xếp hạng**, không làm veto.
- **Code:**
  - `tools/objectnav/instance/export_instance_texts.py`: embedding 755 mô tả intrinsic (SigLIP2 HF, CPU, không prefix, 64 token) → `local-assets/models/b3/siglip2-base-patch16-224/instance_texts/iin_text-val.npz`, khóa sha256 của text. Đây là lệnh đầu vào của agent, không phải GT.
  - `skill/find.py`: `find.attr = {texts, weight}`; crop vật đích được giữ khi spec có thuộc tính; `_attr(cand)` = cos(crop tốt nhất, text) (cache theo crop); `_ranked` = số quan hệ + w·z(cos trong các ứng viên đang chờ), không có crop → z = 0, hòa → gần hơn; ứng viên settle đã chọn được phép dừng dù k thấp hơn ứng viên khác (tránh vòng lặp). Pha search không đổi; spec không có quan hệ vẫn đi như v5 (giới hạn đã biết của v2).
  - `configs/objectnav/find-iin-v2.json` = v1 + `attr` (w = 1, theo DEV oracle).
- **Kiểm chứng:** 85 test qua (thêm 3 test thuộc tính); embedding ảnh của worker OpenVINO khớp HF (cos min 0,987, mean 0,993 trên 24 crop) → số oracle áp dụng được cho runtime.
- **Hàng đợi 2** (`l2_queue_v2.sh`): chạy sau khi hàng đợi 1 báo "queue done": `iin-find-v2-smoke12`, rồi `iin-find-v2-dev160`, so cặp với `iin-find-v1-*`.
- **Chưa chứng minh:** tác dụng runtime (crop detector xa/che khuất), tần suất episode thực sự vào pha settle.

### 27/11 08:25 — smoke12 L2 đầu tiên (iin_text, 12 tập, @ eb82aea + find-skill chưa commit)
- iin-naive-smoke12 (paper-b3-v5, bỏ qua văn bản): SR 3/12 (0.1 m), 4/12 (1 m), SPL 0.157, OSR 0.417.
- iin-find-v1-smoke12: SR 4/12 (0.1 m), 5/12 (1 m), SPL 0.161, OSR 0.750; cặp vs naive: wins 1, losses 0, p = 1.0.
- Chỉ là smoke (n = 12, CI rộng): OSR tăng mạnh (agent đi qua đúng vật hơn) nhưng reached-without-success 5 — cần dev160 để kết luận. dev160 naive đang chạy.

### 27/11 09:40 — công cụ so cặp L2 (find-attr, CPU, không đụng sim)
- `tools/objectnav/instance/l2_compare.py` (+ `tests/test_l2_compare.py`, 2 pass): so cặp 2 run trên tập chung, SR 0.1 m/1 m, McNemar, phân loại kết cục L2 (ok / near_ok / wrong_instance / stop_elsewhere / passed_goal / never_reached; wrong_instance = STOP trong 1 m (mặt bằng, cùng tầng ±0.5 m) của view point một instance cùng loại khác), ma trận chuyển ref→new, chia nhóm n (1, 2–3, ≥4), có/không anchor, theo loại.
- smoke12 v1 vs naive: dừng nhầm instance 5/12 → 3/12 (1 chuyển thành ok, 1 thành stop_elsewhere); n≥4: SR 0.143 → 0.286.
- Watcher `l2_compare_watch.sh` (scratchpad) tự chạy so cặp khi mỗi cặp dev160/v2 có điểm, ghi `[cmp]` vào l2-queue.log.
- Thời lượng: dev160 naive ~353 s/tập (11 tập đầu) → ~16 h mỗi run dev160; cả hàng đợi (naive, v1, v2 smoke, v2 dev160) ~48 h.

### 27/11 10:10 — đọc lỗi find-iin-v1 smoke12 (8 tập không ok; trajectories + evidence, chỉ đọc)
| tập | n | anchor | kết cục v1 | nguyên nhân |
|---|---|---|---|---|
| wcojb4TFT35/809 | 4 | desk, lamp, mirror, window | stop_elsewhere (naive: wrong_instance) | g1 = 3/4 (thiếu mirror, chưa thấy) bị hoãn ở bước 15; robot khám phá rồi xuống cầu thang (y 2.79 → 2.2). Settle (exhausted, bước 192) chọn g1 → `approach_goal_reached_far` sau 2 bước, g3 → `approach_no_path`, g5 → `approach_no_path` → `frontiers_exhausted`, không STOP. Lỗi: hoãn ứng viên gần-đủ rồi rời tầng, không quay lại được. |
| wcojb4TFT35/808 | 4 | dresser | wrong_instance | dresser không bao giờ được detect (seen 0) → mọi giường 0/1, settle chọn giường gần nhất (g7). Thuộc tính ("gỗ đỏ nâu") có thể giúp. |
| wcojb4TFT35/826 | 8 | cabinet | wrong_instance | anchor phổ biến: g8 có cabinet cách 0.13 m → full match, dừng sai. Quan hệ không đủ phân biệt; cần thuộc tính. |
| LT9Jq6dN3Ea/265 | 23 | — | wrong_instance | mô tả không có anchor ("no objects…"); 23 cây cùng loại. v2 không giúp (thuộc tính chỉ ở settle). |
| LT9Jq6dN3Ea/236 | 26 | book, bowl, table, vase, window | near_ok | dừng 0.44 m cạnh g3 (2/5, settle 300) — đúng vật ở 1 m, không đạt 0.1 m. |
| LT9Jq6dN3Ea/228, TEEsavR23oF/337, qyAac8rV8Zk/766 | 3 | — | passed_goal / never_reached | lỗi ObjectNav: không thấy/không xác nhận (337: sofa đích bị clip_verify loại là "armchair"). |
Hệ quả cho v3: (1) hoãn ứng viên rồi bỏ đi xa/khác tầng là rủi ro — cần settle sớm khi sắp rời khu vực của ứng viên tốt nhất, hoặc khi điểm k = n − 1 mà anchor thiếu chưa thấy sau khi đã quét quanh nó; (2) thuộc tính cần dùng cả khi full match (826) và khi không có anchor (265), nhưng chỉ có nghĩa khi đã thấy ≥ 2 ứng viên → cần một quy tắc "khảo sát rồi chọn" có ngân sách.

### 27/11 10:20 — phác thảo find-iin-v3 (chưa code; sẽ làm ở worktree riêng vì find-attr là code của hàng đợi v2)
1. **Settle cục bộ trước khi rời đi**: khi ứng viên hoãn tốt nhất có k = n − 1 (hoặc k ≥ 1 khi n = 1) và frontier được chọn kế tiếp xa nó > R m hoặc khác tầng → settle luôn lên nó thay vì đi tiếp (sửa 809). R chỉnh trên dev160.
2. **Không kết thúc tay không**: nếu settle thất bại trên mọi ứng viên vì lý do di chuyển (MOTION_REASONS), cho phép B0 `revisit` (đã có cơ chế, hiện tắt trong v5) cho ứng viên tốt nhất thay vì `frontiers_exhausted`.
3. **Thuộc tính khi không có anchor / full match mơ hồ** (265, 826): khi đã có ≥ 2 ứng viên cùng loại được crop, chọn theo k + w·z như settle; khi mới có 1, chỉ dừng nếu sim của nó không thấp hơn ngưỡng tương đối … (không có ngưỡng tuyệt đối — oracle 27/11) → cần một ngân sách "khảo sát" (ví dụ tới bước 150) trước khi chấp nhận ứng viên đầu tiên. Rủi ro: SPL giảm, n = 1 chậm hơn; đo theo nhóm n.
Thứ tự đánh giá: từng thay đổi riêng trên smoke12, sau đó dev160 cho bản gộp (≈16 h/run).

### 27/11 11:00 — vì sao dev160 chậm (17 tập đầu)
- Không phải chậm mỗi bước (804 ms/bước so với 1001 của v5 rest473) mà do tập dài: 9/17 chạm 500 bước (v5 rest473: 9%).
- (1) Manifest xếp theo cảnh: 17 tập đầu đều là TEEsavR23oF — cảnh khó với v5 ngay cả ở ObjectNav (dev60 + devx107: 9/28 chạm 500 bước); nhiều tập không hề xác nhận được vật (ví dụ 332: "bed" chỉ có điểm 0.30–0.49, bị nhầm sofa).
- (2) Tập IIN xa hơn: geodesic tới đích median 7.3 m (IIN val) so với 4.8 m (ObjectNav val); dev160 6.6 m; TEEsavR23oF 9.1 vs 6.1, LT9Jq6dN3Ea (58 tập của dev160) 10.5 vs 6.1. Geodesic IIN tính tới MỘT instance, ObjectNav tới instance gần nhất.
- Ước lượng: dev160 ~14–18 h mỗi run; test840 (cảnh mới) ~3–4 ngày mỗi config.

### 27/11 15:20 — iin-naive-dev160 xong (08:25 → 13:41, 5.2 h; ước lượng 16 h ở trên sai vì 17 tập đầu thuộc cảnh khó TEEsavR23oF)
- SR 37/160 = 0.231 [0.169, 0.300] (0.1 m), 46/160 = 0.287 (1 m); SPL 0.101; OSR 0.306; 19/160 chạm 500 bước, median 76.5 bước.
- Kết cục L2 (l2_compare.py): ok 37, near_ok 9, **wrong_instance 86 (53.7%)**, stop_elsewhere 9, passed_goal 7, never_reached 12.
- Theo n: n=1 (5) SR 0.600; n=2–3 (29) 0.241, sai instance 0.276; n≥4 (126) 0.214, sai instance 0.619. Có anchor 141, không anchor 19.
- Theo loại: chair 81 tập, SR 0.160, sai instance 0.667; toilet 0.625; sofa 0.312; bed 0.176; plant 0.182; tv 0.250.
- Ý nghĩa: naive tìm được ĐÚNG LOẠI ở ~80% tập (ok + near_ok + wrong_instance = 132/160) nhưng dừng nhầm instance ở 86 tập → dư địa của L2 là nhóm này; 28 tập còn lại là lỗi ObjectNav. iin-find-v1-dev160 bắt đầu 13:41.

### 27/11 23:40 — iin-find-v1-dev160 xong (13:41 → 23:25, 9.7 h) — paired vs naive (l2_compare.py)
- SR@0.1 m 37 → 44 (wins 16, losses 9, net +7, McNemar p 0.230); SR@1 m 46 → 57 (wins 21, losses 10, net +11, p 0.071). SPL 0.101 → 0.078 (giảm: đi thêm để kiểm anchor). OSR 0.306 → 0.569.
- Kết cục: wrong_instance 86 → 61 (53.7% → 38.1%); ok 37 → 44; near_ok 9 → 13; **stop_elsewhere 9 → 21**; passed_goal 7 → 8; never_reached 12 → 13.
- Chuyển: wrong_instance → ok 13, → near_ok 7, → stop_elsewhere 9; ok → wrong_instance 4, → stop_elsewhere 3, → near_ok 1, → passed_goal 1.
- Nhóm: n≥4 (126) SR 0.214 → 0.270, sai instance 0.619 → 0.452; n=2–3 (29) 0.241 → 0.310; **n=1 (5) 0.600 → 0.200**; no_anchor (19) không đổi (đúng thiết kế). chair 0.160 → 0.247; bed 0.176 → 0.235; sofa 0.312 → 0.438; toilet 0.625 → 0.500; plant 0.182 → 0.136.
- **Lỗi hệ thống — settle khác tầng**: 5 tập kết thúc `frontiers_exhausted` không STOP sau settle (bCPU9suPUw9/454, 455, qyAac8rV8Zk/769, wcojb4TFT35/809, 811). Cả 5: ứng viên hoãn ở tầng xuất phát, robot đổi tầng (y giảm 0.4–2 m), settle (do hết frontier ở tầng mới) → `approach_no_path` / `approach_goal_reached_far` cho mọi ứng viên → dừng tay không. 454, 455 là n = 1 (naive ok) — chính là 2 tập thua ở n = 1.
- Các thua khác (238, 258, 469, 616, 813, 771): settle ở bước 300 chọn ứng viên k = 1–2 sai → dừng nhầm; đây là chỗ thuộc tính (v2) nhắm tới.
- Kết luận tạm: văn bản giúp thật (sai instance −25 tập), chưa có ý nghĩa thống kê ở 0.1 m; lỗi khác tầng là ưu tiên sửa số 1 (cùng lỗi có trong v2 đang chạy).

### 28/11 08:30 — level guard (v3 bước 1) + phân tích 61 tập wrong_instance của v1 (CPU)
**Code** (worktree mới `.runtime/worktrees/find-v3`, nhánh kiet/find-v3 từ eb82aea + trạng thái find-attr, tracked diff đã đối chiếu trùng; chưa commit):
- `find.level_guard_m` (tùy chọn): lưu độ cao base robot khi hoãn mỗi ứng viên; khi robot lệch > guard (0.3 m < level_change 0.5 m của bản đồ) → settle `level_change`; settle chỉ nhắm ứng viên hoãn ở mức bản đồ hiện tại. Không có khóa thì mọi quyết định như cũ. Config `find-iin-v1g.json`, `find-iin-v2g.json`. Test: 2 test mới, 20 pass (find skill + l2_compare).
- `tools/objectnav/instance/gated_subset.py`: `select level` chọn tập có hoãn rồi đổi độ cao (siêu tập của điều kiện kích hoạt) + 5 tập kiểm tra; `merge` ghép run tập con với run gốc, từ chối nếu tập kiểm tra khác run gốc. Trên v1 dev160: 17 kích hoạt + 5 kiểm tra.
- Hàng đợi `l2_guard_queue.sh` (scratchpad): chờ v2 xong → chọn nền v2 nếu SR@0.1 m v2 ≥ v1, ngược lại v1 → chạy tập con → merge → so với nền và naive.

**61 tập wrong_instance của v1** (ánh xạ tọa độ bản đồ (x, y) = habitat (x, −z), kiểm trên 44 tập ok: median 0.27 m giữa ứng viên dừng và vật đích):
- Cơ chế dừng: settle chọn sai 38, khớp đủ nhưng sai vật 12, không có quan hệ (no_anchor) 11.
- **Vật đích chưa từng là ứng viên: 32/61** → xếp hạng (quan hệ hay thuộc tính) không thể cứu. Trong đó 16 tập settle ở bước 300 rồi dừng ở bước 306–448 (agent dừng trước khi thấy đích; 5 tập robot từng đi qua < 1 m của đích); 16 tập dừng sớm (bước 15–223) không settle: 8 no_anchor + 8 khớp đủ 1–2 quan hệ phổ biến.
- Vật đích là ứng viên nhưng thua: 27 (+2 trùng ứng viên do gộp): đích có k thấp hơn ứng viên được chọn (anchor quanh đích không được detect) hoặc chưa từng được chấm (chưa tiếp cận).
- Hệ quả: (1) thời điểm settle (300) có thể quá sớm với nhà nhiều instance — thay đổi có cổng (chỉ ảnh hưởng tập có settle_step), chạy tập con được; (2) spec ít quan hệ + anchor phổ biến cần thêm bằng chứng trước khi dừng (thuộc tính lúc full match, hoặc khảo sát); (3) phần 27 là chỗ thuộc tính/anchor detection nhắm tới.

### 28/11 09:20 — iin-find-v2-dev160 xong (00:06 → 09:10, 9.1 h)
- vs v1: SR@0.1 m 44 → 46 (wins 3, losses 1, net +2, p 0.625); SR@1 m 57 → 58 (4/3, p 1.0); SPL 0.078 → 0.080; wrong_instance 61 → 61.
- vs naive: SR@0.1 m 37 → 46 (wins 17, losses 8, net +9, p 0.108); SR@1 m 46 → 58 (21/9, net +12, **p 0.043**); wrong_instance 86 → 61.
- Thuộc tính tác động ít: 138/160 quỹ đạo trùng v1; 81 tập có settle, ứng viên settle đầu tiên khác v1 ở 26; pool settle có 1 ứng viên ở 28/81 (không có gì để xếp hạng), median 2. Mọi ứng viên settle đầu đều có crop.
- Giải thích: thuộc tính chỉ chọn giữa các ứng viên đã hoãn; 32/61 wrong_instance của v1 là vật đích chưa từng thành ứng viên → nút thắt là khám phá/thời điểm settle, không phải xếp hạng.
- Nền cho level guard: v2 (46 ≥ 44); hàng đợi guard bắt đầu.

### 28/11 09:20 — guard run bắt đầu; tập con cho settle muộn
- `iin-find-v2g-lvsub` bắt đầu 09:13 (nền v2; 17 kích hoạt từ log v2 + 5 kiểm tra).
- `gated_subset.py select settle`: điều kiện = settle bắt đầu do `settle_step`. Trên v2 dev160: **71 tập** (+5 kiểm tra) → ~5 h mỗi giá trị settle_step: không rẻ như guard; chọn 1 giá trị (ví dụ 400) thay vì quét.

### 28/11 10:50 — level guard (v2g, guard 0.3 m): tập con 22 tập (09:13 → 10:46, 1.5 h), ghép vào v2 dev160
- Lệnh: `NSNAV_SET=iin_text tools/objectnav/paper/run_dev60.sh iin-find-v2g-lvsub find configs/objectnav/find-iin-v2g.json iin-find-v2-dev160`; ghép `gated_subset.py merge` → `runs/objectnav/iin-find-v2g-dev160-merged` (worktree find-v3). Exit 0; **5/5 tập kiểm tra trùng y hệt** (bước, STOP, vị trí cuối) → thay đổi đúng là có cổng.
- Ghép dev160 vs v2: SR@0.1 m 46 → **47** (wins 1, losses 0); SR@1 m 58 → **60** (2/0); SPL 0.080 → 0.081. vs naive: SR@0.1 m 37 → 47 (18/8, p 0.075); SR@1 m 46 → 60 (22/8, **p 0.016**).
- 17 tập kích hoạt: stop_elsewhere 13 → 6. Thắng 809 (ok), 771 (near_ok). Chuyển: stop_elsewhere → wrong_instance 4 (giờ dừng cạnh instance khác cùng loại trên cùng tầng — vẫn sai, nhưng là lỗi chọn vật, không còn lỗi đổi tầng), → passed_goal 1; wrong_instance → never_reached 1; never_reached → wrong_instance 1. 253, 259 nay hết 500 bước không STOP (pool settle cùng tầng cạn) — không mất ok nào.
- Quyết định: **GIỮ** (ròng +1/+2, 0 tập ok bị hỏng). `level_guard_m: 0.3` vào bản gộp v3. Số ghép chỉ để chọn hướng; số báo cáo từ run đầy đủ.
- Chưa chứng minh: chưa chạy full dev160 với v2g (chỉ ghép); test840 chưa chạy.
- Tiếp: tập con settle muộn (settle_step 400) chọn lại từ run ghép v2g (chờ người dùng đồng ý, ~5 h).

### 28/11 10:58 — settle 400 chạy; full_rank đã code (worktree find-v4, branch kiet/find-v4, chưa commit)
- `iin-find-v2gs400-sub` bắt đầu 10:51: config `find-iin-v2gs400.json` = v2g + settle_step 400; tập con chọn lại từ run ghép v2g: 62 kích hoạt + 5 kiểm tra (~4 h).
- Phạm vi full-match trên v2g ghép: 37 tập dừng ở pha search do khớp đủ (19 ok, 12 wrong_instance, 3 stop_elsewhere, 3 near_ok); chỉ 14 tập có ứng viên khác đang hoãn lúc khớp đủ (điều kiện `fullrank` của gated_subset.py) → trần lợi ích nhỏ, có tập ok bị đe doạ.
- `find.full_rank: true` (cần `attr`): khớp đủ ở pha search được xếp hạng cùng các ứng viên hoãn bằng rank settle (k + w·z(sim)); nếu ứng viên hoãn đứng đầu → hoãn khớp đủ đó, robot tới ứng viên kia (được dừng ở k < n). Một lần mỗi tập; khớp đủ bị hoãn vẫn nằm trong pool settle. Không có key → quyết định không đổi.
- Test: `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_objectnav_find_skill.py tests/test_l2_compare.py tests/test_objectnav_instance_episodes.py tests/test_gated_subset.py` → 30 passed (exit 0).
- Hàng đợi `l2_fullrank_queue.sh` chờ s400 xong, chọn nền (v2gs400 nếu ròng ≥ +1 ở 0.1 m và ≥ 0 ở 1 m, ngược lại v2g), chạy tập con fullrank (~14 + 5 tập), ghép, so sánh.
- Chưa chứng minh: chưa chạy sim với full_rank.

### 28/11 17:05 — settle_step 400: BỎ
- `iin-find-v2gs400-sub` 10:51 → 17:02 (6.2 h, dài hơn ước 4 h vì các tập này chạy gần hết 500 bước); ghép → `iin-find-v2gs400-dev160-merged`; 5/5 kiểm tra trùng.
- vs v2g ghép: SR@0.1 m 47 → 44 (wins 6, losses 9, net −3, p 0.61); SR@1 m 60 → 55 (4/9, net −5); SPL 0.081 → 0.077. wrong_instance 65 → 59 nhưng passed_goal 9 → 14, budget+settle 3 → 9.
- Cơ chế: 6 thắng đều dừng ở bước 377–480 (thấy đích muộn rồi chọn đúng); 9 thua: 4 hết 500 bước không STOP (255, 264, 277, 819 — settle muộn, không đủ bước tới ứng viên), 5 dừng sai sau khi thấy thêm ứng viên. Đổi thời điểm settle chỉ dời lỗi giữa "chốt sớm" và "hết bước".
- Kết luận: thời điểm settle không phải đòn bẩy đơn lẻ; giữ settle_step 300. Hướng có thể khác (chưa làm): settle theo khoảng cách/bước còn lại tới ứng viên thay vì mốc cố định.
- Hàng đợi full_rank chọn nền v2g, bắt đầu 17:04 (`iin-find-v2gr-sub`, 14 + 5 tập).

### 28/11 18:10 — full_rank: BỎ; explore_text code + full dev160 bắt đầu
- `iin-find-v2gr-sub` (find-v4, `find-iin-v2gr.json`) 17:04 → 18:00; 14 kích hoạt + 5 kiểm tra (5/5 trùng). Ghép vs v2g: SR@0.1 m 47 → 46 (0/1), SR@1 m 60 → 60 (1/1); wrong_instance 65 → 65. Luật hoãn ở 8/14 tập: 1 thắng (446 → near_ok), 1 thua (618 ok → wrong_instance), 6 không đổi.
- Nguyên nhân: z-score trên pool 2 ứng viên luôn là ±1 bất kể chênh lệch sim → với spec 1 quan hệ, luật chỉ là "ai sim cao hơn thắng", nhiễu như tung đồng xu. Đúng với kết luận oracle 27/11 (sim không có ngưỡng tuyệt đối). Không sửa thêm: phạm vi chỉ 14 tập.
- `find.explore_text: a` (worktree find-v5, branch kiet/find-v5, chưa commit): hook `_view_score` trong B3 (giá trị mặc định y như cũ), FindPolicy trộn (1−a)·sim(prompt loại) + a·sim(mô tả instance). Test: `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_objectnav_find_skill.py tests/test_objectnav_b3.py tests/test_gated_subset.py tests/test_l2_compare.py` → 37 passed (exit 0).
- `iin-find-v2gt-dev160` (v2g + explore_text 0.5, full dev160, ~9 h) bắt đầu 18:02.

### 29/11 03:45 — explore_text 0.5: BỎ
- `iin-find-v2gt-dev160` (find-v5, `find-iin-v2gt.json`, full dev160) 18:02 → 03:40 (9.6 h), run exit 0.
- vs v2g (ghép): SR@0.1 m 47 → 42 (wins 4, losses 9, net −5, p 0.27); SR@1 m 60 → 57 (6/9); SPL 0.081 → 0.077; wrong_instance 65 → 65; never_reached 13 → 9 nhưng stop_elsewhere 13 → 18, passed_goal 9 → 11. Tệ nhất ở bed (0.294 → 0.118), n=2-3 (0.276 → 0.172).
- Đọc: mô tả dẫn robot tới gần vùng đích hơn một chút (never_reached −4) nhưng không biến thành STOP đúng; trộn văn bản dài làm nhiễu giá trị loại vật mà B3 v5 dựa vào. Một giá trị (0.5), không quét.
- Kết luận 28–29/11: ba hướng (settle 400, full_rank, explore_text) đều không vượt v2g. Bản L2 tốt nhất = **v2 + level_guard 0.3 (v2g)**: dev160 47/160 @0.1 m, 60/160 @1 m (ghép; vs naive 1 m p 0.016).

### 29/11 — hướng VLM: nghiên cứu oracle cặp trước khi chạy sim
- VLM local duy nhất: Qwen3-VL-2B Q4_K_M (llama.cpp CPU). B1 (20/11): câu yes/no gần như luôn "yes", A/B theo thứ tự → không dùng yes/no.
- `tools/objectnav/instance/vlm_pair_study.py` (find-v5): mỗi goal DEV một distractor (seed 20261129), crop lớn nhất của mỗi instance (crop oracle của attribute_study), hỏi "ảnh nào khớp mô tả, 1 hay 2" theo cả hai thứ tự; chỉ câu trả lời nhất quán được tính. So với SigLIP trên cùng cặp.
- Smoke 3 cặp: 18–38 s/cặp (2 câu); 2/3 trả lời "2" cả hai thứ tự (thiên vị vị trí). Chạy 100 cặp DEV (~50 min). Ngưỡng quyết định (đặt trước): chỉ viết vào find nếu P(goal) VLM ≥ SigLIP + 0.10 trên cùng cặp.
- **Kết quả 100 cặp DEV** (`runs/objectnav/l2-vlm-pair-study`, find-v5; exit 0; median 27 s/cặp): P(goal) VLM 0.675 vs SigLIP 0.690 → **không đạt ngưỡng đặt trước (+0.10)**.
- Chi tiết: 55/100 hòa (53 lần trả lời "2" cả hai thứ tự — thiên vị vị trí); khi nhất quán (45 cặp) VLM đúng 40/45 (0.89), SigLIP đúng 33/45 trên cùng các cặp đó. Ghép hậu kiểm "VLM khi nhất quán, không thì SigLIP": 0.76 (+0.07) — ý tưởng đặt ra sau khi xem số, chưa kiểm trên cặp mới, vẫn dưới ngưỡng.
- Trần tác động trong sim nhỏ: thuộc tính chỉ đổi lựa chọn ở ~26/81 settle (v2) và vật đích chỉ có trong pool ở ~27 tập wrong_instance; mỗi so sánh ~30 s CPU.
- Quyết định: **không chạy sim với VLM 2B**. Còn mở: VLM lớn hơn (cần duyệt tải; CPU sẽ chậm hơn nhiều).
- **Thử lại với logprob (29/11):** `vlm_pair_study.py --logprob`: đọc P("1"), P("2") token đầu ở cả hai thứ tự, s = (P(goal|đầu) + P(goal|sau))/2 triệt tiêu thiên vị vị trí hằng; VLM chọn goal khi s > 0.5. 100 cặp DEV mới (seed 20261130, `--exclude` các cặp của lượt đầu → distractor khác; goal có thể trùng vì DEV chỉ có 112 goal dùng được). Cùng ngưỡng +0.10 so với SigLIP trên cùng cặp. Smoke 3 cặp chạy đúng (30–38 s/cặp).
- Chỉ số chốt trước khi đọc 100 cặp logprob (đề xuất của người dùng 29/11, trùng công thức đã cài: p1 = e^l1/(e^l1+e^l2), S = (p1(A,B) + 1 − p1(B,A))/2): accuracy (S > 0.5), Brier, ECE 5 bin, thiên vị vị trí (trung bình p1 hai thứ tự), số cặp trả lời cùng chữ số; `vlm_pair_report.py`. Không đổi ngưỡng, không đổi cách tính sau khi xem; không đạt → không thử biến thể khác trên DEV.
- **Kết quả logprob, 100 cặp DEV mới** (`runs/objectnav/l2-vlm-pair-study-lp`, find-v5, exit 0; `vlm_pair_report.py`): VLM accuracy **0.73** vs SigLIP **0.71** (+0.02) → **không đạt ngưỡng +0.10**. Brier 0.165; **ECE 0.031** (hiệu chỉnh tốt); thiên vị vị trí p1 trung bình 0.295 (nghiêng mạnh về ảnh 2); 49/100 cặp trả lời cùng chữ số hai thứ tự; VLM đúng–SigLIP sai 14, ngược lại 12.
- Hiệu chỉnh theo bin: độ tự tin 0.5–0.6 (39 cặp) đúng 0.54; ≥ 0.7 (49 cặp) đúng ~0.90. Tức là VLM chỉ có tín hiệu ở khoảng một nửa số cặp; ở nửa còn lại thiên vị nuốt tín hiệu.
- Quyết định (theo luật đã chốt): **dừng hướng VLM 2B cho L2**, không thử biến thể khác trên DEV. Giả thuyết ghi lại cho sau (không kiểm trên DEV này): "chỉ nghe VLM khi max(S, 1−S) ≥ 0.7, còn lại SigLIP" — cần tập mới hoặc model lớn hơn để kiểm.

### 29/11 — anchor-guided exploration (hướng 1): nghiên cứu offline, code, hàng đợi sim (worktree find-v5, chưa commit)
- **Nghiên cứu offline** (EVALUATOR-ONLY, `tools/objectnav/instance/anchor_explore_study.py` trên `iin-find-v2g-dev160-merged`; chỉ đọc bản ghi policy + view point GT):
  - 47 tập thất bại mà vật đích chưa bao giờ thành ứng viên (centroid ứng viên cùng loại trong 1,5 m của view point đích). Trong đó robot **đã detect một anchor trong vòng 2 m / 3 m của đích ở 20 (43 %) / 26 (55 %) tập**. Trên các tập ok là 92 %.
  - Nhưng anchor phổ biến: trung vị tỉ lệ vật anchor đã thấy nằm gần đích (2 m) chỉ **0,06** ở nhóm này. Điểm thưởng kiểu max theo anchor sẽ kéo robot về phía vật nhiễu.
  - Điểm mật độ (số quan hệ khác nhau có anchor trong R quanh một điểm): ở 36 tập nhóm trên có quan hệ, vùng đích đứng đầu duy nhất chỉ ở **1 tập (R 1,5 m) / 5 tập (R 2,5 m)**; hòa hoặc bị vượt ở 11 / 13; quanh đích không có anchor nào được thấy ở 24 / 18 (script tạm trong scratchpad, không giữ).
  - Trần lợi ích vì vậy nhỏ (khoảng 5–13 tập). Lưu ý: số này đo trên quỹ đạo không có điểm thưởng; có điểm thưởng thì robot thấy anchor khác đi.
- **Code** `find.anchor_explore = {bonus_m, radius_m, sigma_m}` (`skill/find.py`, `_frontier_scores` của FindPolicy): điểm frontier của B3 trừ thêm `bonus_m · mean_quan hệ max_anchor exp(−d/sigma)`, chỉ tính anchor trên tầng hiện tại và trong `radius_m`. Lấy trung bình theo quan hệ để ưu tiên chỗ có nhiều loại anchor (đúng hướng của oracle "count"). Không có khóa hoặc spec không có quan hệ thì quyết định không đổi. Ghi `find.anchor_explore_counts` (choices / active / changed).
- Config `find-iin-v2ga.json` = v2g + `anchor_explore {bonus_m 4.0, radius_m 3.0, sigma_m 1.5}`. bonus_m, sigma_m lấy theo context prior của v5; radius_m 3 m theo nghiên cứu offline. Đều là giá trị đặt trước, chưa tinh chỉnh. Test kiểm config v2ga chỉ khác v2g ở khóa này.
- **Kiểm chứng:** `PYTHONPATH=src:tests .venv/bin/python -m pytest -q` trên 11 file (find_skill, b3, paper, paper_b0, b1_ctx, b1_plant, b1_vlm, gated_subset, l2_compare, instance_episodes, episodes) → **97 passed**, exit 0 (3 test mới).
- **Hàng đợi** (nền, một sim): `iin-find-v2ga-smoke12` → `iin-find-v2ga-dev160` (full, không có tập con vì thay đổi chạm mọi tập có quan hệ; khoảng 9–10 h) → `l2_compare.py` so với `iin-find-v2g-dev160-merged`. Log `runs/objectnav/l2-anchor-queue.log` (find-v5).
- **Luật đặt trước:** giữ nếu net SR@0,1 m ≥ +3 so với v2g và SR@1 m không giảm; ngược lại bỏ. Không quét tham số trên DEV nếu không qua.
- **Chưa chứng minh:** chưa có số runtime. Tham chiếu v2g là số ghép, không phải run đầy đủ.
- **29/11 09:23 — smoke12 v2ga xong** (0,6 h, 191 s/tập), chưa có số dev160:
  - So với v2g trên 12 tập này: SR@0,1 m 5 → 5, SR@1 m 6 → 6, không tập nào đổi kết cục; 11/12 quỹ đạo trùng hệt.
  - Điểm thưởng có tác dụng (`active`) ở 205/333 lần chọn frontier, nhưng chỉ **đổi lựa chọn 2 lần**.
  - Giả thuyết: lấy trung bình trên n quan hệ (thường 3–6) làm điểm thưởng nhỏ so với path cost và value map. Không đổi tham số trên DEV (luật đặt trước).
  - dev160 bắt đầu 09:23. Run resume được: tập nào xong thì bỏ qua khi chạy lại.

### 29/11 ~10:00 — kế hoạch báo cáo L2 trên val1000 (người dùng duyệt 29/11)
- `tools/objectnav/instance/l2_val1000_queue.sh` (worktree find-v5) chạy các bước sau và resume được (chạy lại cùng lệnh):
  1. chờ hoặc hoàn tất `iin-find-v2ga-dev160`;
  2. **cổng** v2ga so với v2g trên dev160: giữ v2ga nếu net SR@0,1 m ≥ +3 và net SR@1 m ≥ 0, ngược lại giữ v2g (luật đặt từ trước);
  3. chạy config được giữ trên test840 → `iin-find-<v>-test840`;
  4. ghép dev160 + test840 thành `iin-find-<v>-val1000/REPORT.txt`: SR/SPL ở 0,1 / 0,25 / 1 m (ngân sách 500 bước) cho dev160, test840, val1000, kèm số tập hết ngân sách mà không STOP.
- Log: `runs/objectnav/l2-val1000-queue.log`. Thời gian ước khoảng 2–3,5 ngày cho test840 (191–350 s/tập).
- Nếu config là v2g thì phần dev160 dùng số ghép (`iin-find-v2g-dev160-merged`); 5/5 tập kiểm tra trùng hệt, sim tất định. Cần ghi rõ điều này khi báo cáo.
- **Chưa có trong kế hoạch:** naive trên test840, cần cho phép so NS bật/tắt trên cảnh chưa tinh chỉnh. Chuẩn 1 m / 1000 bước cũng chưa có: chỉ các tập hết 500 bước mới có thể đổi kết quả.
- Sau báo cáo này: chuyển sang L3.

## 29/11 — Đổi hướng: suy luận không gian bằng 3DSG (người dùng duyệt). Dừng hàng đợi sim.
- Đã dừng `l2_anchor_queue.sh` và `l2_val1000_queue.sh`. `iin-find-v2ga-dev160` dừng ở 8/160 tập; chạy lại cùng lệnh thì resume được. Hướng 1 chưa có kết luận.
- Lý do: L2 hiện chỉ có `near` 0,5 m. Mô tả IIN có "on" ở 56 % số tập, left/right 32/21 %, above 20 %, behind 14 %, front 12 %, below 13 %, phòng 12 %. 3DSG nhẹ của B4 (phòng HOV-SG, vật 59 lớp, loại phòng) đã có sẵn trong paper mode.
- **Nghiên cứu oracle quan hệ** (EVALUATOR-ONLY, CPU, hộp GT + region HM3D): `tools/objectnav/instance/relation_study.py`.
  - Các biến thể:
    - V0 = near-count 0,5 m (mốc hiện tại);
    - V1 = near-count 2 m;
    - V2 = V1 + cùng region;
    - V3 = V2 + quan hệ có kiểu on/above/below từ parser luật;
    - V4 = V3 + left/right/front/behind theo điểm nhìn (24 hướng × 4 bán kính, kiểu Context-Nav);
    - mỗi biến thể chạy thêm bản + 1·z(thuộc tính SigLIP), dùng dữ liệu của `l2-attr-study`.
  - **Luật đặt trước khi chạy:** đưa vào runtime nếu biến thể tốt nhất trong V2–V4 hơn V0 ≥ +0,05 P(chọn đúng) trên DEV **và** ≥ +0,03 trên TEST, so cùng điều kiện có hoặc không có thuộc tính. Chọn trên DEV, TEST chỉ để xác nhận. Không quét tham số trên TEST.
- **Lỗi frame của hộp GT (tìm ra 29/11, đã sửa):**
  - `hm3d_instances.py` trả hộp theo frame z-up của file glb nhưng đọc như y-up. Đúng phải là habitat (x, y, z) = glb (x, z, −y).
  - Kiểm: vị trí goal của IIN nằm trong hộp ở 12/1000 tập trước khi sửa, 1000/1000 sau khi sửa. Kiểm ngày 26/11 qua chỉ vì chair_8 nằm gần gốc tọa độ.
  - Đã sửa: hộp có thêm khóa `frame: habitat_y_up`, và `anchor_study` cùng `relation_study` từ chối cache cũ.
  - **Bị ảnh hưởng:** chỉ các con số oracle (anchor_study, phần count của attribute_study). Runtime không bị, vì dùng detection trong frame bản đồ. vlm_pair_study chỉ dùng id của cặp.
  - **Chạy lại:**
    - `runs/objectnav/l2-anchor-study-v2` (34 s): count 0,5 m DEV 0,311 (trước 0,288), TEST 0,309 (trước 0,305). 0,5 m vẫn là bán kính tốt nhất. Veto cứng giữ vật đích ở 26–30 % số goal (trước 32–37 %). **Các kết luận cũ vẫn đứng.**
    - `runs/objectnav/l2-attr-study-v2` (8 phút, dùng env `.runtime/clip-ov` vì có torch): attr DEV 0,357, TEST 0,316 (không đổi); count+1·z DEV 0,393, TEST 0,359.
- **Kết quả relation_study** (`runs/objectnav/l2-relation-study-v2`, mỗi lượt khoảng 15 s CPU). P(chọn đúng), không thuộc tính / có thuộc tính:

  | | DEV (107) | DEV có attr (95) | TEST (538) | TEST có attr (438) |
  |---|---|---|---|---|
  | naive | 0,151 | 0,162 | 0,153 | 0,169 |
  | **V0** near-count 0,5 m | **0,291** | 0,304 / **0,453** | **0,296** | 0,302 / 0,384 |
  | V1 near 2 m | 0,253 | 0,266 / 0,442 | 0,251 | 0,269 / 0,388 |
  | V2 + cùng region | 0,243 | 0,265 / 0,442 | 0,259 | 0,270 / 0,389 |
  | V3 + on/above/below | 0,246 | 0,262 / 0,442 | 0,259 | 0,272 / 0,385 |
  | V4 + left/right/front/behind theo điểm nhìn | 0,246 | 0,262 / 0,432 | 0,265 | 0,280 / 0,385 |
  | P1 (hậu kiểm) near 0,5 m + quan hệ có kiểu | 0,272 | 0,281 / 0,447 | 0,290 | 0,298 / 0,378 |
  | P2 (hậu kiểm) P1 + hướng | 0,268 | 0,278 / 0,437 | 0,298 | 0,307 / 0,381 |

  - **Cổng đặt trước: TRƯỢT.** Không biến thể nào hơn V0 (tốt nhất là −0,045 trên DEV). Biến thể hậu kiểm P1/P2 ngang V0 trong khoảng ±0,02 và không được tính.
  - Hai lần sửa trong lúc đo, đều kiểm bằng cách đọc câu và đo tỉ lệ vật đích thỏa, không theo P(chọn):
    1. parser: "On its left side" bị hiểu là "on"; câu mở đầu bằng cụm quan hệ gán quan hệ cho mọi anchor phía sau;
    2. luật on: đỉnh hộp giường là đầu giường, nên luật cũ chỉ thỏa ở 10 % vật đích.
- **Vì sao không tăng** (vật đích thỏa / vật nhiễu thỏa, với vật nhiễu là instance cùng loại):

  | Quan hệ | Đích | Nhiễu |
  |---|---|---|
  | on (anchor trên đích) | 0,33 | 0,12 |
  | above | 0,41 | 0,23 |
  | below | 0,33 | 0,42 |
  | left / right | 0,87 / 0,86 | 0,71 / 0,70 |
  | behind | 0,86 | 0,66 |
  | front | 0,68 | 0,58 |

  - Quan hệ theo hướng gần như không phân biệt được: với 96 điểm nhìn và anchor trong vòng 3 m thì gần như luôn tìm được một điểm thỏa.
  - "on" có phân biệt nhưng chỉ thỏa ở 1/3 số vật đích (do parse, do hộp GT gộp cả vật, do mô tả sai), nên đổi near → on mất nhiều hơn được.
  - Chỉ 223/795 goal có quan hệ có kiểu liên quan đến vật đích.
  - **Kết luận:** trên InstanceNav (mô tả CogVLM sinh từ một ảnh), suy luận không gian bằng graph, kể cả với perception hoàn hảo và parser luật, **không thêm gì** so với đếm anchor gần. Phần tách instance chủ yếu đến từ thuộc tính (+0,15 DEV / +0,08 TEST).
  - **Chưa loại trừ:** parser tốt hơn (LLM); bộ benchmark mà quan hệ thật sự quyết định (CoIN có vật nhiễu được thiết kế, hoặc probe tự sinh từ GT). Ablation của Context-Nav chỉ làm trên CoIN, không phải InstanceNav.
  - Code: `tools/objectnav/instance/relation_study.py`, `hm3d_instances.py` (đã sửa frame), `anchor_study.py` (từ chối cache cũ). Worktree find-v5, chưa commit.

## 29/11 — L2 KHÓA = v2g (người dùng quyết định)
- `anchor_explore` (v2ga) bị bỏ: smoke12 không đổi tập nào (bonus chỉ đổi lựa chọn frontier 2/333 lần); dev160 dừng ở 8/160, không chạy tiếp.
- Báo cáo val1000: `tools/objectnav/instance/l2_v2g_val1000.sh` (worktree find-v5), resume được.
  - Các bước: freeze sha256 của 240 file (ghi 29/11), cổng tương đương smoke12 so với dev160 v2g, test840, rồi ghép với dev160 và chấm ở 0,1 / 0,25 / 1 m. Tùy chọn `NSNAV_WITH_NAIVE=1`.
  - Chưa chạy thật. Đã chạy thử khô phần chấm (tái tạo naive dev160 0,231 / 0,287), `l2_compare` và `l1_gate`.
- File bàn giao sang L3: [../L2-handoff.md](../L2-handoff.md).
