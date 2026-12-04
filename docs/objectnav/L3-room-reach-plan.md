# L3: đến được đúng phòng — chẩn đoán, ý tưởng từ paper, kế hoạch (bản nháp 01/12/2026)

> Người dùng (01/12): tập trung vào việc đến được đúng phòng trước khi đóng băng L3b và trước L3c; phải xuất phát từ chẩn đoán
> đã có và ý tưởng từ paper. Chưa triển khai. Mọi lượt sim cần người dùng duyệt. Test205 chưa đọc.

## 1. Chẩn đoán đã có (dev40, LangMap room tasks)

| # | Chẩn đoán | Số liệu | Nguồn |
|---|---|---|---|
| D1 | Robot vào phòng đích (region GT chứa vật đích) | v3: 33/40 tập vào, 7 không bao giờ vào; trung vị lần vào đầu ở bước 127. H3: 34/40, bước 120 | `ROOM_ENTRY_DIAG.txt` (v3, H3) |
| D2 | Vì sao không vào / vào muộn (v3, 23 thua) | 3 tập lạc thật (~300 bước, 4–7 phòng khác), 4 tập vào muộn (bước 258–379), 2 tập k1cup (GT không chắc), 2 tập dừng sớm ở vật sai, 12 tập vào sớm mà vẫn thua (nhận diện trong phòng) | như trên |
| D3 | Dừng ở phòng khác | P2b 16/40 → v3 11/40. Trong 11 tập của v3: 5 lần đoán ở pha settle (ứng viên còn chờ), 4 lần hết frontier, 1 chấp nhận nhầm phòng, 1 đúng loại nhưng khác phòng ngủ | phân tích 01/12 (journal) |
| D4 | H3 v1 gần như không can thiệp | 1103 lần chọn frontier: 66 % điểm phòng phẳng, 4 % đổi lựa chọn; SR ròng 0 so với v3 | vết `explore` của `l3-h3v1-dev40` |
| D5 | Bằng chứng phòng có sẵn không | Trong tập chỉ có 1,7 / 2,2 / 2,9 phòng đã cắt (ở 25 / 50 / 100 % tập); 76–91 % phòng có vật thuộc KB; 68–75 % trong số đó có loại phòng được chấp nhận | phân tích offline trên snapshot P2b (V0) |
| D6 | Độ phủ phân đoạn | S1k3: region đích ghép được 0,905 (V0: 0,762) | `MATCH_dev40.txt` |
| D7 | Bộ phân loại | 0,90 với vật GT, 0,65 với vật của detector | `P2B_REPORT_dev.txt` |
| D8 | Bài học B4 (L1) | Cộng điểm phòng vào frontier trượt 4 lần (net −3 đến −6). Phép đo một bước có tín hiệu đúng hướng (132 gần hơn / 65 xa hơn) nhưng không thành SR. Gợi ý ghi lại khi đó: dùng phòng để chọn thứ tự thăm phòng thay vì cộng điểm vào từng frontier | journal `B4-nssearch.md` |

**Kết luận chẩn đoán (giả thuyết chính):** H3 v1 phẳng **không phải vì thiếu bằng chứng** (D5: đa số phòng có vật KB và loại phòng
đã rõ), mà vì **H3 chấm frontier theo phòng chứa nó**. Với chỉ 2–3 phòng đã cắt, phần lớn frontier nằm trong cùng phòng robot
đang đứng ⇒ cùng một điểm. Điều quyết định lại là frontier **dẫn tới đâu**: ra khỏi phòng (lối đi, cửa) hay vào một góc chưa thấy
của chính phòng đó. Giả thuyết phụ: một phần frontier nằm ngoài mọi phòng đã cắt (rid 0). Hai giả thuyết này **chưa đo trực tiếp**
(vết H3 v1 chỉ ghi số đếm) ⇒ bước 1 của kế hoạch là đo.

## 2. Ý tưởng từ paper và chỗ khớp với chẩn đoán

| Paper | Ý tưởng | Khớp với |
|---|---|---|
| HOZ — Zhang et al., ICCV 2021 | Đồ thị vùng (zone) với xác suất kề nhau; tìm đường có xác suất nối cao nhất từ vùng hiện tại tới vùng đích, lấy **vùng kế tiếp làm sub-goal**, lập lại khi đổi vùng; đồ thị cập nhật online | D4, D8: ra quyết định ở **mức phòng** (đi tới phòng nào tiếp) thay vì cộng điểm từng frontier |
| BRM — Wu et al., ICCV 2019 (RoomNav: đi tới loại phòng cho trước) | Đồ thị quan hệ xác suất giữa các **loại phòng**: prior từ dữ liệu, posterior cập nhật khi quan sát, lập kế hoạch sub-goal trên đồ thị | Chính là bài toán `goto(room)`; bảng kề cận KB v2 của ta là prior viết tay |
| ESC — Zhou et al., ICML 2023 | Ràng buộc thường thức mềm (vật–phòng, phòng–phòng) bằng PSL để chọn frontier | H3 v1 đã gần ESC; khác ở chỗ ESC xét vật/phòng **gần frontier** chứ không chỉ phòng chứa nó ⇒ phân biệt frontier trong cùng không gian mở |
| SG-Nav — Yin et al., NeurIPS 2024 | Đồ thị cảnh 3D online (vật, nhóm, phòng), chia **đồ thị con quanh từng frontier**, LLM chấm từng đồ thị con | Cùng hướng "bằng chứng cục bộ quanh frontier"; ta thay LLM bằng bộ phân loại v3 (tất định, giải thích được) |
| ApexNav — Zhang et al., 2025 | Đánh giá độ tin cậy của tín hiệu ngữ nghĩa; mạnh thì đi theo ngữ nghĩa, yếu thì chuyển sang khám phá hình học | D4: khi điểm phòng không phân biệt được frontier thì có chủ đích dùng khám phá hình học, thay vì để H3 im lặng |
| VoroNav — Wu et al., ICML 2024 | Đồ thị Voronoi rút gọn từ bản đồ online: giao lộ và lối đi làm điểm quyết định | Phát hiện **lối ra** của phòng; `rooms.py` của ta đã có Voronoi / cắt tại cửa (S2) |
| VL-Nav (v5, 2026) | Tò mò = tỉ lệ ô chưa biết, nhân với điểm ngữ nghĩa | Đã dùng ở H3 v1, giữ lại |

