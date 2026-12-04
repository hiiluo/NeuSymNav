# L3 — Cổng in_room giữ nhầm vật đích: thiết kế "thu thêm bằng chứng" và đo offline (03–04/12/2026)

Tiếp theo [L3-in-target-waste.md](L3-in-target-waste.md): 13/34 lần cổng in_room chặn (hoãn / loại) là **chính vật đích**.
Hệ quả: 99 m đi thừa ở 6 tập thành công và 3 tập thất bại. Phân tích offline, evaluator-only, trên `l3-nsadj-dev40`.

**Ghi chú quy trình (thẳng thắn):** đo A và A2 dưới đây là **mô tả**, chạy trước khi viết mục đăng ký trong journal, và không
có cổng nào được áp. Bước B (render nhìn quanh tại chỗ, có cổng) **không chạy**, vì A / A2 đã bác bỏ giả thuyết của nó.

## 1. Thiết kế ban đầu (giả thuyết)

Khi một ứng viên đúng lớp bị hoãn vì chưa chắc về phòng, robot ở lại nhìn quanh: quay 360° hoặc tới tâm phòng để thấy thêm
vật neo và view phòng, rồi kiểm lại. Giả thuyết là cổng chặn nhầm vì **thiếu bằng chứng**.

Bước B dự kiến: render 12 view quay tại chỗ ở bước hoãn, thêm vật (detector) và view phòng (SigLIP) vào bằng chứng, chạy lại
quyết định. Cổng dự kiến: ≥ 7/13 lần chặn vật đích chuyển thành A, và ≤ 2/21 lần chặn đúng bị chuyển thành A.

## 2. Đo A — bằng chứng thu sau đó trong cùng tập có lật được quyết định không?

`tools/objectnav/l3/inroom_hold_followup.py` → `runs/objectnav/l3-nsadj-dev40/INROOM_HOLD_A.{txt,jsonl}`.

Có 40 ứng viên có lần kiểm in_room đầu tiên là hoãn hoặc loại (gồm cả k1cup và 5 ứng viên chưa ghép được GT).

| Loại ứng viên bị giữ | n | Được chấp nhận về sau | P(phòng) về sau ≥ 0,5 / 0,1–0,5 / < 0,1 | P lúc giữ (trung vị) |
|---|---|---|---|---|
| **vật đích** | 13 | **0** | 0 / 3 / 10 | 0,125 |
| đúng lớp, khác instance | 10 | 0 | 0 / 1 / 9 | 0,150 |
| sai lớp | 12 | 1 | 1 / 3 / 8 | 0,125 |
| chưa ghép GT | 5 | 0 | 0 / 0 / 5 | 0,158 |

Robot vẫn khám phá tiếp và các ứng viên được kiểm lại (sau khi bỏ loại, hoặc lúc settle), nhưng **không lần nào** P(phòng)
của vật đích vượt 0,5. Thêm bằng chứng cùng loại không giải quyết được.

Các luật phản bác bị kích hoạt ở 13 lần chặn vật đích:

- `E1_bed`: có giường gần → phòng ngủ;
- `E4_kitchen_appl`: thiết bị bếp gần → bếp;
- `E2_toilet_bath`;
- `office_desk_chair`;
- `g_open` / `g_elong`: hình dạng phòng mở / dài.

## 3. Đo A2 — vật "phản bác" có phải lẫn từ phòng bên cạnh không?

`tools/objectnav/l3/inroom_contamination.py` → `runs/objectnav/l3-nsadj-dev40/INROOM_HOLD_A2.txt`.

Dựng lại bằng chứng của từng lần kiểm theo cách của `inroom_replay.py`. Một vật được coi là **phản bác** khi nhãn của nó (KB
object_room) chỉ mạnh về một loại phòng ngoài các loại trong câu lệnh: ≥ 3 lần trung bình ở loại đó, và < 1,5 ở mọi loại yêu
cầu. Sau đó so phòng GT của vật với phòng GT của ứng viên.

