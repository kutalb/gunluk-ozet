import datetime
import json
import os
import re
import urllib.error
import urllib.request

api_key = os.environ.get("GEMINI_API_KEY", "").strip()
if not api_key:
    raise SystemExit("GEMINI_API_KEY secret tanimli degil.")

now_utc = datetime.datetime.now(datetime.timezone.utc)
now_utc_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
cutoff_24h = now_utc - datetime.timedelta(hours=24)
cutoff_48h = now_utc - datetime.timedelta(hours=48)
now_tr = (now_utc + datetime.timedelta(hours=3)).strftime("%d.%m.%Y · %H:%M")

ALLOWED_NEWS_CATS = [
    "Beşiktaş JK",
    "Spor",
    "Teknoloji & AI",
    "Sosyal Medya",
    "Dijital Medya",
    "Google SEO & GEO",
    "Türkiye Gündemi",
]

ALLOWED_DEAL_CATS = [
    "PC & Gaming",
    "Aksiyon & Teknoloji",
    "Akıllı Ev & LED",
    "Motosiklet & Outdoor",
]

prompt = f"""Bugun ({now_tr} Istanbul) icin guncel, dogrulanmis Turkce veri uret.
SADECE gecerli JSON dondur, baska hicbir metin veya markdown blogu yazma:
{{
  "updatedAt": "{now_tr}",
  "deals": [
    {{
      "id": "benzersiz-id",
      "title": "Urun adi",
      "category": "PC & Gaming | Aksiyon & Teknoloji | Akıllı Ev & LED | Motosiklet & Outdoor",
      "store": "Magaza adi (orn: MediaMarkt, Amazon.com.tr, Trendyol, Hepsiburada, Teknosa, Vatan Bilgisayar)",
      "price": 1234.50,
      "refPrice": 1600.00,
      "discountPct": 22.8,
      "isNew": true,
      "inStock": true,
      "note": "Kisa 6 aylik fiyat istikrari ve kaynak notu",
      "imageUrl": "https://... (varsa gercek urun gorseli URL'si, yoksa bos string)",
      "url": "https://... (Turkiye magazasi dogrudan urun linki)",
      "checkUrl": "https://www.cimri.com/... veya https://www.epey.com/..."
    }}
  ],
  "outlet": [
    {{
      "id": "benzersiz-outlet-id",
      "title": "Outlet urun adi",
      "category": "PC & Gaming | Aksiyon & Teknoloji | Akıllı Ev & LED | Motosiklet & Outdoor",
      "store": "MediaMarkt Outlet | Teknosa Outlet | Vatan Bilgisayar Outlet | GameGaraj Outlet | Itopya Outlet | Incehesap Outlet",
      "price": 1234.50,
      "refPrice": 1600.00,
      "discountPct": 22.8,
      "isNew": true,
      "note": "Outlet durumu / garantisi ve fiyat kiyasi",
      "imageUrl": "https://... (urun fotografi URL'si, yoksa bos string)",
      "url": "https://... (genel kategori sayfasi DEGIL, dogrudan urun linki)"
    }}
  ],
  "ramAlerts": [
    {{
      "id": "benzersiz-ram-id",
      "title": "Ilan basligi",
      "store": "Dolap | Sahibinden",
      "price": 3500.00,
      "isNew": true,
      "note": "Kapasite/CL/DDR4/3600 ve durum notu (yazilmamissa belirt)",
      "imageUrl": "https://... (varsa ilan fotografi, yoksa bos string)",
      "url": "https://... (dolap.com veya sahibinden.com dogrudan ilan linki)"
    }}
  ],
  "news": [
    {{
      "id": "benzersiz-id",
      "category": "Beşiktaş JK | Spor | Teknoloji & AI | Sosyal Medya | Dijital Medya | Google SEO & GEO | Türkiye Gündemi",
      "date": "Tarih",
      "title": "Kisa baslik",
      "summary": "1-2 cumle ozet",
      "imageUrl": "https://... (haberin gercek kucuk kapak gorseli/og:image URL'si, yoksa bos string)",
      "url": "https://..."
    }}
  ]
}}
Kurallar:
- Akakce (akakce.com) KULLANMA ve alma.
- 6 aylik fiyat gecmisi ve gercek indirim dogrulamasi icin Cimri (cimri.com), Epey (epey.com), Onual (onual.com), FiyatTrend (fiyattrend.com), Fiyat Arsivi (fiyatarsivi.com) ve dogrudan Turkiye magaza sayfalarini capraz kontrol et; sahte/sisirilmis indirimleri ele ve note alanina son 6 aylik fiyat degisimini yaz.
- Turkiye'deki tum yaygin alisveris uygulamalarindan ve sitelerinden cesitli firsatlar sec (sadece 1-2 yer olmasin): Trendyol, Hepsiburada, Amazon.com.tr, N11, Pazarama, PttAVM, Ciceksepeti, MediaMarkt, MediaMarkt Outlet, Teknosa, Vatan Bilgisayar, GameGaraj, Itopya, Incehesap, Gaming.Gen.TR, Sinerji Bilgisayar, Wraith Esports, A101 Extra, Sok Market, CarrefourSA, Migros Ekstra, BIM, Boyner, Decathlon, Apple TR, Samsung TR.
- Her urunun store alanina satildigi gercek magaza adini net yaz (orn. MediaMarkt, Amazon.com.tr, Trendyol).
- Fiyat ust siniri 50.000 TL'dir (50.000 TL'ye kadar olan gercek indirimli urunleri al).
- SADECE stokta olan, satin alinabilir urunleri al. 'Stokta yok', 'Tukendi', 'Temin edilemiyor' veya sadece hazir sistem icinde gecen urunleri kesinlikle ekleme.
- Dijital Medya kategorisinde web sitelerini ve dijital yayinciligi dogrudan ilgilendiren ozet haberlere yer ver (ornegin web siteleri icin yeni yapay zeka / YZ kurallari, bot/tarayici/telif kisitlamalari, cerez/gizlilik kurallari, dijital reklam ve yayin yonetmelikleri); genel TV/reyting veya derin sirket analizlerine girme.
- Haberlerde category alani YALNIZCA su birebir degerlerden biri olmali: Beşiktaş JK, Spor, Teknoloji & AI, Sosyal Medya, Dijital Medya, Google SEO & GEO, Türkiye Gündemi.
- Transfer soylentilerinin basligina ve ozetine mutlaka (iddia) ekle.
- Her haberi YALNIZCA tek bir kategoriye koy; ayni haberi veya linki birden fazla kategoride kesinlikle tekrarlama.
- Her urun ve haber icin arama sonucundan gercek imageUrl (urun fotografi / minik haber fotografi) almaya calis; bulamazsan bos string birak.
- outlet dizisine MediaMarkt Outlet, Teknosa Outlet, Vatan Bilgisayar Outlet/Teshir, GameGaraj Outlet, Itopya ve Incehesap Outlet kategorilerine yeni dusen, STOKTA OLAN urunleri dogrudan urun linkiyle (kategori sayfasi degil) ekle; yoksa bos dizi [] birak.
- ramAlerts dizisi icin Dolap (dolap.com) ve Sahibinden (sahibinden.com) sitelerinde G.Skill Trident Z Neo RGB 16GB ve uzeri (16GB, 32GB, 64GB, 2x8, 2x16, 4x8) DDR4-3600 CL16 RAM ilanlarini ara. Saticilar eksik veya yazim hatali baslik koyabilecegi icin su GENIS varyasyonlari da tara: 'gskill', 'g.skill', 'g skill', 'gskill ram', 'gskill ddr4', 'trident', 'trident z', 'tridentz', 'trdentz', 'trident z neo', 'trident z rgb', 'trident 16', 'trident 32', 'neo rgb ram', 'F4-3600', '3600 mhz'. CL, GB, DDR4, RGB veya Neo bilgisi hic yazmasa bile G.Skill / Trident ailesinden olma ihtimali varsa ilani ekle ve note alanina 'Bilgiler eksik - ilanda CL/GB/model kontrol et' yaz. Sadece satildi/yayindan kalkti olanlari alma; aktif ilan yoksa ramAlerts bos dizi [] birak.
- Uydurma URL, gorsel veya fiyat yazma; sadece gercek arama sonuclarini kullan. En az 6 farkli magazadan firsat urunu ve her haber kategorisinden 1-2 madde ver."""

