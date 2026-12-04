# Kế hoạch hệ thống end-to-end chung cho L1 / L2 / L3 (03/12/2026)

Trạng thái: **kế hoạch**, chưa chạy bước nào. Cổng chốt trước khi có số liệu. Khi bắt đầu từng bước, chép nguyên văn vào
`journal/L3-sequential.md`.

## 0. Mục tiêu và nguyên tắc

- **Một hệ thống duy nhất** (một code, một config) chạy cả ba cấp. Paper trình bày hệ thống này, không trình bày các bản
  thắng riêng của từng cấp.
  - L1 ObjectNav: đầu vào chỉ có tên lớp vật.
  - L2 InstanceNav: tên lớp + mô tả instance (thuộc tính, quan hệ).
  - L3 LangMap: "Find the <vật> in the <phòng>".
- Mỗi module tự bật theo đầu vào, không cần chọn bằng tay:
  - `find.attr` chỉ hoạt động khi có thuộc tính (L2);
  - `find.scope` chỉ hoạt động khi tập có tên phòng (L3);
  - `find.noun_attr` chỉ hoạt động khi có danh từ câu lệnh và không có thuộc tính (L3);
  - `label_ns`, detector, `clip_verify` chạy ở mọi cấp.
- **Luật nhận module (mới, áp từ nay):** một module được giữ trong hệ thống chung khi (a) nó đạt cổng ở cấp nó nhắm tới, và
  (b) trong lượt chạy chung nó **không làm xấu** các cấp còn lại (mục 4). Module giúp một cấp mà trung tính ở cấp khác vẫn
  được giữ.
- Giữ zero-shot: không fine-tune trên HM3D. Semantic GT chỉ ở evaluator. Mỗi lúc chỉ một sim / GPU.

## 1. Hiện trạng (đã kiểm config ngày 03/12)

| Cấp | Config tốt nhất hiện tại | Quan hệ với các config khác | Số đã có |
|---|---|---|---|
| L1 | `paper-b3-v5-lns.json` (policy `b3`) | B3 v5 với `label_ns` **thay cho** `clip_verify` (02/12); không có `find` | B3 v5 val1000 0,649 / 0,257; lns DEV167 120/167, SPL 0,297; val833 đang chạy |
| L2 | `find-iin-v2g.json` (policy `find`; bản trong worktree l3 trùng hệt find-v5) | **B3 v5 nguyên** (có `clip_verify`) + `find` {parse, near, settle, attr, level_guard} | dev160 đã có; test840 dừng ở 394/840 (worktree find-v5) |
| L3 | `find-l3b-nsadj-v1.json` → `find-l3b-nsadj-noun-v1.json` (đang chờ dev40) | = v2g + `find.scope` (cổng phòng NS + room pull) + `find.noun_attr` | nsadj dev40 23/40, SPL 0,198 |

- Cùng detector profile (`configs/demo-00806.hydra-tour-slm.experimental.local.json`).
- Policy `find` kế thừa `PaperB3Policy`. Với spec trơn, nó tái tạo đúng B3 v5: smoke12 trùng 12/12, theo L2-handoff.

## 2. Config chung U (dự kiến)

**U = `find-l3b-nsadj-noun-v1` với `label_ns` thay cho `clip_verify`** (đúng như L1 đã làm; tức `find-l3b-lns-v1` + `noun_attr`), + detector 26l nếu 26l đạt DEV167. Chạy bằng `--policy find` cho cả ba cấp.

Lịch sử: các cấp được xây **chồng lên nhau**: B3 v5 (L1, 25/11) → v2g = B3 v5 + `find` (L2, 29/11) → nsadj = v2g + `find.scope` (L3, 02/12) → noun (03/12). Chỗ lệch duy nhất là các cải tiến L1 làm **sau** khi L2/L3 tách ra (label_ns thay clip_verify 02/12; detector 26l 03/12): chúng mới được đẩy lên L3 một lần (`l3-lns-dev40`, ròng 0) và chưa lên L2.

Các thành phần sẽ lần đầu chạy chung, nên là nơi có thể có tương tác:

| Ghép | Chưa từng thử | Rủi ro |
|---|---|---|
| `label_ns` thay `clip_verify` trên L2 | chưa thử | L2 chỉnh trên tập ứng viên do clip_verify lọc |
| `label_ns` thay `clip_verify` trên L3 | `l3-lns-dev40` (`find-l3b-lns-v1`) ròng 0 (thắng 3 / thua 3) | trung tính, theo luật mới vẫn giữ được |
| detector 26l trên L2 / L3 | chưa thử | profile nhãn / ngưỡng xác nhận đã chỉnh cho detector cũ |
| `find` (spec trơn) thay `b3` trên L1 | chỉ kiểm trên smoke12 | cần kiểm tương đương trên tập lớn hơn |