| Loại ứng viên bị giữ | Số vật phản bác | Cùng phòng GT | Phòng khác | Chưa gán phòng |
|---|---|---|---|---|
| **vật đích** | 48 | **36 (75 %)** | 2 (4 %) | 10 |
| đúng lớp, khác instance | 21 | 14 (67 %) | 3 (14 %) | 4 |
| sai lớp | 55 | 31 (56 %) | 3 (5 %) | 21 |

- Số lần chặn mà mọi vật phản bác đều ở phòng khác: vật đích 0/11, khác instance 1/9, sai lớp 0/11.
- **Giả thuyết "lẫn bằng chứng từ phòng bên cạnh" bị bác bỏ.** Vật phản bác nằm ngay trong phòng đích.

## 4. Nguyên nhân thật: nhãn phòng của câu lệnh khác chức năng phòng nhìn thấy

Ví dụ từ đo A2:

| Ca (tên phòng trong câu lệnh) | Vật trong cùng phòng GT, gần ứng viên |
|---|---|
| TEE room_10, room_22 ("Hall") | gối, bàn làm việc, bàn trà, lò sưởi, lò nướng, tủ lạnh, TV |
| TEE room_24 ("Office") | gối, ghế đẩu, bàn trà; phòng có giường (`E1_bed`) |
| TEE room_3 ("Hall") | bàn, bàn trà, gối, **giường**, sofa |
| LT9 room_12 ("Dining room") | 3 gối, 2 bàn làm việc, đảo bếp, **giường**, bàn trà |
| bCPU room_31 ("Dining room") | gương, gối, **giường**, **bồn cầu** (cùng region GT) |

Phòng trong HM3D / LangMap thường là **không gian đa chức năng hoặc mở**: "Hall" thực chất là khu sinh hoạt, "Office" có
giường. Đôi khi region GT còn gộp nhiều khu. Bộ phân loại phòng dựa trên vật (v3) cộng ảnh nhìn (NS) đúng với **chức năng**
nhìn thấy, nhưng **khác với tên** mà câu lệnh dùng. Ở các tập này, cổng hành xử đúng thiết kế ("không giống phòng X"), còn
nhãn thì mơ hồ.

Đây cũng là nhận xét đã ghi ở `L3-near-goal-failures.md` (nhãn GT "Office" mơ hồ, sofa trong không gian bếp-khách mở), nay có
số đo cho toàn bộ 13 ca.

## 5. Hệ quả cho thiết kế

- **Bỏ thiết kế "thu thêm bằng chứng tại chỗ"**: dữ liệu sẵn có cho thấy thêm bằng chứng cùng loại không lật quyết định.
  Không chạy bước B (render GPU).
- Hướng hợp lý hơn (chưa code, cần người dùng chọn và đăng ký trước):
  1. **Quyết định so sánh thay vì ngưỡng tuyệt đối.** Hiện tại ứng viên đúng lớp bị giữ cho tới settle (bước 300). Có thể cho
     STOP sớm ở ứng viên đúng lớp có P(phòng yêu cầu) **cao nhất trong những gì đã thấy**, khi robot đã khám phá đủ vùng lân
     cận mà không có ứng viên nào phù hợp hơn. Cổng vẫn giữ để xếp hạng, nhưng không còn chặn tuyệt đối.
     Cần đo offline: với 13 lần chặn vật đích và 21 lần chặn đúng, vật đích có xếp hạng cao hơn ứng viên sai hay không.
  2. **Mô hình phòng đa chức năng.** Thay vì một loại phòng, cho mỗi vùng một tập chức năng, mỗi chức năng là một biến
     Bernoulli (đã đề xuất trong L3-plan R1). Cổng chấp nhận nếu chức năng yêu cầu **không bị loại trừ**, thay vì phải là
     chức năng chính. Rủi ro: tăng dừng sai phòng (cổng hiện tại đã giảm dừng sai phòng 12 → 9).
- Cả hai đều phải được kiểm trên **tập ngoài dev40**. Cổng in_room đã được chỉnh nhiều trên dev40.

## 6. Giới hạn

