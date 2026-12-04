# L3 — quãng đường thừa đi đâu? (nsadj dev40, 03/12/2026)

Phân tích offline, evaluator-only (geodesic trên navmesh và phòng GT chỉ dùng để chấm; không chạy policy). Công cụ:
`tools/objectnav/l3/spl_breakdown.py` → `runs/objectnav/l3-nsadj-dev40/SPL_BREAKDOWN.{txt,jsonl}`.

## Cách đo

Ở mỗi bước t tính khoảng cách geodesic tới view point gần nhất, dtg(t). Với s_t là quãng robot vừa đi, **phần thừa** của
bước đó là w_t = s_t − (dtg(t−1) − dtg(t)). Do đó, chính xác:

  quãng đường = (dtg đầu − dtg cuối) + Σ w_t.

Phần thừa được gán cho:

- **giai đoạn**: trước khi vào phòng đích T / trong T trước điểm gần đích nhất / sau điểm đó;
- **vùng**: T / phòng nằm trên đường ngắn nhất (route) / phòng ngoài đường (off_route);
- **trạng thái policy**: EXPLORE / APPROACH…;
- **đi lại chỗ cũ**: đã từng cách vị trí này < 0,5 m, hơn 20 bước trước.

"SPL nếu bỏ hạng mục c" dùng L' = L − W_c. Đây là **trần**: các bước không được mô phỏng lại.

## Kết quả — 23 tập thành công (SPL tính lại 0,348)

Đường đi 626,9 m, trong đó thừa **456,2 m (73 %)**, chỉ 170,8 m là tiến về đích.

| Tách theo | Phân bổ phần thừa |
|---|---|
| Giai đoạn | **trước khi vào T 235 m (51 %)**, trong T 129 m (28 %), sau điểm gần đích nhất 92 m (20 %) |
| Vùng | phòng trên đường đi 215 m (47 %), T 162 m (35 %), **phòng ngoài đường chỉ 53 m (12 %)** |
| Trạng thái | EXPLORE 346 m (76 %), APPROACH 106 m (23 %); tiếp cận ứng viên không phải cái cuối cùng: 59 m đường đi |
| Đi lại chỗ cũ | 107 m (23 %) |

Trần SPL nếu bỏ từng hạng mục: trước-khi-vào-T **+0,270**, phòng trên đường +0,200, trong T +0,087, sau điểm gần nhất
+0,059, đi lại +0,043, phòng ngoài đường +0,020.

### Phần thừa trước khi vào T không phải do đi sai hướng

- Theo nơi (tập thành công, 235 m): **phòng xuất phát 106 m**, phòng khác trên đường 84 m, phòng ngoài đường 40 m.
- dtg gần như không bao giờ vượt dtg lúc xuất phát: trung vị 0,0 m; chỉ 2/23 tập vượt quá 3 m. 5 m đầu tiên làm dtg tăng
  ở 5/23 tập.
- Theo chuyển động: phần lớn phần thừa là bước làm dtg **tăng** (149 m) hoặc đi ngang (61 m).
- Robot vẫn đi đúng hướng tổng thể nhưng **quét kỹ từng phòng nó đi qua** (phòng xuất phát, hành lang, phòng khách)
  rồi mới đi tiếp. Nó không lạc vào phòng sai.
- Trung vị khoảng 46 bước mới rời phòng xuất phát (gồm 12 bước quay tại chỗ).

Ví dụ TEEsavR23oF room_49 (Living room, d0 7,3 m, L 33,7 m):

- region_10 (trên đường): đi 9,5 m, dtg chỉ giảm 0,4 m;
- rẽ vào region_9 (ngõ cụt) để tiếp cận một ứng viên;
- region_5 (trên đường): đi 10,5 m;
- vào T ở bước 197.

### Hai hạng mục còn lại

- **Trong T (28 %)**: quét phòng đích trước khi thấy vật. Ví dụ TEEsavR23oF room_22 (Hall): 40 m thừa trong T, 24 m là
  đi lại chỗ cũ.
