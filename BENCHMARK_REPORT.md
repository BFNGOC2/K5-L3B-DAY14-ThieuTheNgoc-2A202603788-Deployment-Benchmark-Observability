# Benchmark & Observability Report — Day 14

> Copy file này thành `BENCHMARK_REPORT.md` trong repo của bạn và điền đầy đủ.
> Mọi con số phải lấy từ report JSON / CSV / screenshot thật, không ước lượng.

**Họ tên:** Chưa khai báo
**Ngày chạy:** 2026-11-26
**Môi trường:** Windows, CPython 3.13.13, chạy agent mock local trong virtualenv riêng; benchmark concurrency 1/10/50/100.

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Bắt tail latency; average có thể che các request chậm. |
| Error rate `/ask` | ≤ 2% | Mock upstream phát sinh lỗi khoảng 1%; ngưỡng cho phép sai số ngẫu nhiên nhỏ nhưng vẫn bắt suy giảm rõ. |
| Accuracy trên golden dataset | ≥ 100% sau khi cập nhật KB | CP7 yêu cầu sửa các keyword còn thiếu và quality gate cuối phải đạt toàn bộ 23 câu. |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.30 | 199.6 | 233.1 | 1699.2 | 1.33% | PASS |
| 10 | 36.74 | 199.9 | 467.1 | 1707.6 | 1.33% | PASS |
| 50 | 95.86 | 207.7 | 511.9 | 1716.4 | 1.33% | FAIL (p95) |
| 100 | 63.98 | 515.2 | 2306.3 | 2575.4 | 1.00% | FAIL (p95) |

**Nhận xét:** RPS có tăng tuyến tính theo concurrency không? Vì sao?

RPS tăng từ concurrency 1 đến 50 nhưng giảm ở 100; tải đồng thời cao hơn làm tăng thời gian chờ và giảm throughput hiệu dụng. p95 vượt 500 ms từ concurrency 50. Mỗi lượt 300 request có khoảng 1% mock upstream error; các lỗi 503 này vẫn dưới ngưỡng error rate 2%.

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 214.0 | 469.9 | 507.7 |
| 0.03 (mặc định) | 280.1 | 494.5 | 1702.6 |
| 0.1 | 365.1 | 1698.8 | 1723.0 |

**Nhận xét:** Chỉ số nào nhạy nhất với request chậm? Vì sao SLO không nên đặt theo average?

p95/p99 nhạy với tỷ lệ request chậm hơn average: khi slow rate tăng từ 3% lên 10%, p95 tăng từ 494.5 ms lên 1698.8 ms, trong khi average tăng từ 280.1 ms lên 365.1 ms. Vì vậy SLO dựa vào percentile giúp phát hiện trải nghiệm xấu ở nhóm người dùng cuối thay vì bị trung bình che khuất.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100% (23/23) |
| Avg tokens / câu | 57.0 | 109.0 | 116.4 |
| Tổng cost (USD) | 0.000403 | 0.000759 | 0.000814 |
| Cost / câu đúng (USD) | 0.00040275 | 0.00003616 | 0.00003541 |
| Quality gate | FAIL (ngưỡng 80%) | PASS (ngưỡng 80%) | PASS (ngưỡng 100%, không regression) |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry phân biệt JWT (claims, chữ ký, hạn dùng) với API key opaque cần rotate. |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry HPA nêu rõ ba nhóm metric và Metrics API/adapter. |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

v2 dùng thêm token và chi phí tổng cao hơn v1 nhưng nâng accuracy từ 4.3% lên 91.3%, đồng thời giảm cost cho mỗi câu đúng từ $0.00040275 xuống $0.00003616. Sau khi bổ sung hai entry còn thiếu, v2 đạt 100% và cost/câu đúng còn $0.00003541. Load test cho thấy riêng quality eval không đại diện cho latency tail: p95 của eval cao do một vài request slow ngẫu nhiên.

**CI quality gate:** chạy `python eval/run_eval.py --url <agent-url> --baseline reports/eval_v2.json --min-accuracy 1.0 --out reports/eval_ci.json`; cho job CI trả về exit code của script để chặn merge khi accuracy dưới 100% hoặc có regression.

---

## 4. Observability stack (production)

### 4.1 Screenshot evidence

- [x] Grafana dashboard during load: [grafana-dashboard.png](screenshots/grafana-dashboard.png)
- [x] Slow Jaeger trace: [jaeger-slow-trace.png](screenshots/jaeger-slow-trace.png)
- [x] Error Jaeger trace with `exception`: [jaeger-error-trace.png](screenshots/jaeger-error-trace.png)
- [x] Prometheus Alerts with `AgentHighErrorRate` and `AgentHighLatencyP95` firing together: [prometheus-alert-firing.png](screenshots/prometheus-alert-firing.png)
- CP6 Railway deployment: [railway-deployment.png](screenshots/railway-deployment.png)

### Exercise 7.4

