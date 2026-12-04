# L3: tình trạng đầy đủ (dành cho người mới đọc code)

Cập nhật: **04/12/2026**, nhánh `kiet/l3`. File này là bản tóm tắt; chi tiết từng bước (đăng ký trước, lệnh, exit code, artifact)
nằm trong `docs/objectnav/journal/L3-sequential.md`. Bản tốt nhất của cả ba cấp và cách dựng môi trường: `docs/objectnav/BEST.md`.

Mọi số dưới đây là **dev40** (6 scene DEV, đã dùng để tinh chỉnh), trừ khi ghi khác. **test205 chưa chạy lần nào.**

---

## 1. L3 là gì, đang đo trên gì

**Mục tiêu dài hạn của L3:** lệnh nhiều bước có cấu trúc phòng, ví dụ *"Go to the kitchen, then find the sofa in the living room"*.
Kế hoạch tổng chia ba phần (`docs/objectnav/L3-plan.md`):

| Phần | Nội dung | Trạng thái |
|---|---|---|
| L3a | chuỗi ObjectNav nối nhau | chưa làm |
| **L3b** | **"tìm vật X trong phòng Y"**: `find(spec, scope=room)` | **đang làm, toàn bộ kết quả hiện có thuộc phần này** |
| L3c | chương trình `goto(room)` + `find(..., scope)`; LangMap multi-goal (5 mục tiêu nối tiếp, không reset) | chưa làm |

**Benchmark: LangMap / HieraNav** (arXiv 2602.02220, NeurIPS 2026), **mức Room**, mỗi tập một mục tiêu.

- 36 scene HM3D-Sem val (trùng scene của L1/L2). Nhãn phòng do người gán (12 loại, có nhãn "Tie: A & B" cho phòng mở).
- Thành công: STOP trong **0,25 m** tới viewpoint của một vật hợp lệ (đúng loại vật **và** nằm trong phòng được nêu). 500 bước.
- Embodiment: paper mode của mình (0,88 m, quay 30°), **không phải** Stretch 1,41 m của LangMap. Số không so trực tiếp được với bảng
  của paper LangMap (PlaNaVid-3B 36,0, MTU3D 32,5 ở mức Room).
- Split:

  | Split | Tập | Vai trò |
  |---|---|---|
  | `dev` (dev40) | 40 | 6 scene DEV. Mọi lựa chọn L3 làm ở đây |
  | `test` (test205) | 205 | 30 scene còn lại. Chỉ chạy **một lần** sau khi đóng băng (script chặn nếu chưa có freeze) |

- **Tập con theo taxonomy:** LangMap có 349 loại vật, detector có 59 lớp. Chỉ 48–55 % task có loại vật thuộc taxonomy (67–70 % nếu
  gộp theo danh từ chính). dev40 / test205 là các task **trong taxonomy**. Đây là giới hạn phải nêu khi báo số.
- Vì sao chọn LangMap (cổng P1): 51 % task Room có vật cùng loại ở phòng sai; ở 73 % số đó vật gần nhất là vật nhiễu ⇒ ràng buộc
  phòng thực sự có tác dụng.
- Dữ liệu LangMap: CC BY-NC, **không có trong repo**; tải từ `github.com/bo-miao/LangMap`, đặt ở `~/dl/langmap`.

## 2. Kiến trúc L3b (code đang chạy ở bản tốt nhất)

L3b = **L2 v2g nguyên vẹn** + khối `find.scope` trong config. Không có `find.scope` thì hành vi là L2.

```
câu lệnh LangMap ──► spec: loại vật (+ text) + scope = loại phòng (qua room-alias-v1)
                                │
RGB-D + pose ──► B3 v5 (L1): detector YOLOE, value map SigLIP, frontier, context prior
                                │
             ┌──────────────────┴───────────────────┐
             ▼                                      ▼
  IncrementalRooms (HOV-SG)                 room_pull (RoomAdj8)
  cắt phòng theo flood địa hình,            mỗi view SigLIP → p(loại phòng);
  mỗi 5 view ngữ nghĩa                      giá trị = p(T) + 0,5·Σ p(t)·kề(t,T)·(1−p(T))
             │                              → value map phòng riêng, trọng số 8 m
             ▼                              (kéo khám phá về phòng đích và phòng kề)
  in_room(ứng viên, T):
   (1) room_type_v3: luật/log-likelihood trên vật quanh ứng viên (≤ 2,5 m, cùng phòng HOV-SG),
       KB nssearch-kb-v2, trọng số theo khoảng cách (DW), hình dạng phòng
   (2) NS: bằng chứng ảnh SigLIP (≤ 10 view nhìn về ứng viên, ±40°, ≤ 4 m, τ 100, β 0,5)
   → accept (cho STOP) / pending (hoãn, xét lại) / reject (loại, xét lại khi khám phá thêm)
             │
             ▼
  quyết định của skill find (L2): dừng ngay nếu đủ; settle từ bước 300 hoặc khi hết frontier;
  hết frontier mà chỉ còn ứng viên bị loại phòng → dừng ở ứng viên có P(phòng) cao nhất
```

