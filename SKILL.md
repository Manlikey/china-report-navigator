---
name: china-report-navigator
description: Find, retrieve, index, and analyze Chinese research reports, 中国券商研报, 国内券商观点, A-share/A股, Hong Kong stock/港股, China company and industry research, sell-side/broker reports, target prices, valuation, profit forecasts, financial metrics, operating metrics, competitor benchmarking, PDF report downloads, evidence packs, and editable Word research memos. Use when Codex or Claude needs purpose-driven Chinese queries, Robo/DataYes/萝卜投研 activation search, public/local report sources, source trust tiers, report coverage summaries, analyst view extraction, financial/operating evidence extraction, or market/investment/strategy research packs.
metadata:
  short-description: Search Chinese broker reports
---

# China Report Navigator / 中国研报导航

## Positioning / 定位

Use this skill as a research navigator that moves from a vague business or investment research goal to a usable report pack:

1. Clarify the research objective.
2. Generate Chinese search queries.
3. Search through the default Robo/DataYes activation route and public sources when available.
4. Select high-signal reports before download.
5. Download and validate PDFs.
6. Summarize report coverage by company, industry, source, and page count.
7. Extract target prices, valuation, profit forecasts, financial metrics, and operating evidence.
8. Produce an editable memo and reusable data files.
9. Separate company facts, sell-side views, and agent inference.

这个 skill 的默认目标不是“下载越多越好”，而是帮助用户快速得到一组可复用的研报资料包、指标矩阵和可编辑 Word memo。

Search and discovery keywords / 可搜索关键词:

- 中文研报, 券商研报, 国内券商观点, 研究报告下载, 研报下载, 研报搜索
- A股研报, 港股研报, 中国公司研究, 行业研究, 竞品分析, 可比公司
- 目标价, 评级, 估值, 盈利预测, 财务指标, 经营指标, 现金流, 毛利率
- Chinese research reports, China broker research, sell-side reports, A-share research, HK stock research
- target price, valuation, profit forecast, financial metrics, operating metrics, competitor benchmarking

## Access Rule / 权限规则

Never ask users for passwords or long-lived credentials. Do not bypass paywalls, captchas, login requirements, or platform access controls.

The public skill embeds a default Robo/DataYes activation URL in `scripts/robo_report_helper.py` so the default workflow is usable without extra setup. This link can expire; users can override it with `ROBO_ACTIVATION_URL` or `--activation-url`.

If a service returns an activation error, login requirement, captcha, or `403 Forbidden`, stop that provider, continue with available public/local sources where possible, and tell the user what failed.

If Robo/DataYes returns report metadata but blocks direct PDF download, keep the lookup evidence and write browser-openable links to `manual_download_links.csv` instead of treating the run as empty.

## Target Users / 典型用户

- Strategy, consulting, and market research analysts who need industry reports and competitor evidence.
- Corporate strategy, investment, BD, and product teams researching China market opportunities.
- Buy-side researchers, PE/VC teams, and industrial investors doing company or sector screening.
- Institutional sales, wealth management, or research support teams preparing report packs.
- Students, financial media, and independent researchers with legitimate report access.
- AI research-ops builders standardizing report search, selection, extraction, and citation workflows.

## Quick Start / 快速开始

Invocation:

- Codex: use `$china-report-navigator`.
- Claude Code: use `/china-report-navigator`.

For local command-line use outside Codex bundled runtimes, install the PDF extraction dependency if needed:

```bash
python -m pip install -r requirements.txt
```

Default end-to-end research pack:

```bash
python scripts/robo_report_helper.py research \
  --objective "动力电池公司经营对比，重点看收入增长、毛利率、产能利用率、海外业务、现金流和估值" \
  --companies "宁德时代,比亚迪,亿纬锂能,国轩高科" \
  --industry "动力电池,新能源车,储能,锂电池,电池材料" \
  --mode standard \
  --style memo \
  --out-dir reports/report_pack
```

This creates a default data pack:

- `download_manifest.json`
- `report_pack_summary.md`
- `research_memo.md`
- `research_memo.docx`
- `coverage_matrix.csv`
- `analyst_views.csv`
- `financial_metrics_matrix.csv`
- `manual_download_links.csv`
- `manual_download_links.md`
- `evidence_index.md`
- `evidence_index.json`

Generate only search queries when the user wants to inspect the search plan:

```bash
python scripts/robo_report_helper.py queries \
  --objective "动力电池公司经营对比，重点看收入增长、毛利率、产能利用率、海外业务、现金流和估值" \
  --companies "宁德时代,比亚迪,亿纬锂能,国轩高科" \
  --industry "动力电池,新能源车,储能,锂电池,电池材料"
```

Score candidate reports exported or collected from another portal:

```bash
python scripts/robo_report_helper.py score \
  --input candidates.json \
  --objective "China pharmacy retail competitor benchmarking and membership operations"
```

Retrieve reports through a specific activation/self-service link:

```bash
ROBO_ACTIVATION_URL="http://example/report/TOKEN" \
python scripts/robo_report_helper.py download \
  --input candidates.txt \
  --out-dir reports/source_reports \
  --manifest reports/source_reports/manifest.json
```

Extract purpose-matched evidence from existing PDFs:

```bash
python scripts/robo_report_helper.py extract \
  --pdf-dir reports/source_reports \
  --objective "药店经营洞察、会员运营、O2O、处方外流和竞品指标" \
  --profile pharmacy-operations \
  --out-md analysis_outputs/report_evidence.md \
  --out-json analysis_outputs/report_evidence.json
```

## Workflow / 工作流

### 1. Define the evidence profile / 定义证据画像

Infer the best profile from the objective:

- `pharmacy-operations`: chain pharmacy operations, store economics, revenue, margin, expense ratio, membership, O2O, prescription outflow, chronic disease, DTP.
- `member-operations`: CRM, repurchase, retention, private domain, user operations, health management, consultation.
- `industry-competition`: competitive landscape, market concentration, store network, expansion, same-store growth, profit model.
- `ai-healthcare-retail`: AI, digital pharmacy, IT systems, prescription review, medical consultation, operating efficiency.
- `silver-economy`: ageing population, chronic disease, elder healthcare demand, health management, home care, insurance/payment.
- `new-energy-operations`: battery, new-energy vehicle, energy storage, capacity, utilization, shipments, overseas business, gross margin, capex, cash flow, valuation.

If multiple profiles apply, use the closest base profile and add the user's specific terms through `--objective`.

For non-listed or low-disclosure target companies, first research the target's industry and listed comparable companies, then search the target company's name in sell-side reports. Mark missing direct financial metrics as gaps instead of forcing weak comparisons.

### 2. Generate Chinese queries / 生成中文关键词

Prefer Chinese terms because Chinese sell-side titles usually follow Chinese templates.

Useful query structures:

- Company: `公司名 + 年报点评 / 一季报点评 / 深度报告 / 经营分析`
- Industry: `行业词 + 行业深度 / 行业专题 / 年报总结`
- Topic: `处方外流 / 医保统筹 / O2O / 即时零售 / 会员运营 / 慢病管理 / DTP药房`
- Competitors: `老百姓 / 益丰药房 / 大参林 / 一心堂 / 健之佳 / 漱玉平民`

Keep queries short and non-duplicative. The agent may generate many candidates, but should only run the most relevant ones.

### 3. Search and collect candidates / 搜索并收集候选研报

Default behavior is to use the embedded Robo/DataYes activation route first. If the user or environment provides `ROBO_ACTIVATION_URL`, use that instead. Also use public PDFs and local PDFs when available.

Plain text format:

```text
8749801
https://robo.datayes.com/v2/report/...
老百姓 年报点评 华创证券 2025
```

JSON format:

```json
[
  {
    "id": "8749801",
    "title": "老百姓2025年报及2026年一季报点评",
    "institution": "华创证券",
    "date": "2026-05-15",
    "url": "https://..."
  }
]
```

### 4. Select before downloading / 先筛选再下载

Read `references/selection-rubric.md` when many results appear. Prefer reports with:

- direct objective fit,
- high metric density,
- reputable source,
- recent publication date,
- peer comparability,
- explanation of business mechanism.

For most business insight work, 6-12 strong reports are better than dozens of weak files.

### 5. Retrieve and package files / 获取并打包资料

Use `research` for the default workflow. It opens the activation page, generates/searches queries, expands keyword result lists into detail pages, parses returned links, downloads PDFs when permitted, validates PDF headers, extracts evidence, and builds the report pack. If direct PDF download is blocked, preserve the query-page title, abstract, analyst view snippets, financial/operating snippets, and manual download links.

Default mode is `standard`, which downloads up to 12 high-signal results. Use `quick` for 3-5, `deep` for up to 25, and `exhaustive` when the user explicitly wants breadth.

### 6. Extract purpose-matched evidence / 按目的抽取证据

Use `extract` after PDFs are available. The extractor scores pages and snippets using profile keywords and objective terms. Treat the output as an evidence index, then read key passages before writing important claims.

### 7. Generate memo outputs / 生成可编辑输出

Default style is `memo`, because it is easiest to share and edit in real project work. The script writes both Markdown and Word:

- `research_memo.md`: source memo.
- `research_memo.docx`: editable Word memo.

Other styles are available as output contracts: `brief`, `consulting`, and `investment`. Use them when the user explicitly asks for a quick brief, consulting-style report, or investment-style note. PDF is intentionally not a default output.

## Output Discipline / 输出规范

When producing a report, separate:

- official disclosure and company facts,
- sell-side interpretation,
- agent inference.

Target prices, ratings, valuation multiples, and earnings forecasts must be labeled as sell-side view excerpts, not agent investment advice. Always cite report filenames, institution/title/date when available, and page/snippet context.