- **Sau điểm gần đích nhất (20 %)**: đã đi ngang qua vật, đi nơi khác rồi mới quay lại dừng. Ví dụ LT9Jq6dN3Ea room_12:
  38 m; bCPU9suPUw9 room_18: 24 m, trong đó 16 m đi lại chỗ cũ. Cùng gốc với nhóm "đã ở cạnh đích mà không chốt"
  (`L3-near-goal-failures.md`), nhưng ở đây robot vẫn kịp quay lại.

## 17 tập thất bại (để tham khảo)

Đường đi 880 m, thừa 889 m. Sau điểm gần đích nhất 510 m (57 %), phòng ngoài đường 359 m (40 %), đi lại chỗ cũ 321 m
(36 %). Thất bại chủ yếu là đã qua đích rồi lang thang khắp nhà. Đây là vấn đề nhận ra / chốt vật, đã phân tích riêng.

## Kết luận cho hướng cải tiến (chưa code)

SPL thấp chủ yếu vì **chiến lược khám phá không phân biệt "phòng đi qua" và "phòng cần tìm"**. Frontier trong phòng
hiện tại luôn được ưu tiên vì gần, nên robot quét hết mỗi phòng trên đường. Đây cũng là chỗ PlaNaVid hơn (đường đi trung
vị 11,7–13,9 m so với 24,9 m của mình).

Hướng "hiểu không gian" tương ứng:

1. **Phòng trung chuyển:** khi đã nhận ra loại phòng hiện tại khác phòng yêu cầu (bộ phân loại phòng đã có), và vật đích
   ít khả năng ở đó, thì ưu tiên frontier dẫn ra khỏi phòng (cửa, lối thông sang vùng chưa biết) thay vì frontier trong
   phòng. Dư địa trần +0,27 SPL (giai đoạn trước khi vào T).
2. **Tìm trong phòng đích theo tầm nhìn:** chọn điểm nhìn bao phủ nhiều bề mặt chưa thấy (camera thấy cả phòng từ cửa),
   thay vì đi tới từng frontier. Trần +0,09.
3. Hạng mục sau điểm gần nhất (+0,06) thuộc khâu nhận ra / chốt vật.

## Kiểm nhận phòng lúc quét phòng trung chuyển (03/12, offline)

Công cụ `tools/objectnav/l3/transit_room_diag.py` → `runs/objectnav/l3-nsadj-dev40/TRANSIT_ROOM_DIAG.txt`. Nó ghép phần
thừa từng bước với niềm tin về phòng phát lại tại bước đó (explore_replay.Ctx, như stay_diag), gồm hai tín hiệu:

- **quyết định NS** về phòng HOV-SG hiện tại: A / D / R, tức vật trong phòng (v3) cộng ảnh nhìn;
- **pT ảnh nhìn**: P(loại phòng yêu cầu), trung bình 5 view SigLIP gần nhất.

Đúng/sai được xét theo phòng GT dưới chân robot.

| Phòng GT dưới robot | Số bước | pT ảnh nhìn: trung vị / ≥ 0,5 | Quyết định NS (A / D / R) |
|---|---|---|---|
| phòng khác loại (trung chuyển) | 3 425 | **0,02 / 7 %** | A 18 % / D 43 % / **R chỉ 37 %** |
| cùng loại với phòng yêu cầu nhưng không phải T | 402 | 0,68 / 66 % | A 46 % / D 54 % |
| T (phòng đích thật) | 1 369 | 0,27 / 39 % | A 43 % / D 30 % / R 19 % |

Phần thừa trước khi vào T, ở phòng khác loại (tập thành công, 164 m):

- theo quyết định NS lúc đó: D 50 %, R 33 %, A 16 %;
- 57 lượt đi qua phòng trung chuyển: pT ảnh nhìn ≥ 0,5 chỉ ở **1/57**;
- thừa **trước** khi NS ra R: 73 m; thừa **sau** khi đã R: **87 m**.

Kết luận:

