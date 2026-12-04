# L3 — Phần đi thừa trong phòng đích và sau điểm gần đích nhất (nsadj dev40, 03/12/2026 đêm)

Phân tích offline, evaluator-only, chỉ mô tả, không có cổng. Bổ sung cho [L3-spl-breakdown.md](L3-spl-breakdown.md).
Bối cảnh: trên 23 tập thành công, phần đi thừa gồm 51 % trước khi vào phòng đích, 28 % trong phòng đích và 20 % sau điểm
gần đích nhất. Hướng bố cục (cho phần 51 %) đã dừng ([L3-layout-directions.md](L3-layout-directions.md)). Tài liệu này xét
48 % còn lại.

Công cụ:

- `tools/objectnav/l3/in_target_waste_diag.py` → `runs/objectnav/l3-nsadj-dev40/IN_TARGET_WASTE.{txt,jsonl}`;
- bảng quyết định của cổng in_room so với GT ứng viên (`CAND_GT.jsonl`), lệnh ghi trong journal.

## 1. Mỗi bước được gán vào đâu

Mỗi bước trong hai pha được gán đúng một nhãn, dựa trên trạng thái policy và ứng viên cuối cùng mà robot STOP:

| Nhãn | Ý nghĩa |
|---|---|
| search_unseen | chưa từng thấy ứng viên cuối |
| seen_idle | đã thấy, nhưng policy đang khám phá chứ không theo đuổi nó |
| other_cand | đang tiếp cận / xác minh ứng viên khác |
| pursue_final | đang tiếp cận / xác minh chính ứng viên cuối |
| after_reject | ứng viên cuối **đã bị cổng in_room hoãn hoặc loại**; robot khám phá chỗ khác rồi mới quay lại (settle / hồi sinh) |

## 2. Kết quả (23 tập thành công)

| Nhãn | Trong phòng đích (129,3 m) | Sau điểm gần nhất (92,1 m) | Tổng | Trần SPL nếu bỏ |
|---|---|---|---|---|
| search_unseen | 13,2 m (10 %, 5 tập) | 0 | 13,2 m | +0,025 |
| seen_idle | 25,1 m (19 %, 4 tập) | 7,8 m (8 %, 2 tập) | 32,9 m | +0,012 |
| other_cand | 15,0 m (12 %, 4 tập) | 16,1 m (17 %, 3 tập) | 31,1 m | +0,008 |
| pursue_final | 25,0 m (19 %, 11 tập) | 19,9 m (22 %, 14 tập) | 44,9 m | +0,048 |
| **after_reject** | **50,9 m (39 %, 3 tập)** | **48,3 m (52 %, 2 tập)** | **99,2 m (45 %)** | **+0,030** |

SPL tính lại trên 23 tập: 0,348. Trần SPL dùng L − W, không mô phỏng lại.

Đọc kết quả:

1. **Gần một nửa phần thừa ở hai pha này (99 m) đến từ việc cổng in_room hoãn hoặc loại đúng vật đích.** Nó dồn vào 5 tập,
   mỗi tập tốn 10–35 m:
   - LT9 room_12: 34,8 m;
   - TEE room_22: 27,0 m;
   - bCPU room_31: 13,6 m;
   - bCPU room_18: 13,5 m;
   - TEE room_3: 10,3 m.
   Robot đã đứng cạnh vật, cổng nói "chưa chắc là phòng đúng", robot bỏ đi khám phá rồi tới khoảng bước 300 mới quay lại.
2. pursue_final rải đều trên nhiều tập, mỗi tập 1–7 m. Đây là đường tiếp cận / xoay mặt / xác minh, phần dư nhỏ khó cắt.
3. Tìm trong phòng trước khi thấy vật (search_unseen) chỉ 13 m: robot thường **thấy vật đích trước hoặc ngay khi vào phòng**
   (first seen ≤ entry ở 15/23 tập).

## 3. Cổng in_room: có ích bao nhiêu, gây hại bao nhiêu

Mỗi (tập, ứng viên, loại chặn) đếm một lần, trên 40 tập dev40:

| Cổng chặn | Đúng là **vật đích** | Đúng lớp, khác instance | Sai lớp | Chưa ghép được GT |
|---|---|---|---|---|
| hoãn (`predicate_partial`) | **8** | 7 | 7 | 5 |
| loại (`predicate_reject`) | **5** | 3 | 4 | 0 |
| tổng | **13 (38 %)** | 10 | 11 | 5 |

Ngoài ra `clip_rejected` (xác minh nhãn): 7 sai lớp, 2 chưa ghép, 0 vật đích.

- Trong 34 lần chặn đã ghép được GT, **13 lần là chính vật đích**. Cổng có ích ở 21 lần (khác instance hoặc sai lớp).
- 13 lần chặn nhầm vật đích rơi vào 10 tập:
  - 6 tập vẫn thành công nhưng tốn đường (mục 2);
  - TEE room_10 hoãn đúng vật rồi settle chọn ghế khác (sửa 2, noun, nhắm vào đây);
  - TEE room_24, qy room_49 (loại), qy room_1 (hoãn) **thất bại** (nhóm A, `L3-near-goal-failures.md`).
  - (k1cup room_1 có mesh hỏng nên không tính.)
- Vậy cổng in_room vừa là nguồn đi thừa lớn nhất trong phòng đích (khoảng +0,03 SPL), vừa là nguyên nhân của 3–4 tập thất
  bại. Nhưng nó cũng chặn được 21 ứng viên sai. Bỏ cổng không phải lời giải: trước đây cổng đã giảm dừng sai phòng 12 → 9.

## 4. Hướng có thể làm tiếp (chưa code, cần đăng ký trước)

Theo đúng hướng "hiểu không gian" thay cho luật cứng: **khi một ứng viên đúng lớp bị hoãn vì chưa chắc về phòng, thu thêm
bằng chứng về phòng ngay tại chỗ trước khi rời đi.** Ví dụ: quay nhìn thêm các hướng chưa thấy của phòng hiện tại, tới tâm
phòng để thấy thêm vật neo. Hiện tại robot bỏ đi khám phá ngay, rồi quyết lại ở bước 300 khi đã xa.

Cách đo offline trước khi code:

- bao nhiêu trong 13 lần chặn nhầm (và 21 lần chặn đúng) sẽ đổi quyết định nếu có thêm bằng chứng phòng;
- số view hay vật bổ sung cần, ước bằng phát lại có thêm các view render tại chỗ.

Trần thô:

- đi thừa after_reject: 99 m, SPL khoảng +0,03 trên các tập thành công;
- thêm tối đa 3 tập thất bại nhóm A.

## 5. Giới hạn

- dev40 đã tinh chỉnh, 23 tập thành công. Hai mục lớn nhất mỗi mục chỉ đến từ 2–5 tập, nên rất nhạy với từng tập.
- Ghép GT ứng viên theo `CAND_GT.jsonl` (bán kính 1 m tới instance đích); 5 lần chặn chưa ghép được.
- "Ứng viên cuối" là ứng viên robot STOP. Ở tập thành công, nó nằm trong 0,25 m của view point đích, nhưng có thể là
  instance đích khác với instance robot đi qua gần nhất.