- 13 ca vật đích đến từ 10 tập. Định nghĩa "vật phản bác" là ngưỡng mô tả (3× / 1,5×), không chỉnh.
- Dựng lại bằng chứng theo bảng tên đã log. Vật dùng bán kính 2,5 m thay cho giao phòng HOV-SG (như `inroom_replay.py`).
- Phòng GT của HM3D có thể gộp nhiều khu. "Cùng phòng GT" không có nghĩa là cùng khu chức năng.

## 7. Thử "hiểu phòng theo câu lệnh" (grounding tên phòng mở) — 04/12, đăng ký trước — **TRƯỢT**

Ý tưởng: thay vì ép mỗi vùng vào 1/8 loại phòng, chấm trực tiếp "khu này có thể gọi là <tên trong câu lệnh> không?".

- Dùng xác suất khớp ảnh–văn bản kiểu sigmoid của chính SigLIP: đa nhãn, không có tập đối chứng.
- Ba khuôn mẫu câu; trung bình trên ≤ 10 view nhìn về ứng viên.
- Text mã hóa offline: `tools/objectnav/l3/export_room_name_texts.py` → `configs/objectnav/l3/langmap-room-name-texts-v1.npz`. Gồm
  10 tên phòng của LangMap (cả tên ngoài KB: rec room, walk-in closet, storage room) và 8 prompt KB. logit scale 112,7, bias −16,8.
- Chấm: `tools/objectnav/l3/room_name_grounding.py` → `runs/objectnav/l3-nsadj-dev40/ROOM_NAME_GROUNDING.{txt,jsonl}`.

Mẫu: 48 lần kiểm in_room có view và P (27 đúng phòng / 21 sai phòng). 24/34 lần chặn khớp được (7 vật đích / 17 chặn đúng); 10
lần còn lại thiếu P đã log hoặc thiếu view.

| Điểm | AUC mọi lần kiểm | AUC trên các lần chặn (vật đích vs chặn đúng) |
|---|---|---|
| **G0**: cổng hiện tại (P đã log) | **0,787** | 0,420 |
| S_sig: sigmoid SigLIP với tên câu lệnh | 0,686 | 0,227 |
| S_soft: softmax trên 8 prompt KB + tên câu lệnh | 0,668 | 0,227 |
| S_comb: trung bình hạng của G0 và S_sig | 0,727 | 0,286 |

- Tại cùng số lần chấp nhận sai phòng như G0 (2 lần): G0 nhận 16 lần đúng phòng, S_sig 13, S_comb 15.
- Theo tên phòng: **Hall** cho G0 0,54, S_sig **0,09**; Dining room 0,25 → 0,62 (n nhỏ); Bedroom / Living room / Office đều cao ở cả
  hai cách.
- **Áp luật: TRƯỢT.** Cần AUC ≥ G0 + 0,05 và AUC trên các lần chặn ≥ 0,70. Chấm tên phòng mở **kém hơn** cổng hiện tại, và
  trên các lần chặn thì **ngược chiều** (AUC < 0,5).

Diễn giải:

- Với các "Hall" của HM3D / LangMap, **hình ảnh nói "phòng khách"**. SigLIP thấy vùng Hall thật ít giống "a hall" hơn vùng sai
  phòng (AUC 0,09). Tên "Hall" mà người chú thích dùng **không dựa trên ngoại hình**. Nó dựa trên vai trò trong nhà (lối vào, khu
  lưu thông, khu chung) mà một ảnh không thấy được.
- Vì vậy, cả bộ phân loại đóng (G0) lẫn grounding mở bằng ảnh đều không giải quyết được nhãn mơ hồ. Bằng chứng về tên phòng loại
  này, nếu có, phải đến từ **vị trí trong bố cục** (gần cửa chính, nối nhiều phòng, là hub), tức hướng "ngữ pháp ngôi nhà". Kiểm
  nhanh bậc của region "Hall" trên đồ thị phòng GT (`gt_room_graph_dev.json`) không cho tín hiệu rõ (trung vị 1, như phòng tắm).
  Nhưng đồ thị đó thưa (đường thẳng giữa hai điểm đại diện, cùng tầng), nên chưa kết luận được.
- Giới hạn: 48 lần kiểm và 24 lần chặn là mẫu rất nhỏ. Chỉ dùng embedding cả khung (không crop); chỉ một model SigLIP.
