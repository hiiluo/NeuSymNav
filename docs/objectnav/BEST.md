# Nhánh `kiet/l3`: bản tốt nhất L1 / L2 / L3 (đọc file này trước)

Tình trạng chi tiết của L3 (kiến trúc, các phiên bản, phân tích, phần chưa làm): [L3-STATUS.md](L3-STATUS.md).

Cập nhật: **04/12/2026**. Nhánh này là code chung của cả ba cấp. Các cấp **chồng lên nhau**, không phải ba code riêng:

```
main → a8d7ba6 paper protocol (B0) → d1592f7 L1 B3 v5 (tag b3v5-best-20261125, PR #7)
     → eb82aea docs val1000 L1 → 78f569b L2 v2g + nền L3 → các commit L3 (nsadj, label_ns)
```

- **L1** = B3 v5 (`PaperB3Policy`, `--policy b3`).
- **L2** = L1 + skill `find` (`FindPolicy` kế thừa `PaperB3Policy`, `--policy find`). Config L2 = toàn bộ config B3 v5 + khối `find`.
- **L3** = L2 + `find.scope` (ràng buộc phòng `in_room` + kéo khám phá về phòng đích). Config L3 = config v2g + `find.scope`.

Mọi phần mới của cấp trên đều **tắt mặc định** và chỉ bật khi config có khối tương ứng. Vì vậy config cấp dưới chạy trên
code này vẫn ra đúng hành vi cũ (xem mục 4 về mức độ đã kiểm).

---

## 1. Ba config cần dùng (chỉ ba file này)

| Cấp | Benchmark | Config | Policy | Số liệu tốt nhất |
|---|---|---|---|---|
| L1 ObjectNav | HM3D v2 val (paper protocol, như VLFM/ApexNav) | `configs/objectnav/paper-b3-v5.json` | `b3` | **val1000: SR 64,9 % / SPL 0,257** (B0 kiểu VLFM: 57,4 %). DEV167 113/167 |
| L2 InstanceNav (text) | PSL InstanceNav, HM3D val | `configs/objectnav/find-iin-v2g.json` | `find` | **dev160** (scene đã tinh chỉnh): SR@0,1 m 29,4 %, SR@1 m 37,5 %; so naive net +14 @1 m (p 0,016). Chưa có số held-out (test840 dừng ở 394/840) |
| L3 LangMap Room | LangMap mức Room ("vật X trong phòng Y"), 0,25 m | `configs/objectnav/find-l3b-nsadj-v1.json` | `find` | **dev40** (scene đã tinh chỉnh): 23/40, SPL 0,198 (v2g không phòng: 16/40). test205 **chưa chạy** |

**Đang chờ kết quả (có thể thay bản tốt nhất, sẽ báo lại):**
- L1: `paper-b3-v5-lns.json` = B3 v5 với `label_ns` (hậu nghiệm nhãn neuro-symbolic) **thay** `clip_verify`. Đang chạy val833
  (held-out). Kết quả tạm: holdout180 + test180 net +4 tập, SPL 0,257 → 0,267. Luật đăng ký trước: net > 0 và ΔSPL ≥ 0 thì thành
  nền L1 mới.
- L1: `paper-b3-v5-lns-26l.json` (lns + detector 26l), chờ DEV167.
- L3: `find-l3b-nsadj-noun-v1.json` = nsadj + `find.noun_attr`, chờ dev40.

Hệ thống chung dự kiến (một config cho cả ba cấp) = nsadj-noun với `label_ns` thay `clip_verify`; kế hoạch và cổng
không-tụt-cấp ở `docs/objectnav/unified-e2e-plan.md`. **Chưa có config chung nào đã kiểm.**

## 2. Lệnh chạy

Cần môi trường habitat-sim (`~/miniconda3/envs/habitat`) cho sim/score và `.venv` của repo cho policy (xem mục 3).

