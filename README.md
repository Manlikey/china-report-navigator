# China Report Navigator / 中国研报导航

让 Codex 和 Claude 不只给你一段泛泛的回答，而是带你走到中文研报、券商研报、国内券商观点和可复核证据面前。

China Report Navigator 是一个面向 Codex / Claude Code 的中文研报工作流 skill。它适合搜索、下载、索引和分析中国券商研报、A 股研报、港股研报、行业深度、公司点评、目标价、估值、盈利预测、财务指标和经营指标。它的目标不是“多搜几个网页”，也不是“下载一堆 PDF 就结束”，而是把一个真实研究问题转化成一套可以继续分析、复核和交付的研报资料包。

你最终拿到的不是一段聊天答案，而是一组更接近实际研究工作的产物：

- 哪些国内机构覆盖了这个公司或行业；
- 哪些报告给出了目标价、评级、估值倍数和盈利预测；
- 哪些报告包含营收、利润、毛利率、费用率、现金流、门店数、产能、销量等经营指标；
- 哪些报告可以直接下载，哪些需要打开详情页手动获取；
- 哪些证据可以继续写进 Word memo、投资备忘录、竞品分析或行业研究底稿。

## 你可以用这些词找到它

如果你在 Codex、Claude、skills finder 或 GitHub 里搜索这些需求，这个 skill 就是为这些场景准备的：

- 中文研报、券商研报、国内券商观点、研究报告下载、研报搜索、研报资料包
- A股研报、港股研报、中国公司研究、行业研究、市场研究、投资研究
- 目标价、评级、估值、盈利预测、财务指标、经营指标、现金流、毛利率
- 竞品分析、同行比较、可比公司、公司深度、行业深度、年报点评、一季报点评
- Chinese research reports, China broker research, sell-side reports, A-share research, HK stock research
- target price, valuation, profit forecast, financial metrics, operating metrics, competitor benchmarking
- PDF report download, research evidence pack, editable Word memo, investment memo, strategy memo

## 为什么需要它？

当你直接向通用大模型提问时，无论是 Codex、Claude，还是其他对话模型，它们往往更容易给出概括性答案，或者引用公开网页、英文材料、新闻摘要和二手信息。对于中国公司研究来说，真正有价值的材料常常藏在国内券商研报里：

- 国内券商对 A 股和港股公司的持续跟踪；
- 年报点评、一季报点评、深度报告和行业专题；
- 目标价、评级、估值方法和盈利预测；
- 经营指标、财务预测表、行业比较和分析师判断；
- 很多普通问答模型不会稳定呈现的中文机构观点。

这个 skill 的意义，是把这些国内研究机构的观点和数据带进 Codex / Claude 的工作流，让 AI 不再只“凭印象总结”，而是先构建一组可核查的中文研报证据。

## 它和普通搜索 / 普通 skill 有什么不同？

**1. 从研究目的出发，而不是从关键词出发**

普通搜索通常问：“搜什么词？”

这个 skill 会先问：“你到底想判断什么问题？”

例如，你不是只说“帮我搜宁德时代”，而是可以说：

```text
我想比较宁德时代、比亚迪、亿纬锂能、国轩高科在动力电池业务中的经营表现，
重点看收入增长、毛利率、产能利用率、海外业务、现金流、资本开支和券商估值判断。
```

skill 会围绕这个目的生成中文研报查询、同行列表、行业主题和指标线索。

**2. 专门适配中文券商研报的命名方式**

中文券商研报不是随便命名的。它们常见结构包括：

- `公司名 + 年报点评`
- `公司名 + 一季报点评`
- `公司名 + 深度报告`
- `行业词 + 行业深度`
- `行业词 + 行业专题`
- `主题词 + 经营分析 / 估值 / 盈利预测`

这个 skill 会按中文研报的真实搜索习惯组织查询，而不是只做通用网页搜索。

**3. 把国内券商观点带进国外大模型工作流**

Codex 和 Claude 很适合推理、写作、整理结构和生成代码，但它们默认不一定能稳定拿到国内券商研报里的细节。这个 skill 提供了一个连接层：先把中文研报标题、摘要、指标、观点和链接整理出来，再让模型进行分析。

换句话说，它不是替代大模型，而是帮大模型拿到更适合中国市场研究的材料。

**4. 参考材料有可信度分层**

在正式研究里，不同材料不能混在一起看。这个 skill 鼓励按可信度分层处理来源：

- **一级材料**：公司官网、公告、交易所、监管机构、年报、招股书、投资者关系材料、权威统计来源。
- **二级材料**：券商研报、行业深度、公司点评、分析师预测和估值观点。
- **三级材料**：新闻、媒体摘要、第三方报告聚合页、普通网页和论坛讨论。

这很重要：官方网站和公告适合确认事实；券商研报适合理解机构观点、估值框架和经营解释；普通网页更多用于补充线索。

很多通用 skill 会把材料混成一团，而这个 skill 明确要求把公司事实、券商观点和 agent 推断分开。

**5. 权限路径更简洁**

很多中文研报不是完全不能获取，而是入口分散、权限路径曲折、下载链接容易过期或被拦截。这个 skill 内置了 Robo/DataYes 激活路径，并支持用户用新的激活链接覆盖。

当 PDF 可以下载时，它会保存 PDF；当自动下载被 `403 Forbidden` 拦截时，它不会直接失败，而是保留详情页、标题、摘要、指标片段和可手动打开的链接，继续生成资料包。