1. **Robot "biết" phòng trung chuyển không phải phòng cần tìm, nhờ ảnh nhìn** (pT trung vị 0,02). Nút thắt không phải
   nhận phòng.
2. Hiểu biết đó **không thành hành động**, vì hai lý do:
   - Quyết định NS dùng vật trong phòng (cái dùng cho logic phòng) kém quyết đoán ở phòng trung chuyển: phần lớn là D,
     và 18 % là A sai. Hành lang và phòng ăn ít vật neo.
   - nsadj không có luật "rời phòng". Ngay cả khi NS đã ra R, robot vẫn quét tiếp (87 m). Stay (02/12) có luật R → thưởng
     4 m cho frontier rời phòng nhưng không cải thiện SPL (0,199 so với 0,198). Chưa rõ vì sao: thưởng yếu so với value map,
     ít khi kích hoạt (R chỉ 37 %), hay gán frontier vào phòng sai.
3. **Rủi ro nếu dùng pT thấp để "rời phòng":** ngay trong T, pT ảnh nhìn thường thấp (trung vị 0,27, chỉ 39 % ≥ 0,5),
   nhất là khi đứng ở cửa hoặc phòng đích là Hall. Luật "pT thấp ⇒ rời" sẽ đẩy robot ra khỏi phòng đích. Tín hiệu đáng tin
   là pT **cao ⇒ ở lại** ít hơn là pT **thấp ⇒ đi**. Muốn đi thì cần bằng chứng tích lũy của cả phòng (nhiều view, nhiều
   hướng), không phải 5 view gần nhất.

Bước kế đề xuất (offline, trước mọi sim): phát lại lựa chọn frontier (`explore_replay.py`) chỉ ở giai đoạn trước khi vào
T. So nsadj với một biến thể "phòng trung chuyển" dùng bằng chứng tích lũy theo phòng (pT ảnh nhìn của cả phòng HOV-SG +
quyết định NS). Đo hai thứ: (a) regret khoảng cách tới T khi robot ở phòng khác loại; (b) tần suất nó sẽ kéo robot rời T
khi đang ở trong T (phải ≈ 0). Đồng thời soi vì sao Stay-R không giảm phần thừa.

## Phát lại "phòng trung chuyển" (03/12, offline, đăng ký trước trong journal)

### Stay-R (02/12) gần như không chạm tới giai đoạn trước khi vào T

So sánh `spl_breakdown.py` trên `l3-nsadjstay-dev40` với nsadj, ở 21 tập thành công ở cả hai lượt: phần thừa trước khi vào
T **giống hệt ở 18/21 tập**, tổng 227 → 211 m. Stay không cải thiện SPL vì luật R hầu như không đổi đường đi lúc trung
chuyển.

### Phát lại lựa chọn frontier

Công cụ `tools/objectnav/l3/transit_replay.py` → `runs/objectnav/l3-nsadj-dev40/TRANSIT_REPLAY.txt`. Có 326 quyết định
lúc robot ở phòng GT khác loại trước khi vào T, và 207 quyết định trong T.

- **Lối ra thật (GT) có sẵn ở 98 % quyết định.** Robot không bị buộc phải quét.
- nsadj (nền) **đã chọn frontier dẫn ra khỏi phòng ở 58 %** quyết định; 42 % còn lại chọn frontier trong phòng.
- Runtime đánh dấu được "frontier ngoài phòng hiện tại" ở 73 % quyết định, nhưng chỉ 69 % trong số đó trúng lối ra thật.
  Đây là chỗ phân đoạn phòng HOV-SG gán frontier ở cửa vào phòng hiện tại.

