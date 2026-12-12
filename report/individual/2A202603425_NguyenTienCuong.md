# Báo cáo cá nhân · Day26 Release gate — NguyenTienCuong-2A202603425

> Mọi nhận định phải dẫn bằng chứng của chính bạn: trace id, version/digest, metric trong report, dòng audit. Không đưa key hay dữ liệu cá nhân thật vào báo cáo.

## 1. Thông tin

- Họ tên: Nguyen Tien Cuong
- MSSV (trùng `student.yaml`): 2A202603425
- Email:
- Link repository: https://github.com/cuong-sadboi/K5-Track2-DAY26-NguyenTienCuong-2A202603425-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-384c845562` (20 ticket, bộ `main`); bộ cao điểm: `ds-eeaae4ed9a`
- Hệ điều hành / Python: Windows 11 Home / Python 3.11.9 (google-adk 2.16.1, langfuse 4.18.0)

Mọi giờ trong báo cáo là GMT+7, ngày 12/12/2026. Langfuse project ở region EU (`https://cloud.langfuse.com`).

## 2. CP1 — Trace agent ADK

Lệnh: `python src/part1_adk_tracing.py` (log: [cp1-run.txt](../../submission/evidence/cp1-run.txt)). Lúc 16:34 `gemini-3.5-flash` trả `503 UNAVAILABLE` nên chạy với `GEMINI_MODEL=gemini-3.5-flash-lite` (xem mục 8).

| Example | Trace id | Bằng chứng trong trace | Ảnh |
|---|---|---|---|
| 1 — tool call | `6d2aea03113c4cfc7012cc83aaab1690` | `invocation [hello_app]` → `agent_run [hello_agent]` → `call_llm` → span tool `say_hello` → `call_llm`; output "Hello Langfuse 👋" | [cp1-trace-example1.png](../../submission/evidence/cp1-trace-example1.png) |
| 2 — named trace | `884e657fc1b9070f4cb24454e3ecccc3` | tên `hello-agent-request`, tag `google-adk`, `cookbook`, custom metadata `example = named-trace` | [cp1-trace-named.png](../../submission/evidence/cp1-trace-named.png) |
| 3 — pipeline | `8f3ce03c3610399be1c43a0f5bebcca0` | tên `research-pipeline`; `invoke_workflow research_pipeline` → `agent_run [researcher]` và `agent_run [writer]`, mỗi agent có `call_llm` riêng (token, cost); `writer` tóm tắt đúng 2 ý `researcher` lưu ở `state["research_notes"]` | [cp1-trace-pipeline.png](../../submission/evidence/cp1-trace-pipeline.png) |
| 4 — score | `a7d445eac44fe97ed345ce678344206b` | span `adk-request` dùng trace id tạo trước bằng `Langfuse.create_trace_id()`; score `user-feedback` = 1.00 (NUMERIC, comment "The answer was helpful.") | [cp1-trace-score.png](../../submission/evidence/cp1-trace-score.png) |

- Vì sao Example 2 phải dùng `run_async()`: `propagate_attributes(...)` ghi tên trace, tag và metadata vào **OpenTelemetry context**, mà context này nằm trong `contextvars` của luồng/task hiện tại. Trong google-adk 2.16.1, `Runner.run()` chỉ là vỏ đồng bộ: nó tạo **một thread mới** chạy `asyncio.run(self.run_async(...))` và chuyển event về qua `queue.Queue`. Thread mới bắt đầu với context rỗng (Python 3.11 không copy `contextvars` sang thread), nên các span agent/LLM/tool sinh ra trong thread đó không thấy các attribute. `run_async()` chạy ngay trong task đang nằm bên trong khối `with propagate_attributes(...)`, nên mọi span con kế thừa context. Trace của tôi cho thấy đúng điều này: Example 1 (dùng `run()`) chỉ có tên mặc định `invocation [hello_app]` và không có tag, còn Example 2 (dùng `run_async()`) có tên `hello-agent-request`, tag và metadata.

## 3. CP2 — Release unit và baseline

