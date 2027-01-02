import datetime
import email.utils
import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

DATA_PATH = Path("data.json")

now_utc = datetime.datetime.now(datetime.timezone.utc)
now_utc_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
cutoff_24h = now_utc - datetime.timedelta(hours=24)
now_tr = (now_utc + datetime.timedelta(hours=3)).strftime("%d.%m.%Y · %H:%M")

# Tamamen ucretsiz Google News RSS kaynaklari (API anahtari / ucret / kart GEREKMEZ)
RSS_FEEDS = [
    ("Beşiktaş JK", "Beşiktaş JK futbol maç transfer", 4),
    ("Spor", "Süper Lig basketbol Avrupa futbolu Türk sporcu", 3),
    ("Teknoloji & AI", "yapay zeka OpenAI ChatGPT Claude Google Gemini", 3),
    ("Sosyal Medya", "Instagram YouTube TikTok X algoritma güncelleme", 3),
    ("Dijital Medya", "dijital yayıncılık telif çerez web sitesi yapay zeka", 2),
    ("Google SEO & GEO", "Google SEO Core Update Search Console AI Search", 3),
    ("Türkiye Gündemi", "Türkiye ekonomi Resmi Gazete son dakika", 4),
]

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def make_gnews_rss_url(query: str) -> str:
    q = urllib.parse.quote_plus(f"{query} when:1d")
    return f"https://news.google.com/rss/search?q={q}&hl=tr&gl=TR&ceid=TR:tr"


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    txt = html.unescape(raw)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def parse_pubdate(raw_date: str):
    if not raw_date:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(datetime.timezone.utc)
    except Exception:
        return None


def fetch_rss_items(category: str, query: str, limit: int):
    url = make_gnews_rss_url(query)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    items = []
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        for node in root.findall(".//item"):
            title_raw = node.findtext("title") or ""
            link = (node.findtext("link") or "").strip()
            pub_raw = node.findtext("pubDate") or ""
            desc_raw = node.findtext("description") or ""
            source_el = node.find("source")
            source_name = (source_el.text or "").strip() if source_el is not None else ""

            title = strip_html(title_raw)
            # Google News basliklarindaki " - Kaynak" ekini temizle
            if source_name and title.endswith(f" - {source_name}"):
                title = title[: -(len(source_name) + 3)].strip()

            if not title or not link:
                continue

            pub_dt = parse_pubdate(pub_raw) or now_utc
            # 24 saatten eski haberleri ele
            if pub_dt < cutoff_24h:
                continue

            summary = strip_html(desc_raw)
            if source_name and summary == f"{title} {source_name}":
                summary = ""
            if len(summary) > 190:
                summary = summary[:187].rstrip() + "..."
            if not summary:
                summary = f"{source_name} kaynağından güncel haber." if source_name else "Güncel gelişme."

            # Transfer soylentisi kontrolu
            if category == "Beşiktaş JK" and any(k in title.lower() for k in ("iddia", "söylenti", "transfer", "teklif")):
                if "(iddia)" not in title.lower() and "iddia" not in title.lower():
                    summary = f"(iddia) {summary}"

            items.append({
                "id": f"rss-{abs(hash(link)) % 10**10}",
                "category": category,
                "title": title,
                "summary": summary,
                "source": source_name or "Google News",
                "url": link,
                "imageUrl": "",
                "addedAt": pub_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "isNew": (now_utc - pub_dt).total_seconds() < 6 * 3600,
            })
            if len(items) >= limit:
                break
    except Exception as e:
        print(f"[UYARI] {category} RSS okunamadi: {e}")
    return items


def load_existing_data():
    if not DATA_PATH.exists():
        return {"updatedAt": now_tr, "deals": [], "outlet": [], "ramAlerts": [], "news": []}
    try:
        return json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"updatedAt": now_tr, "deals": [], "outlet": [], "ramAlerts": [], "news": []}


def send_ntfy_if_changed(new_news_count: int):
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic or new_news_count <= 0:
        return
    try:
        msg = f"MyPersonelWeb guncellendi ({now_tr}): {new_news_count} yeni haber eklendi."
        req = urllib.request.Request(
            f"https://ntfy.sh/{topic}",
            data=msg.encode("utf-8"),
            headers={"Title": "MyPersonelWeb", "Priority": "default"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:
        print(f"[UYARI] ntfy bildirimi gonderilemedi: {e}")


def main():
    existing = load_existing_data()
    seen_titles = set()
    seen_urls = set()
    collected_news = []

    for cat, query, limit in RSS_FEEDS:
        fetched = fetch_rss_items(cat, query, limit)
        for item in fetched:
            tkey = re.sub(r"\W+", "", item["title"].lower())[:60]
            if tkey in seen_titles or item["url"] in seen_urls:
                continue
            seen_titles.add(tkey)
            seen_urls.add(item["url"])
            collected_news.append(item)

    # Yeni cekilen haber yoksa mevcut haberleri koru (BOS BIRAKMA)
    if collected_news:
        collected_news.sort(key=lambda x: x.get("addedAt", ""), reverse=True)
        final_news = collected_news
    else:
        final_news = existing.get("news", [])

    # Eski haber sayisiyla kiyasla
    old_urls = {n.get("url") for n in existing.get("news", []) if isinstance(n, dict)}
    new_count = sum(1 for n in final_news if n.get("url") not in old_urls)

    # Firsat / Outlet / RAM kayitlarini koru (ucretsiz RSS bunlari silmez)
    output = {
        "updatedAt": now_tr,
        "deals": existing.get("deals", []),
        "outlet": existing.get("outlet", []),
        "ramAlerts": existing.get("ramAlerts", []),
        "news": final_news,
    }

    DATA_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"TAMAM (UCRETSIZ RSS): {len(final_news)} haber ({new_count} yeni), "
        f"{len(output['deals'])} firsat korundu. Tarih: {now_tr}"
    )
    send_ntfy_if_changed(new_count)


if __name__ == "__main__":
    main()