File chính:

| File | Vai trò |
|---|---|
| `src/neusymnav/objectnav/skill/find.py`, `spec.py` | skill `find` (L2) + đọc `find.scope` |
| `src/neusymnav/objectnav/l3/room_scope.py` | dựng scope từ tập LangMap (alias tên phòng → loại KB) |
| `src/neusymnav/objectnav/l3/room_type_v3.py` | bộ phân loại loại phòng v3 (giá trị đóng băng từ oracle P2a'') |
| `src/neusymnav/objectnav/l3/in_room.py` | vị từ `in_room` (v3 + NS) |
| `src/neusymnav/objectnav/l3/room_explore.py` | `room_pull` (RoomAdj8) |
| `src/neusymnav/objectnav/paper/b4/rooms.py` | `IncrementalRooms` (cắt phòng; gốc từ B4 đã bỏ ở L1, nhưng L3 dùng) |
| `src/neusymnav/objectnav/l3/label_ns.py` | hậu nghiệm nhãn vật (nhánh detector, xem mục 4) |
| `src/neusymnav/objectnav/langmap_episodes.py` | loader `--set langmap_room` |
| `configs/objectnav/kb/nssearch-kb-v2.json`, `configs/objectnav/l3/room-alias-v1.json`, `configs/taxonomy-v1.json` | KB vật–phòng, alias tên phòng, taxonomy |
| `src/neusymnav/objectnav/l3/p2b.py` | **chỉ ghi dữ liệu** (`--policy find-p2b`) cho phân tích; không ảnh hưởng quyết định |

Chạy: `L3B_CFG=configs/objectnav/find-l3b-nsadj-v1.json bash tools/objectnav/l3/run_l3b.sh <tên> dev [limit] [run-so-sánh]`.

## 3. Các phiên bản đã chạy trên dev40 (0,25 m, cùng 40 tập, sim tất định)

| Run | Config | Thay đổi | SR | SPL | Quyết định |
|---|---|---|---|---|---|
| `l3-p2b-dev40` | `find-iin-v2g` (+ bộ ghi) | **L2 v2g, không dùng phòng** (mốc) | 16/40 | 0,184 | mốc |
| `l3-l3b-dev40` | `find-l3b-v1` | + in_room (v3, option d) | 16/40 | 0,148 | bước đầu |
| `l3-l3b2-dev40` | `find-l3b-v2` | + cắt phòng S1k3 (`seg.high_min_bins 3`) | 17/40 | 0,154 | giữ |
| `l3-l3b3-dev40` | `find-l3b-v3` | + DW (bằng chứng theo khoảng cách) | 17/40 | 0,160 | **giữ; đóng băng phần chấp nhận** |
| `l3-l3b4-dev40` | `find-l3b-v4` | + SL (ứng viên chỉ góp nhãn đích) | 17/40 | 0,153 | bỏ (ròng 0, SPL giảm) |
| `l3-h3v1-dev40` | `find-l3b-h3-v1` | + khám phá theo phòng H3 v1 (`scope.explore`) | 17/40 | 0,166 | bỏ (ròng 0) |
| `l3-ns-dev40` | `find-l3b-ns-v1` | v3 + NS (bằng chứng ảnh SigLIP) | 18/40 | 0,165 | giữ (người dùng chọn; trượt luật đăng ký 1 tập dừng sai phòng) |
| **`l3-nsadj-dev40`** | **`find-l3b-nsadj-v1`** | **NS + RoomAdj8 (`room_pull`)** | **23/40** | **0,198** | **BẢN TỐT NHẤT** |
| `l3-nsadjstay-dev40` | `find-l3b-nsadjstay-v1` | + Stay (thưởng ở lại phòng hiện tại) | 22/40 | 0,199 | bỏ |
| `l3-lns-dev40` | `find-l3b-lns-v1` | nsadj + `label_ns` thay `clip_verify` | 23/40 | 0,207 | không giữ theo luật (ròng 0: thắng 3 / thua 3); module được đem sang đo ở L1 |
| (đang chờ) | `find-l3b-nsadj-noun-v1` | nsadj + `noun_attr` (phá hòa settle bằng danh từ câu lệnh) | — | — | dev40 chạy sau chuỗi hiện tại |

