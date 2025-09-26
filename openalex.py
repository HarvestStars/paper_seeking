# ---- OpenAlex: 关键词 + 近两年 + 会议/期刊，只取核心字段 ----
import requests, pandas as pd, datetime as dt

q = 'foundation model "time series"'
start_date = "2024-01-01"  # 你也可以改为更近
per_page = 200

params = {
    "search": q,
    "filter": ",".join([
        f"from_publication_date:{start_date}",
        "type:article",  # OpenAlex把期刊/会议/预印本都归到 article，再用 source.type 区分
        "primary_location.version:!submittedVersion",  # 去掉仅预印本（可按需保留）
    ]),
    "per-page": per_page,
    "sort": "publication_date:desc"
}

url = "https://api.openalex.org/works"
rows = []
cursor = "*"

while True:
    r = requests.get(url, params={**params, "cursor": cursor}, headers={"User-Agent": "lit-search-notebook"})
    r.raise_for_status()
    data = r.json()
    for w in data["results"]:
        src_type = (w.get("primary_location") or {}).get("source", {}).get("type")
        if src_type in ("journal", "conference"):  # 只要会议/期刊
            rows.append({
                "title": w.get("title"),
                "year": w.get("publication_year"),
                "venue": (w.get("host_venue") or {}).get("display_name"),
                "venue_type": src_type,
                "openalex_id": w.get("id"),
                "doi": (w.get("doi") or "").replace("https://doi.org/", ""),
                "oa_url": (w.get("open_access") or {}).get("oa_url"),
            })
    cursor = data.get("meta", {}).get("next_cursor")
    if not cursor or len(rows) >= 500:  # 安全上限
        break

df_ox = pd.DataFrame(rows)
df_ox.head(10)