MODELS = ["gemini-helium", "gemini-3.5-flash-lite", "gemini-3.8-flash"]
payload = {
    "contents": [{"parts": [{"text": prompt}]}],
    "tools": [{"google_search": {}}],
    "generationConfig": {"temperature": 0.2},
}
data = None
last_err = None
for model in MODELS:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        print(f"Kullanilan model: {model}")
        break
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:400]
        except Exception:
            pass
        print(f"Model {model} hata verdi: HTTP {e.code} {body}")
        last_err = e
    except Exception as e:
        print(f"Model {model} baglanti hatasi: {e}")
        last_err = e

if data is None:
    raise SystemExit(f"Hicbir Gemini modeli yanit vermedi: {last_err}")

text = data["candidates"][0]["content"]["parts"][0]["text"]
m = re.search(r"\{.*\}", text, re.S)
if not m:
    raise SystemExit("JSON cikmadi: " + text[:300])

parsed = json.loads(m.group(0))
if not isinstance(parsed.get("deals"), list) or not isinstance(parsed.get("news"), list):
    raise SystemExit("Gecersiz JSON semasi.")


def parse_iso(ts):
    if not ts or not isinstance(ts, str):
        return None
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def prepare_deals(new_items, prev_items):
    merged = []
    seen = set()

    # Fresh deals (0-24h, active)
    for item in new_items:
        if not isinstance(item, dict):
            continue
        u_raw = (item.get("url") or "").lower()
        c_raw = (item.get("checkUrl") or "").lower()
        if "akakce.com" in u_raw:
            continue
        if "akakce.com" in c_raw:
            item["checkUrl"] = ""
        url_key = (item.get("url") or "").strip().lower()
        title_key = (item.get("title") or "").strip().lower()
        if (url_key and url_key in seen) or (title_key and title_key in seen) or (not url_key and not title_key):
            continue
        if url_key: seen.add(url_key)
        if title_key: seen.add(title_key)
        if item.get("category") not in ALLOWED_DEAL_CATS:
            item["category"] = "Aksiyon & Teknoloji"
        item["addedAt"] = now_utc_iso
        if "inStock" not in item:
            item["inStock"] = True
        item["archived"] = False
        if not isinstance(item.get("imageUrl"), str):
            item["imageUrl"] = ""
        merged.append(item)

    # Previous deals: 0-24h active, 24-48h archived (Eskiler), >48h deleted
    for item in prev_items:
        if not isinstance(item, dict):
            continue
        u_raw = (item.get("url") or "").lower()
        if "akakce.com" in u_raw:
            continue
        key = (item.get("url") or item.get("id") or item.get("title") or "").strip().lower()
        if not key or key in seen:
            continue
        dt = parse_iso(item.get("addedAt"))
        if not dt or dt < cutoff_48h:
            continue
        seen.add(key)
        item["inStock"] = False
        item["stockStatus"] = "bitti"
        item["isNew"] = False
        item["archived"] = dt < cutoff_24h
        if item.get("category") not in ALLOWED_DEAL_CATS:
            item["category"] = "Aksiyon & Teknoloji"
        if not isinstance(item.get("imageUrl"), str):
            item["imageUrl"] = ""
        merged.append(item)

    merged.sort(key=lambda x: (0 if x.get("inStock", True) is not False else 1, 0 if x.get("isNew") else 1, -(parse_iso(x.get("addedAt")).timestamp() if parse_iso(x.get("addedAt")) else 0)))
    return merged


