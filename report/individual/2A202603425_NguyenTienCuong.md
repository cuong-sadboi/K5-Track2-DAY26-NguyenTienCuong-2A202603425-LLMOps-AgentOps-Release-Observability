# Báo cáo cá nhân · Day26 Release gate — NguyenTienCuong-2A202603425

> Mọi nhận định phải dẫn bằng chứng của chính bạn: trace id, version/digest, metric trong report, dòng audit. Không đưa key hay dữ liệu cá nhân thật vào báo cáo.

## 1. Thông tin

- Họ tên: Nguyen Tien Cuong
- MSSV (trùng `student.yaml`): 2A202603425
- Email:
- Link repository: https://github.com/cuong-sadboi/K5-Track2-DAY26-NguyenTienCuong-2A202603425-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-384c845562` (20 ticket, bộ `main`)
- Hệ điều hành / Python: Windows 11 Home / Python 3.11.9

## 2. CP1 — Trace agent ADK

- Trace Example 1 (span tool), Example 2 (tên/tag/metadata), Example 3 (span từng agent), Example 4 (score), mỗi trace ghi trace id + ảnh hoặc link:
- Vì sao Example 2 phải dùng `run_async()`:

## 3. CP2 — Release unit và baseline

- Digest của v1:
- Trường nào nằm trong digest, trường nào không, vì sao:
- Metric baseline v1 (score và từng field, json_valid, tool_error, p95, cost):
- Field yếu nhất và 2 trace minh họa (trace id + ticket id + output sai ở đâu):
- Điều gì xảy ra khi sửa `v1.yaml` sau khi đã đăng ký, và vì sao như vậy là đúng:

## 4. CP3 — Eval gate

- Lần INCONCLUSIVE: lệnh, kết quả, lý do:
- Lần thử với bundle `scratch/`: lệnh, kết quả, check nào hỏng/đạt:
- INCONCLUSIVE khác FAIL thế nào, vì sao không được coi là PASS:
- Vì sao `score_drop` so với baseline:

## 5. CP4 — Candidate và phát hành

- Bạn sửa gì trong `v2.yaml`, nhắm vào điểm yếu nào ở CP2:
- Metric v1 → v2 (bảng):

| Metric | v1 | v2 |
|---|---|---|
| score | | |
| category / priority / escalate | | |
| p95 latency | | |
| cost / item | | |

- Đánh đổi cost/latency so với giới hạn trong policy:
- Release `paused` (judge-timeout) và `promoted`: release id, đường dẫn evidence:
- Link PR có check `eval-gate` xanh:
- So sánh trace v1 và v2 trên cùng một ticket (trace id):

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline** (giờ, sự kiện, release id): hotfix → gate chặn → override → phát hiện regression → rollback:
- **Thay đổi trong hotfix** (`diff` với v2):
- **Nguyên nhân gốc** và chuỗi bằng chứng: trường bị đổi → biểu hiện trong trace (≥ 2 trace id) → check gate hỏng (giá trị so với ngưỡng):
- **Nếu policy chỉ có ngưỡng tuyệt đối**, lỗi này có bị bắt không? (dẫn số):
- **Override:** reason, ticket. Override nên được kiểm soát thế nào:
- **Rollback:** lệnh, thời gian thực hiện, vì sao nhanh hơn rollback code:
- **Phòng ngừa:** bạn sẽ đổi gì trong policy/quy trình:
- Link PR có check `eval-gate` đỏ:

## 7. Bonus (bỏ trống nếu không làm)

- B1 — Canary: test bạn tự viết kiểm tra điều gì; vì sao hash ổn định theo session_id vẫn chưa đủ:
- B2 — Drift: PSI, mức cảnh báo, metric production trên dữ liệu cao điểm thay đổi thế nào, ngưỡng cảnh báo đề xuất:

## 8. Khó khăn và cách xử lý

- Lỗi đã gặp (log đã che key), nguyên nhân, cách xử lý:

## 9. Tự đánh giá

- Điểm tự chấm theo `RUBRIC.md` (C1–C6, bonus):
- Điều bạn học được nhiều nhất:

## 10. Tài liệu tham khảo

- Tài liệu đã dùng:
- Công cụ AI đã dùng, dùng cho phần nào:
