# L3 — soi 9 tập "đã ở cạnh đích mà không chốt" (nsadj dev40, 03/12/2026)

Phân tích offline, evaluator-only (vị trí vật đích GT chỉ dùng để chấm). Công cụ:
`tools/objectnav/l3/near_goal_diag.py` → `runs/objectnav/l3-nsadj-dev40/NEAR_GOAL_DIAG.txt`, cộng log vị từ `in_room`
(`diagnostics.policy.find.predicates`) và `CAND_GT.jsonl`. Tập chọn: thua, `dtg_min_m` < 0,25 m, bỏ 2 tập k1cup (mesh hỏng).

"Ứng viên đích" = ứng viên trong bộ nhớ có tâm cách một vật đích GT ≤ 1 m.

## Bảng từng tập

| Tập (đích, phòng) | Ứng viên đích trong bộ nhớ | Điều đã xảy ra | Nhóm |
|---|---|---|---|
| TEEsavR23oF room_10 (armchair, Hall) | cid 12: 37 khung, xác nhận "chair" | in_room **pending** (P hallway 0,28) ⇒ hoãn `predicate_partial:0/1`; ghế khác cid 10 cùng phòng cũng hoãn; settle ở bước 300 chọn cid 10 (đồng hạng 0, gần hơn) ⇒ dừng sai instance (cách đích 3,3 m) | A |
| TEEsavR23oF room_24 (couch, Office) | cid 4: 18 khung, xác nhận sofa | in_room **reject** (P office 0,009: phòng có giường ⇒ bộ phân loại nói bedroom; nhãn GT "Office" mơ hồ); hết 500 bước, room_fallback chỉ chạy khi hết frontier nên không kịp | A |
| qyAac8rV8Zk room_1 (tv, Kitchen) | cid 12: 9 khung, xác nhận tv, robot cách vật 0,75 m | in_room **pending** (P kitchen 0,16, bếp mở) ⇒ hoãn; bước 284 đổi tầng ⇒ settle nhắm cid 12 nhưng `approach_no_path`; room_fallback chọn tranh (cid 15) | A |
| qyAac8rV8Zk room_49 (couch, Kitchen) | cid 9: 38 khung, xác nhận sofa | in_room **reject** (P kitchen 0,015, sofa trong không gian bếp-khách mở); room_fallback chọn ứng viên khác, kết thúc hết frontier không STOP | A |
| TEEsavR23oF room_2 (tv, Bedroom) | cid 18: chỉ 3 khung "television" (0,49), bước 220–225 | không đủ view để xác nhận; không quay lại nhìn thêm; hết bước | B |
| LT9Jq6dN3Ea room_13 (couch, Living room) | cid 11: 59 khung, nhãn chia chair 27 / sofa 19 | nhầm nhãn sofa/ghế ⇒ không xác nhận; hết bước | B |
| qyAac8rV8Zk room_0 (tv, Bedroom) | không có | tv không bao giờ được phát hiện (quanh điểm gần nhất chỉ thấy bed); fallback dừng ở tranh | C |
| bCPU9suPUw9 room_19 (couch, Living room) | không có | quanh đích thấy chair 51 / sofa 18 khung nhưng không ứng viên nào trùng vật đích; hết frontier | C |
| LT9Jq6dN3Ea room_1 (tv, Living room) | không có | tv không bao giờ được phát hiện; hết bước | C |

## Tổng hợp

| Nhóm | Số tập | Nguyên nhân | Thuộc khâu |
|---|---|---|---|
| **A — cổng in_room chặn vật đích đã xác nhận** | **4** | 2 pending (phòng chưa đủ bằng chứng), 2 reject (không gian mở, nhãn phòng GT mơ hồ) | quyết định (policy) |
| B — thấy nhưng không đủ để xác nhận | 2 | quá ít view (tv 3 khung); nhầm sofa/ghế | xác nhận nhãn + chủ động nhìn lại |
| C — vật đích không thành ứng viên | 3 | detector không phát hiện / gán sai | detector |

Ghi chú:
- Cả 4 tập nhóm A, robot **đã xác nhận đúng vật đích** (đúng lớp, đúng instance) rồi bỏ vì luật phòng.
- 5 / 9 tập kết thúc **không có STOP** (hết bước hoặc hết frontier) trong khi bộ nhớ đã có ứng viên đúng lớp ở 4 tập trong đó.
- Các tập này nằm sát biên: lượt `l3-lns-dev40` thắng room_2 và qy room_1, lượt `l3-nsadjstay-dev40` thắng room_24
  (dao động sim), nên ±1–2 tập trên dev40 không phân biệt được với nhiễu.
- label_ns (lượt `l3-lns-dev40`) không cứu được room_13 (vẫn hết bước).

## Hướng sửa gợi ý (chưa code, cần đăng ký trước)

1. **Fallback theo ngân sách bước (nhóm A, B):** khi số bước còn lại vừa đủ để đi tới ứng viên tốt nhất (ước theo đường
   đi trên bản đồ + biên), đi tới ứng viên đúng lớp tốt nhất đang bị hoãn / bị loại vì phòng (xếp theo P(phòng đích),
   số view, label_ns) và STOP. Chỉ đổi những tập lẽ ra kết thúc không STOP ⇒ không thể làm mất tập đang thắng (một tập
   hết bước luôn là thất bại). Trần: room_24, room_13, room_2, qy room_49 (≈ 2–4 tập).
2. **Settle xếp hạng có thông tin (room_10):** khi đồng hạng, ưu tiên ứng viên có P(phòng đích) cao hơn / được xác
   nhận mạnh hơn thay vì chỉ gần hơn. Trần 1 tập, rủi ro thấp.
3. **Nới in_room ở không gian mở (room_24, room_49, qy room_1):** chỉ khi phòng bị phân đoạn là vùng mở / nhiều loại
   phòng. Rủi ro cao hơn (in_room đã giảm dừng sai phòng 12 → 9); để sau 1 và 2.
4. **Chủ động nhìn lại ứng viên đúng lớp có ít view (room_2):** quay lại / đổi góc trước khi bỏ. Trần 1 tập.
5. Nhóm C (3 tập) thuộc detector — không xử lý ở đây.

Ưu tiên đề xuất: (1) + (2) gộp thành một thay đổi, đăng ký trước, chạy dev40 so cặp với nsadj; vì dev40 dao động ±3,
kết luận cần thêm tập ngoài dev40 (LangMap test hoặc dev mở rộng).