def prepare_news(new_items, prev_items):
    merged = []
    seen = set()

    for item in new_items:
        if not isinstance(item, dict):
            continue
        url_key = (item.get("url") or "").strip().lower()
        title_key = (item.get("title") or "").strip().lower()
        if (url_key and url_key in seen) or (title_key and title_key in seen) or (not url_key and not title_key):
            continue
        if url_key: seen.add(url_key)
        if title_key: seen.add(title_key)
        if item.get("category") not in ALLOWED_NEWS_CATS:
            item["category"] = "Türkiye Gündemi"
        item["addedAt"] = now_utc_iso
        if not isinstance(item.get("imageUrl"), str):
            item["imageUrl"] = ""
        merged.append(item)

    for item in prev_items:
        if not isinstance(item, dict):
            continue
        dt = parse_iso(item.get("addedAt"))
        if not dt or dt < cutoff_24h:
            continue
        url_key = (item.get("url") or "").strip().lower()
        title_key = (item.get("title") or "").strip().lower()
        if (url_key and url_key in seen) or (title_key and title_key in seen) or (not url_key and not title_key):
            continue
        if url_key: seen.add(url_key)
        if title_key: seen.add(title_key)
        if item.get("category") not in ALLOWED_NEWS_CATS:
            item["category"] = "Türkiye Gündemi"
        if not isinstance(item.get("imageUrl"), str):
            item["imageUrl"] = ""
        merged.append(item)

    merged.sort(key=lambda x: -(parse_iso(x.get("addedAt")).timestamp() if parse_iso(x.get("addedAt")) else 0))
    return merged


