# L3 — so từng tập nsadj với PlaNaVid trên dev40 (03/12/2026)

Mục đích: biết PlaNaVid hơn mình ở đâu (đường đi, chọn phòng/instance hay quyết định dừng), để chọn hướng cải tiến L3
ngoài detector. Phân tích offline, không chạy sim.

## Nguồn và điều kiện

- Mình: `runs/objectnav/l3-nsadj-dev40/score-0.25m-outcomes.jsonl` (baseline L3 nsadj, 23/40).
- PlaNaVid: log từng tập do tác giả LangMap công bố, `~/dl/langmap/repo/tmp/planavid_single_{3b,7b}/log/stats_*.json`
  (NeurIPS 2026, arXiv 2602.02220). Khớp 40/40 tập theo `<scene>_room_<k>`.
- Cùng tiêu chí: thành công khi dừng trong 0,25 m tới goal view point, tối đa 500 bước. Khoảng cách tối ưu dùng cho SPL
  trùng nhau (tỉ số d_opt của họ / `dtg_start_m` của mình: trung vị 1,000, khoảng 1,000–1,011) ⇒ SPL so được trực tiếp.
- Khác: PlaNaVid là policy học (Uni-NaVid, RGB một camera, VLM planner Qwen 3B/7B trên GPU, VLN-CE quay 15°); mình
  zero-shot, RGB-D, CPU/iGPU, quay 30°. dev40 là tập mình đã dùng để tinh chỉnh L3, và chỉ có 40 tập (dao động ±3).

## Kết quả tổng

| | SR | SPL |
|---|---|---|
| PlaNaVid-3B | 25 / 40 | 0,370 |
| PlaNaVid-7B | 22 / 40 | 0,290 |
| nsadj (mình) | 23 / 40 | 0,198 |
| nsadj, oracle (đã đi qua trong 0,25 m của view point) | 34 / 40 | — |
| hợp nsadj ∪ 3B / nsadj ∪ 7B | 33 / 32 | — |

So cặp: nsadj vs 3B thắng 8 / thua 10; vs 7B thắng 10 / thua 9. Hai hệ thống hỏng ở những tập khác nhau (hợp 32–33/40).

## Phát hiện 1 — 11 / 17 tập thua: robot đã đứng ở đích mà không dừng

11 tập thua có lúc đi qua trong 0,25 m của goal view point (`dtg_min_m` < 0,25), rồi đi tiếp:

| Tập | Kết thúc | Bước gần đích nhất / tổng |
|---|---|---|
| TEEsavR23oF room_10 (armchair, Hall) | dừng chỗ khác | 123 / 305 |
| TEEsavR23oF room_2 (tv, Bedroom) | hết bước | 187 / 500 |
| TEEsavR23oF room_24 (couch, Office) | hết bước | 99 / 500 |
| k1cupFYWXJ6 room_0, room_1 (mesh hỏng) | dừng chỗ khác | 130 / 322, 113 / 338 |
| qyAac8rV8Zk room_0 (tv, Bedroom) | dừng chỗ khác | 153 / 497 |
| qyAac8rV8Zk room_1 (tv, Kitchen) | dừng chỗ khác | 160 / 414 |
| qyAac8rV8Zk room_49 (couch, Kitchen) | dừng chỗ khác | 224 / 311 |
| bCPU9suPUw9 room_19 (couch, Living room) | dừng chỗ khác | 131 / 244 |
| LT9Jq6dN3Ea room_1 (tv, Living room) | hết bước | 190 / 500 |
| LT9Jq6dN3Ea room_13 (couch, Living room) | hết bước | 309 / 500 |

⇒ Không phải thiếu khám phá: SR oracle 34/40 đã cao hơn PlaNaVid-3B (25). Chỗ thua là **nhận ra và chốt vật đích khi
đã ở cạnh nó** (detector không nhận, label_ns/in_room chưa xác nhận, hoặc chọn ứng viên khác rồi bỏ đi). Lưu ý: đi qua
view point thường nghĩa là vật nằm trong tầm nhìn, nhưng không chắc camera đang hướng về vật.

## Phát hiện 2 — kể cả khi thành công, đường đi dài gấp 1,6–2,4 lần

| | Tập cùng thành công | SPL mình | SPL họ | Đường đi mình / họ (trung vị) |
|---|---|---|---|---|
| vs 3B | 15 | 0,358 | 0,615 | 2,44 × |
| vs 7B | 13 | 0,371 | 0,549 | 1,56 × |

- Tập thành công của mình: đường đi trung vị 24,9 m cho khoảng cách tối ưu trung vị 7,3 m (3,4 ×); PlaNaVid trung vị
  11,7–13,9 m.
- Ví dụ: TEEsavR23oF room_22 (couch, d_opt 7,3 m): mình 54,1 m, 3B 8,9 m; LT9Jq6dN3Ea room_12: 60,0 m vs 14,6 m.
- Khi đã tới gần vật thì dừng nhanh (trung vị 7 bước sau điểm gần nhất) ⇒ phần thừa nằm ở **giai đoạn tìm** (đi vòng
  qua phòng khác, frontier xa) chứ không ở giai đoạn tiếp cận.

## Phát hiện 3 — mình hơn PlaNaVid ở đâu

Mình thắng ở các tập vật đích ở xa hoặc phải qua nhiều phòng (TEE room_3, room_4 tv ở 13–15 m; toilet bCPU room_16;
couch qyAac room_51; armchair bCPU room_30/31): PlaNaVid thường dừng sớm cách đích 8–11 m. Bản đồ + khám phá theo phòng
cho độ phủ tốt hơn; policy học cho đường đi ngắn hơn khi vật ở gần.

## Hướng cải tiến L3 (không phải detector), xếp theo dư địa

1. **Chốt vật khi đã ở cạnh nó** (dư địa tới 9 tập, trừ 2 tập mesh hỏng): khi robot đứng gần một ứng viên đúng loại
   trong phòng đích, quay về phía nó để lấy thêm góc nhìn và xác nhận ngay, thay vì bỏ đi; trước khi hết bước, quay lại
   ứng viên tốt nhất đã thấy. Cần soi lại 9 tập này ở mức bước (đã thấy gì, vì sao bỏ) trước khi code.
2. **Rút ngắn giai đoạn tìm** (SPL): ưu tiên đi thẳng về phía phòng đích có xác suất cao nhất, tránh đi vào phòng khác
   loại; giảm spin/frontier xa khi đã có giả thuyết phòng.
3. Chỉ sau đó mới đến detector (VLM kiểm chứng) cho nhóm dừng sai loại vật.

## Giới hạn

- dev40 là tập đã tinh chỉnh; mọi cải tiến phải được kiểm lại trên tập khác của LangMap trước khi báo cáo.
- `dtg_min_m` đo theo vị trí, không theo hướng camera; "đứng ở đích" chưa chắc là "đã nhìn thấy vật".
- PlaNaVid đo `path_length` theo cách của VLN-CE; SPL hai bên cùng công thức và cùng d_opt nên so được, nhưng cách
  di chuyển (quay 15° và 30°, sliding) khác nhau.
