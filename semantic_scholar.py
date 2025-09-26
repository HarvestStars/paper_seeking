# Semantic Scholar Step 1: Keyword search（bulk）获取“Foundation model + time series”近年论文
# 依赖：pip install requests pandas

import os, json, requests, pandas as pd
from datetime import date

API_URL = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"

# === 1) 关键词：严格/宽松 两套模板（任选其一） ===
# 严格版：必须同时出现 "time series" 短语 与 “foundation model”家族/常见别名/代表模型名之一
# QUERY_STRICT = (
#     '+ ("time series") + ('
#     '"foundation model" | "foundational model" | "foundation models" | "foundational models" |'
#     'TimesFM | Chronos | MOMENT | MOIRAI | UniTS | "TimeGPT" | "Timer-XL" | "Lag-LLama"'
#     ")"
# )

QUERY_STRICT = (
        '+ "time series" + ("foundation model" | "foundational model" | "foundation models" | '
        'TSFM | TimesFM | Chronos | MOIRAI | "TimeGPT" | "Timer-XL" | "Lag-LLama" | "Lag-Llama" | "LagLlama")'
        '-survey'   # 排除 survey（可选）
)


# 宽松版：不强制短语，但仍强调两个概念共同出现（召回更高）
QUERY_BROAD = '+ "foundation" model + "time series"'

QUERY = QUERY_STRICT  # ← 想放宽可切到 QUERY_BROAD

# === 2) 时间过滤：近两年（可改，如 "2023-" 表示 >=2023 年） ===
YEAR_FROM = "2024-"  # 例：从 2024 年到现在（教程里示例用的是 "2023-"）

# === 3) 选择返回字段（越少越快） ===
# 教程示例建议的字段：title,url,publicationTypes,publicationDate,openAccessPdf
FIELDS = "title,url,publicationTypes,publicationDate,openAccessPdf,citationCount,externalIds"

# === 4) 可选：API Key（推荐），环境变量 S2_API_KEY 或手动填 ===
API_KEY = os.getenv("S2_API_KEY") or ""   # 若没有也能用，但限流更严格
HEADERS = {"x-api-key": API_KEY} if API_KEY else {}

# === 5) 发送首个请求 ===
params = {
    "query": QUERY,
    "fields": FIELDS,
    "year": YEAR_FROM,           # 教程建议的按年过滤写法
    "fieldsOfStudy": "Computer Science",
    "publicationTypes": "JournalArticle,Conference",
    "sort": "publicationDate"

    # 还可以按需添加（见教程列举）：publicationTypes / venue / fieldsOfStudy /
    # minCitationCount / openAccessPdf / sort / publicationDateOrYear 等
}

resp = requests.get(API_URL, params=params, headers=HEADERS)
resp.raise_for_status()
payload = resp.json()

total = payload.get("total", 0)   # 估算匹配总量(教程说明)
token = payload.get("token")      # 下一页令牌(bulk 分页方式)
items = payload.get("data", [])   # 当前批次数据

# === 6) 继续用 token 自动分页直到取完 ===
while token:
    nxt = requests.get(API_URL, params={**params, "token": token}, headers=HEADERS)
    nxt.raise_for_status()
    page = nxt.json()
    items.extend(page.get("data", []))
    token = page.get("token")

print(f"Fetched {len(items)} / ~{total} candidates")

# === 7) （可选）只保留“会议/期刊”类（客户端筛一次，避免 publicationTypes 取值不一致带来的 400 风险） ===
def is_conf_or_journal(pt):
    if not pt: return False
    if isinstance(pt, list):
        return any(x in ("JournalArticle", "Conference") for x in pt)
    return pt in ("JournalArticle", "Conference")

filtered = [p for p in items if is_conf_or_journal(p.get("publicationTypes"))]

# === 8) 转成 DataFrame 看一眼 & 导出 CSV/JSONL ===
def row(p):
    return {
        "title": p.get("title"),
        "url": p.get("url"),
        "publicationTypes": ",".join(p.get("publicationTypes", [])) if isinstance(p.get("publicationTypes"), list) else p.get("publicationTypes"),
        "publicationDate": p.get("publicationDate"),
        "citationCount": p.get("citationCount"),
        "openAccessPdf": (p.get("openAccessPdf") or {}).get("url") if isinstance(p.get("openAccessPdf"), dict) else None,
        "doi": (p.get("externalIds") or {}).get("DOI"),
    }

df = pd.DataFrame([row(p) for p in filtered])
print(df.head(10))

# 导出
out_csv = "s2_foundation_model_time_series.csv"
out_jsonl = "s2_foundation_model_time_series.jsonl"

df.to_csv(out_csv, index=False, encoding="utf-8")
with open(out_jsonl, "w", encoding="utf-8") as f:
    for p in filtered:
        f.write(json.dumps(p, ensure_ascii=False) + "\n")

print(f"Saved: {out_csv} | {out_jsonl}")
