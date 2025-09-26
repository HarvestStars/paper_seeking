# -*- coding: utf-8 -*-
# S2 bulk 搜索 + OpenAlex 富化 一体脚本
# 依赖: pip install requests pandas

import os, json, time, re, urllib.parse, requests, pandas as pd
from datetime import date

# ========== Semantic Scholar (Step 1) ==========
S2_URL = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"
S2_API_KEY = os.getenv("S2_API_KEY") or ""      # 可为空
S2_HEADERS = {"x-api-key": S2_API_KEY} if S2_API_KEY else {}

# 严格关键词（避免歧义词）
QUERY = (
    '+ "time series" + ('
    '"foundation model" | "foundational model" | "foundation models" | TSFM | '
    'TimesFM | Chronos | MOIRAI | "TimeGPT" | "Timer-XL" | "Lag-LLama" | "Lag-Llama" | "LagLlama") '
    '-survey'
)
YEAR_FROM = "2024-"
S2_FIELDS = "title,url,publicationTypes,publicationDate,openAccessPdf,citationCount,externalIds"

S2_PARAMS = {
    "query": QUERY,
    "fields": S2_FIELDS,
    "year": YEAR_FROM,
    "fieldsOfStudy": "Computer Science",
    "publicationTypes": "JournalArticle,Conference",
    "sort": "publicationDate",
}

def s2_fetch_all():
    items, token = [], None
    r = requests.get(S2_URL, params=S2_PARAMS, headers=S2_HEADERS)
    r.raise_for_status()
    data = r.json()
    items.extend(data.get("data", []))
    token = data.get("token")
    print(f"S2 fetched: {len(items)} / ~{data.get('total', 0)}")

    while token:
        r = requests.get(S2_URL, params={**S2_PARAMS, "token": token}, headers=S2_HEADERS)
        r.raise_for_status()
        page = r.json()
        items.extend(page.get("data", []))
        token = page.get("token")
        print(f"S2 fetched: {len(items)}")
        # 基本礼貌速率
        time.sleep(0.2)
    return items

def is_conf_or_journal(pt):
    if not pt: return False
    if isinstance(pt, list):
        return any(x in ("JournalArticle", "Conference") for x in pt)
    return pt in ("JournalArticle", "Conference")

def s2_to_row(p):
    return {
        "title": p.get("title"),
        "s2_url": p.get("url"),
        "publicationTypes": ",".join(p.get("publicationTypes", [])) if isinstance(p.get("publicationTypes"), list) else p.get("publicationTypes"),
        "publicationDate": p.get("publicationDate"),
        "citationCount_s2": p.get("citationCount"),
        "oa_pdf_url": (p.get("openAccessPdf") or {}).get("url") if isinstance(p.get("openAccessPdf"), dict) else None,
        "doi": (p.get("externalIds") or {}).get("DOI"),
        "year": (p.get("publicationDate") or "")[:4] if p.get("publicationDate") else None,
    }

# ========== OpenAlex enrichment ==========
OA_BASE = "https://api.openalex.org/works"
OA_HEADERS = {"User-Agent": "paper_seeking/1.0 (mailto:xiaoxuan.zhang@student.uva.nl)"}  # 建议改成你的邮箱/项目标识

def _clean_doi(doi: str) -> str:
    if not doi: return ""
    doi = doi.strip()
    doi = doi.replace("https://doi.org/", "").replace("http://doi.org/", "")
    doi = doi.replace("doi:", "").strip()
    return doi

def _req_with_retry(url, params=None, headers=None, tries=3, backoff=0.6):
    for i in range(tries):
        resp = requests.get(url, params=params, headers=headers, timeout=30)
        if resp.status_code in (200, 404):  # 404 也直接返回
            return resp
        time.sleep(backoff * (2 ** i))
    resp.raise_for_status()
    return resp

