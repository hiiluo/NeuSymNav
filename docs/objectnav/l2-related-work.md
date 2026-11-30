# L2 — đối chiếu related work (29/11/2026)

Nguồn đã đọc:
- **Paper:** arXiv HTML của PSL (2403.11650v2), UniGoal (2503.10630v2), AIUTA/CoIN (2412.01250v3) và Context-Nav (2603.09506v2, CVPR 2026).
- **Code:** đọc qua `gh api`, chỉ đọc, không chạy: `XinyuSun/PSL-InstanceNav`, `bagh2178/UniGoal` (`src/agent/unigoal/agent.py`, `src/graph/graph.py`), `intelligolabs/CoIN` (`vlfm/brain/*`).
- Context-Nav chưa có repo công khai.

Mục ghi [tóm tắt] là phần appendix chỉ đọc được qua bản tóm tắt, chưa đối chiếu nguyên văn. Supplement của PSL và Context-Nav không tải được: PDF hỏng với PSL, HTTP 403 với Context-Nav.

## 1. Số liệu L2

### InstanceNav text-goal
HM3D, 1000 tập, 795 instance, 36 scene, 6 loại.

| Phương pháp | Huấn luyện | 0,1 m (PSL gốc) | **1 m / 1000 bước** | 0,25 m / 500 bước (Context-Nav, App. F) |
|---|---|---|---|---|
| CoW | zero-shot | 1,8 / 1,1 | – | – |
| ESC (LLM) | zero-shot | 6,5 / 3,7 | – | – |
| ZSON | ImageNav RL | 10,6 / 4,9 | – | – |
| PSL | ImageNav RL (16×3090) | 16,5 / 7,5 | 16,5 / 7,5 theo UniGoal; **26,0 / 10,2** khi Context-Nav chạy lại | 18,0 / 7,2 |
| GOAT | train trên GOAT-Bench | – | 17,0 / 8,8 | – |
| VLFM | zero-shot, chỉ dùng loại vật | – | 14,9 / 9,3 | 9,5 / 5,7 |
| UniGoal | zero-shot (LLaMA-2-7B, LLaVA-7B) | – | 20,2 / 11,4 | 13,5 / 6,7 |
| **Context-Nav** | zero-shot (GPT-OSS-20B, Qwen2.5-VL-7B, A100) | – | **26,2** / 9,1 | **21,2 / 7,9** |

Ghi chú về bảng:
- Ô dạng SR / SPL, đơn vị %.
- PSL gốc ghi tiêu chí 0,1 m. UniGoal chép số đó sang cột 1 m. Context-Nav chạy lại PSL đúng chuẩn 1 m / 1000 bước và được 26,0.
- Ở 1 m, SOTA SR là Context-Nav 26,2 (hơn PSL chạy lại 0,2), còn SOTA SPL là UniGoal 11,4.

### CoIN-Bench
0,25 m, 500 bước, quay 15°, trung bình khoảng 5 vật nhiễu mỗi tập. Mỗi ô là SR / SPL.

| Phương pháp | Val Seen (831) | Val Seen Syn (359) | Val Unseen (459) |
|---|---|---|---|
| GOAT (train) | 6,6 / 3,1 | 13,1 / 6,5 | 0,2 / 0,1 |
| PSL (train) | 8,8 / 3,3 | 8,9 / 2,8 | 4,6 / 1,4 |
| OVON (train) | 8,2 / 5,2 | 15,9 / 11,4 | 2,6 / 1,3 |
| VLFM | 0,4 / 0,3 | 0,0 / 0,0 | 0,0 / 0,0 |
| AIUTA (có người dùng mô phỏng, NQ 1,1–1,7) | 7,4 / 2,9 | 14,4 / 8,0 | 6,7 / 2,3 |
| UniGoal | 2,8 / 2,4 | 3,9 / 3,2 | 2,6 / 2,2 |
| **Context-Nav** | **13,5 / 6,7** | **20,3 / 10,9** | **11,3 / 5,2** |

### NeuSymNav, chưa so trực tiếp được
dev160: 6 scene đã tinh chỉnh v5, 160 tập, **500 bước**, paper mode quay 30°, CPU/iGPU.

| | 0,1 m | 1 m |
|---|---|---|
| v5 bỏ qua text (naive) | 23,1 / 10,1 | 28,8 / 12,7 |
| **v2g** (số ghép) | **29,4 / 8,1** | **37,5 / 10,0** |

Không so thẳng với các bảng trên được vì:
1. dev160 là scene đã tinh chỉnh, chỉ 160 tập, lại là số ghép;
2. chuẩn 1 m của InstanceNav dùng 1000 bước, mình dùng 500;
3. các paper đều chạy trên đủ 1000 tập.

Muốn so thì cần chạy test840 (+ dev160 = đủ 1000 tập), chấm ở 1 m với 1000 bước và ở 0,25 m với 500 bước. Riêng naive (chỉ dùng loại vật, 0,1 m) đã 23,1 trên dev160; VLFM được 14,9 ở 1 m trên đủ 1000 tập. Điều này gợi ý B3 v5 là nền L1 mạnh, nhưng chưa chứng minh.