```bash
# L1 (DEV60 / DEV167 / val); NSNAV_SET mặc định hm3d_v2, manifest mặc định configs/objectnav/splits/hm3d_v2-val-dev.json
bash tools/objectnav/paper/run_dev60.sh <tên-run> b3 configs/objectnav/paper-b3-v5.json
# L2 InstanceNav (manifest configs/objectnav/splits/iin_text-val-dev.json = dev160)
NSNAV_SET=iin_text bash tools/objectnav/paper/run_dev60.sh <tên-run> find configs/objectnav/find-iin-v2g.json
# L3 LangMap Room dev40
L3B_CFG=configs/objectnav/find-l3b-nsadj-v1.json bash tools/objectnav/l3/run_l3b.sh <tên-run> dev
```

Kết quả ở `runs/objectnav/<tên-run>/REPORT.txt`. Các script resume được (chạy lại đúng lệnh). Chỉ chạy **một** sim một lúc.
Chi tiết L1: `docs/objectnav/b3-v5-handoff.md`; L2: `docs/objectnav/L2-handoff.md`; L3: `docs/objectnav/L3b-inroom-design.md`
và journal `docs/objectnav/journal/L3-sequential.md`.

## 3. Những thứ KHÔNG có trong git (phải tự dựng)

| Thứ | Dùng ở | Cách có |
|---|---|---|
| SigLIP2 xuất OpenVINO `local-assets/models/b3/siglip2-base-patch16-224/` + venv `.runtime/clip-ov` | L1, L2, L3 | `docs/objectnav/b3-v5-handoff.md` mục setup (`clip_bench.py`, `export_texts.py`); lần đầu tải `google/siglip2-base-patch16-224` |
| Embedding mô tả InstanceNav `.../instance_texts/iin_text-val.npz` | L2, L3 | `tools/objectnav/instance/export_instance_texts.py` |
| YOLOE 26m (`local-assets/models/yoloe-26m-seg.pt`) + bản OpenVINO | L1, L2, L3 | xem `docs/objectnav/phase2-detector-design.md` |
| **Detector profile** `configs/demo-00806.hydra-tour-slm.experimental.local.json` | mọi config ở mục 1 (`detector_profile`) | file `.local.json` bị ignore, chứa **đường dẫn tuyệt đối máy Kiệt** (`/home/kiettran05/...`). Teammate cần bản sao (xin Kiệt) rồi sửa đường dẫn model cho máy mình |
| Dữ liệu HM3D v0.2 + ObjectNav v2 + InstanceNav | mọi cấp | đường dẫn cứng `DEFAULT_HABITAT_DATA` trong `src/neusymnav/objectnav/episodes.py` (`~/Desktop/test_Room_segmentation/Rebuild_3DScene_OccuSG/artifacts/habitat_data`) |
| Dữ liệu **LangMap** (annotation + task) | L3 | tải từ `github.com/bo-miao/LangMap` (CC BY-NC, **không được đưa vào repo**), đặt ở `~/dl/langmap` (`DEFAULT_ROOT` trong `src/neusymnav/objectnav/langmap_episodes.py`) |

Các file `.npz` nhỏ trong `configs/objectnav/l3/` (embedding text prompt / tên phòng / danh từ) **có trong git**, tạo bởi các tool
`tools/objectnav/l3/encode_prompts.py`, `export_room_name_texts.py`.

## 4. Tình trạng kiểm chứng (thật thà)

| Kiểm | Trạng thái |
|---|---|
| Test CPU (`pytest tests -m "not native"`) | qua ở local và CI (xem lịch sử CI của nhánh) |
| L1: code nhánh này + `paper-b3-v5.json` ra đúng quỹ đạo B3 v5 gốc | **đã kiểm** trên 4 tập DEV60, trùng từng vị trí (`l1-v5repro4`) |
| L2: code nhánh này + `find-iin-v2g.json` ra đúng quỹ đạo v2g gốc (worktree find-v5) | **chưa chạy sim kiểm** (bước U0b, ~40 phút, smoke12). Đã kiểm tĩnh: các file L2 trùng byte hoặc chỉ khác ở phần L3 thêm vào, tắt mặc định; config trùng hệt |
| Số L2 dev160 | là **số ghép** (v2 dev160, thay 22 tập bằng v2g), ngân sách 500 bước |
| Số L3 | chỉ trên **dev40**, scene đã tinh chỉnh; dev40 dao động ±3 tập giữa các lượt. Tập con task có loại vật thuộc taxonomy 59 lớp |
| Số L1 val1000 | 1000 tập; trong đó DEV167 là scene đã tinh chỉnh |

