#!/usr/bin/env python3
"""Helpers for China sell-side report retrieval and purpose-matched extraction."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import textwrap
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, asdict
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Iterable


DEFAULT_ROBO_ACTIVATION_URL = "http://139.224.101.45/report/LBTYXAZCE93DB5CW"

MODE_LIMITS = {
    "quick": 5,
    "standard": 12,
    "deep": 25,
    "exhaustive": 0,
}

DEFAULT_PEERS = [
    "老百姓", "益丰药房", "大参林", "一心堂", "健之佳", "漱玉平民",
    "国大药房", "华润医药零售",
]


PROFILE_KEYWORDS = {
    "pharmacy-operations": [
        "收入", "营收", "利润", "毛利率", "净利率", "费用率", "经营现金流", "门店",
        "客流", "客单价", "坪效", "同店", "处方外流", "门诊统筹", "医保", "DTP",
        "O2O", "即时零售", "会员", "慢病", "健康管理", "药事服务", "库存", "周转",
    ],
    "member-operations": [
        "会员", "复购", "留存", "活跃", "私域", "CRM", "用户运营", "权益", "积分",
        "健康管理", "慢病", "咨询", "画像", "生命周期", "客单价", "转化",
    ],
    "industry-competition": [
        "竞争格局", "集中度", "市占率", "门店", "扩张", "并购", "加盟", "直营",
        "同店", "区域", "华南", "全国", "龙头", "老百姓", "益丰", "大参林",
        "一心堂", "健之佳", "漱玉平民",
    ],
    "ai-healthcare-retail": [
        "AI", "人工智能", "数字化", "IT", "系统", "处方审核", "智能问诊",
        "药事服务", "自动化", "数据中台", "推荐", "客服", "运营效率",
    ],
    "silver-economy": [
        "银发", "老龄", "老年", "慢病", "养老", "康养", "健康管理", "护理",
        "医疗服务", "消费", "长期护理", "适老", "保健", "处方药",
    ],
    "new-energy-operations": [
        "动力电池", "新能源车", "储能", "锂电池", "电池材料", "产能",
        "产能利用率", "装机量", "出货量", "海外", "海外业务", "毛利率",
        "净利率", "资本开支", "现金流", "收入", "利润", "碳酸锂",
        "宁德时代", "比亚迪", "亿纬锂能", "国轩高科",
    ],
}

GENERIC_REPORT_TYPES = [
    "年报点评", "一季报点评", "半年报点评", "三季报点评", "深度报告",
    "行业深度", "行业专题", "年报总结", "业绩点评", "经营分析",
]

DEFAULT_TOPIC_TERMS = [
    "医药零售", "连锁药房", "药店", "处方外流", "门诊统筹", "医保统筹",
    "O2O", "即时零售", "会员运营", "慢病管理", "DTP药房", "银发经济",
]

HIGH_QUALITY_INSTITUTIONS = [
    "中金", "中信", "华创", "中泰", "国泰君安", "招商", "华泰", "天风",
    "光大", "广发", "海通", "申万宏源", "国信", "兴业", "东方证券",
]


@dataclass
class QueryItem:
    query: str
    purpose: str
    reason: str


@dataclass
class Candidate:
    query: str
    title: str = ""
    url: str = ""
    institution: str = ""
    date: str = ""
    summary: str = ""
    score: int = 0
    reason: str = ""


def split_terms(value: str | None) -> list[str]:
    if not value:
        return []
    parts = re.split(r"[,，;；\n]+", value)
    return [p.strip() for p in parts if p.strip()]


def uniq(items: Iterable[str]) -> list[str]:
    seen = set()
    out = []
    for item in items:
        clean = re.sub(r"\s+", " ", item).strip()
        if clean and clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def infer_profile(objective: str, explicit: str | None = None) -> str:
    if explicit:
        return explicit
    objective_lower = objective.lower()
    hits: dict[str, int] = {}
    for profile, terms in PROFILE_KEYWORDS.items():
        hits[profile] = sum(1 for term in terms if term.lower() in objective_lower or term in objective)
    return max(hits.items(), key=lambda kv: kv[1])[0] if max(hits.values(), default=0) else "pharmacy-operations"


def generate_queries(args: argparse.Namespace) -> list[QueryItem]:
    objective = args.objective or ""
    profile = infer_profile(objective, args.profile)
    companies = split_terms(args.companies)
    industry_terms = split_terms(args.industry) or DEFAULT_TOPIC_TERMS
    objective_terms = [term for term in PROFILE_KEYWORDS[profile] if term in objective]
    if not objective_terms:
        objective_terms = PROFILE_KEYWORDS[profile][:8]

    queries: list[QueryItem] = []
    for company in companies:
        for report_type in ["年报点评", "一季报点评", "深度报告", "经营分析"]:
            queries.append(QueryItem(f"{company} {report_type}", "company", f"{company} operating report"))
        for topic in objective_terms[:6]:
            queries.append(QueryItem(f"{company} {topic}", "company-topic", f"{company} plus objective term"))

    for term in industry_terms:
        for report_type in ["行业深度", "行业专题", "年报总结"]:
            queries.append(QueryItem(f"{term} {report_type}", "industry", f"{term} industry report"))
        for topic in objective_terms[:4]:
            if topic not in term:
                queries.append(QueryItem(f"{term} {topic}", "industry-topic", f"{term} plus objective term"))

    if args.extra:
        for term in split_terms(args.extra):
            queries.append(QueryItem(term, "extra", "user supplied"))

    unique = []
    seen = set()
    for item in queries:
        if item.query not in seen:
            seen.add(item.query)
            unique.append(item)
        if len(unique) >= args.max_queries:
            break
    return unique


def load_candidates(path: Path) -> list[Candidate]:
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    if raw[0] in "[{":
        data = json.loads(raw)
        if isinstance(data, dict):
            data = data.get("candidates", [])
        candidates = []
        for row in data:
            if isinstance(row, str):
                candidates.append(Candidate(query=row))
            else:
                candidates.append(Candidate(
                    query=str(row.get("query") or row.get("id") or row.get("url") or ""),
                    title=str(row.get("title") or ""),
                    url=str(row.get("url") or ""),
                    institution=str(row.get("institution") or row.get("org") or ""),
                    date=str(row.get("date") or ""),
                    summary=str(row.get("summary") or ""),
                ))
        return [c for c in candidates if c.query or c.url]

    candidates = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        candidates.append(Candidate(query=line, url=line if line.startswith("http") else ""))
    return candidates


def score_candidate(candidate: Candidate, objective: str, profile: str) -> Candidate:
    text = " ".join([candidate.title, candidate.summary, candidate.institution, candidate.query, candidate.url])
    score = 0
    reasons = []
    objective_terms = split_objective_terms(objective)
    keyword_hits = [kw for kw in PROFILE_KEYWORDS.get(profile, []) if kw in text]
    objective_hits = [kw for kw in objective_terms if kw in text]
    institution_hits = [name for name in HIGH_QUALITY_INSTITUTIONS if name in text]

    score += min(30, 5 * len(objective_hits))
    score += min(25, 3 * len(keyword_hits))
    if institution_hits:
        score += 15
        reasons.append("reputable institution: " + ",".join(institution_hits[:2]))
    if any(t in text for t in GENERIC_REPORT_TYPES):
        score += 15
        reasons.append("high-value report type")
    if re.search(r"202[4-9]|203\d", text):
        score += 10
        reasons.append("recent date signal")
    if any(peer in text for peer in ["老百姓", "益丰", "大参林", "一心堂", "健之佳", "漱玉", "宁德", "比亚迪", "亿纬", "国轩"]):
        score += 5
        reasons.append("peer/company comparable")

    if objective_hits:
        reasons.append("objective hits: " + ",".join(objective_hits[:4]))
    if keyword_hits:
        reasons.append("profile hits: " + ",".join(keyword_hits[:4]))

    candidate.score = min(score, 100)
    candidate.reason = "; ".join(reasons)
    return candidate


def split_objective_terms(objective: str) -> list[str]:
    terms = re.split(r"[\s,，;；、。:：()（）]+", objective)
    return [t for t in terms if len(t) >= 2]


def make_opener() -> urllib.request.OpenerDirector:
    jar = CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def read_url(
    opener: urllib.request.OpenerDirector,
    url: str,
    timeout: int = 45,
    referer: str | None = None,
    accept: str = "*/*",
) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36",
            "Accept": accept,
            "Referer": referer or url,
        },
    )
    with opener.open(req, timeout=timeout) as resp:
        return resp.read()


def parse_download_links(response_html: str, base_url: str) -> list[str]:
    decoded = html.unescape(response_html)
    patterns = [
        r"openReport\(['\"]([^'\"]+)['\"]\)",
        r"href=['\"]([^'\"]*(?:download|\.pdf)[^'\"]*)['\"]",
        r"(https?://[^'\"\s<>]+(?:download|\.pdf)[^'\"\s<>]*)",
    ]
    links = []
    for pattern in patterns:
        links.extend(re.findall(pattern, decoded, flags=re.I))
    normalized = []
    for link in links:
        link = link.strip()
        if not link:
            continue
        normalized.append(urllib.parse.urljoin(base_url, link))
    return uniq(normalized)


def parse_detail_links(response_html: str, base_url: str) -> list[str]:
    decoded = html.unescape(response_html)
    links = re.findall(r"href=['\"]([^'\"]*/jx_detail\?[^'\"]+)['\"]", decoded, flags=re.I)
    return uniq(urllib.parse.urljoin(base_url, link.strip()) for link in links if link.strip())


def clean_html_text(value: str, limit: int = 0) -> str:
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit] if limit else value


def parse_report_title_meta(title: str) -> dict:
    title = clean_html_text(title)
    parts = [part.strip() for part in title.split("_") if part.strip()]
    institution = parts[1] if len(parts) >= 2 else ""
    date_match = re.search(r"(20\d{6}|20\d{2}[-./]\d{1,2}[-./]\d{1,2})", title)
    date = date_match.group(1) if date_match else ""
    return {
        "title": title,
        "institution": institution,
        "date": date,
    }


def parse_lookup_metadata(response_html: str) -> dict:
    decoded = html.unescape(response_html)
    item: dict[str, str] = {}
    id_match = re.search(r"\[编号\]：\s*([^<\r\n]+)", decoded)
    if id_match:
        item["report_id"] = clean_html_text(id_match.group(1))
    title_match = re.search(r"\[标题\]：\s*<strong><big>(.*?)</big></strong>", decoded, flags=re.S)
    if title_match:
        item.update(parse_report_title_meta(title_match.group(1)))
    summary_match = re.search(r"\[摘要\]：\s*<div>(.*?)</div>\s*</li>", decoded, flags=re.S)
    if summary_match:
        item["summary"] = clean_html_text(summary_match.group(1))
    message_match = re.search(r"系统提示：([^<]+)", decoded)
    if message_match:
        item["message"] = clean_html_text(message_match.group(1))
    remaining_match = re.search(r"总剩余数：\s*(\d+)\s*·\s*日剩余数：\s*(\d+)", decoded)
    if remaining_match:
        item["total_remaining"] = remaining_match.group(1)
        item["daily_remaining"] = remaining_match.group(2)
    return item


def safe_name(value: str, fallback: str) -> str:
    value = html.unescape(value or "").strip() or fallback
    value = re.sub(r"[\\/:*?\"<>|]+", "_", value)
    value = re.sub(r"\s+", "_", value)
    return value[:140].strip("._") or fallback


def filename_from_link(link: str, fallback: str) -> str:
    parsed = urllib.parse.urlparse(link)
    name = Path(urllib.parse.unquote(parsed.path)).name
    if not name or "." not in name:
        name = fallback
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    return safe_name(name, fallback)


def is_pdf(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return f.read(4) == b"%PDF"
    except OSError:
        return False


def download_reports(args: argparse.Namespace) -> dict:
    activation_url = args.activation_url or os.environ.get("ROBO_ACTIVATION_URL") or DEFAULT_ROBO_ACTIVATION_URL
    if not activation_url:
        raise SystemExit("Missing activation URL. Pass --activation-url or set ROBO_ACTIVATION_URL.")

    candidates = load_candidates(Path(args.input))
    profile = infer_profile(args.objective or "", args.profile)
    candidates = [score_candidate(c, args.objective or "", profile) for c in candidates]
    if args.min_score:
        candidates = [c for c in candidates if c.score >= args.min_score]
    candidates = sorted(candidates, key=lambda c: c.score, reverse=True)
    if args.limit:
        candidates = candidates[: args.limit]

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    opener = make_opener()
    base = "{uri.scheme}://{uri.netloc}".format(uri=urllib.parse.urlparse(activation_url))
    activation_html = read_url(opener, activation_url, referer=activation_url).decode("utf-8", errors="replace")
    if "到期时间" not in activation_html and "萝卜投研" not in activation_html:
        print("Warning: activation page did not look like the expected Robo self-service page.", file=sys.stderr)

    results = []
    seen_detail_urls: set[str] = set()
    results_per_query = max(1, int(getattr(args, "results_per_query", 3) or 1))

    def make_result_row(candidate: Candidate, lookup_url: str, parent_lookup_url: str = "") -> dict:
        row = {
            "candidate": asdict(candidate),
            "lookup_url": lookup_url,
            "lookup_metadata": {},
            "download_links": [],
            "files": [],
            "errors": [],
        }
        if parent_lookup_url:
            row["parent_lookup_url"] = parent_lookup_url
        return row

    def process_lookup_response(row: dict, response: str, referer_url: str) -> None:
        row["lookup_metadata"] = parse_lookup_metadata(response)
        if "激活链接错误" in response or ("系统提示" in response and "查询成功" not in response):
            row["errors"].append(clean_text(response))
        links = parse_download_links(response, base)
        row["download_links"] = links
        if not links:
            row["errors"].append("No download links parsed from lookup response.")
        for link_no, link in enumerate(links, 1):
            lookup_title = row.get("lookup_metadata", {}).get("title", "")
            candidate = Candidate(**row["candidate"])
            fallback = f"{len(results) + 1:02d}_{link_no:02d}_{safe_name(lookup_title or candidate.title or candidate.query, 'report')}.pdf"
            filename = filename_from_link(link, fallback)
            path = out_dir / filename
            payload = read_url(opener, link, referer=referer_url, accept="application/pdf,*/*")
            path.write_bytes(payload)
            row["files"].append({
                "path": str(path),
                "bytes": path.stat().st_size,
                "valid_pdf": is_pdf(path),
                "link": link,
            })

    for idx, candidate in enumerate(candidates, 1):
        query = candidate.url or candidate.query
        endpoint = urllib.parse.urljoin(base, "/jx_report")
        params = urllib.parse.urlencode({"type": args.query_type, "query": query})
        lookup_url = endpoint + "?" + params
        try:
            response = read_url(opener, lookup_url, referer=activation_url).decode("utf-8", errors="replace")
            detail_links = parse_detail_links(response, base)
            if detail_links:
                for detail_url in detail_links[:results_per_query]:
                    if detail_url in seen_detail_urls:
                        continue
                    seen_detail_urls.add(detail_url)
                    row = make_result_row(candidate, detail_url, parent_lookup_url=lookup_url)
                    try:
                        detail_response = read_url(opener, detail_url, referer=lookup_url).decode("utf-8", errors="replace")
                        process_lookup_response(row, detail_response, detail_url)
                    except (urllib.error.URLError, TimeoutError, OSError) as exc:
                        row["errors"].append(str(exc))
                    results.append(row)
                continue
            row = make_result_row(candidate, lookup_url)
            process_lookup_response(row, response, lookup_url)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            row = make_result_row(candidate, lookup_url)
            row["errors"].append(str(exc))
        results.append(row)

    manifest = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "objective": args.objective or "",
        "profile": profile,
        "activation_host": urllib.parse.urlparse(activation_url).netloc,
        "activation_source": "argument" if args.activation_url else ("environment" if os.environ.get("ROBO_ACTIVATION_URL") else "embedded_default"),
        "results": results,
    }
    if args.manifest:
        Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
        Path(args.manifest).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def clean_text(value: str) -> str:
    return clean_html_text(value, limit=300)


def extract_pdf_pages(path: Path) -> list[dict]:
    try:
        from pypdf import PdfReader  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on runtime package set
        raise SystemExit("pypdf is required for extraction. Use the Codex bundled Python runtime.") from exc

    reader = PdfReader(str(path))
    pages = []
    for i, page in enumerate(reader.pages, 1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages.append({"page": i, "text": text})
    return pages


def score_page(text: str, terms: list[str]) -> int:
    return sum(text.count(term) for term in terms if term)


def snippets_for_page(text: str, terms: list[str], max_snippets: int) -> list[str]:
    compact = re.sub(r"\s+", " ", text)
    snippets = []
    for term in terms:
        if not term:
            continue
        for match in re.finditer(re.escape(term), compact):
            start = max(0, match.start() - 90)
            end = min(len(compact), match.end() + 160)
            snippet = compact[start:end].strip()
            if snippet and snippet not in snippets:
                snippets.append(snippet)
            if len(snippets) >= max_snippets:
                return snippets
    return snippets


def extract_evidence(args: argparse.Namespace) -> dict:
    profile = infer_profile(args.objective or "", args.profile)
    terms = uniq(PROFILE_KEYWORDS.get(profile, []) + split_objective_terms(args.objective or ""))
    pdfs = sorted(Path(args.pdf_dir).glob("*.pdf"))
    evidence = []
    for pdf in pdfs:
        if not is_pdf(pdf):
            continue
        pages = extract_pdf_pages(pdf)
        ranked = []
        for page in pages:
            score = score_page(page["text"], terms)
            if score:
                ranked.append((score, page))
        ranked.sort(key=lambda item: item[0], reverse=True)
        file_item = {
            "file": str(pdf),
            "profile": profile,
            "top_pages": [],
        }
        for score, page in ranked[: args.pages_per_pdf]:
            file_item["top_pages"].append({
                "page": page["page"],
                "score": score,
                "snippets": snippets_for_page(page["text"], terms, args.snippets_per_page),
            })
        evidence.append(file_item)

    output = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "objective": args.objective or "",
        "profile": profile,
        "terms": terms,
        "evidence": evidence,
    }
    if args.out_json:
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.out_md:
        Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_md).write_text(render_markdown_evidence(output), encoding="utf-8")
    return output


def render_markdown_evidence(output: dict) -> str:
    lines = [
        "# Report Evidence Index",
        "",
        f"- Objective: {output['objective']}",
        f"- Profile: {output['profile']}",
        f"- Generated: {output['generated_at']}",
        "",
    ]
    for item in output["evidence"]:
        lines.extend([f"## {Path(item['file']).name}", ""])
        if not item["top_pages"]:
            lines.extend(["No profile-matched pages found.", ""])
            continue
        for page in item["top_pages"]:
            lines.append(f"### Page {page['page']} (score {page['score']})")
            for snippet in page["snippets"]:
                lines.append(f"- {snippet}")
            lines.append("")
    return "\n".join(lines)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pdf_page_count(path: Path) -> int | None:
    try:
        from pypdf import PdfReader  # type: ignore
        return len(PdfReader(str(path)).pages)
    except Exception:
        return None


def pypdf_available() -> bool:
    try:
        import pypdf  # type: ignore  # noqa: F401
        return True
    except Exception:
        return False


def infer_report_type(text: str) -> str:
    hits = [kind for kind in GENERIC_REPORT_TYPES if kind in text]
    if "行业" in text and not hits:
        hits.append("行业研究")
    if "公司研究" in text and not hits:
        hits.append("公司研究")
    return "、".join(uniq(hits)) or "未识别"


def find_terms(text: str, terms: Iterable[str]) -> list[str]:
    return [term for term in uniq(terms) if term and term in text]


def flatten_manifest_files(manifest: dict | None, pdf_dir: Path | None = None) -> list[dict]:
    rows: list[dict] = []
    if manifest:
        for result in manifest.get("results", []):
            candidate = result.get("candidate", {}) or {}
            lookup = result.get("lookup_metadata", {}) or {}
            links = result.get("download_links", []) or []
            base_row = {
                "title": lookup.get("title") or candidate.get("title") or candidate.get("query") or "",
                "institution": lookup.get("institution") or candidate.get("institution", ""),
                "date": lookup.get("date") or candidate.get("date", ""),
                "query": candidate.get("query", ""),
                "lookup_url": result.get("lookup_url", ""),
                "lookup_summary": lookup.get("summary", ""),
                "lookup_message": lookup.get("message", ""),
                "provider": "robo_activation",
            }
            for file_info in result.get("files", []):
                path = Path(file_info.get("path", ""))
                rows.append({
                    "path": str(path),
                    **base_row,
                    "source_url": file_info.get("link", ""),
                    "access_mode": "embedded_activation",
                    "valid_pdf": file_info.get("valid_pdf", False),
                    "bytes": file_info.get("bytes", 0),
                })
            if not result.get("files") and (links or lookup):
                rows.append({
                    "path": "",
                    **base_row,
                    "source_url": links[0] if links else "",
                    "access_mode": "lookup_only",
                    "valid_pdf": False,
                    "bytes": 0,
                })
    if not rows and pdf_dir:
        for path in sorted(pdf_dir.glob("*.pdf")):
            rows.append({
                "path": str(path),
                "title": path.stem,
                "institution": "",
                "date": "",
                "query": "",
                "source_url": "",
                "provider": "local_pdf",
                "access_mode": "existing_file",
                "valid_pdf": is_pdf(path),
                "bytes": path.stat().st_size,
            })
    return rows


def flatten_manifest_links(manifest: dict | None) -> list[dict]:
    if not manifest:
        return []
    rows = []
    for result in manifest.get("results", []):
        candidate = result.get("candidate", {}) or {}
        lookup = result.get("lookup_metadata", {}) or {}
        links = result.get("download_links", []) or []
        if not links:
            links = [""]
        for link in links:
            rows.append({
                "report_name": lookup.get("title") or candidate.get("title") or candidate.get("query") or "",
                "institution": lookup.get("institution") or candidate.get("institution", ""),
                "date": lookup.get("date") or candidate.get("date", ""),
                "query": candidate.get("query", ""),
                "lookup_url": result.get("lookup_url", ""),
                "download_url": link,
                "errors": " | ".join(result.get("errors", []) or []),
                "note": "Open lookup_url in a browser and click 查看/下载 if automated PDF download is blocked by 403.",
            })
    return rows


def render_manual_links(rows: list[dict]) -> str:
    lines = [
        "# Manual Download Links",
        "",
        "Use these links when automated PDF download is blocked. Open the detail page first and click 查看/下载 in the browser.",
        "",
    ]
    if not rows:
        lines.append("No manual links were collected.")
        return "\n".join(lines)
    for idx, row in enumerate(rows, 1):
        lines.extend([
            f"## {idx}. {row.get('report_name', '')}",
            "",
            f"- Institution: {row.get('institution', '')}",
            f"- Date: {row.get('date', '')}",
            f"- Query: {row.get('query', '')}",
            f"- Detail page: {row.get('lookup_url', '')}",
            f"- Direct link: {row.get('download_url', '')}",
            f"- Errors: {row.get('errors', '')}",
            "",
        ])
    return "\n".join(lines)


def load_json_file(path: str | None) -> dict | None:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def safe_csv_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "、".join(str(item) for item in value if item)
    return str(value)


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: safe_csv_value(row.get(name, "")) for name in fieldnames})


def iter_pdf_pages(path: Path) -> list[dict]:
    if not is_pdf(path):
        return []
    try:
        return extract_pdf_pages(path)
    except SystemExit:
        return []


def compact_snippet(text: str, start: int, end: int) -> str:
    start = max(0, start - 80)
    end = min(len(text), end + 180)
    return re.sub(r"\s+", " ", text[start:end]).strip()


def extract_matches_from_pdf(path: Path, patterns: list[tuple[str, str]]) -> list[dict]:
    matches = []
    for page in iter_pdf_pages(path):
        text = re.sub(r"\s+", " ", page.get("text", ""))
        for field, pattern in patterns:
            for match in re.finditer(pattern, text, flags=re.I):
                matches.append({
                    "field": field,
                    "value": match.group(0).strip(),
                    "page": page.get("page", ""),
                    "evidence": compact_snippet(text, match.start(), match.end()),
                })
                if len(matches) >= 40:
                    return matches
    return matches


def extract_matches_from_text(text: str, patterns: list[tuple[str, str]]) -> list[dict]:
    matches = []
    text = re.sub(r"\s+", " ", text or "")
    if not text:
        return matches
    for field, pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.I):
            matches.append({
                "field": field,
                "value": match.group(0).strip(),
                "page": "",
                "evidence": compact_snippet(text, match.start(), match.end()),
            })
            if len(matches) >= 40:
                return matches
    return matches


ANALYST_VIEW_PATTERNS = [
    ("rating", r"(?:维持|给予|首次覆盖|上调|下调)[^。；;]{0,50}(?:买入|增持|推荐|优于大市|跑赢行业|持有|中性|卖出)"),
    ("target_price", r"(?:目标价|目标价格)[^。；;]{0,40}\d+(?:\.\d+)?\s*元"),
    ("valuation", r"(?:\d+(?:\.\d+)?\s*(?:x|X|倍)\s*(?:PE|P/E|PB|P/B|EV/EBITDA)|(?:PE|P/E|PB|P/B|EV/EBITDA)[^。；;]{0,30}\d+(?:\.\d+)?\s*(?:x|X|倍))"),
    ("profit_forecast", r"(?:归母净利润|净利润|EPS|每股收益)[^。；;]{0,90}(?:\d+(?:\.\d+)?[\/、]\d+(?:\.\d+)?[\/、]\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:亿元|元))"),
]

FINANCIAL_METRIC_PATTERNS = [
    ("revenue", r"(?:营收|收入)[^。；;]{0,80}\d+(?:\.\d+)?\s*亿元"),
    ("net_profit", r"(?:归母净利润|扣非净利润|净利润)[^。；;]{0,80}\d+(?:\.\d+)?\s*亿元"),
    ("gross_margin", r"毛利率[^。；;]{0,50}\d+(?:\.\d+)?\s*%"),
    ("net_margin", r"净利率[^。；;]{0,50}\d+(?:\.\d+)?\s*%"),
    ("sales_expense_ratio", r"销售费用率[^。；;]{0,50}\d+(?:\.\d+)?\s*%"),
    ("admin_expense_ratio", r"管理费用率[^。；;]{0,50}\d+(?:\.\d+)?\s*%"),
    ("operating_cash_flow", r"经营(?:性)?(?:活动)?现金流[^。；;]{0,80}\d+(?:\.\d+)?\s*亿元"),
    ("store_count", r"门店[^。；;]{0,80}\d{2,6}\s*家"),
]


def build_pack(args: argparse.Namespace) -> dict:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_dir = Path(args.pdf_dir) if args.pdf_dir else None
    manifest = load_json_file(args.manifest)
    evidence = load_json_file(args.evidence_json)
    companies = uniq(split_terms(args.companies) + DEFAULT_PEERS)
    industries = uniq(split_terms(args.industry) + DEFAULT_TOPIC_TERMS)
    report_rows = flatten_manifest_files(manifest, pdf_dir)
    manual_link_rows = flatten_manifest_links(manifest)
    warnings = []
    if any(row.get("path") for row in report_rows) and not pypdf_available():
        warnings.append("pypdf is not installed; PDF page counts, analyst views, and financial metrics may be empty. Run: python -m pip install -r requirements.txt")

    coverage_rows = []
    analyst_rows = []
    metric_rows = []
    summary_reports = []
    for row in report_rows:
        path = Path(row["path"]) if row.get("path") else None
        path_stem = path.stem if path else ""
        lookup_summary = row.get("lookup_summary", "")
        title_blob = " ".join([row.get("title", ""), path_stem, row.get("query", ""), lookup_summary])
        company_hits = find_terms(title_blob, companies)
        industry_hits = find_terms(title_blob, industries)
        page_count = pdf_page_count(path) if path and path.exists() and is_pdf(path) else None
        sha = file_sha256(path) if path and path.exists() and is_pdf(path) else ""
        coverage = {
            "local_file": str(path) if path else "",
            "report_name": row.get("title") or path_stem or row.get("query", ""),
            "institution": row.get("institution", ""),
            "date": row.get("date", ""),
            "page_count": page_count or "",
            "covered_companies": company_hits,
            "covered_industries": industry_hits,
            "report_type": infer_report_type(title_blob),
            "provider": row.get("provider", ""),
            "access_mode": row.get("access_mode", ""),
            "source_url": row.get("source_url", ""),
            "valid_pdf": row.get("valid_pdf", False),
            "sha256": sha,
        }
        coverage_rows.append(coverage)
        summary_reports.append(coverage)

        analyst_matches = extract_matches_from_pdf(path, ANALYST_VIEW_PATTERNS) if path else []
        analyst_matches.extend(extract_matches_from_text(lookup_summary, ANALYST_VIEW_PATTERNS))
        for match in analyst_matches:
            analyst_rows.append({
                "company": "、".join(company_hits),
                "report_name": coverage["report_name"],
                "institution": coverage["institution"],
                "date": coverage["date"],
                "field": match["field"],
                "value": match["value"],
                "page": match["page"],
                "source_file": str(path) if path else row.get("source_url", ""),
                "evidence": match["evidence"],
                "note": "券商观点摘录，不是 Codex 投资建议",
            })
        metric_matches = extract_matches_from_pdf(path, FINANCIAL_METRIC_PATTERNS) if path else []
        metric_matches.extend(extract_matches_from_text(lookup_summary, FINANCIAL_METRIC_PATTERNS))
        for match in metric_matches:
            metric_rows.append({
                "company": "、".join(company_hits),
                "report_name": coverage["report_name"],
                "institution": coverage["institution"],
                "date": coverage["date"],
                "metric": match["field"],
                "value": match["value"],
                "page": match["page"],
                "source_file": str(path) if path else row.get("source_url", ""),
                "evidence": match["evidence"],
                "source_type": "券商研报摘录" if path else "查询页摘要摘录",
            })

    write_csv(out_dir / "coverage_matrix.csv", coverage_rows, [
        "local_file", "report_name", "institution", "date", "page_count",
        "covered_companies", "covered_industries", "report_type", "provider",
        "access_mode", "source_url", "valid_pdf", "sha256",
    ])
    write_csv(out_dir / "analyst_views.csv", analyst_rows, [
        "company", "report_name", "institution", "date", "field", "value",
        "page", "source_file", "evidence", "note",
    ])
    write_csv(out_dir / "financial_metrics_matrix.csv", metric_rows, [
        "company", "report_name", "institution", "date", "metric", "value",
        "page", "source_file", "evidence", "source_type",
    ])
    write_csv(out_dir / "manual_download_links.csv", manual_link_rows, [
        "report_name", "institution", "date", "query", "lookup_url",
        "download_url", "errors", "note",
    ])
    (out_dir / "manual_download_links.md").write_text(render_manual_links(manual_link_rows), encoding="utf-8")

    summary_md = render_pack_summary(args.objective, args.mode, summary_reports, analyst_rows, metric_rows, evidence, warnings)
    (out_dir / "report_pack_summary.md").write_text(summary_md, encoding="utf-8")
    memo_md = render_research_memo(args.objective, summary_reports, analyst_rows, metric_rows, evidence)
    (out_dir / "research_memo.md").write_text(memo_md, encoding="utf-8")
    write_docx(out_dir / "research_memo.docx", memo_md)

    return {
        "out_dir": str(out_dir),
        "reports": len(summary_reports),
        "analyst_view_rows": len(analyst_rows),
        "financial_metric_rows": len(metric_rows),
        "warnings": warnings,
        "files": {
            "report_pack_summary": str(out_dir / "report_pack_summary.md"),
            "research_memo_docx": str(out_dir / "research_memo.docx"),
            "coverage_matrix": str(out_dir / "coverage_matrix.csv"),
            "analyst_views": str(out_dir / "analyst_views.csv"),
            "financial_metrics_matrix": str(out_dir / "financial_metrics_matrix.csv"),
            "manual_download_links": str(out_dir / "manual_download_links.csv"),
            "manual_download_links_md": str(out_dir / "manual_download_links.md"),
        },
    }


def render_pack_summary(objective: str, mode: str, reports: list[dict], analyst_rows: list[dict], metric_rows: list[dict], evidence: dict | None, warnings: list[str] | None = None) -> str:
    covered_companies = sorted({company for report in reports for company in report.get("covered_companies", [])})
    covered_industries = sorted({term for report in reports for term in report.get("covered_industries", [])})
    lines = [
        "# Report Pack Summary",
        "",
        f"- Objective: {objective}",
        f"- Mode: {mode}",
        f"- Reports downloaded/indexed: {len(reports)}",
        f"- Analyst view rows: {len(analyst_rows)}",
        f"- Financial metric rows: {len(metric_rows)}",
        f"- Covered companies: {'、'.join(covered_companies) if covered_companies else '未识别'}",
        f"- Covered industries/topics: {'、'.join(covered_industries) if covered_industries else '未识别'}",
        "",
        "## Downloaded / Indexed Reports",
        "",
        "| # | Report | Institution | Date | Pages | Companies | Industries | Provider | Access |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for idx, report in enumerate(reports, 1):
        lines.append(
            f"| {idx} | {report.get('report_name', '')} | {report.get('institution', '')} | "
            f"{report.get('date', '')} | {report.get('page_count', '')} | "
            f"{'、'.join(report.get('covered_companies', []))} | "
            f"{'、'.join(report.get('covered_industries', []))} | {report.get('provider', '')} | "
            f"{report.get('access_mode', '')} |"
        )
    lines.extend([
        "",
        "## Output Files",
        "",
        "- `coverage_matrix.csv`: downloaded report coverage by company, industry, type, page count, provider, and source URL.",
        "- `analyst_views.csv`: broker ratings, target prices, valuation methods, and profit forecast snippets.",
        "- `financial_metrics_matrix.csv`: revenue, profit, margin, expense ratio, cash flow, and store-count snippets.",
        "- `manual_download_links.csv` / `manual_download_links.md`: browser-openable detail pages and report links when automated PDF download is blocked.",
        "- `evidence_index.md` / `evidence_index.json`: purpose-matched page and snippet evidence when extraction is enabled.",
        "- `research_memo.docx`: editable Word memo generated from this pack.",
        "",
        "## Boundary",
        "",
        "Target price, rating, valuation, and profit forecast rows are sell-side view excerpts, not Codex investment advice.",
    ])
    if evidence:
        lines.extend(["", f"Evidence index PDFs: {len(evidence.get('evidence', []))}"])
    if warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in warnings)
    return "\n".join(lines)


def render_research_memo(objective: str, reports: list[dict], analyst_rows: list[dict], metric_rows: list[dict], evidence: dict | None) -> str:
    company_gaps = []
    if any(term in objective for term in ["非上市", "未上市", "可比公司"]) and not reports:
        company_gaps.append("目标公司如为非上市或资料稀疏主体，应优先使用行业研报、上市可比公司、官网资料和目标公司名称检索结果补证据。")
    lines = [
        "# Research Memo",
        "",
        "## 研究目的",
        "",
        objective,
        "",
        "## 资料覆盖情况",
        "",
        f"本次资料包共整理 {len(reports)} 份研报/PDF，抽取 {len(analyst_rows)} 条券商观点线索和 {len(metric_rows)} 条财务/经营指标线索。",
        "",
        "## 研报清单",
        "",
        "| Report | Institution | Date | Pages | Companies |",
        "|---|---|---|---|---|",
    ]
    for report in reports:
        lines.append(
            f"| {report.get('report_name', '')} | {report.get('institution', '')} | "
            f"{report.get('date', '')} | {report.get('page_count', '')} | "
            f"{'、'.join(report.get('covered_companies', []))} |"
        )
    lines.extend([
        "",
        "## 目标价、估值与盈利预测摘录",
        "",
        "以下内容为券商观点摘录，不是 Codex 投资建议。",
        "",
    ])
    for row in analyst_rows[:20]:
        lines.append(f"- {row.get('company') or '未识别公司'} / {row.get('field')}: {row.get('value')}（{Path(row.get('source_file', '')).name} p.{row.get('page')}）")
    if not analyst_rows:
        lines.append("- 未从当前 PDF 中自动抽取到目标价、评级、估值或盈利预测线索。")
    lines.extend([
        "",
        "## 财务与经营指标摘录",
        "",
    ])
    for row in metric_rows[:30]:
        lines.append(f"- {row.get('company') or '未识别公司'} / {row.get('metric')}: {row.get('value')}（{Path(row.get('source_file', '')).name} p.{row.get('page')}）")
    if not metric_rows:
        lines.append("- 未从当前 PDF 中自动抽取到财务或经营指标线索。")
    lines.extend([
        "",
        "## 初步判断",
        "",
        "- 对非上市目标公司，先用行业机制和上市可比公司的公开经营指标建立参照系，再补目标公司名称检索、官网、媒体和访谈资料。",
        "- 对上市同行，优先比较门店数、直营/加盟、同店/坪效、毛利率、费用率、O2O、医保/处方外流、库存周转和经营现金流。",
        "",
        "## 缺口与下一步",
        "",
    ])
    if company_gaps:
        lines.extend(f"- {gap}" for gap in company_gaps)
    else:
        lines.append("- 检查 `coverage_matrix.csv` 中未覆盖公司和行业，再决定是否追加搜索。")
    if evidence:
        lines.append("- 使用 `evidence_index.md` 复核关键页码和证据片段，再写正式结论。")
    return "\n".join(lines)


def write_docx(path: Path, markdown_text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = []
    for line in markdown_text.splitlines():
        if line.startswith("# "):
            body.append(word_paragraph(line[2:].strip(), "Heading1"))
        elif line.startswith("## "):
            body.append(word_paragraph(line[3:].strip(), "Heading2"))
        elif line.startswith("- "):
            body.append(word_paragraph("• " + line[2:].strip()))
        elif line.startswith("|"):
            body.append(word_paragraph(line.strip()))
        elif not line.strip():
            body.append("<w:p/>")
        else:
            body.append(word_paragraph(line.strip()))
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        + "".join(body)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>'
        + "</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as docx:
        docx.writestr("[Content_Types].xml", DOCX_CONTENT_TYPES)
        docx.writestr("_rels/.rels", DOCX_RELS)
        docx.writestr("word/document.xml", document_xml)


def word_paragraph(text: str, style: str | None = None) -> str:
    style_xml = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    escaped = html.escape(text, quote=False)
    return f"<w:p>{style_xml}<w:r><w:t>{escaped}</w:t></w:r></w:p>"


DOCX_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

DOCX_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def cmd_queries(args: argparse.Namespace) -> None:
    queries = generate_queries(args)
    if args.format == "json":
        print(json.dumps([asdict(q) for q in queries], ensure_ascii=False, indent=2))
    else:
        for item in queries:
            print(item.query)


def cmd_score(args: argparse.Namespace) -> None:
    profile = infer_profile(args.objective or "", args.profile)
    candidates = [score_candidate(c, args.objective or "", profile) for c in load_candidates(Path(args.input))]
    candidates.sort(key=lambda c: c.score, reverse=True)
    payload = [asdict(c) for c in candidates]
    if args.output:
        Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def cmd_download(args: argparse.Namespace) -> None:
    manifest = download_reports(args)
    print(json.dumps({
        "results": len(manifest["results"]),
        "downloaded_files": sum(len(r["files"]) for r in manifest["results"]),
        "valid_pdfs": sum(1 for r in manifest["results"] for f in r["files"] if f["valid_pdf"]),
        "manifest": args.manifest,
    }, ensure_ascii=False, indent=2))


def cmd_extract(args: argparse.Namespace) -> None:
    output = extract_evidence(args)
    print(json.dumps({
        "pdfs": len(output["evidence"]),
        "profile": output["profile"],
        "out_json": args.out_json,
        "out_md": args.out_md,
    }, ensure_ascii=False, indent=2))


def objective_default_companies(objective: str, supplied: str) -> str:
    if supplied:
        return supplied
    if any(term in objective for term in ["药店", "药房", "医药零售", "连锁药"]):
        return ",".join(DEFAULT_PEERS)
    return ""


def cmd_pack(args: argparse.Namespace) -> None:
    result = build_pack(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_research(args: argparse.Namespace) -> None:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    source_dir = out_dir / "source_reports"
    source_dir.mkdir(parents=True, exist_ok=True)

    companies = objective_default_companies(args.objective, args.companies)
    query_args = argparse.Namespace(
        objective=args.objective,
        companies=companies,
        industry=args.industry,
        extra=args.extra,
        profile=args.profile,
        max_queries=args.max_queries,
    )
    queries = generate_queries(query_args)
    (out_dir / "search_queries.txt").write_text("\n".join(item.query for item in queries), encoding="utf-8")
    (out_dir / "search_queries.json").write_text(
        json.dumps([asdict(item) for item in queries], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    candidates = [
        {
            "query": item.query,
            "title": item.query,
            "summary": item.reason,
            "institution": "",
            "date": "",
            "provider": "robo_activation_query",
        }
        for item in queries
    ]
    candidate_path = out_dir / "candidate_queries.json"
    candidate_path.write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")

    limit = args.limit if args.limit is not None else MODE_LIMITS[args.mode]
    manifest_path = out_dir / "download_manifest.json"
    download_args = argparse.Namespace(
        input=str(candidate_path),
        activation_url=args.activation_url,
        objective=args.objective,
        profile=args.profile,
        query_type=args.query_type,
        out_dir=str(source_dir),
        manifest=str(manifest_path),
        limit=limit,
        min_score=args.min_score,
        results_per_query=args.results_per_query,
    )
    manifest = download_reports(download_args)

    evidence_json = out_dir / "evidence_index.json"
    evidence_md = out_dir / "evidence_index.md"
    extract_args = argparse.Namespace(
        pdf_dir=str(source_dir),
        objective=args.objective,
        profile=args.profile,
        pages_per_pdf=args.pages_per_pdf,
        snippets_per_page=args.snippets_per_page,
        out_json=str(evidence_json),
        out_md=str(evidence_md),
    )
    evidence = extract_evidence(extract_args)

    pack_args = argparse.Namespace(
        out_dir=str(out_dir),
        pdf_dir=str(source_dir),
        manifest=str(manifest_path),
        evidence_json=str(evidence_json),
        objective=args.objective,
        mode=args.mode,
        companies=companies,
        industry=args.industry,
        style=args.style,
        deliverable=args.deliverable,
    )
    pack = build_pack(pack_args)
    print(json.dumps({
        "mode": args.mode,
        "queries": len(queries),
        "downloaded_files": sum(len(r["files"]) for r in manifest["results"]),
        "valid_pdfs": sum(1 for r in manifest["results"] for f in r["files"] if f["valid_pdf"]),
        "evidence_pdfs": len(evidence["evidence"]),
        "out_dir": str(out_dir),
        "pack": pack["files"],
    }, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Purpose-driven helpers for Chinese sell-side report retrieval.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(
            """\
            Typical flow:
              queries  -> search in Robo/DataYes -> save IDs/URLs
              score    -> rank candidate result exports
              download -> use activation bridge to fetch PDFs
              extract  -> build an evidence index matched to the objective
              research -> default end-to-end report pack workflow
            """
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    q = sub.add_parser("queries", help="Generate deduplicated Chinese search queries.")
    q.add_argument("--objective", required=True)
    q.add_argument("--companies", default="")
    q.add_argument("--industry", default="")
    q.add_argument("--extra", default="")
    q.add_argument("--profile", choices=sorted(PROFILE_KEYWORDS), default=None)
    q.add_argument("--max-queries", type=int, default=60)
    q.add_argument("--format", choices=["text", "json"], default="text")
    q.set_defaults(func=cmd_queries)

    s = sub.add_parser("score", help="Score candidate report results from text or JSON.")
    s.add_argument("--input", required=True)
    s.add_argument("--objective", required=True)
    s.add_argument("--profile", choices=sorted(PROFILE_KEYWORDS), default=None)
    s.add_argument("--output")
    s.set_defaults(func=cmd_score)

    d = sub.add_parser("download", help="Download candidate reports through the activation bridge.")
    d.add_argument("--input", required=True)
    d.add_argument("--activation-url")
    d.add_argument("--objective", default="")
    d.add_argument("--profile", choices=sorted(PROFILE_KEYWORDS), default=None)
    d.add_argument("--query-type", default="search")
    d.add_argument("--out-dir", required=True)
    d.add_argument("--manifest")
    d.add_argument("--limit", type=int, default=0)
    d.add_argument("--min-score", type=int, default=0)
    d.add_argument("--results-per-query", type=int, default=3)
    d.set_defaults(func=cmd_download)

    e = sub.add_parser("extract", help="Extract purpose-matched evidence from downloaded PDFs.")
    e.add_argument("--pdf-dir", required=True)
    e.add_argument("--objective", required=True)
    e.add_argument("--profile", choices=sorted(PROFILE_KEYWORDS), default=None)
    e.add_argument("--pages-per-pdf", type=int, default=8)
    e.add_argument("--snippets-per-page", type=int, default=4)
    e.add_argument("--out-json")
    e.add_argument("--out-md")
    e.set_defaults(func=cmd_extract)

    p = sub.add_parser("pack", help="Build report-pack outputs from PDFs, manifest, and evidence.")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--pdf-dir")
    p.add_argument("--manifest")
    p.add_argument("--evidence-json")
    p.add_argument("--objective", required=True)
    p.add_argument("--mode", choices=sorted(MODE_LIMITS), default="standard")
    p.add_argument("--companies", default="")
    p.add_argument("--industry", default="")
    p.add_argument("--style", choices=["brief", "memo", "consulting", "investment"], default="memo")
    p.add_argument("--deliverable", choices=["data-pack", "report", "memo", "brief"], default="data-pack")
    p.set_defaults(func=cmd_pack)

    r = sub.add_parser("research", help="Run the default end-to-end research pack workflow.")
    r.add_argument("--objective", required=True)
    r.add_argument("--companies", default="")
    r.add_argument("--industry", default="")
    r.add_argument("--extra", default="")
    r.add_argument("--profile", choices=sorted(PROFILE_KEYWORDS), default=None)
    r.add_argument("--mode", choices=sorted(MODE_LIMITS), default="standard")
    r.add_argument("--limit", type=int, default=None)
    r.add_argument("--min-score", type=int, default=0)
    r.add_argument("--activation-url")
    r.add_argument("--query-type", default="search")
    r.add_argument("--max-queries", type=int, default=80)
    r.add_argument("--results-per-query", type=int, default=3)
    r.add_argument("--pages-per-pdf", type=int, default=8)
    r.add_argument("--snippets-per-page", type=int, default=4)
    r.add_argument("--style", choices=["brief", "memo", "consulting", "investment"], default="memo")
    r.add_argument("--deliverable", choices=["data-pack", "report", "memo", "brief"], default="data-pack")
    r.add_argument("--out-dir", default="reports/report_pack")
    r.set_defaults(func=cmd_research)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
