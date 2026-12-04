# L3b: predicate `in_room` cho skill Find — thiết kế (30/11; bằng chứng = phương án (d), đã chốt; **đã code H2, chưa chạy sim** — xem journal L3-sequential)

Trạng thái: **chỉ thiết kế**. Theo quyết định 30/11, chỉ code sau khi P2b có kết quả (smoke3 → dev40 → freeze → test205).
Nếu P2b FAIL, đọc ba tầng của P2b rồi sửa đúng chỗ trước khi code phần này.
Nguồn: L3-plan §10 (v3), §10.8 (P2b), journal L3-sequential (B1 trên tập con, P2a''), code Find hiện tại
(`skill/find.py`, `skill/predicates.py`).

## 1. Mục tiêu

Lệnh dạng "tìm X trong phòng T" (LangMap room-level). Find v2g hiện chỉ nhận X, nên khi gặp X ở phòng sai vẫn dừng.
`in_room` thêm ràng buộc phạm vi:
- **H2:** lọc vật nhiễu ở phòng sai, tức là tăng SR.
- **H3, bước sau:** ưu tiên khám phá về phía phòng đúng loại, tức là tăng SPL.

### Dư địa đo được (B1 trên đúng tập con 6 lớp, 30/11)

| | dev 40 | test 205 (190 có loại phòng trong 8 loại KB) |
|---|---|---|
| task có vật cùng loại ngoài tập đích | 52,5 % | 50,5 % |
| ... nằm ở phòng **khác loại** (`in_room` lọc được) | **52,5 %** | **50,5 %** |
| ... chỉ ở phòng **cùng loại** (`in_room` không lọc được) | 0 % | 0 % |
| vật cùng loại **gần điểm xuất phát nhất** là nhiễu phòng sai | **42,5 %** | **33,7 %** |

Trên tập này, mọi vật nhiễu đều nằm ở phòng khác loại. Lý do: tập đích của LangMap mức phòng gồm mọi instance nằm trong mọi
phòng cùng loại. Vì vậy `in_room` đúng là thứ benchmark thưởng. Một agent "đi tới vật gần nhất" sẽ trượt khoảng 34–43 % task
chỉ vì vật nhiễu; đây là trần trên thô của H2, tính theo khoảng cách euclid.

## 2. Đặc tả

`TargetSpec` thêm trường `scope: Optional[RoomScope]`:
- `RoomScope(types: frozenset[str], text: str)`. `types` là các chức năng KB chấp nhận được, lấy từ `room_name` qua bảng ánh xạ
  viết tay (`ROOM_MAP` của v2).
- `Tie: A & B` → {A, B}. Tên ngoài 8 loại (Rec room, Walk-in closet, Storage, Garage) → `scope = None`, Find chạy thuần, và
  ghi `scope_dropped` (R5).
- `plain` vẫn chỉ là "không có relation và không có scope". Spec thuần thì **mọi quyết định giống v2g** (cổng l1_gate).

## 3. Predicate `InRoomPredicate`

Predicate cùng giao diện với `NearPredicate`: `check(cand_id, cand_points_xy, scene) -> Verdict(answer, detail)`.

1. **Phòng của ứng viên:** `rooms.room_at(tâm ứng viên)`. Nếu không có thì lấy ID phổ biến nhất trong bán kính 1,0 m, như
   `FullSceneGraph._room_of`. Không có phòng (chưa segment, ngoài vùng) → `pending`.
