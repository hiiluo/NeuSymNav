# Hướng đi: Neuro-Symbolic Reasoning cho ObjectNav / instruction navigation

Ngày cập nhật: 26/11/2026. Tài liệu này để các phiên chat sau đọc đầu tiên, nhằm không phải suy lại hướng đi.

## 1. Mục tiêu chính

Chứng minh **lợi ích của symbolic reasoning** khi robot thực hiện các lệnh điều hướng phức tạp, không chỉ tìm một vật.

Phạm vi bắt buộc (không thu hẹp):

| Mức | Ví dụ lệnh | Kỹ năng cần có |
|---|---|---|
| Level 1 | "Find a chair." | Nhận diện vật, khám phá |
| Level 2 | "Find the red chair next to the bed." | Grounding thuộc tính, suy luận không gian |
| Level 3 | "Go to the kitchen, then find the sofa in the living room." | Phân rã nhiệm vụ, lập kế hoạch tuần tự |
| Level 4 | "Find a chair in the bedroom. If there is no chair, go to the living room." | Suy luận logic, lập kế hoạch có điều kiện, replan |

Luận điểm cần chứng minh: một hệ neuro-symbolic đạt kết quả tốt hơn một hệ end-to-end neural trên Level 2–4, và lợi ích đến từ lớp symbolic.

## 2. Kiến trúc mục tiêu

- **Tầng neural:** quan sát RGB-D, detection, value map ngữ nghĩa, xác nhận vật. Hiện là B3v5.
- **Parser lệnh:** chuyển câu lệnh thành chương trình có cấu trúc (mục tiêu, quan hệ, thứ tự bước, điều kiện). Đây là điểm tiếp xúc neural–symbolic. Chưa chọn LLM hay grammar cố định.
- **Tầng symbolic:** đồ thị cảnh (phòng, vật, frontier), tri thức có version (KB), luật suy diễn có dấu vết giải thích. Nền là B4-nssearch.
- **Executor:** thực thi chương trình trên đồ thị, gọi planner và policy.

Nguyên tắc không đổi: runtime chỉ dùng RGB-D và pose; semantic GT chỉ dùng trong evaluator offline; graph bắt đầu rỗng theo episode.

## 3. Tầng 1 (Level 1): hiện trạng

- B3v5 là nền được chọn. val1000: SR 0,649; SPL 0,257. B0: SR 0,574 (tag `b3v5-best-20261125`).
- Điểm yếu: SPL thấp, agent đi vòng nhiều. Cần cải thiện trước khi làm tầng trên.
- Tầng 1 phải không suy giảm khi thêm symbolic (non-regression).
- Chi tiết: [B3-semsearch](journal/B3-semsearch.md), [B4 design](b4-nssearch-design.md).

## 4. Thiết kế thí nghiệm bắt buộc

- **Ablation:** cùng stack, bật/tắt lớp symbolic. Không có ablation này thì không kết luận được lợi ích đến từ symbolic.
- **Baseline:** end-to-end neural trên cùng Level 2–4.
- **Level 1:** kiểm tra không thua B3v5.
- **Chỉ số:** SR và SPL theo từng mức; số bước; số lần replan; tỷ lệ lệnh parse đúng.
- **Benchmark Level 2–4:** HM3D không có sẵn. Cần spec mới sinh episode từ ground truth scene, semantic GT chỉ dùng cho evaluator offline. Chưa được duyệt.

## 5. Ràng buộc và quyết định đang chờ

1. **Chưa duyệt:** spec benchmark Level 2–4; cách làm parser (LLM hay grammar); tải model mới.
2. **Quy tắc repo (AGENTS.md):** chỉ sửa trong `NeuSymNav/`; `../NewOH3DSG/` và `../3DSG/` chỉ đọc; mỗi file một writer; chỉ một GPU workload tại một thời điểm; không mang lệnh cũ sang nhiệm vụ mới.
3. **Thời gian:** chiến dịch B3 kết thúc 28/11/2026. Giai đoạn neuro-symbolic cần mở riêng, không nhồi vào chiến dịch này.
4. **Trạng thái nhánh:** nhánh hiện tại `kiet/B1-lastmile-plant` có nhiều thay đổi chưa commit. Chưa commit trước khi bàn với teammate ([quy tắc](commit-after-dev60-and-teammate.md)).

## 5b. Cập nhật 26/11: L2

Khảo sát B3v5 → skill `find` và benchmark L2 nằm ở [journal/L2-instance-relational.md](journal/L2-instance-relational.md).
- Kết luận: không xóa `context_prior`, `clip_verify`, `low_conf`, mà chuyển chúng vào một category profile. L1 phải tái
  tạo đúng v5.
- L2 chính là InstanceNav text-goal (HM3D, cùng 6 loại), kèm CoIN-Bench (distractor) và GOAT-Bench language (cầu nối
  sang L3).

## 6. Bước tiếp theo đề xuất

1. Cải thiện SPL của B3v5 để có tầng 1 ổn định.
2. Viết spec benchmark Level 2–4 và chờ người dùng duyệt.
3. Thiết kế parser và executor cho Level 2 trước (đơn giản nhất), rồi mở rộng sang Level 3, 4.
4. Chạy ablation symbolic on/off trên Level 2.

## 7. Liên kết tài liệu

- Kiến trúc tổng: [architecture.md](../architecture.md)
- Trạng thái: [implementation-status.md](../implementation-status.md)
- Điều phối agent: [agent-orchestration.md](../agent-orchestration.md)
- Kế hoạch paper protocol: [paper-protocol-plan.md](paper-protocol-plan.md)
- Thiết kế B4: [b4-nssearch-design.md](b4-nssearch-design.md)
- Journal B3: [B3-semsearch.md](journal/B3-semsearch.md)
