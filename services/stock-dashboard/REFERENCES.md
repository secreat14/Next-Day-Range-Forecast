# stock-dashboard 外部来源

最后整理：2026-12-10（TASK-20261210-001）。下列网址来自项目代码和 README，本次**未联网核实**，已记入根 TODO.md。

| 名称 | 网址 | 机构域名 | 用途 | 登录或权限 | 适用版本 | 核对状态 |
| --- | --- | --- | --- | --- | --- | --- |
| Yahoo Finance chart 接口 | `https://query1.finance.yahoo.com/v8/finance/chart/{symbol}` | finance.yahoo.com | 默认日线来源 | 无需登录；没有官方公开文档 | v8 | 未核实 |
| Alpaca Market Data API（stock bars） | `https://data.alpaca.markets/v2/stocks/bars` | alpaca.markets | 可选日线来源（SIP feed） | Paper API Key ID 和 Secret | v2 | 未核实 |
| Alpaca Paper Trading 入门 | https://alpaca.markets/learn/start-paper-trading | alpaca.markets | 申请 Paper API key | 需要 Alpaca 账号 | — | 未核实 |
| Kaggle Huge Stock Market Dataset | https://www.kaggle.com/datasets/borismarjanovic/price-volume-data-for-all-us-stocks-etfs | kaggle.com | 回测数据（CC0，作者 Boris Marjanovic） | 下载需要 Kaggle 账号 | 仓库中的 6 个文件 | 未核实 |
