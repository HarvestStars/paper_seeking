# Paper Seeking: S2 Fetch + OpenAlex Enrichment

This repository provides a Python script that automates **literature retrieval and enrichment** for recent academic papers, with a focus on topics like *Foundation Models* and *Time Series*.  

The pipeline works as follows:

1. **Fetch candidates from Semantic Scholar (S2)**  
   - Use the [Semantic Scholar Graph API](https://www.semanticscholar.org/product/api/tutorial) `paper/search/bulk` endpoint.  
   - Supports advanced query syntax (`+`, `|`, `-`, `"phrase"`, `*`, `~`, etc.).  
   - Filters by publication year, publication type (journal / conference), and field of study.  
   - Returns metadata such as title, DOI, citation counts, open access PDF links, etc.

2. **Enrich metadata with OpenAlex (OA)**  
   - Query the [OpenAlex API](https://docs.openalex.org/api-entities/works) for each candidate.  
   - Prefer **DOI direct lookup** (`/works/doi/{doi}`);  
   - If DOI is missing or not found, **fall back** to `search=<title> + filter=publication_year`.  
   - Extract venue, venue type, open access status, concepts, authors, institutions, and citation counts.  
   - Caching and polite request pacing are built in.

3. **Clean & deduplicate**  
   - Normalize DOIs, drop duplicates.  
   - Fall back to `title+year` keys when DOI is missing.  
   - Sort results by publication date and citation counts.

4. **Export results**  
   - Save as both `fm_time_series_enriched.csv` and `fm_time_series_enriched.jsonl`.  
   - Optional pretty preview in terminal (`to_markdown`, requires `tabulate`).

---

## Features

- 🔍 **Keyword search** with Boolean and phrase matching (S2 bulk search).  
- 📑 **Metadata enrichment** from OpenAlex: venue, OA status, authors, concepts, citations.  
- 🗑 **Deduplication** by DOI or `(title, year)`.  
- 📂 **Multi-format export**: CSV + JSONL for downstream analysis.  
- ⚖️ **Rate limiting & retry**: avoid API throttling (sleep + exponential backoff).  

---

## Requirements

- Python 3.9+
- Dependencies:
  ```bash
  pip install requests pandas tabulate
  ```
  (`tabulate` is only needed if you want pretty Markdown preview of the top rows.)

---

## Usage

1. Clone the repo and enter the folder:
   ```bash
   git clone https://github.com/yourname/paper_seeking.git
   cd paper_seeking
   ```

2. (Optional) Set your Semantic Scholar API key:
   ```bash
   export S2_API_KEY="your_api_key_here"   # Linux / Mac
   setx S2_API_KEY "your_api_key_here"     # Windows PowerShell
   ```

3. Run the script:
   ```bash
   python main.py
   ```

4. Output files:
   - `fm_time_series_enriched.csv`  
   - `fm_time_series_enriched.jsonl`

---

## Example Query

In `main.py`, adjust the `QUERY` string to your needs. Example:

```python
QUERY = '+ "time series" + ("foundation model" | TSFM | TimesFM | Chronos | MOIRAI | "TimeGPT" | "Timer-XL" | "Lag-Llama") -survey'
```

This will fetch papers that must contain **"time series"** and at least one **foundation model keyword**, excluding surveys.

You can also tweak:
- `YEAR_FROM = "2024-"` → only papers from 2024 onward  
- `fieldsOfStudy = "Computer Science"`  
- `publicationTypes = "JournalArticle,Conference"`

---

## Good Practice with OpenAlex

- Set a descriptive `User-Agent` with your email to join the [polite pool](https://docs.openalex.org/api#rate-limits-and-authentication):
  ```python
  OA_HEADERS = {"User-Agent": "paper-seeking/1.0 (mailto:you@example.com)"}
  ```

This ensures better rate limits and lets maintainers contact you if needed.

---

## Caveats

- **Coverage is broad but not complete**:  
  Semantic Scholar and OpenAlex both index hundreds of millions of papers, but they are not exhaustive.  
  For cutting-edge work, consider adding **arXiv** queries to your pipeline.
- **Title+year fallback** may mis-match if multiple papers share similar titles.  
  You can add a **similarity threshold** check to reduce false enrichments.
- **APIs have rate limits**: respect polite pool rules, add sleep if querying thousands of papers.

---

## License

MIT License. See [LICENSE](LICENSE) for details.