## 5. Phần THỪA trong nhánh và vì sao còn giữ

Nhánh là bản làm việc nghiên cứu, không phải bản rút gọn. Phần thừa được giữ có chủ đích:

1. **Lý do chung:** xóa code trước khi push có thể làm đổi hành vi mà không có cổng kiểm (sim tất định, so quỹ đạo). Mọi
   số liệu và kết luận trong journal được tạo từ chính code này; giữ nguyên để **tái tạo được** và để các kết quả âm tính có
   bằng chứng. Ngoài ra lúc push, một chuỗi chạy val833 đang dùng đúng các file này.
2. **Config phiên bản cũ / đã bỏ** (khoảng 45 file trong `configs/objectnav/`): `b0-policy-v*`, `lockstep-*` (chế độ lockstep cũ),
   `paper-b1*` (các nhánh B1 đã bỏ), `paper-b3-v1..v4, v6, v5-novmap`, `find-iin-v1*, v2, v2ga, v2gr, v2gs400*, v2gt` (biến thể L2 đã
   thua v2g), `find-l3b-v1..v4, ns, nsadjstay, h3, lns-v2` (biến thể L3 thua hoặc là bước trung gian). Mỗi file là một dòng trong
   bảng kết quả của journal. **Không dùng** chúng cho chạy mới.
3. **Tùy chọn đã bỏ trong code, mặc định tắt:** `find.full_rank`, `find.explore_text`, `find.anchor_explore` (L2, thua hoặc không
   đổi gì), `find.scope.stay` (L3, thua), `find.scope.explore` (L3 H3 v1, thay bằng `room_pull`). Chúng chỉ chạy khi config bật.
4. **Code ghi dữ liệu / oracle (không ảnh hưởng quyết định):** `src/neusymnav/objectnav/l3/p2b.py` (`--policy find-p2b`, ghi
   phòng/vật để phân tích offline), `paper/b4/` (B4 đã bỏ ở L1, nhưng `IncrementalRooms` trong `b4/rooms.py` **đang được L3 dùng**).
5. **Tool phân tích offline** (`tools/objectnav/l3/`, 74 file; `tools/objectnav/instance/`): oracle, replay, nghiên cứu
   SPL, bố cục, VLM... Chỉ đọc log run, phần lớn dùng GT ⇒ **evaluator-only**, không bao giờ chạy trong policy.
6. **Tài liệu nghiên cứu** (`docs/objectnav/L3-*.md`, `journal/`, `figures/`): kế hoạch, kết quả âm tính (bố cục, quay nhìn,
   cam kết, ngữ pháp nhà, grounding tên phòng), số liệu cho paper (`report-numbers-20261203.md`).

**Code thật sự chạy ở bản tốt nhất:**
`src/neusymnav/objectnav/paper/{b0.py, obstacle_map.py, b3/, ...}`, `src/neusymnav/objectnav/skill/`,
`src/neusymnav/objectnav/l3/{in_room.py, room_scope.py, room_explore.py, room_type_v3.py, label_ns.py}`,
`src/neusymnav/objectnav/paper/b4/rooms.py` (IncrementalRooms), loader `episodes.py`, `instance_episodes.py`,
`langmap_episodes.py`; tool chạy `tools/objectnav/run_paper_episodes.py`, `score_trajectories.py`,
`tools/objectnav/paper/run_dev60.sh`, `tools/objectnav/l3/run_l3b.sh`; KB `configs/objectnav/kb/nssearch-kb-v2.json`,
`configs/objectnav/l3/room-alias-v1.json`, `configs/taxonomy-v1.json`.

## 6. Quy ước khi làm tiếp

- Mọi lựa chọn làm trên split **dev** (DEV60/DEV167 cho L1, dev160 cho L2, dev40 cho L3); test180 / test840 / test205 chỉ đọc một
  lần để báo cáo. Đăng ký trước luật giữ / bỏ trong journal trước khi chạy.
- Semantic GT chỉ dùng cho evaluator offline, không bao giờ trong policy.
- Muốn thêm module: giữ khi đạt cổng ở cấp nó nhắm tới **và** không làm tụt các cấp khác (`unified-e2e-plan.md` §4).
