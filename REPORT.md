# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Nguyễn Đức Minh · **MSSV:** 2A202603765 · **Provider / model:** `LLM_PROVIDER=openai`, `MODEL_STRONG=gpt-4o`, `MODEL_FAST=gpt-4o-mini`

## 0. Đọc repo (mục 0.1)

1. Trong `kb/llm.py`, tất cả các hệ thống đều gọi chung `llm.chat()` và `flat_rag.generate()` (cùng `ANSWER_SYSTEM`, cùng `MODEL_STRONG` và `max_tokens=500`), chỉ khác phần `context` đưa vào. Khi chạy song song bằng `imap()`, mỗi worker giữ bộ đếm `threading.local()` riêng qua `reset_usage()` rồi cộng dồn về `parent = usage()` bằng `_merge()` dưới `_lock`. Nếu gặp cache hit, hàm vẫn cộng lại `sec` đã lưu nên latency giữa các hệ thống vẫn đo công bằng.
2. Mỗi trang trong `data/raw/` có metadata gồm `url`, `title`, `section`, `prev`, `next`, `links`, `symbols`. Trong đó `prev`/`next` và `links` được dùng cho `tool_follow_links` (Part 3) và các cạnh `NEXT`, `LINKS_TO` (Part 5); còn `symbols` dùng để tạo node `Symbol`/`Object` và cạnh `MENTIONS`, `MEMBER_OF` (Part 5).
3. `data/questions.json` có 25 câu thuộc 6 loại: `single_hop` (13), `multi_hop` (4), `cross_component` (3), `aggregation` (2), `unanswerable` (2), `conflict` (1). Dự đoán ban đầu là `flat` RAG sẽ gặp khó ở `multi_hop`, `cross_component` và `conflict` vì top-k chunk dễ sót trang liên quan thứ hai hoặc không đối chiếu được mâu thuẫn giữa các trang.

## 1. Khám phá corpus

| Section | Số trang | Section | Số trang |
|---|---|---|---|
| `timeline-js` | 24 | `best-practices` | 7 |
| `timeline-react` | 21 | `integrations` | 6 |
| `examples` | 13 | `about` | 5 |
| `features` | 12 | `graph-nexus` | 3 |
| `installing` | 10 | `site` | 1 |
| `basics` | 8 | Tổng | 110 |

- Trang dài nhất là `graph-nexus-timeline-js-api` (41,246 ký tự), ngắn nhất là `examples-teammessages` (105 ký tự).
- Có 16 cặp trang gần trùng khác section (shingle 5 từ, Jaccard >= 0.5), chủ yếu giữa `timeline-js` và `timeline-react`, ví dụ `timeline-js-entities` và `timeline-react-entities` (0.853), `timeline-js-docs` và `timeline-react-docs` (0.784), `timeline-js-api` và `timeline-react-api` (0.745).
- Top symbol xuất hiện ở nhiều trang nhất: `Chart.load` (12), `Chart.layout` (10), `Chart.foreground` (8), `Chart.merge` (6), `Chart.expand` (6), `Graph.neighbours` (6).
- Nhận xét: Các cặp trang gần trùng giữa `timeline-js` và `timeline-react` dễ chiếm chỗ trong top-k chunk khi tìm kiếm. Ngoài ra, thông tin của một số câu hỏi nằm rải trên nhiều trang khác section, thậm chí mâu thuẫn nhau như phần PDF export, nên lấy chunk đơn lẻ dễ bị thiếu hoặc chỉ thấy một phía.

## 2. Chunking, BM25, flat RAG

Khi chạy `kb.chunking`, `fixed` tạo 499 chunks (median 1200 ký tự) còn `heading` tạo 811 chunks (median 388, max 3577 ký tự). Recall top-6 trung bình trên 23 câu có gold page tăng từ 0.920 (`fixed`) lên 0.935 (`heading`).