def _parse_oa(work: dict) -> dict:
    host = (work.get("host_venue") or {})
    prim = (work.get("primary_location") or {})
    src  = (prim.get("source") or {})
    oa   = (work.get("open_access") or {})
    concepts = [c.get("display_name") for c in (work.get("concepts") or [])][:8]
    authors = []
    insts = set()
    for a in (work.get("authorships") or []):
        an = (a.get("author") or {}).get("display_name")
        if an: authors.append(an)
        for i in (a.get("institutions") or []):
            nm = i.get("display_name")
            if nm: insts.add(nm)
    return {
        "openalex_id": work.get("id"),
        "venue": host.get("display_name") or src.get("display_name"),
        "venue_type": src.get("type") or host.get("type"),
        "oa_url": oa.get("oa_url") or (prim.get("landing_page_url") or None),
        "is_oa": oa.get("is_oa"),
        "oa_status": oa.get("oa_status"),
        "concepts": "; ".join(concepts) if concepts else None,
        "authors": "; ".join(authors) if authors else None,
        "institutions": "; ".join(sorted(insts)) if insts else None,
        "publication_year_oa": work.get("publication_year"),
        "cited_by_count_oa": work.get("cited_by_count"),
    }

def oa_by_title_year(title: str, year: str):
    """无 DOI 时回退：按标题+年份精确检索（小心同名冲突，取第一条）"""
    if not title:
        return {}
    params = {
        "search": title,
        "filter": f"publication_year:{year}" if year else None,
        "per-page": 3,
        "sort": "relevance_score:desc",
    }
    # 去掉 None
    params = {k:v for k,v in params.items() if v is not None}
    r = _req_with_retry(OA_BASE, params=params, headers=OA_HEADERS)
    if r.status_code != 200:
        return {}
    js = r.json()
    results = js.get("results", [])
    if not results:
        return {}
    return _parse_oa(results[0])

def enrich_openalex(row: dict, cache: dict):
    # 用 DOI 命中；无/404 则标题+年份回退
    doi = _clean_doi(row.get("doi") or "")
    if doi:
        if doi in cache:
            return cache[doi]
        url = f"{OA_BASE}/doi/{urllib.parse.quote(doi)}"
        resp = _req_with_retry(url, headers=OA_HEADERS)
        if resp.status_code == 200:
            d = _parse_oa(resp.json())
            cache[doi] = d
            return d
        # 404 回退
    # 回退：title+year
    key = f"T:{row.get('title','')}_Y:{row.get('year','')}"
    if key in cache:
        return cache[key]
    d = oa_by_title_year(row.get("title"), row.get("year"))
    cache[key] = d
    return d

# ========== Pipeline ==========
def main():
    # 1) S2 拉取 + 初筛
    s2_items = s2_fetch_all()
    s2_items = [p for p in s2_items if is_conf_or_journal(p.get("publicationTypes"))]
    base_rows = [s2_to_row(p) for p in s2_items]

    # 2) OpenAlex 富化（带缓存 & 退避）
    cache = {}
    enriched_rows = []
    for i, r in enumerate(base_rows, 1):
        oa = enrich_openalex(r, cache)
        enriched_rows.append({**r, **oa})
        if i % 20 == 0:
            print(f"Enriched {i}/{len(base_rows)}")
        time.sleep(0.15)  # 礼貌速率

    df = pd.DataFrame(enriched_rows)

    # 3) 去重（优先 DOI；无 DOI 用 标题(简化)+年份）
    def norm_title(t: str) -> str:
        if not t: return ""
        t = t.lower()
        t = re.sub(r"\s+", " ", t)
        t = re.sub(r"[^a-z0-9 ]", "", t)
        return t.strip()

    df["__key"] = df.apply(
        lambda x: ("doi:" + (x.get("doi") or "").lower())
        if x.get("doi") else ("ty:" + norm_title(x.get("title")) + ":" + str(x.get("year"))),
        axis=1,
    )
    df = df.drop_duplicates("__key").drop(columns="__key")

    # 4) 排序（先按发布日期/年，再按引用）
    df["year_int"] = pd.to_numeric(df.get("year"), errors="coerce")
    df = df.sort_values(by=["publicationDate", "year_int", "citationCount_s2"], ascending=[False, False, False]).drop(columns=["year_int"])

    # 5) 导出
    out_csv = "fm_time_series_enriched.csv"
    out_jsonl = "fm_time_series_enriched.jsonl"
    df.to_csv(out_csv, index=False, encoding="utf-8")
    with open(out_jsonl, "w", encoding="utf-8") as f:
        for rec in df.to_dict(orient="records"):
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Saved: {out_csv} | {out_jsonl}")

    # 可选：预览
    print(df.head(10).to_markdown(index=False))

if __name__ == "__main__":
    main()