## 2. Ý tưởng và code

### Context-Nav (CVPR 2026): gần nhất với stack của mình
- **Value map theo text:** dùng full caption với GOAL-CLIP (CLIP fine-tune cho text dài). Ablation trên CoIN Val Seen Syn:
  - GOAL-CLIP: full text 20,3, chỉ thuộc tính nội tại 16,7, chỉ tên loại 13,7.
  - BLIP-2: full text 16,4, kém hơn chỉ thuộc tính nội tại 17,8.

  Như vậy backbone quyết định. Kết quả này khớp với `explore_text` của mình bị −5: SigLIP2 cắt ở 64 token, và text dài làm nhiễu giá trị theo loại vật.
- **Ghi đè ở mức phòng:** khi đã thấy vật đích, nếu còn vật ngữ cảnh chưa thấy trong phòng của nó và phòng đó còn frontier chưa khám phá, thì đi tới frontier gần nhất trong phòng đó, một lần. Phòng = thành phần liên thông của không gian trống trong lớp tường; tường lấy từ RANSAC trên depth.
- **Xác minh:**
  - Thuộc tính nội tại (màu, hình dạng) được hỏi bằng VQA với Qwen2.5-VL-7B, điểm 0–15 chia ba nhóm có / không biết / không. Khi "không biết", agent lưu 5 frame trong 5 bước kế tiếp rồi hỏi lại trên frame tốt nhất.
  - Quan hệ được kiểm bằng 3D theo điểm nhìn: thử 24 hướng × 4 bán kính quanh anchor; điều kiện near là ≤ 2,0 m; các anchor phải cùng phòng.
  - Chỉ dừng khi cả hai bước đều qua; nếu không, loại vật đó và khám phá tiếp.
- **Ablation** (Val Seen Syn, đủ hệ thống là 20,3):
  - đổi sang frontier gần nhất: 10,6;
  - bỏ xác minh loại bằng VLM: 11,1;
  - bỏ xác minh thuộc tính: 12,5;
  - bỏ xác minh ngữ cảnh: 12,0.
- **Chi phí** [tóm tắt]: A100, 0,54 s/bước; VLM được gọi ở khoảng 10% số bước.

### UniGoal (CVPR 2025)
- **Ý tưởng:** text được LLM chuyển thành goal graph, rồi so khớp với scene graph dựng online. Có 3 giai đoạn:
  - 0 khớp: LLM tách goal graph thành subgraph, đoán phòng chứa subgraph đó, rồi chấm frontier.
  - Khớp một phần, khi đã có 2 anchor: LLM suy tọa độ tương đối của các node còn lại, rồi biến đổi đồng dạng 2D để đặt chúng vào bản đồ. Đích khám phá là tâm của đường tròn nhỏ nhất bao các node chiếu.
  - Khớp đủ: tới vật đích và xác minh.

  Ablation trên IIN: bỏ blacklist còn 50,6, đầy đủ là 60,2.
- **Code text-goal, đã đọc:**
  - `graph.explore()` cài đúng 3 giai đoạn trên. `get_goal()` cộng điểm frontier theo khoảng cách tới robot và khoảng cách tới điểm đoán.
  - Nhưng trong `agent.instance_discriminator`, ở chế độ text, robot **chấp nhận vật đầu tiên đúng loại ở trong khoảng 15 ô** (`goal_type == 'text' and goal_dis < 15`). Không có so khớp hay xác minh instance; LightGlue chỉ dùng cho mục tiêu ảnh.
  - Vậy với text, graph chỉ dẫn hướng khám phá. Việc chọn instance thực chất giống ObjectNav. Điều này giải thích vì sao UniGoal chỉ được 2,6–3,9 SR trên CoIN, nơi bắt buộc có vật nhiễu.

### AIUTA / CoIN (ICCV 2025)
- **Nền:** VLFM (BLIP-2 value map, Grounding-DINO).
- **Khi detect vật đúng loại:**
  - VLM LLaVA-1.6-7B mô tả vật; GPT-4o sinh câu hỏi về thuộc tính; VLM trả lời Yes / No / "?".
  - Độ bất định = entropy chuẩn hóa trên 3 token (`filter_self_questioner_answer_by_uncertainty`), τ = 0,75. Thuộc tính nào bất định thì bị bỏ.
  - LLM cho điểm khớp s từ 0 đến 10 với các thông tin đã biết về đích: s ≥ 7 thì dừng; s < 5 thì bỏ qua và khám phá tiếp; ở giữa thì hỏi người dùng.
  - Code lưu điểm của từng vật (`get_best_object_based_on_score`).
- **Ablation** (split ablation):
  - không Self-Questioner, không skip: 9,2;
  - chỉ có Self-Questioner: 9,9;
  - có cả hai: 14,5.
- **Chi phí:** 4090, khoảng 25 s cho mỗi lần xác minh, chủ yếu do gọi LLM.
- **Hạn chế:** thiết kế quanh việc hỏi người dùng. InstanceNav không có người dùng.