| Câu hỏi | Loại | Gold page | `fixed` top-6 | `heading` top-6 |
|---|---|---|---|---|
| `q01` | `single_hop` | `integrations-webgl` | 1.00 | 1.00 |
| `q04` | `single_hop` | `basics-combos`, `basics-layout-basics` | 1.00 | 1.00 |
| `q09` | `cross_component` | `basics-map-mode`, `basics-combos` | 0.50 | 0.50 |
| `q10` | `cross_component` | `features-3d-view`, `basics-map-mode` | 0.50 | 0.50 |
| `q11` | `conflict` | `pdf-export`, `about-security`, `third-party-libraries` | 0.67 | 1.00 |
| `q17` | `multi_hop` | `aggregate-links`, `alpha-beta-features` | 1.00 | 1.00 |
| `q18` | `multi_hop` | `deprecation-process`, `installing-upgrading` | 0.50 | 0.50 |
| `q23` | `multi_hop` | `about-performance`, `combos`, `layout-basics` | 1.00 | 1.00 |

Breadcrumb (`Page title > H2 > H3`) giữ lại tên trang và mục cha cho các đoạn ngắn dưới heading con, giúp BM25 tìm đủ cả 3 trang ở `q11` (tăng từ 0.67 lên 1.00). Cùng với đó, `tokenize()` tách `GraphNexus.webGLSupport()` thành cả tên đầy đủ lẫn từng từ (`graphnexus`, `webgl`, `support`), nên truy vấn bằng tiếng Anh thông thường vẫn khớp được tên hàm trong docs.

## 3. Agentic loop

| Câu | Số bước | Chuỗi hành động | Dừng vì |
|---|---|---|---|
| `q01` (dừng bước 1) | 1 | `answer()` (`sufficient=True`) | Đủ bằng chứng ngay sau tìm kiếm đầu tiên |
| `q07` (đa bước) | 2 | `search("centrality measures ignoring link direction")` (+2), `search("centrality measures including directionality")` (+0) | Kẹt do không thêm item mới (trên 25 câu, `gpt-4o-mini` chọn `search` thay vì `follow_links`) |
| `q24` (unanswerable) | 3 | `search("Nexus license cost per developer seat")` (+1), `search("Nexus license cost")` (+3), `search("Nexus commercial license cost")` (+0) | Kẹt với `sufficient=False`, sau đó trả lời từ chối (1.0) |

Trung bình `agentic` dùng 2.2 lời gọi LLM mỗi câu (1,887 token vào / 94 token ra, 3.44s), tức nhiều hơn `flat` 1.2 lời gọi `fast` và gần gấp đôi token đầu vào (so với 1.0 call, 1,005 / 59 tokens, 1.73s của `flat`). Tuy nhiên vì các bước điều khiển dùng `gpt-4o-mini` rẻ hơn `gpt-4o`, chi phí mỗi câu của `agentic` là $0.0027, thấp hơn một chút so với $0.0031 của `flat`.

## 4. Compiled wiki

- Dòng `CONFLICT:` trong `data/wiki/_lint.md` (mục `getting-started`):
  > `CONFLICT: Nexus export requires no dependency for PDF export [graph-nexus-api][graph-nexus] vs Nexus includes dependencies for PDF export which require separate documentation [graph-nexus-installing-using-graph-nexus-with-plain-javascript].`
- Đối chiếu trên trang gốc: trong `data/raw/graph-nexus-features-pdf-export.md` (mục `## Dependencies`), tài liệu ghi *"None. The PDF writer is built into Nexus, so there is nothing extra to install"*, còn `graph-nexus-about-security.md` và `graph-nexus-integrations-third-party-libraries.md` lại ghi *"PDF export uses PDFKit and can also use SVG-to-PDFKit"*. Riêng bài `data/wiki/export.md` không phát hiện mâu thuẫn này vì tập `related_facts` top-15 chưa kéo được đoạn từ `about-security`.
- Chi phí index wiki (`out/index_costs.json`): 132 lời gọi, 198,102 token vào / 32,870 token ra (485.0s, $0.3187).

## 5. Knowledge graph

Đồ thị gồm 1,173 node và 4,858 cạnh trên 3 lớp (`deterministic`: 1,242; `llm`: 1,081; `derived`: 2,535):