## 3. Các bước

| Bước | Việc | Loại | Khi nào | Ước giờ máy |
|---|---|---|---|---|
| **U0a** | Dựng `configs/objectnav/unified-e2e-v1.json` (hai bản: có / không 26l); test cấu hình; bảng khác biệt so với 3 config hiện tại | offline | ngay | — |
| **U0b** | **Cổng tương đương code** (trước mọi so sánh): (1) code worktree l3 + `find-iin-v2g` trên L2 smoke12 phải trùng 12/12 quỹ đạo của v2g gốc (`l1_gate.py`), để chứng minh các sửa của L3 (mặc định tắt) không đổi L2; (2) `--policy find` + config tương đương lns trên L1 smoke phải trùng `paper-b3-v5-lns` | sim nhỏ | xen vào hàng đợi | ~1 giờ |
| **U1** | Đọc kết quả hàng đợi theo luật đã đăng ký: val833 (label_ns), 26l DEV167, noun dev40 ⇒ chốt thành phần của U | đọc | khi hàng đợi xong (~06/12) | — |
| **U2** | **Lượt chạy chung trên dev của cả ba cấp:** L1 DEV167, L2 dev160, L3 dev40 với U | sim | sau U1 | L1 ~6 giờ, L2 ~8–15 giờ, L3 ~2 giờ |
| **U3** | Nếu một cấp xấu đi: tách nguyên nhân bằng ablation tắt từng thành phần mới trên cấp đó (tối đa 2 lượt), chốt U' | sim | nếu cần | tùy |
| **U4** | **Freeze** U (sha256 code + config + data, như L2-handoff) | offline | sau U2/U3 | — |
| **U5** | **Held-out một lần** với U đã freeze: L1 val833, L2 test840 (hoặc test180 nếu thiếu giờ), L3 test205 | sim | sau U4 | L1 ~30 giờ, L2 test840 44–82 giờ / test180 ~10–17 giờ, L3 ~8–10 giờ |
| **U6** | Bảng số cuối cho paper: mỗi cấp so với baseline của cấp đó; ablation chính lấy từ các lượt dev | tài liệu | sau U5 | — |

## 4. Cổng (chốt trước)

- **U0b:** quỹ đạo trùng 100 % trên smoke. Không trùng thì dừng và tìm nguyên nhân trước khi so sánh.
- **U2, không làm xấu**, so cặp theo tập với config tốt nhất riêng của từng cấp:

| Cấp | Mốc so | Đạt nếu |
|---|---|---|
| L1 DEV167 | lns (hoặc lns-26l nếu 26l đạt) | SR ròng ≥ **−2** và SPL ≥ mốc − 0,005 |
| L2 dev160 | v2g dev160 (merged) | SR ròng ≥ **−2** (ở 0,1 m) và SR 1 m ròng ≥ −2 |
| L3 dev40 | bản L3 tốt nhất (nsadj hoặc noun) | SR ròng ≥ **−1** và SPL ≥ mốc − 0,01 |

  - Ngưỡng −2 / −1 phản ánh dao động đã đo của từng tập dev (L3 dev40 ±3; L1 DEV167 có p của McNemar).
  - Đạt cả ba thì U thành hệ thống chung. Trượt cấp nào thì làm U3 cho cấp đó.
- **U5:** không có cổng, chỉ báo cáo. Không chỉnh gì sau khi xem held-out.

## 5. Cần người dùng quyết

1. **Mở lại L2 để kiểm.** L2 đang khóa ở v2g. U2 cần chạy L2 dev160 với U, chỉ để kiểm "không làm xấu", không tinh chỉnh L2.
2. **Ngân sách held-out (U5).** Đủ test840 cho L2 thì khoảng 44–82 giờ; chỉ test180 thì khoảng 10–17 giờ. L2 test840 cũ
   (v2g, dừng ở 394/840) chỉ có giá trị nếu U trùng v2g trên L2.
3. **Detector 26l cho L2 / L3:** chỉ đưa vào U nếu đạt DEV167 ở L1; U2 sẽ kiểm L2 / L3.

## 6. Rủi ro

- L2 dev160 tốn thời gian (190–350 giây mỗi tập). Lượt U2 kéo dài khoảng 1–1,5 ngày máy.
- dev40 của L3 nhỏ và đã tinh chỉnh nhiều. Cổng "không làm xấu" ở L3 vì vậy lỏng (±1); số thật nằm ở test205.
- Mọi lựa chọn đều làm trên các tập dev đã dùng nhiều lần, nên số held-out (U5) có thể thấp hơn số dev.