Lưu ý đọc số: dev40 dao động **±3 tập** giữa các lượt gần nhau; +3 tập ≈ +7,5 điểm SR. Các bước +1 ở trên nằm trong nhiễu; chỉ nsadj
(+5 so với NS, +7 so với mốc) là thay đổi rõ.

So với PlaNaVid trên **cùng 40 tập** (log tác giả LangMap công bố; cùng tiêu chí 0,25 m, SPL so được trực tiếp; `L3-vs-planavid-dev40.md`):

| | SR | SPL |
|---|---|---|
| PlaNaVid-3B (policy học, GPU) | 25/40 | 0,370 |
| PlaNaVid-7B | 22/40 | 0,290 |
| nsadj (zero-shot, CPU/iGPU) | 23/40 | 0,198 |
| nsadj oracle (đã đi qua trong 0,25 m) | 34/40 | — |

Hai hệ hỏng ở tập khác nhau (hợp 32–33/40). 11/17 tập nsadj thua là **đã đứng ở đích mà không dừng**.

## 4. Nhánh detector (label_ns) và hệ thống chung

- `label_ns`: hậu nghiệm SigLIP2 trên nhãn của ứng viên (trung bình tới 8 ảnh cắt, bảng nhầm lẫn `configs/objectnav/l3/label-confusion-v1.json`,
  prompt phủ định `label-prompts-v1-neg`), cho bed/chair/sofa/tv_monitor; **thay** `clip_verify` của B3 v5.
- Trên L3 dev40: ròng 0 (không giữ cho L3). Trên L1 (đang chạy, val833 held-out): tạm thời net +4 tập, SPL 0,257 → 0,267. Nếu đạt luật
  thì thành nền L1 mới, và sẽ vào hệ thống chung.
- **Hệ thống chung dự kiến** (một config cho L1/L2/L3, `docs/objectnav/unified-e2e-plan.md`): nsadj-noun với `label_ns` thay
  `clip_verify`. Module chỉ được giữ khi đạt cổng cấp của nó **và** không làm tụt cấp khác (L1 ròng ≥ −2, L2 ≥ −2, L3 ≥ −1).
  **Chưa có config chung nào đã chạy kiểm.**

## 5. Đã biết gì (phân tích offline, evaluator-only, trên nsadj dev40)

### 5.1 SPL thấp vì đi thừa, và đi thừa do **thiếu thông tin về phần nhà chưa thấy**
- 23 tập thành công: 73 % quãng đường là thừa (đi – tiến bộ trắc địa). Trước khi vào phòng đích 51 %, trong phòng đích 28 %, sau điểm gần
  đích nhất 20 % (`L3-spl-breakdown.md`).
- Các thử nghiệm hành vi đều **trượt** cổng lọc đăng ký trước:
  - "rời phòng sai loại" một bước: −1…−3 % regret (rời hoàn hảo −18…−30 %);
  - quay 360° khi vào phòng mới: chỉ thay được 3–5 % quãng đường, SPL +0,009;
  - cam kết frontier: quay lại vô ích chỉ 2 %, SPL +0,003; các vòng đi–về (28 % đường) là thăm dò ngõ cụt cần thiết.

### 5.2 Lập kế hoạch theo bố cục (LSP-style): trần cao nhưng **không ước lượng được** xác suất nhánh
- Trần mô phỏng (biết topo GT, lạc quan): −26 % quãng đường (KB + diện tích), −32 % (+ nhìn qua cửa), −42 % (oracle) (`L3-layout-plan.md` §9).
- Trích lối thông/nhánh ở runtime làm được: precision 0,853 / recall 0,829.
- Nhưng ước lượng P(nhánh dẫn tới phòng đích) zero-shot gần ngẫu nhiên: AUC 0,545–0,622 qua 5 nguồn (KB, crop cửa, ngó qua cửa, VLM 2B,
  ngữ pháp nhà). Cần AUC ≈ 0,72 mới hòa vốn (`L3-layout-directions.md`, `L3-layout-negative-result.md`, hình `figures/fig_layout_ps_*`).
  Đây là **kết quả âm tính** được ghi đầy đủ cho paper.