2. **Vật làm bằng chứng — phương án (d), người dùng chốt 30/11:** các vật đã thấy có tâm nằm **trong bán kính 2,5 m quanh
   ứng viên VÀ cùng phòng HOV-SG với ứng viên**. Vật lấy từ **một owner** (mục 5).
   - **Gồm cả** các ứng viên lớp mục tiêu (ví dụ đang tìm bed thì giường cũng là bằng chứng bedroom).
   - Hình dạng: diện tích và độ thon của **cả phòng** HOV-SG (như `cell_shape` của P2b), để giữ luật hình học của hall.
   - **Lý do:** đo trên dev, vật GT, 167 quỹ đạo, 3554 cặp tập–task (journal L3-sequential, "đo trước thiệt hại do gộp
     phòng"). Chấp nhận nhầm nhiễu:
     - chấm theo cả phòng: 0,290;
     - chỉ lân cận 2,5 m: 0,118;
     - **(d) lân cận ∩ cùng phòng: 0,088**, với hit 0,613 và hit-or-defer 0,985;
     - trần (region GT): 0,016.

     Phòng agent cắt bỏ vật bên kia vách; bán kính cắt bỏ phần phòng bị gộp.
   - **Đã biết:** hit thấp hơn chấm cả phòng (0,613 so với 0,727), tức hoãn nhiều hơn, nên cần theo dõi SPL. Bán kính 2,5 m
     cố định từ trước, chưa chỉnh.
3. **Chấm:** `RoomTypeV3.score(objs, shape)` với giá trị frozen của P2a'', rồi lấy quyết định tốt nhất trên các loại chấp nhận
   được (multi-label):

   | v3 trên loại trong `scope` | Verdict | Find làm gì |
   |---|---|---|
   | có ít nhất một **A** | `accept` | tiếp tục như hiện tại: được STOP nếu mọi predicate khác cũng accept |
   | không có A, có **D** | `pending` | **hoãn** (`predicate_partial`), nhìn thêm. Revival khi phòng thành A |
   | tất cả **R** | `reject` | **loại khỏi vòng tìm kiếm** (`predicate_reject:in_room`); xem mục 4 |

4. **Detail ghi lại:** room id, revision, P theo từng loại, luật đã kích hoạt, nhãn KB. Dùng để chấm offline giống P2b.
5. **Cache** theo (ứng viên, room id, revision của phân vùng, số vật trong bán kính), để không chấm lại mỗi bước.

## 4. Thay đổi trong vòng STOP / defer / settle của Find (chỗ khác so với `near`)

Hiện tại Find đếm `k` = số predicate `accept`, nên `reject` và `pending` đều thành "partial". Với `in_room` cần tách ra:
- **Search** (step < `settle_step`): `accept` thì xét STOP như cũ. `pending` thì defer như partial. `reject` thì đánh dấu
  `predicate_reject`. Ứng viên bị reject **không** vào settle pool, nhưng vẫn được chấm lại trong `_review`: phòng có thêm vật
  hoặc được phân vùng lại có thể đổi R thành D hoặc A, và khi đó nó vào lại pool. Đây là soft, không veto vĩnh viễn: bài học
  veto oan của L2.
- **Settle** (từ step 300, hoặc hết frontier, hoặc đổi tầng), xếp hạng:
  1. ứng viên có `in_room` = accept;
  2. rồi ứng viên pending, theo `max P(t ∈ scope)` của phòng;
  3. rồi số relation thoả (nếu có);
  4. gần nhất khi hoà.
- **Hết mọi lựa chọn:** chỉ còn ứng viên bị reject và hết frontier. Hai phương án:
  - (a) dừng ở ứng viên reject có P cao nhất (fallback giống `fallback_best_unconfirmed`);
  - (b) không STOP.

  **Người dùng chọn (a), 30/11:** dừng ở ứng viên bị reject có P cao nhất.
- **Level guard** giữ nguyên: phòng thuộc một tầng, và ứng viên deferred chỉ nằm trên tầng hiện tại.

## 5. Owner duy nhất (invariant)

- **Region ID:** `IncrementalRooms` do policy sở hữu, một owner. ID hình học, độc lập nhãn loại phòng. Nhãn loại phòng là
  kết quả của v3, tính khi cần, không lưu vào ID.
- **Vật:**
  - bỏ `ObjectLayer` của B4 trong đường quyết định;
  - vật ngữ cảnh lấy từ `ContextObjects` của Find (đã có, nạp qua `_on_other_detection`);
  - vật lớp mục tiêu lấy từ `CandidateMemory` (owner ứng viên).
  - Một adapter `RoomObjects(scene, rooms)` gom hai nguồn theo phòng, chỉ đọc, không cấp ID mới.
  - Recorder P2b, đang dùng `ObjectLayer` thụ động, vẫn giữ để chấm offline nhưng không ảnh hưởng quyết định.

## 6. H3, khám phá theo phòng (bước sau H2, config riêng, tắt mặc định)

Điểm frontier của B3 trừ thêm `bonus_m × u(f)`. Dự kiến:
- u = 1 nếu frontier mở **từ** một phòng có quyết định A hoặc D cho loại trong scope;
- u = 0 nếu phòng đó là R;
- u = prior nếu frontier không thuộc phòng nào.

Có thể kế thừa `frontier_utility` "behind" của B4, dùng ma trận kề phòng của KB. Bật/tắt bằng key; **không** gộp với H2
trong cùng ablation.

## 7. Thí nghiệm và cổng (nháp, đăng ký trước sau P2b)

- **Lượt A:** Find v2g không có scope. Chính là lượt P2b (`find-p2b`), cùng tập, nên không cần chạy lại.
- **Lượt B:** Find v2g + `in_room` (H2).
- **Lượt C, sau B:** B + H3.
- **Dữ liệu:** dev 40 để phát triển; test 205 là cổng, một lần, kèm ghi chú test đã bị nhiễm.
- **Cổng H2 theo plan: net SR ≥ +3 trên dev.** Có một vấn đề: dev chỉ có 40 tập, +3 tập ≈ +7,5 điểm SR, và một tập lệch là
  2,5 điểm. **Người dùng chọn, 30/11:** cổng báo trên **test205**, kèm số tập thắng/thua theo từng cặp A/B. Dev chỉ
  dùng để bắt lỗi.
- **Chẩn đoán đi kèm:**
  - phân loại tập thắng/thua: v3 đúng hay sai ở phòng của ứng viên; phòng chưa segment; ứng viên reject oan;
  - số lần defer/revival;
  - số bước thêm.

## 8. Rủi ro đã biết

- **Vật thưa lúc gặp ứng viên:** robot có thể vừa vào phòng, chưa thấy đủ vật. v3 sẽ cho D (hoãn) và robot khám phá tiếp; lần
  quay lại sẽ tốn bước. Theo dõi bằng SPL.
- **HOV-SG gộp phòng mở** (bếp + khách): v3 đa nhãn xử lý được nếu đủ bằng chứng; nếu không, phòng gộp thành D.
- **Hall:** hit thấp (0,26 trên MP3D). Lệnh "trong Hall" chủ yếu sẽ ở trạng thái hoãn rồi settle.
- **Giới hạn 6 lớp của Find:** chỉ có 205 tập test. Mở rộng lên 59 lớp là bước riêng, ngoài L3b.
- **Phía ngôn ngữ (R5):** chỉ có bảng ánh xạ tên phòng, chưa có parser. L3b lấy `room_name` có cấu trúc từ episode, nên
  chưa đo được khả năng hiểu câu lệnh.
