# L3 — tổng kết đêm 01→02/12/2026 (nhận phòng đúng + khám phá cho goto(room) + hành lang)

Chi tiết, lệnh, exit code và đăng ký trước: `docs/objectnav/journal/L3-sequential.md`. Chưa commit gì. Test205 chưa đọc.

## Kết quả chính
| Hạng mục | Kết quả | Trạng thái |
|---|---|---|
| **NS** — xác nhận phòng = v3 (vật) + SigLIP (≤ 10 view nhìn về ứng viên), không áp cho hallway | sim dev40: **SR 18/40 = 0,450** (v3 17/40; P2b 16/40); thắng 2 / thua 1 so với v3; dừng ở phòng khác 12 (v3 11) | trượt luật giữ đúng 1 tập dừng sai phòng ⇒ **chưa chốt, người dùng quyết** |
| Khám phá hút về phòng (RoomVM / RoomAdj: value map xác suất phòng SigLIP + kề cận KB kiểu BRM) | phát lại offline, pha goto(room), 3 bộ quỹ đạo (1.257 quyết định): chọn frontier trong 1 m của phòng đích +0,029…+0,048 (≈ +10–18 % tương đối), khoảng cách −0,14…−0,21 m | ổn định nhưng nhỏ; **trượt** ngưỡng 0,5 m ⇒ không chạy sim |
| Chọn hướng trước kiểu HOZ, ở lại / rời đi theo NS, thưởng vật đặc trưng phòng (ESC) | không tốt hơn cộng điểm | trượt |
| CL — nhãn ứng viên bằng ảnh cắt SigLIP | đúng nhãn 0,606 → **0,722** (ghế gọi thành sofa 37 → 11); nhưng làm yếu loại phòng sai | trượt luật phòng ⇒ không dùng cho bằng chứng phòng (có thể hữu ích cho xác minh dừng ở L2) |
| Hành lang | hall bị gộp khi phân đoạn (S1k3 ghép 12/34); dev40 chỉ 6 tập hall, 4 cùng 1 region "Hall & Living room"; mô hình HL1 ở mức region GT: recall 0,37, precision 0,58 (v3: 0,05) | **chưa giải được**, thiếu dữ liệu dev; cần tách hall ở phân đoạn + dữ liệu ngoài dev |
| Detector T0.1 (prompt đồng nghĩa) | recall +0,063 nhưng dương tính sai +52 % ("couch" bắt ghế) | trượt |

## Hạ tầng mới (dùng lại được)
- `tools/objectnav/l3/rerender_embed.py`: render lại RGB tại mọi tư thế camera đã ghi + embedding SigLIP (sai lệch depth 3 mm).
  Đã có cho v3, P2b, H3.
- `tools/objectnav/l3/explore_replay.py`: phát lại chọn frontier offline (bản đồ, frontier, value map, phòng, vật; chi phí đường thật
  + thưởng ngữ cảnh), trung thực 0,57–0,60.
- `tools/objectnav/l3/inroom_replay.py` round 4–6 (NS, hall, CL), `crop_embed.py` + `cl_eval.py`, `hall_replay.py`,
  `hall_point_replay.py`, `seg_match_replay.py`, `room_entry_diag.py`.
- Runtime (mặc định tắt): `find.scope.ns` (NS), `find.scope.maj_label` (MAJ), `find.scope.explore` (H3); config
  `find-l3b-ns-v1.json`.

## Điều rút ra
1. Tín hiệu thị giác SigLIP giúp **xác nhận phòng** rõ (phát lại: chấp nhận đúng 12 → 16, chấp nhận sai 1 → 0; sim: +1 SR) — đúng ý
   "robot biết phòng trông như thế nào". Ví dụ `bCPU9suPUw9/room_4`: q(bedroom) = 0,71 ⇒ chấp nhận ở bước 49, xong trong 51 bước
   (v3: 313 bước, dừng sai).
2. Cùng tín hiệu đó dùng để **chọn hướng khám phá** chỉ cho lợi ích nhỏ: nhìn từ xa, khung hình chưa nói được phòng đích ở đâu.
   Dư địa chọn frontier vẫn lớn (regret TB ~1,5 m).
3. dev40 quá thô (1 tập = 2,5 điểm SR) và không có thêm cảnh dev ngoài test ⇒ các quyết định cỡ ±1 tập không phân xử được.

## Việc cần người dùng quyết
- NS: giữ (SR cao nhất, +1) hay bỏ theo luật (dừng sai phòng +1)?
- Khám phá: chấp nhận chạy một sim NS + RoomAdj8 dựa trên tín hiệu nhỏ nhưng lặp lại (dù trượt ngưỡng 0,5 m đã đăng ký), hay dừng
  hướng khám phá bằng điểm phòng?
- Hall: có muốn đầu tư tách hall ở khâu phân đoạn (cần thiết kế mới) không?