### 5.3 Trong phòng đích: cổng in_room giữ nhầm vật đích vì **nhãn phòng mơ hồ**
- 13/34 lần cổng chặn là chính vật đích; 0/13 được lật bởi bằng chứng sau đó (`L3-inroom-hold-study.md`).
- 75 % vật "phản bác" nằm cùng phòng GT ⇒ không phải lẫn từ phòng bên. Nguyên nhân: tên phòng trong câu lệnh khác chức năng nhìn thấy
  ("Hall" thực chất là khu sinh hoạt, "Office" có giường).
- Grounding tên phòng mở bằng SigLIP **kém hơn** cổng hiện tại (AUC 0,686 vs 0,787; với "Hall" AUC 0,09).

### 5.4 Thất bại còn lại chủ yếu là detector
- Dừng ở vật sai lớp, hoặc không bao giờ thấy vật đích (`L3-near-goal-failures.md`, `report-numbers-20261203.md`).

## 6. Chưa làm / chưa chứng minh

| Mục | Ghi chú |
|---|---|
| **test205** | chưa chạy; `run_l3b.sh ... test` chặn nếu chưa có `runs/objectnav/l3-l3b-freeze/FROZEN.sha256` (đóng băng sha256 các file code/config, ghi trong journal) |
| L3c multi-goal (720 chuỗi × 5), L3a | chưa làm |
| LangMap mức Region / Instance | chưa chạy |
| Từ vựng mở (349 loại) | chưa; cần detector từ vựng lớn |
| Embodiment Stretch 1,41 m | chưa; cần trước khi so trực tiếp với bảng paper LangMap |
| Code nhánh này + `find-iin-v2g` ra đúng quỹ đạo L2 cũ | chưa chạy sim kiểm (U0b); kiểm tĩnh đã qua (BEST.md mục 4) |
| Số L3 trên scene chưa tinh chỉnh | không có (chỉ dev40) |

Ý tưởng đã đề xuất nhưng **chưa code** (cần đăng ký trước): quyết định in_room so sánh thay ngưỡng tuyệt đối; mô hình phòng đa chức năng
(Bernoulli mỗi chức năng); ghi nhớ phòng đã kết luận sai loại (đo offline trước); bộ nhớ giữ qua các mục tiêu cho L3c.

## 7. Bản đồ tài liệu L3

| Tài liệu | Nội dung |
|---|---|
| `L3-plan.md` | khảo sát benchmark, kế hoạch L3a/b/c, rủi ro, thiết kế room classifier |
| `L3b-inroom-design.md` | thiết kế `in_room` / `find.scope` |
| `L3-room-reach-plan.md` | chẩn đoán "đến đúng phòng", các ý tưởng khám phá theo phòng |
| `L3-night-0212-summary.md` | tóm tắt đêm 02/12 (NS, RoomAdj8, Stay) |
| `L3-vs-planavid-dev40.md` | so từng tập với PlaNaVid |
| `L3-near-goal-failures.md` | các tập đứng gần đích mà thua |
| `L3-spl-breakdown.md` | phân rã SPL, rời phòng, quay nhìn, cam kết |
| `L3-layout-plan.md`, `L3-layout-directions.md`, `L3-layout-negative-result.md` | hướng lập kế hoạch bố cục và kết quả âm tính |
| `L3-in-target-waste.md`, `L3-inroom-hold-study.md` | đi thừa trong phòng đích, cổng in_room giữ nhầm, grounding tên phòng |
| `unified-e2e-plan.md` | kế hoạch hệ thống chung L1/L2/L3 |
| `report-numbers-20261203.md`, `baselines-L1-sources.md` | số liệu cho báo cáo / paper |
| `journal/L3-sequential.md` | nhật ký đầy đủ, mọi đăng ký trước và kết quả |

Tool phân tích nằm trong `tools/objectnav/l3/` (74 file). Chúng đọc log run và GT ⇒ **evaluator-only**, không bao giờ chạy trong policy.
Kết quả của chúng nằm trong `runs/` (không có trong git); muốn tái tạo cần chạy lại run tương ứng.