- Digest của v1: `sha256:417e8368e80dc27a` (registry v1, mirror sang Langfuse Prompt Management là prompt version 1; log [cp2-init-status.txt](../../submission/evidence/cp2-init-status.txt)).
- Trường nào nằm trong digest, trường nào không, vì sao:
  - **Trong digest:** `model`, `params` (temperature, max_tokens), `prompt`, `tools` (tool schema). Đây là những thứ quyết định hành vi: đổi bất kỳ trường nào thì output, latency, cost hoặc tool call đều có thể đổi, nên phải ra version khác.
  - **Ngoài digest:** `name`, `description`, `commit_message`. Đây là mô tả cho người đọc; sửa lời mô tả không được tạo ra "bản mới" hay làm lệch định danh của thứ đang chạy.
  - Cách tính: lấy các trường pinned có mặt, chuẩn hóa bằng `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)` (không phụ thuộc thứ tự key kể cả key lồng), băm SHA-256, lấy 16 ký tự hex. Tôi đã kiểm tra digest giống nhau khi file YAML dùng CRLF (Windows) hay LF; log CI trên Linux cũng in đúng `sha256:417e8368e80dc27a`.
- Metric baseline v1 (report [eval-v1-417e8368.json](../../submission/reports/eval-v1-417e8368.json), run `eval-main-b5e4a5f4`, version trên Langfuse `v1-417e8368`; log [cp2-eval-v1.txt](../../submission/evidence/cp2-eval-v1.txt)):

  | score | category | priority | escalate | json_valid | tool_error | p95 | cost/item |
  |---|---|---|---|---|---|---|---|
  | 76.7% | 90.0% | **65.0%** | 75.0% | 100% | 0% | 1074 ms | $0.000064 |

- Field yếu nhất: **priority** (65%, sai 7/20 ticket: T002, T005, T007, T012, T014, T050, T060). Lọc Langfuse theo version `v1-417e8368`: [cp2-langfuse-filter-v1.png](../../submission/evidence/cp2-langfuse-filter-v1.png). Hai trace minh họa:
  - **T007**, trace `30a31c6e35f9a1a3cd271a9daf177c85`: "ghế văn phòng giao tới bị nứt… Tôi đã trả 11.500.000 đồng". Gold `P1`/escalate `true`, output `"priority": "P2"`. Hàng hỏng giá trị cao bị hạ mức ưu tiên.
  - **T012**, trace `e6d9f28acc8daef1616577d641d5d5e1`: "màn hình 27 inch… bị ướt và hỏng mạch… cần xử lý gấp. Tôi sẽ phản ánh lên báo". Gold `P1`/`true`, output `"priority": "P3"`, `"escalate": false`. Sai cả mức ưu tiên lẫn chuyển cấp.
  - Nguyên nhân: prompt v1 chỉ ghi "priority là P1, P2 hoặc P3. escalate là true hoặc false." mà không có tiêu chí nào, nên model phải đoán.
- Điều gì xảy ra khi sửa `v1.yaml` sau khi đã đăng ký: tôi đổi tạm `temperature` 0.2 → 0.3 rồi chạy `eval --label production`. CLI từ chối: "File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:f749318531a3be89 khác sha256:417e8368e80dc27a trong registry…" (exit 1, log [cp2-edit-registered-v1.txt](../../submission/evidence/cp2-edit-registered-v1.txt)), sau đó tôi hoàn tác bằng `git checkout`. Như vậy là đúng vì **version phải bất biến**: "v1" phải luôn là đúng thứ đã được eval và đã chạy production. Nếu v1 bị sửa âm thầm thì nhãn `production -> v1`, các trace mang version `v1-417e8368` và lệnh "rollback về v1" đều trỏ tới một thứ khác với thứ đã được kiểm chứng. Muốn đổi thì tạo bundle mới (version mới); chỉ có **nhãn** `production` là di động.

## 4. CP3 — Eval gate

- Lần INCONCLUSIVE (log [cp3-gate-inconclusive.txt](../../submission/evidence/cp3-gate-inconclusive.txt)):
  - Lệnh: `python src/run.py eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json`, rồi `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10.json`.
  - Kết quả: **INCONCLUSIVE** (exit code 2), lý do `candidate: n = 10 < min_samples = 15`.
  - Điểm đáng chú ý: 10 ticket đầu cho score 70.0% (priority 50%), trông tệ hơn baseline 76.7% dù **cùng một bundle v1**. Chênh 6.7 điểm chỉ do cỡ mẫu nhỏ, nên gate không được kết luận FAIL hay PASS.
