# stock-dashboard 接口契约

依据代码 `stock-dashboard/app/http_handler.py`、`core/service.py`（main `d0e3244`）。最后更新：2026-12-10。

## 通用约定

- 地址：`http://127.0.0.1:<port>`，默认端口 18765，只绑定本机回环地址。
- 身份验证：无（只能本机访问）。
- 所有响应都带 `Cache-Control: no-store`、`X-Content-Type-Options: nosniff`。
- 错误统一返回 JSON `{"error": "<code>"}`，HTTP 状态码见下表；不返回内部细节，原因写入服务日志。
- POST 请求体：`Content-Type: application/json`，大小 1–1024 字节，格式 `{"symbol": "<代码>"}`；不满足时返回 400 `invalid_request`。
- 代码规范化：去掉首尾空格、转大写、`.` 改成 `-`（如 `brk.b` → `BRK-B`）；不是合法代码时返回 400 `invalid_symbol`。

### 错误码

| 代码 | HTTP | 含义 | 前端处理 |
| --- | --- | --- | --- |
| `invalid_request` | 400 | POST 请求体缺失、过大、不是 JSON 或缺少 `symbol` | 提示请求无效 |
| `invalid_symbol` | 400 | 代码格式不合法 | 提示检查输入 |
| `unsupported_symbol` | 400 | Yahoo 返回的品种不是股票或 ETF | 提示不支持该品种 |
| `invalid_api_keys` | 401 | Alpaca 拒绝凭据 | 提示检查 `.env` |
| `api_access_denied` | 403 | Alpaca 账号没有该数据权限 | 提示权限不足 |
| `symbol_not_found` | 404 | 代码不在目录中，或行情源找不到 | 提示先添加或检查代码 |
| `not_found` | 404 | 路由或静态文件不存在 | — |
| `internal_error` | 500 | 未预期的异常（服务日志有堆栈） | 提示稍后重试 |
| `provider_unavailable` | 503 | 行情源网络或 HTTP 失败，且本地没有缓存 | 提示稍后重试 |
| `invalid_provider_data` | 503 | 行情源返回的数据无法使用 | 提示稍后重试 |
| `history_building` | 503 | 回测文件正在生成（带 `Retry-After: 5`） | 5 秒后重试 |

## 接口清单

| 标识 | 方法与路径 | 用途 |
| --- | --- | --- |
| `page` | `GET /` | 看板 HTML 页面 |
| `instruments.list` | `GET /api/instruments` | 列出目录中的证券 |
| `instruments.add` | `POST /api/instruments` | 添加证券代码 |
| `forecast.get` | `GET /api/forecast?symbol=AAPL` | 获取下一交易日预测 |
| `forecast.refresh` | `POST /api/refresh` | 强制重新拉取行情并返回预测 |
| `history.status` | `GET /api/history/status` | 回测文件生成状态 |
| `static` | `GET /static/<path>` | CSS、JS 和回测 JSON |

### instruments.list — `GET /api/instruments`

- 输入：无。
- 成功 200：数组，按代码排序，每项 `{"symbol": "AAPL", "name": "Apple", "kind": "EQUITY"}`。
- 失败：500 `internal_error`。

### instruments.add — `POST /api/instruments`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `symbol` | string | 是 | 美国股票或 ETF 代码 |

- 成功 200：`{"symbol", "name", "kind"}`。证券已在目录中时直接返回；否则先从行情源拉取历史数据并保存。
- 失败：`invalid_request`、`invalid_symbol`、`unsupported_symbol`、`symbol_not_found`、`invalid_api_keys`、`api_access_denied`、`provider_unavailable`、`invalid_provider_data`。

### forecast.get — `GET /api/forecast`

| 参数 | 位置 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- | --- |
| `symbol` | query | string | 是 | 必须已在目录中 |

满足任一条件时会重新同步行情：从未同步过；或距上次同步已满 5 分钟，且最近 5 分钟内没有同步失败。

成功 200 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `instrument` | object | `{symbol, name, kind}` |
| `provider` | string | 当前行情源名称 |
| `sourceState` | `current` / `cached` / `delayed` | `current` 表示行情是最新的；`cached` 表示同步失败、使用了缓存；`delayed` 表示缺少最近一个已完成交易日的数据 |
| `dataRevision` | int | 该代码的数据版本号，数据变化时递增 |
| `syncedAt` | string | 最近同步时间（ISO 8601，UTC） |
| `expectedSession` / `latestSession` / `targetSession` | string | 应有的最新交易日、实际最新交易日、被预测的交易日（YYYY-MM-DD） |
| `currency` | string | 固定为 `USD` |
| `bar` | object 或 null | 最后一根 K 线 |
| `quotes` | array | `{date, values: [open, high, low, close, volume, previous_close]}` |
| `forecast` | object 或 null | `amplitude`、`baseline`、`features`、`trainingRows`、`trainingStart`、`trainingEnd`、`estimators`、`trees` |
| `reason` | string 或 null | `forecast` 为 null 时的原因：`missing_sessions`（数据缺少交易日）或 `insufficient_history`（历史数据不足） |

- 失败：`invalid_symbol`、`symbol_not_found`；首次同步失败且没有缓存时返回行情源的错误码。

### forecast.refresh — `POST /api/refresh`

- 输入：同 `instruments.add`。
- 行为：强制同步后返回与 `forecast.get` 相同的结构；同步失败但有缓存时，返回缓存结果并把 `sourceState` 标为 `cached`。

### history.status — `GET /api/history/status`

- 成功 200：`{"state": "ready" | "building" | "missing" | "failed"}`。

### static — `GET /static/<path>`

- 根目录为 `stock-dashboard/app/static/`，路径越出该目录时返回 404。
- `history/backtest.json`、`quotes.json`、`models.json`、`manifest.json` 由回测流程生成。文件生成中返回 503 `history_building`。

## 上游依赖

| 调用方 | 外部接口 | 错误映射 |
| --- | --- | --- |
| `core/providers/yahoo.py` | `GET https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=2y&interval=1d` | 网络或 HTTP 失败 → `provider_unavailable`；数据无效 → `invalid_provider_data`；找不到 → `symbol_not_found` |
| `core/providers/alpaca.py` | `GET https://data.alpaca.markets/v2/stocks/bars`（SIP feed） | 401 → `invalid_api_keys`；403 → `api_access_denied`；其他失败 → `provider_unavailable` |

## 兼容性

前端 `app/static/js/dashboard.js` 与本服务一起发布，接口不单独做版本管理。修改字段时需同时修改前端、本文件和 `docs/api-interfaces.html`。