### PSL (ECCV 2024)
- **Ý tưởng:** policy RL end-to-end (ResNet-50 + CLIP, PPO, 7,2 triệu tập ImageNav, 16×3090).
  - Toàn bộ text được mã hóa thành một embedding CLIP, cộng thêm phần "semantic expansion": truy hồi embedding ảnh tương tự từ một tập hỗ trợ 0,1 triệu vector.
  - Không có cơ chế xử lý vật nhiễu. STOP là một action của policy.
- **Code:** chỉ có phần đánh giá và checkpoint, mỗi split chỉ có val. Đây là nguồn của benchmark (`val_text.json.gz`), không phải nguồn ý tưởng.

## 3. Áp vào các lỗi hiện tại (v2g dev160)

| Lỗi của mình | Ý tưởng có sẵn | Độ phù hợp |
|---|---|---|
| 32/61 nhầm vật mà vật đích chưa từng thành ứng viên | Hướng 1 (`anchor_explore`, đang chạy). UniGoal giai đoạn 2: chiếu vị trí đích từ 2 anchor. Context-Nav: value map với text dài | Trung bình. Trần offline chỉ 5–13 tập. Phần chiếu tọa độ cần LLM. Value map cần model text dài (GOAL-CLIP hoặc Long-CLIP, phải tải và export OpenVINO) |
| 27 tập vật đích có trong danh sách ứng viên nhưng thua vì anchor quanh nó không được detect | **Context-Nav ghi đè ở mức phòng**: khảo sát phòng của ứng viên trước khi quyết định | **Cao.** Dùng thuật toán thuần, có thể tận dụng `b4/rooms.py`, không cần model mới |
| 12 tập khớp đủ quan hệ nhưng là vật sai (anchor phổ biến); 11 tập không có anchor | Xác minh thuộc tính bằng VLM, chỉ tin khi VLM chắc chắn (AIUTA entropy, Context-Nav ba nhóm có hỏi lại) | **Cao về ý tưởng.** Khớp với phát hiện logprob 29/11: khi độ tin ≥ 0,7, Qwen3-VL-2B đúng khoảng 90%. Cần kiểm trên tập cặp mới (không phải DEV) và đặt ngưỡng trước |
| near_m 0,5 m có trần oracle khoảng 0,30 | Context-Nav dùng near ≤ 2,0 m cộng ràng buộc cùng phòng | **Rẻ để thử:** chạy lại `anchor_study.py` với r = 2 m và chỉ giữ anchor cùng region của HM3D (offline, CPU) |
| Dừng nhầm khi pool chỉ có 1 ứng viên | AIUTA: s < 5 thì bỏ qua và khám phá tiếp | Phụ thuộc vào chất lượng VLM |
| SPL thấp | Không bài nào giải. SPL của Context-Nav (9,1) còn thấp hơn UniGoal (11,4) | — |

PSL và UniGoal (ở chế độ text) không có cơ chế chọn instance nào mình dùng lại được. Context-Nav là bài khớp nhất và cũng mạnh nhất. Các bài đều xác minh cứng (qua thì dừng, trượt thì loại vật đó). Phép đo oracle của mình (veto cứng làm mất vật đích ở khoảng 2/3 số tập, với near 0,5 m) là khác biệt cần nêu rõ, nhưng phải đo lại với near 2 m và ràng buộc phòng trước khi khẳng định.

## 4. Có thật tốt hơn không? (kiểm nhanh 29/11, CPU)
- **Phân bố của dev160 gần giống đủ 1000 tập.** Chair chiếm 0,51 ở cả hai; số tập có ≥ 4 vật cùng loại là 0,79 so với 0,81. Riêng toilet bị dư ở dev160 (0,10 so với 0,05), mà đây là loại dễ.
- **Cân lại SR theo phân bố của test840** (theo ô loại vật × nhóm n; ô không có trong dev160 thì lấy trung bình theo loại, chiếm 68 tập). Ô dạng 0,1 m / 1 m:

  | | Thô | Sau khi cân lại |
  |---|---|---|
  | naive | 23,1 / 28,7 | 19,4 / 24,6 |
  | v2g | 29,4 / 37,5 | 27,5 / 35,7 |
- **Hiệu ứng scene đã tinh chỉnh ở L1:** v5 đạt 67,7 % trên DEV167, so với 64,3 % trên 833 tập chưa tinh chỉnh, tức khoảng −3 điểm.
- **Khoảng tin cậy 95 % (Wilson)** của v2g ở 1 m với 60/160 là khoảng [30, 45].
- **Ngân sách 500 bước** của mình chặt hơn chuẩn 1000 bước của họ, nên điểm này không có lợi cho mình.
- **Kết luận tạm:** SR ở 1 m nhiều khả năng vẫn ≥ 26,2 (Context-Nav), nhưng mức chênh nhỏ hơn số thô. SPL (10,0) chỉ ngang họ, không hơn. Chưa chứng minh; cần test180 hoặc test840.