| Luật | Regret một bước (m) | so với nền | Chọn lối ra | Rời T sai |
|---|---|---|---|---|
| nền (RoomAdj8 = nsadj) | 1,71 | — | 0,58 | 0 % |
| TR4 / TR8 (NS = R ⇒ thưởng rời phòng) | 1,70 / 1,69 | −1 % / −1 % | 0,59 / 0,60 | 0 / 2,4 % |
| TP4 / TP8 (pT tích lũy cả phòng < 0,1) | 1,68 / 1,68 | −1 % / −2 % | 0,59 / 0,61 | 0 / 2,9 % |
| TRP4 / TRP8 (TR hoặc TP) | 1,67 / 1,66 | −2 % / −3 % | 0,60 / 0,63 | 0 / 3,9 % |
| ORACLE4 / ORACLE8 (lối ra GT, chỉ để đo trần) | 1,40 / 1,19 | −18 % / −30 % | 0,77 / 0,91 | 0 % |

**Theo luật đăng ký** (regret −20 % và rời sai ≤ 2 %), **không biến thể runtime nào đạt**, nên không chạy sim. Kể cả
"rời phòng hoàn hảo" (ORACLE) cũng chỉ giảm 18–30 % regret một bước.

### Diễn giải

1. "Biết sai phòng mà vẫn loay hoay" **đúng một phần**: robot ở lại trong khoảng 42 % quyết định ở phòng trung chuyển.
   Một thưởng "rời phòng" dựa trên phân đoạn phòng hiện tại không sửa được, vì ranh giới phòng ở cửa không đủ chính xác.
2. Phần còn lại của regret là **chọn lối ra nào**. Robot không biết phòng yêu cầu nằm hướng nào, nên rời phòng nhưng
   chưa chắc đi về phía phòng đích.
3. Hướng có dư địa hơn là **suy luận bố cục**: dự đoán phòng phía sau mỗi lối ra từ cái nhìn qua cửa và từ tri thức kề
   phòng. Nhánh rời phòng chỉ đáng làm nếu nhận ra lối ra chính xác hơn (cửa / lối thông trên bản đồ thay vì phân đoạn
   phòng).

Giới hạn:
- dev40 là tập đã tinh chỉnh.
- Trần SPL không tính hệ quả dây chuyền: đi ít hơn có thể thấy ít hơn.
- Phòng GT của HM3D có nhãn "Tie"/"Unknown".
- Vị trí xuất phát không thuộc phòng nào (None) ở 5 tập.

## "Quay nhìn thay vì đi" — proxy offline (04/12, đăng ký trước) — **TRƯỢT tiêu chí lọc**

Ý tưởng: SPL chỉ tính quãng đường. Nếu robot quay 360° (12 bước, 0 m) mỗi khi vào một phòng mới, nó sẽ thấy các góc chưa thấy
thay vì phải đi tới đó.

Công cụ `tools/objectnav/l3/spin_proxy.py` → `runs/objectnav/l3-nsadj-dev40/SPIN_PROXY.{txt,jsonl}`. Một chuyến đi được tính là
**tránh được** nếu ≥ 80 % ô mới mà nó làm lộ ra đã nằm trong tầm nhìn (≤ 5 m, không bị che) từ điểm vào phòng, và robot đang
ở trạng thái EXPLORE.

| | Tập thành công (23) | Tập thất bại (17) |
|---|---|---|
| Quãng đường | 626,9 m | 879,8 m |
| Tránh được (ngưỡng 80 %) | **18,8 m (3 %)**: trước khi vào T 12,3, trong T 3,5, sau điểm gần nhất 3,0 | 28,3 m (3 %) |
| Tránh được (kiểm độ bền, ngưỡng 50 %) | 33,5 m (5 %) | 42,7 m (5 %) |
| Số lần vào phòng mới | 65 (2,8 / tập), thêm 780 bước quay | 82 (4,8 / tập), thêm 984 bước |
| Tập thành công bị đẩy quá 500 bước | 0 | — |

- Trần SPL trên tập thành công: 0,348 → **0,357 (+0,009)**. Với ngưỡng 50 %: +0,015. Tiêu chí lọc cần ≥ +0,03 ⇒ **TRƯỢT**,
  kết luận không đổi khi nới ngưỡng.