| Loại node | Số lượng | Quan hệ (lớp) | Số lượng |
|---|---|---|---|
| `Symbol` / `Object` | 266 / 11 | `MENTIONS` / `MEMBER_OF` (`deterministic`) | 434 / 256 |
| `Page` / `Section` | 110 / 11 | `LINKS_TO` / `IN_SECTION` / `NEXT` (`deterministic`) | 347 / 110 / 95 |
| `Option` / `Feature` / `Value` | 203 / 181 / 111 | `CONFIGURED_BY` / `PART_OF` / `REQUIRES` / `DEFAULT_IS` (`llm`) | 368 / 339 / 127 / 112 |
| `Component` / `Method` / `Library` | 85 / 80 / 65 | `INCOMPATIBLE_WITH` / `ALTERNATIVE_TO` / `REPLACED_BY` / `IGNORES` (`llm`) | 38 / 38 / 36 / 23 |
| `Event` / `Mode` | 32 / 18 | `MENTIONED_IN` / `RELATED` (`derived`) | 1,353 / 1,182 |

- Tỉ lệ triple bị loại trên 1,106 triple thô từ cache: sai ontology 17 (1.5%), sai evidence 8 (0.7%).
- 3 triple hữu ích:
  1. `PDF export -[REQUIRES]-> PDFKit` (`[graph-nexus-about-security]`)
  2. `map mode -[INCOMPATIBLE_WITH]-> combos` (`[graph-nexus-basics-map-mode]`)
  3. `chart.load -[REQUIRES]-> GraphNexus.create` (`[graph-nexus-basics-chart-basics]`)
- 1 triple sai lọt qua bộ lọc: `Advanced node styles -[PART_OF]-> 3D view` (`[examples-advancednodestyles]`, `evidence: "fits your charts into any application"`). Lý do lọt: `evidence_ok()` chỉ kiểm tra câu trích dẫn có nằm trong nội dung trang hay không, chứ không kiểm tra câu đó có thực sự nói về quan hệ `PART_OF` giữa hai thực thể hay không.

## 6. GraphRAG

- Ở `q11`, subgraph `graph` chọn 6 trang: `graph-nexus-features-pdf-export`, `graph-nexus-basics-architecture`, `graph-nexus-about-accessibility`, `graph-nexus-timeline-react-api`, `graph-nexus-integrations-third-party-libraries`, `graph-nexus-timeline-js-api` (2/3 gold pages, thiếu `graph-nexus-about-security`), trong khi `flat` top-6 lấy đủ 3/3 gold pages. Cả hai hệ thống đều đạt 0.5 ở câu này vì chỉ trả lời một phía mà không nhắc tới mâu thuẫn.
- Khi bỏ hub cut-off (`HUB_DEGREE=40`), subgraph của `q11` tăng từ 312 node / 716 cạnh lên 777 node / 2,669 cạnh (khoảng 2/3 số node toàn đồ thị), kéo theo nhiều trang không liên quan qua các node bậc cao như `obj:Chart`.

## 7. Benchmark

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| `closed_book` | 22% | 0% | 1.79 | 1.0 | 52 / 77 | 0.0009 | 0 |
| `flat` | 96% | 93% | 1.73 | 1.0 | 1005 / 59 | 0.0031 | 0 |
| `agentic` | 98% | 92% | 3.44 | 2.2 | 1887 / 94 | 0.0027 | 0 |
| `wiki` | 64% | 86% | 1.24 | 1.0 | 1028 / 33 | 0.0029 | 0 |
| `graph` | 76% | 74% | 1.43 | 1.0 | 2509 / 48 | 0.0068 | 0 |
| `hybrid` | 86% | 98% | 1.42 | 1.0 | 2685 / 54 | 0.0073 | 0 |

Accuracy theo loại câu (`out/benchmark.md`): `aggregation (n=2)` `agentic` 100%, các hệ RAG khác 75%; `conflict (n=1)` `wiki` 100%, các hệ RAG khác 50%; `cross_component (n=3)` `flat`/`agentic` 100%, `wiki`/`hybrid` 83%, `graph` 67%; `multi_hop (n=4)` `flat`/`agentic` 100%, `hybrid` 75%, `wiki`/`graph` 62%; `single_hop (n=13)` `flat`/`agentic` 100%, `hybrid` 92%, `graph` 81%, `wiki` 50%; `unanswerable (n=2)` cả 5 hệ RAG đều 100% (`closed_book` 50%).

