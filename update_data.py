import datetime, json, os, re, urllib.request

api_key = os.environ.get("GEMINI_API_KEY", "").strip()
if not api_key:
    raise SystemExit("GEMINI_API_KEY secret tanimli degil.")

now_tr = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).strftime("%d.%m.%Y · %H:%M")

prompt = f"""Bugun ({now_tr} Istanbul) icin guncel, dogrulanmis Turkce veri uret.
SADECE gecerli JSON dondur, baska hicbir metin yazma:
{{
  "updatedAt": "{now_tr}",
  "deals": [
    {{
      "id": "benzersiz-id",
      "title": "Urun adi",
      "category": "PC & Gaming | Aksiyon & Teknoloji | Akıllı Ev & LED | Motosiklet & Outdoor",
      "store": "Magaza adi",
      "price": 1234.50,
      "refPrice": 1600.00,
      "discountPct": 22.8,
      "isNew": true,
      "note": "Kisa fiyat istikrari ve kaynak notu",
      "url": "https://...",
      "checkUrl": "https://www.akakce.com/..."
    }}
  ],
  "news": [
    {{
      "id": "benzersiz-id",
      "category": "Beşiktaş JK | Genel Spor | Teknoloji & AI | Sosyal Medya | Google SEO & GEO | Türkiye Gündemi",
      "date": "Tarih",
      "title": "Kisa baslik",
      "summary": "1-2 cumle ozet",
      "url": "https://..."
    }}
  ]
}}
Kategoriler: Trendyol, Hepsiburada, Amazon.com.tr, N11, Pazarama, PttAVM, MediaMarkt Outlet, GameGaraj, Itopya, Incehesap, Gaming.Gen.TR, Sinerji, Wraith, Vatan.
Uydurma URL veya fiyat yazma; sadece gercek arama sonuclarini kullan. En az 4 firsat urunu ve her haber kategorisinden 1-2 madde ver."""

url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
payload = {
    "contents": [{"parts": [{"text": prompt}]}],
    "tools": [{"google_search": {}}],
    "generationConfig": {"temperature": 0.2}
}
req = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST"
)
with urllib.request.urlopen(req, timeout=90) as resp:
    data = json.loads(resp.read().decode("utf-8"))

text = data["candidates"][0]["content"]["parts"][0]["text"]
m = re.search(r"\{.*\}", text, re.S)
if not m:
    raise SystemExit("JSON cikmadi: " + text[:300])

parsed = json.loads(m.group(0))
if not isinstance(parsed.get("deals"), list) or not isinstance(parsed.get("news"), list):
    raise SystemExit("Gecersiz JSON semasi.")

with open("data.json", "w", encoding="utf-8") as f:
    json.dump(parsed, f, ensure_ascii=False, indent=2)
print("data.json guncellendi:", now_tr)