**6. 输出直接面向工作结果**

默认输出不是一段“看起来很聪明”的总结，而是一套可以继续用的文件：

- CSV 指标矩阵；
- 研报覆盖清单；
- 目标价、评级、估值、盈利预测摘录；
- 财务和经营指标摘录；
- 证据索引；
- Markdown memo；
- 可编辑 Word memo。

这让你可以继续做深度分析、交给同事复核，或者作为正式报告的底稿。

## 适合谁用？

- 研究中国公司和行业的投资、战略、咨询、BD、产品和市场团队；
- 想比较 A 股 / 港股上市公司同行表现的人；
- 想研究非上市公司，并用上市可比公司建立参照系的人；
- 想从券商研报中抽取目标价、估值、盈利预测和经营指标的人；
- 想让 Codex / Claude 生成研究 memo，但不想只依赖模型记忆或普通网页搜索的人；
- 想把中文研报检索、下载、证据抽取和 memo 输出流程标准化的人。

## 示例：动力电池公司比较

你可以这样让 agent 使用它：

```text
使用 $china-report-navigator 帮我做一个中文研报资料包。
我的目标是比较宁德时代、比亚迪、亿纬锂能、国轩高科在动力电池业务中的经营表现，
重点看收入增长、毛利率、产能利用率、海外业务、现金流、资本开支、目标价、估值和盈利预测。
请优先使用公司公告和权威材料确认事实，再使用国内券商研报提取机构观点和指标，
最后生成 coverage matrix、financial metrics matrix 和 Word memo。
```

Claude Code 中可以这样调用：

```text
/china-report-navigator build a Chinese report pack for CATL, BYD, EVE Energy, and Gotion,
focusing on revenue growth, gross margin, capacity utilization, overseas business,
cash flow, capex, valuation, target prices, and profit forecasts.
```

## 快速开始

安装 PDF 文本抽取依赖：

```bash
python -m pip install -r requirements.txt
```

运行默认研究资料包流程：

```bash
python scripts/robo_report_helper.py research \
  --objective "动力电池公司经营对比，重点看收入增长、毛利率、产能利用率、海外业务、现金流和估值" \
  --companies "宁德时代,比亚迪,亿纬锂能,国轩高科" \
  --industry "动力电池,新能源车,储能,锂电池,电池材料" \
  --mode standard \
  --style memo \
  --out-dir reports/report_pack
```

如果内置激活链接过期，可以传入新的链接：

```bash
ROBO_ACTIVATION_URL="http://example/report/TOKEN" \
python scripts/robo_report_helper.py research \
  --objective "宁德时代 年报点评 目标价 估值 盈利预测" \
  --companies "宁德时代" \
  --industry "动力电池,储能,新能源车" \
  --out-dir reports/report_pack
```

## 输出文件

默认流程会生成：

- `download_manifest.json`: 下载和索引记录
- `report_pack_summary.md`: 资料包总览
- `research_memo.md`: memo Markdown 源文件
- `research_memo.docx`: 可编辑 Word memo
- `coverage_matrix.csv`: 研报覆盖矩阵
- `analyst_views.csv`: 目标价、评级、估值、盈利预测摘录
- `financial_metrics_matrix.csv`: 财务和经营指标摘录
- `manual_download_links.csv`: 手动打开链接表
- `manual_download_links.md`: 手动打开链接说明
- `evidence_index.md`: 证据索引
- `evidence_index.json`: 结构化证据索引

## 怎么问，效果更好？

建议从一个具体判断开始，而不是只给一个公司名：

```text
不太好：帮我搜宁德时代。

更好：帮我判断宁德时代相对比亚迪、亿纬锂能、国轩高科，
在收入增长、毛利率、产能利用率、海外业务、现金流和资本开支方面，
是否存在经营优势或风险，并提取国内券商的目标价、估值和盈利预测依据。
```

问题越具体，skill 越容易生成有用的查询、筛选逻辑和指标矩阵。

## 访问和合规边界

这个 skill 不会要求用户提供密码或长期凭证，也不用于绕过付费墙、验证码、登录要求或平台访问控制。

内置 Robo/DataYes 激活链接可能会过期。过期后，可以用 `ROBO_ACTIVATION_URL` 或 `--activation-url` 覆盖。

目标价、评级、估值倍数和盈利预测都必须被视为券商观点摘录，不是 agent 的投资建议。重要结论请回到研报标题、机构、日期、页码、片段和来源链接进行复核。

## English Summary

China Report Navigator is a Codex / Claude Code skill for Chinese sell-side research report workflows.

It helps an agent turn a research objective into a reusable report pack with Chinese broker views, source hierarchy, metric extraction, evidence files, and editable memo outputs.

What makes it different:

- It starts from the research objective, not just keywords.
- It is tuned for Chinese broker report titles, topics, and search patterns.
- It brings domestic Chinese sell-side views into Codex / Claude workflows.
- It separates official facts, broker opinions, and agent inference.
- It preserves lookup evidence even when automated PDF download is blocked.
- It outputs reusable CSV matrices, evidence files, and an editable Word memo.

Use in Codex:

```text
Use $china-report-navigator to build a Chinese research report pack for my objective...
```

Use in Claude Code:

```text
/china-report-navigator build a Chinese research report pack for my objective...
```