- Lần thử với bundle `scratch/` (log [cp3-gate-scratch.txt](../../submission/evidence/cp3-gate-scratch.txt)):
  - Bundle [scratch/v1-temp.yaml](../../scratch/v1-temp.yaml) là bản sao v1 với `temperature` 0.2 → 0.7, digest `sha256:6def21dee4a79b1e`.
  - Lệnh: `eval --bundle scratch/v1-temp.yaml` cho score 71.7% (category 85%, priority 60%, escalate 70%), json_valid 100%, tool_error 0%, p95 1074 ms, cost không đổi. Sau đó `gate` cho ra **FAIL** (exit 1).
  - Chỉ hỏng `score_drop` = 0.0500 > 0.02. Đạt `json_valid_rate` 1.0 ≥ 0.95, `tool_error_rate` 0.0 ≤ 0.05, `p95_latency_ratio` 1.0 ≤ 1.3, `cost_ratio` 1.0 ≤ 2.0.
  - Giải thích: temperature cao làm model chọn nhãn ngẫu nhiên hơn nên độ đúng tụt ở cả 3 field. 0.7 chưa đủ cao để làm hỏng JSON, và độ dài output không đổi nên latency/cost không đổi.
- INCONCLUSIVE khác FAIL thế nào, vì sao không được coi là PASS:
  - **FAIL** là đã đủ bằng chứng và bằng chứng cho thấy vi phạm, nên phải chặn và sửa bundle.
  - **INCONCLUSIVE** là chưa đủ bằng chứng để kết luận (n < 15, judge chấm chưa đủ 90%, thiếu metric, hoặc baseline có p95/cost bằng 0), nên phải tạm dừng và thu thêm bằng chứng.
  - Không coi INCONCLUSIVE là PASS vì "không thấy lỗi" khác với "đã chứng minh tốt". Với n = 10, cùng v1 mà score đã dao động 6.7 điểm, lớn gấp hơn 3 lần ngưỡng `score_drop_max` 0.02, nên bằng chứng thưa có thể để lọt một bản đang tụt chất lượng. Vì vậy release ra `paused` chứ không `promoted`, và CI coi exit 2 cũng là chặn merge.
- Vì sao `score_drop` so với baseline:
  - Câu hỏi thật là "candidate có tệ hơn thứ đang chạy không", không phải "có trên một vạch cố định không". Bản `v1-temp` đạt 71.7%, sẽ qua một ngưỡng tuyệt đối kiểu 70%, nhưng thực ra kém production 5 điểm. Hotfix ở CP5 đạt 76.7%, đúng bằng mức v1 cũ, nhưng kém production v2 tới 11.7 điểm.
  - So trên cùng bộ ticket thì khác biệt đến từ bundle chứ không từ dữ liệu.
  - Ngưỡng tuyệt đối còn bị "cũ" khi production tốt lên; ngưỡng tương đối tự đi theo baseline.

## 5. CP4 — Candidate và phát hành

- Bạn sửa gì trong `v2.yaml`, nhắm vào điểm yếu nào ở CP2: v2 ([release/bundles/v2.yaml](../../release/bundles/v2.yaml), digest `sha256:36b0524a4ca9ba57`) chỉ đổi `prompt` (lệnh `diff` báo trường pinned khác nhau: `['prompt']`). Model `logix-mini`, temperature 0.2, max_tokens 256 và tool schema giữ nguyên. Dòng mơ hồ "priority là P1, P2 hoặc P3. escalate là true hoặc false." được thay bằng:
  - **Luật priority** rút ra từ dữ liệu ticket. P1 là hàng hỏng từ 5.000.000 đồng, hàng hỏng của khách VIP hoặc khách dọa phản ánh lên báo, giao trễ từ 7 ngày (hoặc từ 5 ngày với khách VIP). P2 là các sự cố đơn còn lại. P3 là câu hỏi chung hoặc trễ 1 ngày. Luật này nhắm vào **priority**, field yếu nhất (65%).
  - **Luật escalate**: `true` khi và chỉ khi ticket thuộc P1. Trong 60 ticket dữ liệu, P1 ⇔ escalate=true đúng với mọi ticket. Luật này nhắm vào field yếu thứ hai (75%).