## 3. Thiết kế đề xuất: H3b — chọn **lối ra** theo đồ thị phòng (rule-based, giải thích được)

Ý: quyết định hai tầng như HOZ/BRM, thay cho việc cộng điểm phòng vào mọi frontier.

1. **Phòng hiện tại c** (phòng HOV-SG dưới robot) và quyết định v3 cho loại đích T: A / D / R.
2. **Phân loại frontier** (cụm frontier của B3):
   - *trong phòng*: rid(f) = c;
   - *lối ra*: rid(f) ≠ c (phòng khác hoặc ngoài mọi phòng đã cắt), hoặc nằm ở chỗ hẹp nối ra ngoài (Voronoi / cửa, như VoroNav).
3. **Luật chọn** (mỗi luật ghi lý do vào vết):
   - c là **A** (đang ở phòng đích): ưu tiên frontier trong phòng (lục soát phòng trước khi rời).
   - c là **R** (chắc chắn không phải phòng đích): ưu tiên lối ra; xếp các lối ra theo phòng chúng dẫn tới —
     phòng đã biết: P(T | phòng đó); phòng chưa biết: prior kề cận từ loại của c (BRM/HOZ).
   - c là **D** hoặc chưa có phòng: giữ điểm B3 v5 (value map + ngữ cảnh), như ApexNav khi tín hiệu ngữ nghĩa yếu.
4. **Bằng chứng cục bộ quanh frontier** (ESC/SG-Nav, tùy chọn cho không gian mở): vật trong bán kính r quanh frontier chấm bằng v3
   để phân biệt frontier trong cùng một phòng lớn.

Khác H3 v1: H3 v1 cho mọi frontier trong cùng phòng một điểm; H3b phân biệt "ở lại" và "rời đi" theo trạng thái phòng hiện tại.

## 4. Kế hoạch đo, rẻ trước đắt sau

| Bước | Việc | Chi phí | Kết quả cần |
|---|---|---|---|
| 1 | **Vết chi tiết cho mỗi lần chọn frontier** (không đổi hành vi): rid của từng frontier, phòng robot, quyết định v3 của phòng hiện tại, lý do phẳng, frontier được chọn. Ghi ở chế độ shadow như B4 v4 | code nhỏ + test | — |
| 2 | **Một lượt sim dev40 = v3 + MAJ + vết shadow.** Vừa kiểm chứng MAJ bằng sim (đã đạt phát lại offline), vừa thu dữ liệu frontier cho bước 3 | ~2 giờ 15 phút, **cần duyệt** | luật MAJ đăng ký trước; dữ liệu frontier |
| 3 | **Phân tích offline trên vết:** tỉ lệ phẳng theo từng lý do (cùng phòng / rid 0 / không có vật KB) để xác nhận giả thuyết; phát lại luật H3b trên từng lần chọn đã ghi: frontier H3b chọn có thuộc / gần region đích hơn không | vài phút CPU | xác nhận hoặc bác giả thuyết §1 |
| 4 | Nếu bước 3 ủng hộ: cài H3b, **một** lượt sim dev40 so với bản tốt nhất của bước 2 | ~2 giờ 15 phút, cần duyệt | SR ròng, bước vào phòng đích |

**Cảnh báo từ B4 (D8):** phép đo một bước (frontier gần đích hơn) từng có tín hiệu đúng mà không thành SR. Vì vậy bước 3 chỉ dùng
để **lọc**: bản nào không cải thiện phép đo offline thì không chạy sim; bản nào cải thiện thì vẫn phải qua sim mới tính.

## 5. Luật quyết định (đăng ký vào journal trước mỗi bước)
- MAJ (bước 2): giữ nếu SR ròng ≥ 0 so với v3 và số lần dừng ở phòng khác không tăng (v3: 11/40).
- H3b (bước 4): giữ nếu SR ròng ≥ +2 so với nền bước 2 **và** trung vị bước vào phòng đích giảm; ròng 0/+1 với chỉ số gián
  tiếp tốt hơn ⇒ báo người dùng, không tự chỉnh.

## 6. Chưa chứng minh
- Giả thuyết "phẳng vì cùng phòng" mới suy từ D5 (snapshot V0 của P2b), chưa đo trên frontier thật.
- Headroom của việc đến đúng phòng ≈ 7 tập (D2); kỳ vọng thực tế nhỏ hơn.
- Mô tả paper ở §2 lấy từ abstract và trang tóm tắt; cần đọc kỹ HOZ/BRM trước khi trích dẫn chi tiết trong báo cáo.

## Nguồn
- HOZ: https://arxiv.org/abs/2109.02066 · BRM: https://arxiv.org/abs/1909.04306 · ESC: https://arxiv.org/abs/2301.13166
- SG-Nav: https://arxiv.org/abs/2410.08189 · ApexNav: https://arxiv.org/abs/2504.14478 · VoroNav: https://arxiv.org/abs/2401.02695
- VL-Nav: https://arxiv.org/abs/2502.00931