- The mean latency is lower than p95 because most requests finish quickly while a smaller slow tail pulls p95 upward. At `MOCK_SLOW_RATE=0.03`, the measured average was 280.1 ms and p95 was 494.5 ms; p99 reached 1,702.6 ms. A mean-only SLO would hide that tail.
- Prompt input can exceed generated output because input includes system instructions, the question, and retrieved context. In the sampled slow trace, input was 37 tokens and output was 24 tokens.
- Nginx returns 404 for public `GET /metrics` to avoid exposing internal metrics. Prometheus scrapes the agent directly over the private Compose network, so scraping does not need to pass through the public load balancer.

### 4.2 Fault injection experiments

| # | Change | Alert firing | Time from change to firing | Clearest panel |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | about 1m 13s (pending began 09:07:52; rule `for: 1m`) | Error rate; 18.2% errors over the Locust run |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | about 2m 18s (pending began 09:07:57; rule `for: 2m`) | p95/p99; observed p95 about 1.9s |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` | about 2m 31s after agents started at 09:16:51 (pending 09:17:22; rule `for: 2m`) | Cost burn rate; about $15.20/hour when firing |
| D | `docker pause k5-day14-observability-agent-1` | `AgentInstanceDown` | about 35s to firing threshold; confirmed after 40s | Instances up; Locust recorded 26 HTTP 504s during the 1-minute run |
| E | `AGENT_VERSION=v1` | No infrastructure alert | N/A | Golden-dataset evaluation caught the regression: 1/23 correct (4.3%), quality gate FAIL |

A and B ran together in one 4-minute Locust run with 100 users: 13,199 requests, 2,404 failures, p95 1,700 ms. The quality regression in E is not an infrastructure failure, so production needs a golden-dataset or semantic quality gate before deployment and accuracy tracking by version; latency/error/CPU metrics do not detect wrong answers.

Experiment C used 30 users for 3 minutes with the large model: 3,102 requests, 17.34 RPS, p95 510 ms, p99 2,000 ms, and 26 failures (0.84%). The cost burn rate exceeded $2/hour and the alert fired after about 2m 31s.

### 4.3 Trace debugging

**Slow trace**

- `trace_id`: `468bcabc18c7e7a3c45de10763d05a66`
- Total `POST /ask` duration: 1,695.6 ms
- Longest span: `chat mock-llm-small`, 1,669.6 ms (98.5% of the request)
- [Slow trace screenshot](screenshots/jaeger-slow-trace.png)

Matching JSON log from `docker compose logs agent`:

```json
{"ts":"2026-11-26T09:08:31.059075+00:00","level":"INFO","service":"observable-agent","instance":"9fa6d515f4d8","event":"llm_call","trace_id":"468bcabc18c7e7a3c45de10763d05a66","span_id":"855ef51446e17f1a","request_id":"0215a9bf0a97","model":"mock-llm-small","agent_version":"v2","input_tokens":37,"output_tokens":24,"cost_usd":0.00001995,"llm_ms":1668.9}
```

**Error trace**

- `trace_id`: `635e496c9808129eac6c16e3abe35fab`
- Total `POST /ask` duration: 857.4 ms, HTTP 503
- Jaeger records an `exception` event on `agent.run`, type `utils.mock_llm.LLMError`, message `Upstream LLM error: 503 Service Unavailable (mock)`.
- [Error trace screenshot](screenshots/jaeger-error-trace.png)

Matching JSON log:

```json
{"ts":"2026-11-26T09:07:48.806741+00:00","level":"INFO","service":"observable-agent","instance":"55a4f7e62904","event":"llm_error","trace_id":"635e496c9808129eac6c16e3abe35fab","span_id":"41b5aa88f0b9c085","request_id":"c27103255049","error":"Upstream LLM error: 503 Service Unavailable (mock)"}
```

---

## 5. Production scaling benchmark (Locust headless, 100 users, 2 minutes)

| Instances | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---:|---:|---:|---:|---:|
| 1 | 65.78 | 190 | 250 | 1,700 | 78/7,861 (0.99%) |
| 3 | 66.29 | 190 | 220 | 1,700 | 73/7,926 (0.92%) |

**Interpretation:** Scaling from 1 to 3 replicas improved p95 by 30 ms (12%), while RPS stayed almost constant and p99 remained 1.7 seconds due to the slow-request tail. Locust uses a closed-loop workload: 100 users wait 0.5-2 seconds between requests, so request pacing limits total throughput. This does not establish the service's maximum capacity; use more users/concurrency or open-loop load to measure that. The slow LLM mock is the main cause of the high p99.

---

## 6. Conclusion

- Three lessons:
  1. RPS, p95/p99, and error rate complement one another; an average hides tail latency.
  2. More replicas help only when the service is the bottleneck; upstream latency or the load generator can mask scaling gains.
  3. Traces connect slow/error requests to spans and logs by `trace_id`; alert `for` durations distinguish brief spikes from sustained degradation.
- For real production, add external synthetic checks, CPU/memory/thread-pool saturation, queue depth, timeout/retry rates, token/cost by model and tenant, and quality/groundedness evaluations by version.