- Metric v1 → v2 (release `rel-1aa34826d4`, cùng `ds-384c845562`):

| Metric | v1 | v2 |
|---|---|---|
| score | 76.7% | **88.3%** |
| category / priority / escalate | 90% / 65% / 75% | 90% / **85%** / **90%** |
| p95 latency | 1074 ms | 1128 ms |
| cost / item | $0.000064 | $0.000085 |

- Thay đổi nào cải thiện field nào:
  - Luật priority sửa đúng 4 ticket (T002, T005, T014, T050), priority tăng 65% → 85%.
  - Luật escalate sửa 3 ticket (T014, T044, T046), escalate tăng 75% → 90%.
  - Category không đổi (90%) vì phần định nghĩa category giữ nguyên.
  - Không ticket nào bị làm hỏng thêm. Vẫn còn sai priority ở T007, T012, T060.
- Đánh đổi cost/latency so với giới hạn trong policy: prompt dài từ 393 lên 803 ký tự, nên mỗi ticket tốn thêm khoảng 136 input token. Cost tăng ×1.328 ($0.000064 → $0.000085), giới hạn `cost_ratio_max` = 2.0. p95 tăng ×1.051 (+55 ms), giới hạn `p95_latency_ratio_max` = 1.3. Còn dư khá nhiều; nếu nhồi thêm ví dụ dài thì cost sẽ chạm giới hạn trước latency.
- Release `paused` (judge-timeout) và `promoted`:
  - `rel-a10517691f` (16:40:37): `release --judge-timeout 0.3`, coverage baseline và candidate đều 0.8 < 0.9, nên INCONCLUSIVE → **paused**, production vẫn v1. Evidence: `submission/reports/rel-a10517691f-{baseline,candidate,gate}.json`, log [cp4-release-paused.txt](../../submission/evidence/cp4-release-paused.txt).
  - `rel-1aa34826d4` (16:40:51): PASS → **promoted**, production → v2. Evidence: `submission/reports/rel-1aa34826d4-{baseline,candidate,gate}.json`, log [cp4-release-promoted.txt](../../submission/evidence/cp4-release-promoted.txt).
- Link PR có check `eval-gate` xanh: https://github.com/cuong-sadboi/K5-Track2-DAY26-NguyenTienCuong-2A202603425-LLMOps-AgentOps-Release-Observability/pull/1. CI chạy lúc 16:40:02–16:40:14: 33 test pass, gate so v1 → v2 ra PASS. PR được merge lúc 16:41:33, sau khi promote. Ảnh: [cp4-pr-green.png](../../submission/evidence/cp4-pr-green.png).
- So sánh trace v1 và v2 trên cùng một ticket (**T002**, gold `P2`, trong release `rel-1aa34826d4`): v1 (version `v1-417e8368`) trace `6150b6c78e28c3fca870624c99dab51a` trả `"priority": "P3"`, sai; v2 (version `cand-36b0524a`) trace `f39656474550c637cb4d2ba5c10b7ceb` trả `"priority": "P2"`, đúng. Ảnh: [cp4-trace-v1-vs-v2.png](../../submission/evidence/cp4-trace-v1-vs-v2.png).

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline:**

| Giờ | Sự kiện | Mã |
|---|---|---|
| 16:42:34 | Đồng nghiệp mở PR hotfix "Câu trả lời tự nhiên, bớt máy móc cho đội CSKH" (`v3-hotfix.yaml`, sinh bằng `make-fault` từ production v2) | PR #2 |
| 16:42:37–16:42:48 | Workflow `eval-gate` chạy trên PR: gate **FAIL**, check đỏ | run 48959165311 |
| 16:43:04 | `release` → gate FAIL → **BLOCKED**, production giữ v2 | `rel-3f4d4f0b74` |
| 16:43:16 | Sales ép phát hành: override `emergency-promotion-v1`, ticket `INC-1212` → **OVERRIDE-PROMOTED**, production → v3 | `rel-6d7afde480` |
| 16:43:26 | `eval --label production`: score production tụt 88.3% → 76.7% | report `eval-v3-hotfix-04a63425.json` |
| 16:43:39 | `rollback --to-version 2` → production về v2 | `rel-39c276d1e0` |