1. **Hệ thống thắng theo loại câu:** `agentic` đạt 98% tổng thể, hơn `flat` (96%) ở `aggregation` (`q07`: 1.0 vs 0.5) nhờ lần search thứ hai bổ sung thông tin `betweenness`. `wiki` đạt 1.0 ở `conflict` (`q11`) do gom được mâu thuẫn vào cùng chủ đề, nhưng chỉ đạt 50% ở `single_hop` (`q04`, `q08`, `q16`, `q22`) vì mỗi trang chỉ giữ tối đa 10 facts nên mất nhiều chi tiết API. Khác với dự đoán ban đầu ở mục 0, `flat` vẫn đạt 100% ở cả `multi_hop` lẫn `cross_component`, còn `graph` và `hybrid` lại mất điểm ở `q17` (0.0).
2. **Recall và accuracy:** Recall cao không đảm bảo trả lời đúng. `wiki` đạt recall 1.0 ở `q04`, `q08`, `q16`, `q22` nhưng đều bị 0.0 điểm vì bài biên dịch đã làm rơi mất chi tiết cần thiết. `flat` và `hybrid` đạt recall 1.0 ở `q11` nhưng vẫn nhận 0.5 vì bỏ qua phần mâu thuẫn; còn `hybrid` ở `q17` có recall 1.0 nhưng vẫn 0.0 do context dài (2,685 tokens) làm sót chi tiết trạng thái beta.
3. **Điểm hoà vốn:** Theo công thức `cost_index / (cost_flat - cost_sys)`:
   - `wiki`: `$0.3187 / ($0.0031 - $0.0029) ≈ 1,594` câu (chỉ tiết kiệm $0.0002/câu trong khi accuracy giảm 32 điểm %).
   - `graph` ($0.0068/câu) và `hybrid` ($0.0073/câu) đều đắt hơn `flat` ($0.0031/câu) trên mỗi truy vấn nên không bao giờ hoà vốn.
4. **Kiểm tra tay judge (đồng ý 5/5):** `flat q07` (0.5, thiếu `betweenness`), `wiki q11` (1.0, nêu đủ 2 phía mâu thuẫn), `graph q17` (0.0, phủ nhận sai trạng thái beta), `hybrid q09` (0.5, thiếu ý không mở được combo trong map mode), `agentic q11` (0.5, chỉ chọn PDFKit). Khi dùng cùng `gpt-4o` cho cả generator và judge, kết quả có thể bị thiên lệch tự ưu tiên văn phong của chính model đó hoặc ưu tiên câu dài.
5. **Ý nghĩa thống kê & giới hạn:** Chạy bootstrap 1000 lần cho khoảng tin cậy 95% của hiệu accuracy: `agentic - flat` nằm trong `[0.000, +0.060]` (chứa 0 nên chưa đủ bằng chứng tách biệt rõ), còn `hybrid - flat` `[-0.220, -0.020]`, `graph - flat` `[-0.360, -0.060]`, `wiki - flat` `[-0.480, -0.140]` đều âm. Giới hạn của thực nghiệm là cỡ mẫu nhỏ (25 câu, `conflict` chỉ có 1 câu), chỉ chạy 1 lượt, judge cùng model với generator, và giá token lấy theo cấu hình trong `.env` (`2.50/10.00` và `0.15/0.60`).

## 8. Khuyến nghị

> *"Với một bộ tài liệu SDK thật của công ty, tôi sẽ chọn `flat` RAG (heading chunking + BM25) làm mặc định và chỉ bật `agentic` cho câu hỏi nhiều ý hoặc cần đối chiếu, vì trên 25 câu thử nghiệm `flat` đã đạt 96% với chi phí $0.0031/câu và không tốn chi phí index, còn `agentic` nâng lên 98% ($0.0027/câu) mà vẫn cập nhật tức thì khi docs thay đổi. Ngược lại, `wiki` (64%, $0.3187 index) mất quá nhiều chi tiết API khi tóm tắt, còn `graph` (76%, $0.9476 index) và `hybrid` (86%) tốn hơn gấp đôi chi phí mỗi câu hỏi nhưng lại kém hơn `flat`."*