- Chi phí bước thì thấp: không tập thành công nào vượt 500 bước.
- Diễn giải: phần đi thừa trong phòng trung chuyển **không phải để nhìn những gì một vòng quay từ cửa thấy được**. Chỗ robot
  đi tới thường ở xa hơn 5 m hoặc bị che (sau đồ đạc, quanh góc). Ngoài ra robot đã quay nhiều trong lúc chọn frontier
  (khoảng 1/3 số hành động là quay).
- Giới hạn: proxy không đo được hiệu ứng tích lũy. Một vòng quay còn làm value map giàu hơn và có thể đổi các lựa chọn sau
  đó; RoomAdj8 từng cho thấy proxy offline đánh giá thấp loại lợi ích này. Bản đồ replay dựng từ depth thưa; V lạc quan vì
  unknown không chặn tia.

## "Cam kết frontier" — proxy offline (04/12, đăng ký trước) — **TRƯỢT tiêu chí lọc**

Log không ghi frontier đích của từng bước, nên proxy dựa trên chuyển động. Công cụ `tools/objectnav/l3/commit_proxy.py` →
`runs/objectnav/l3-nsadj-dev40/COMMIT_PROXY.{txt,jsonl}`.

- **Chuyến vòng:** đang EXPLORE, đi ≥ 2 m, rồi quay về cách điểm xuất phát < 0,5 m, trong 6–60 bước.
- **Vô ích:** chuyến vòng làm lộ ra < 1 m² vùng mới.

| | Tập thành công (23) | Tập thất bại (17) |
|---|---|---|
| Chuyến vòng | 30 chuyến, 173,4 m (**28 %** quãng đường) | 59 chuyến, 365,8 m (42 %) |
| — trong đó vô ích | 3 chuyến, 13,0 m (**2 %**) | 9 chuyến, 50,1 m (6 %) |
| Diện tích mới mỗi chuyến vòng (phân vị 10 / 25 / 50 / 75 / 90) | 0,8 / 2,6 / **6,9** / 12,0 / 20,8 m² (gộp hai nhóm) | |

- Trần SPL: bỏ chuyến vô ích 0,348 → 0,351 (**+0,003**) ⇒ **TRƯỢT** tiêu chí lọc (+0,03).
- Nếu bỏ **mọi** chuyến vòng thì trần là 0,447 (+0,099). Nhưng các chuyến này **có thấy thêm** (trung vị 6,9 m²): robot đi vào
  một ngõ / góc phụ, nhìn xong rồi quay ra. Đó không phải do dự đổi ý (thứ mà cam kết sửa được), mà là **thăm dò ngõ cụt**.
- Muốn tránh thăm dò ngõ cụt thì phải đoán trước "ngõ này không có gì", tức lại là bài toán đoán phía sau lối thông. Bài toán đó
  đã được đo: zero-shot đạt AUC 0,55–0,62, cần khoảng 0,72.

## Tổng kết các hướng hành vi khám phá đã đo (04/12)

| Hướng | Phần đi thừa nhắm tới | Trần SPL đo được | Kết luận |
|---|---|---|---|
| Rời phòng trung chuyển (TR / TP / TRP) | quét phòng trung chuyển | regret −1…−3 % | trượt |
| Lập kế hoạch bố cục (LSP) | chọn nhánh / quay lui | cần P_S AUC ≈ 0,72; có 0,55–0,62 | dừng |
| Quay nhìn khi vào phòng | đi để nhìn góc gần | +0,009 (+0,015 khi nới) | trượt |
| Cam kết frontier | đổi ý giữa chừng | +0,003 | trượt |
| (chuyến vòng nói chung) | thăm dò ngõ cụt | +0,099 nếu biết trước ngõ nào rỗng | phụ thuộc cảm nhận |

Kết luận: phần đi thừa lớn của nsadj **không do hành vi kém** (do dự, quét thừa, không quay nhìn), mà do **thiếu thông tin về chỗ
chưa thấy**. Mọi đòn bẩy lớn đều quy về một năng lực: đoán phía sau lối thông / ngõ có gì.