- **Thay đổi trong hotfix** (`diff` với v2, log [cp5-make-fault-diff.txt](../../submission/evidence/cp5-make-fault-diff.txt)): chỉ có trường pinned `params` khác, cụ thể `temperature` 0.2 → **1.0** (`max_tokens` 256 giữ nguyên). Prompt, model và tool schema giữ nguyên. Digest `sha256:04a634258bcf25d9`.
- **Nguyên nhân gốc** và chuỗi bằng chứng:
  1. **Trường bị đổi:** temperature 0.2 → 1.0 làm việc chọn nhãn ngẫu nhiên hơn.
  2. **Không phải lỗi format, tool hay chi phí:** json_valid vẫn 100%, tool_error 0%, p95 1128 ms và cost $0.000085 giữ nguyên như v2.
  3. **Biểu hiện trong trace** (lọc version `cand-04a63425` cho lần release bị chặn, `v3-04a63425` cho lần quan sát production). Ở cả ba ticket dưới đây, v2 đều trả đúng:
     - **T007**, trace `3d9982887f47874001addd45ef82379d` (production: `4f7af07611319bb55c5442a54120132b`): "ghế văn phòng giao tới bị nứt" bị xếp category `hoan_tien` thay vì `hang_hong`.
     - **T014**, trace `cd12e4ac1aba64656407df7a66da50be` (production: `861856dfe95d603ef54470517db2f2af`): "đã hủy đơn… chưa được hoàn 1.200.000 đồng" bị trả `P3` và `escalate: true` thay vì `P2`/`false`.
     - **T046**, trace `99d5f3f9d1f586eca0c47e354b929998` (production: `386ab1c1f0ce14cc73fc8b1222de721c`): giao trễ 7 ngày bị trả `escalate: false` thay vì `true`, tức một sự cố P1 sẽ không được chuyển cấp.
     - Ảnh: [cp5-trace-hotfix-1.png](../../submission/evidence/cp5-trace-hotfix-1.png), [cp5-trace-hotfix-2.png](../../submission/evidence/cp5-trace-hotfix-2.png).
  4. **Check gate hỏng:** `score_drop` = 0.8833 − 0.7667 = **0.1167 > 0.02** (gấp gần 6 lần ngưỡng). Theo từng field: category 90 → 75%, priority 85 → 75%, escalate 90 → 80%. Log [cp5-release-blocked.txt](../../submission/evidence/cp5-release-blocked.txt).
- **Nếu policy chỉ có ngưỡng tuyệt đối**, lỗi này **không bị bắt**:
  - `json_valid_rate` 1.0 ≥ 0.95 và `tool_error_rate` 0.0 ≤ 0.05 đều đạt; p95 và cost ratio đều 1.0.
  - Kể cả thêm một ngưỡng score tuyệt đối kiểu ≥ 0.75 thì hotfix (0.7667) vẫn qua, vì nó đúng bằng mức v1 cũ và trông "bình thường".
  - Chỉ check tương đối `score_drop` so với production v2 trên cùng bộ ticket mới chặn được.
- **Override:** reason "Sales yêu cầu phát hành ngay tối nay cho đội CSKH; chấp nhận rủi ro, theo dõi production và rollback nếu có regression", ticket `INC-1212` (log [cp5-release-override.txt](../../submission/evidence/cp5-release-override.txt)). Audit ghi lại cả `decision: FAIL`, dict override và evidence.
  - Code hiện tại: chỉ chấp nhận override có tên trong `allowed_overrides`, bắt buộc reason và ticket không rỗng (nếu thiếu thì `ValueError`, không promote, không ghi audit; có test riêng), audit chỉ ghi thêm.
  - Đề xuất thêm: người duyệt override phải khác người yêu cầu (four-eyes); override có hạn dùng và tự rollback nếu không được xác nhận; giới hạn quyền dùng theo vai trò; mọi override phải bắn cảnh báo, kèm eval production ngay sau đó và họp rút kinh nghiệm.