prev_deals = []
prev_news = []
prev_outlet = []
prev_ram = []
if os.path.exists("data.json"):
    try:
        with open("data.json", "r", encoding="utf-8") as f:
            prev = json.load(f)
        prev_deals = prev.get("deals", [])
        prev_news = prev.get("news", [])
        prev_outlet = prev.get("outlet", [])
        prev_ram = prev.get("ramAlerts", [])
    except Exception:
        prev_deals, prev_news, prev_outlet, prev_ram = [], [], [], []

final_deals = prepare_deals(parsed["deals"], prev_deals)
final_news = prepare_news(parsed["news"], prev_news)
final_outlet = prepare_deals(parsed.get("outlet", []) if isinstance(parsed.get("outlet"), list) else [], prev_outlet)
final_ram = prepare_deals(parsed.get("ramAlerts", []) if isinstance(parsed.get("ramAlerts"), list) else [], prev_ram)

output = {
    "updatedAt": now_tr,
    "deals": final_deals,
    "outlet": final_outlet,
    "ramAlerts": final_ram,
    "news": final_news,
}

with open("data.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

active_cnt = sum(1 for d in final_deals if not d.get("archived"))
archived_cnt = sum(1 for d in final_deals if d.get("archived"))
print(f"data.json guncellendi ({now_tr}) | aktif={active_cnt} eskiler={archived_cnt} outlet={len(final_outlet)} ram={len(final_ram)} news={len(final_news)}")


def send_ntfy_if_changed(prev_deals, prev_outlet, prev_ram, prev_news,
                         final_deals, final_outlet, final_ram, final_news):
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        return

    def ids(items):
        return {str(x.get("id") or x.get("url") or x.get("title") or "").strip().lower() for x in (items or [])}

    new_deals = [d for d in final_deals if not d.get("archived") and str(d.get("id") or d.get("url") or d.get("title") or "").strip().lower() not in ids(prev_deals)]
    new_outlet = [d for d in final_outlet if str(d.get("id") or d.get("url") or d.get("title") or "").strip().lower() not in ids(prev_outlet)]
    new_ram = [d for d in final_ram if str(d.get("id") or d.get("url") or d.get("title") or "").strip().lower() not in ids(prev_ram)]
    new_news = [n for n in final_news if str(n.get("id") or n.get("url") or n.get("title") or "").strip().lower() not in ids(prev_news)]

    prev_stock = {str(d.get("id") or "").strip(): d.get("inStock", True) for d in (prev_deals or [])}
    sold_out_now = [d for d in final_deals if d.get("inStock", True) is False and prev_stock.get(str(d.get("id") or "").strip(), True) is not False]

    parts = []
    if new_deals:
        parts.append(f"{len(new_deals)} yeni firsat")
    if new_outlet:
        parts.append(f"{len(new_outlet)} yeni outlet")
    if new_ram:
        parts.append(f"{len(new_ram)} yeni RAM ilani")
    if new_news:
        parts.append(f"{len(new_news)} yeni haber")
    if sold_out_now:
        parts.append(f"{len(sold_out_now)} urun STOK BITTI")

    if not parts:
        print("Degisiklik yok, bildirim gonderilmedi.")
        return

    title = "MyPersonelWeb Guncellendi"
    body = " • ".join(parts) + "\nhttps://kutalb.github.io/gunluk-ozet/"
    try:
        req = urllib.request.Request(
            f"https://ntfy.sh/{topic}",
            data=body.encode("utf-8"),
            headers={"Title": title, "Tags": "bell"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15):
            print("ntfy bildirimi gonderildi:", body.replace("\n", " | "))
    except Exception as e:
        print("ntfy bildirim hatasi:", e)


send_ntfy_if_changed(
    prev_deals, prev_outlet, prev_ram, prev_news,
    final_deals, final_outlet, final_ram, final_news,
)