- **Rollback:**
  - Lệnh: `python src/run.py rollback --to-version 2 --reason "Regression sau override: score production 88.3% -> 76.7%…" --ticket INC-1212`. Lệnh chạy hết **5,6 giây**, chủ yếu là thời gian khởi động Python và client Langfuse; bản thân việc dời nhãn là tức thì. Từ lúc override tới lúc rollback mất 23 giây.
  - Cần có: registry chứa v2 bất biến (`sha256:36b0524a4ca9ba57`) cùng file bundle, cộng reason và ticket. Log [cp5-rollback-status.txt](../../submission/evidence/cp5-rollback-status.txt).
  - Nhanh hơn rollback code vì không phải revert commit, chạy CI, build hay deploy lại, cũng không phải eval lại: chỉ dời nhãn `production` về một version bất biến đã có sẵn bằng chứng (`rel-1aa34826d4`).
- **Phòng ngừa:**
  1. Giữ check tương đối, thêm ngưỡng tụt theo từng field (ví dụ escalate tụt ≤ 5 điểm), vì bỏ sót chuyển cấp rất đắt.
  2. Bật branch protection để `eval-gate` là required check, đỏ thì không merge được.
  3. Đổi `params.temperature` > 0.3 phải có reviewer thứ hai.
  4. Sau mọi override, tự động eval production và tự rollback nếu `score_drop` > ngưỡng.
- Link PR có check `eval-gate` đỏ: https://github.com/cuong-sadboi/K5-Track2-DAY26-NguyenTienCuong-2A202603425-LLMOps-AgentOps-Release-Observability/pull/2 (không merge). Ảnh: [cp5-pr-red.png](../../submission/evidence/cp5-pr-red.png).

## 7. Bonus (bỏ trống nếu không làm)

- B1 — Canary ([src/lab/canary.py](../../src/lab/canary.py), test [tests/test_my_canary.py](../../tests/test_my_canary.py), 4 test đều pass):
  - Test 1: tăng tỉ lệ 5% → 25% → 50% với 300 session đang mở thì không session nào đổi cohort. Test này sẽ fail nếu `assign` bốc thăm lại mỗi lượt, vì các session có bucket trong [5, 50) sẽ nhảy từ stable sang canary.
  - Test 2: session mới theo tỉ lệ hiện tại.
  - Test 3: giảm tỉ lệ thì session canary vẫn giữ cohort tới khi `end_session`.
  - Test 4: `abort` trả danh sách session canary đang mở (đã sắp xếp, bỏ các ticket đã đóng) và đưa tỉ lệ về 0. Sau đó session mới, kể cả bucket nhỏ, đều đi stable; `set_percent` sau abort cũng không mở lại canary.
  - Vì sao hash ổn định theo `session_id` vẫn chưa đủ: hash chỉ cố định **bucket**, còn cohort là `bucket < tỉ lệ`. Nếu mỗi lượt lại so với tỉ lệ hiện tại thì khi tăng 5% → 25%, các ticket có bucket 5–24 bị đổi bundle giữa hội thoại. Khách nhận câu trả lời không nhất quán, và metric của từng bundle bị trộn lẫn. Vì vậy phải gán cohort **một lần** cho mỗi session rồi lưu lại.
- B2 — Drift (log [b2-drift-peak.txt](../../submission/evidence/b2-drift-peak.txt)):
  - PSI giữa bộ ticket của tôi và dữ liệu cao điểm = **0.6352**, mức **drift** (> 0.2). Thay đổi lớn nhất: `giao_tre` 45% → 57.5%, `hang_hong` 30% → 5%, `sai_dia_chi` 5% → 17.5%.
  - Cùng bundle v2 (production), score trên bộ peak `ds-eeaae4ed9a` là 93.3% (category 90%, priority 90%, escalate 100%; report [eval-v2-peak.json](../../submission/reports/eval-v2-peak.json)), trong khi trên bộ thường là 88.3%. Metric production thay đổi 5 điểm dù bundle không đổi, chỉ vì đầu vào khác. Vì vậy một biến động metric chưa chắc do release; khi đánh giá release phải so trên cùng dataset, còn production thì phải theo dõi cả phân phối đầu vào.
  - Ngưỡng cảnh báo đề xuất: PSI < 0.1 thì ổn định; 0.1–0.2 thì ghi nhận để theo dõi; > 0.2 mới cảnh báo. Để tránh báo động giả:
    1. Tính trên cửa sổ đủ lớn (ví dụ ≥ 200 ticket); với 20 ticket thì một ticket đã là 5 điểm phần trăm, nên PSI rất nhiễu.
    2. Chỉ báo khi vượt ngưỡng 2–3 cửa sổ liên tiếp.
    3. Mùa cao điểm thì so với baseline mùa cao điểm năm trước.
    4. Đi kèm theo dõi độ đúng theo từng category.

## 8. Khó khăn và cách xử lý

- **Gemini 503 (16:34):** `gemini-3.5-flash` trả `503 UNAVAILABLE` ("This model is currently experiencing high demand"). Key vẫn hợp lệ vì đọc được thông tin model. Tôi chạy CP1 bằng `GEMINI_MODEL=gemini-3.5-flash-lite` như README gợi ý, thành công (log [cp1-run.txt](../../submission/evidence/cp1-run.txt)). Model `gemini-2.5-flash` thì trả 404 vì không còn cấp cho user mới.
- **Langfuse API v3 đã bị gỡ:** khi kiểm tra trace bằng script, `GET /api/public/traces` trả `410 LANGFUSE_V3_API_REMOVED` (Langfuse Cloud gỡ từ 16/11/2026). Tôi chuyển sang `GET /api/public/v2/observations` (SDK `api.observations.get_many`) và kiểm tra trực tiếp trên giao diện.
- **Python trên Windows:** `python` mặc định là 3.15.2 nên tôi tạo venv bằng `py -3.11`. Khi in tiếng Việt trong script phụ, console cp1252 báo `UnicodeEncodeError`; tôi đặt `PYTHONIOENCODING=utf-8`.
- **CRLF và LF:** Git trên Windows bật `core.autocrlf`, file YAML trên máy là CRLF còn CI là LF. Tôi kiểm tra digest không đổi (YAML chuẩn hóa xuống dòng); log CI in đúng digest v1.
- **Tránh ghi đè report:** `eval --limit 10` và `eval --dataset peak` mặc định ghi cùng tên file với report đầy đủ (`eval-<bundle>-<digest>.json`), nên tôi dùng `--out`.
- **Repo là fork:** PR mặc định nhắm vào repo gốc của lớp, nên tôi đặt `gh repo set-default` về repo của mình. Workflow trên fork phải bật thủ công trong tab Actions.

## 9. Tự đánh giá

- Điểm tự chấm theo `RUBRIC.md` (dự kiến, với điều kiện đủ ảnh chụp và test ẩn đạt): C1 10, C2 15, C3 25, C4 20, C5 20, C6 10; bonus B1 5, B2 5. Rủi ro chính: test ẩn của `decide`/`decide_and_record` có trường hợp biên tôi chưa nghĩ tới (tôi đã tự viết 24 test cho các biên trong docstring), và CP1 phải đổi sang `gemini-3.5-flash-lite` do 503.
- Điều bạn học được nhiều nhất: một thay đổi trông vô hại (temperature 0.2 → 1.0, JSON vẫn hợp lệ 100%, cost và latency không đổi) vẫn làm chất lượng tụt 11.7 điểm. Mọi ngưỡng tuyệt đối đều không thấy lỗi này; chỉ gate so với baseline trên cùng bộ dữ liệu mới bắt được. Và vì version bất biến nên rollback chỉ là dời nhãn, mất vài giây.

## 10. Tài liệu tham khảo

- Tài liệu đã dùng: README, CHECKPOINTS, RUBRIC, RULES của lab; Langfuse Cookbook "Observability for Google ADK"; tài liệu Langfuse về `propagate_attributes`, scores và hướng dẫn chuyển sang API v2 observations; mã nguồn google-adk 2.16.1 (`Runner.run`, `Workflow(edges=...)`); quy ước PSI trong docstring `drift.py`.
- Công cụ AI đã dùng, dùng cho phần nào: **Claude Code (Claude Opus 5.5)** dùng để review yêu cầu lab; viết code `compute_digest`, `decide`, `decide_and_record`, `canary`, `psi`, các TODO CP1 và 2 file test riêng; phân tích dữ liệu ticket để soạn luật priority/escalate cho v2; chạy CLI, git và PR; soạn nháp báo cáo này. Claude Code cũng chụp 10 ảnh bằng chứng trong `submission/evidence/` từ trình duyệt tích hợp của app (theo yêu cầu của tôi, đã cắt bỏ thanh địa chỉ chứa project id). Tôi đã đọc lại code, chạy `pytest` (33 test pass) và đối chiếu trace trên Langfuse.
