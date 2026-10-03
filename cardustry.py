import streamlit as st
import feedparser
from bs4 import BeautifulSoup
from email.utils import parsedate_to_datetime
from datetime import datetime
import trafilatura
import sqlite3
import pandas as pd
import collections
import asyncio
import httpx
import json
from google import genai
from google.genai import types

# --- SAYFA YAPILANDIRMASI ---
st.set_page_config(
    page_title="Cardustry View v2",
    page_icon="🏎️",
    layout="wide",
    initial_sidebar_state="expanded"
)

DB_PATH = "cardustry.db"
DEFAULT_IMAGE = "https://images.unsplash.com/photo-1492144534655-ae79c964c9d7?w=800&q=80"

# --- VERİTABANI YÖNETİMİ (Thread-Safe) ---
def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS favoriler
                     (link TEXT PRIMARY KEY, kaynak TEXT, baslik TEXT, gorsel TEXT, tarih TEXT, ozet TEXT)''')
        conn.commit()

init_db()

def favori_ekle(haber):
    try:
        with sqlite3.connect(DB_PATH) as conn:
            c = conn.cursor()
            c.execute("INSERT OR REPLACE INTO favoriler VALUES (?,?,?,?,?,?)", 
                      (haber['Link'], haber['Kaynak'], haber['Başlık'], haber['Görsel'], haber['Tarih'], haber['Özet']))
            conn.commit()
    except Exception as e:
        st.error(f"Favori eklenirken hata: {e}")

def favori_cikar(link):
    with sqlite3.connect(DB_PATH) as conn:
        c = conn.cursor()
        c.execute("DELETE FROM favoriler WHERE link=?", (link,))
        conn.commit()

def favorileri_getir():
    with sqlite3.connect(DB_PATH) as conn:
        c = conn.cursor()
        c.execute("SELECT link, kaynak, baslik, gorsel, tarih, ozet FROM favoriler")
        rows = c.fetchall()
        return [{"Link": r[0], "Kaynak": r[1], "Başlık": r[2], "Görsel": r[3], "Tarih": r[4], "Özet": r[5]} for r in rows]

# --- ASENKRON VERİ ÇEKME & GÖRSEL YAKALAMA MOTORU ---
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
}

async def fetch_og_image(client: httpx.AsyncClient, link: str):
    try:
        resp = await client.get(link, headers=HEADERS, timeout=6.0, follow_redirects=True)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, 'html.parser')
            og_img = soup.find('meta', property='og:image') or soup.find('meta', attrs={'name': 'twitter:image'})
            if og_img and og_img.get('content'):
                return link, og_img['content']
    except Exception:
        pass
    return link, DEFAULT_IMAGE

async def parse_single_feed(client: httpx.AsyncClient, kaynak_adi: str, rss_url: str, limit: int = 25):
    try:
        resp = await client.get(rss_url, headers=HEADERS, timeout=8.0, follow_redirects=True)
        feed = feedparser.parse(resp.text)
    except Exception:
        return []

    haberler = []
    resimsiz_linkler = []

    for entry in feed.entries[:limit]:
        gorsel_url = None

        # Enclosures kontrolü
        if 'enclosures' in entry:
            for enc in entry.enclosures:
                if 'image' in enc.get('type', ''):
                    gorsel_url = enc.get('href')
                    break

        # Media Content kontrolü
        if not gorsel_url and 'media_content' in entry and len(entry.media_content) > 0:
            gorsel_url = entry.media_content[0].get('url')

        # İçerikten Görsel / Metin Çıkarma
        icerik_metni = entry.content[0].value if 'content' in entry else entry.summary if 'summary' in entry else ""
        if not gorsel_url and icerik_metni:
            soup = BeautifulSoup(icerik_metni, 'html.parser')
            img_tag = soup.find('img')
            if img_tag and img_tag.get('src'):
                gorsel_url = img_tag['src']

        # Tarih Ayrıştırma
        tarih_objesi = datetime.min
        tarih_metni = "Tarih Belirtilmemiş"
        if 'published' in entry:
            try:
                tarih_objesi = parsedate_to_datetime(entry.published)
                tarih_metni = tarih_objesi.strftime("%d %b %Y - %H:%M")
            except Exception:
                tarih_metni = str(entry.published)

        temiz_ozet = BeautifulSoup(icerik_metni, "html.parser").get_text(separator=" ", strip=True)

        haber_item = {
            "Kaynak": kaynak_adi,
            "Başlık": entry.title,
            "Link": entry.link,
            "Görsel": gorsel_url,
            "Tarih": tarih_metni,
            "Tarih_Objesi": tarih_objesi,
            "Özet": temiz_ozet[:300] + "..." if len(temiz_ozet) > 300 else temiz_ozet
        }

        if not gorsel_url:
            resimsiz_linkler.append(entry.link)

        haberler.append(haber_item)

    # Eksik görselleri asenkron tamamla
    if resimsiz_linkler:
        tasks = [fetch_og_image(client, url) for url in resimsiz_linkler]
        sonuclar = dict(await asyncio.gather(*tasks))
        for h in haberler:
            if not h["Görsel"]:
                h["Görsel"] = sonuclar.get(h["Link"], DEFAULT_IMAGE)

    return haberler

async def fetch_all_sources():
    sources = [
        ("Motor1 TR", "https://tr.motor1.com/rss/news/all/", 25),
        ("NTV Otomobil", "https://www.ntv.com.tr/otomobil.rss", 25),
        ("Otopark", "https://otopark.com/feed/", 20),
        ("LOG", "https://www.log.com.tr/kategori/otomobil/feed/", 20),
        ("ShiftDelete", "https://shiftdelete.net/otomobil/feed", 20),
        ("DonanımHaber", "https://www.donanimhaber.com/rss/c/otomobil", 20),
        ("Webtekno", "https://www.webtekno.com/otomobil/rss.xml", 20)
    ]
    async with httpx.AsyncClient(limits=httpx.Limits(max_keepalive_connections=20, max_connections=40)) as client:
        tasks = [parse_single_feed(client, k, u, l) for k, u, l in sources]
        results = await asyncio.gather(*tasks)
    
    tum_liste = []
    for r in results:
        tum_liste.extend(r)
    return tum_liste

@st.cache_data(ttl=600, show_spinner=False)
def verileri_yukle():
    return asyncio.run(fetch_all_sources())

# --- GEMINI YENİ SDK ANALİZ MOTORU ---
def gemini_ile_analiz_et(api_key: str, metin: str):
    try:
        client = genai.Client(api_key=api_key)
        prompt = f"""
Sen uzman bir otomotiv editörüsün. Aşağıdaki metni analiz et ve JSON formatında yanıt ver:
- "ozet": En fazla 3 maddelik, emojili hap özet (Türkçe).
- "etiketler": Haberle ilgili 3 anahtar kelime (örn: Elektrikli, SUV, Fiyat, Lansman).
- "duygu": 'Olumlu', 'Olumsuz' veya 'Nötr'.

Haber Metni:
{metin}
"""
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json"
            )
        )
        return json.loads(response.text)
    except Exception as e:
        return {"hata": str(e)}

# --- UYGULAMA BAŞLANGICI ---
with st.spinner("🚀 Motorlar çalışıyor, güncel otomotiv beslemeleri taranıyor..."):
    tum_haberler = verileri_yukle()

favori_haberler = favorileri_getir()
favori_linkler = {f['Link'] for f in favori_haberler}

# --- YAN MENÜ ---
with st.sidebar:
    st.title("⚙️ Cardustry v2")
    api_key = st.text_input("🔑 Gemini API Key", type="password", placeholder="AIzaSy...")
    
    st.divider()
    aranan_kelime = st.text_input("🔍 Başlıkta Ara...", placeholder="Örn: TOGG, BYD, Hibrit")
    
    kaynaklar = sorted(list(set(h["Kaynak"] for h in tum_haberler)))
    secilen_kaynaklar = st.multiselect("📰 Kaynak Filtresi", kaynaklar, default=kaynaklar)
    siralama = st.radio("⏱️ Tarihe Göre", ["En Yeni", "En Eski"], horizontal=True)
    
    st.divider()
    st.caption("🏎️ Cardustry View | Yeni Nesil Otomotiv Masası")

# Filtreleme
filtrelenmis = [
    h for h in tum_haberler
    if (aranan_kelime.lower() in h["Başlık"].lower() if aranan_kelime else True)
    and h["Kaynak"] in secilen_kaynaklar
]

filtrelenmis.sort(
    key=lambda x: x["Tarih_Objesi"].timestamp() if x["Tarih_Objesi"] != datetime.min else 0,
    reverse=(siralama == "En Yeni")
)

# --- ANA EKRAN & SEKMELER ---
st.title("🏎️ Cardustry View")
st.caption("Yapay Zeka Destekli Otomotiv Haber ve Sektörel Analiz Merkezi")

tab1, tab2, tab3, tab4 = st.tabs([
    f"📰 Haber Akışı ({len(filtrelenmis)})", 
    f"⭐ Favorilerim ({len(favori_haberler)})", 
    "📈 Sektör Analitiği", 
    "▶️ YouTube Radar"
])

def haber_karti(h, context="feed"):
    with st.container(border=True):
        col_img, col_info, col_act = st.columns([2.5, 5.5, 2])
        
        with col_img:
            st.image(h["Görsel"], use_container_width=True)
            
        with col_info:
            st.subheader(h["Başlık"])
            st.caption(f"🏢 **{h['Kaynak']}** | 🕒 {h['Tarih']}")
            st.write(h["Özet"])
            
            with st.expander("🤖 Yapay Zeka Özeti ve Analiz"):
                if st.button("✨ Haberi Derinlemesine Analiz Et", key=f"ai_{context}_{h['Link']}"):
                    if not api_key:
                        st.warning("Lütfen sol menüden Gemini API anahtarınızı girin.")
                    else:
                        with st.spinner("AI haberi okuyor ve analiz çıkarıyor..."):
                            # Tam metin çıkarma denemesi
                            indirilen = trafilatura.fetch_url(h['Link'])
                            tam_metin = trafilatura.extract(indirilen) if indirilen else h['Özet']
                            
                            analiz = gemini_ile_analiz_et(api_key, tam_metin or h['Özet'])
                            
                            if "hata" in analiz:
                                st.error(f"Analiz sırasında hata oluştu: {analiz['hata']}")
                            else:
                                st.markdown("##### 📝 Hap Özet:")
                                for madde in analiz.get("ozet", []):
                                    st.write(f"- {madde}")
                                
                                st.markdown(f"**Duygu / Ton:** `{analiz.get('duygu', 'Bilinmiyor')}`")
                                etiketler = " ".join([f"`#{e}`" for e in analiz.get("etiketler", [])])
                                st.markdown(f"**Etiketler:** {etiketler}")

        with col_act:
            st.link_button("🌐 Orijinal Haber", h["Link"], use_container_width=True)
            if h["Link"] in favori_linkler:
                if st.button("🗑️ Favoriden Çıkar", key=f"del_{context}_{h['Link']}", use_container_width=True):
                    favori_cikar(h["Link"])
                    st.rerun()
            else:
                if st.button("⭐ Favoriye Ekle", key=f"add_{context}_{h['Link']}", use_container_width=True):
                    favori_ekle(h)
                    st.rerun()

with tab1:
    if not filtrelenmis:
        st.warning("Seçilen kriterlere uygun haber bulunamadı.")
    for h in filtrelenmis:
        haber_karti(h, context="feed")

with tab2:
    if not favori_haberler:
        st.info("Henüz favorilere eklenmiş bir haber yok.")
    for h in favori_haberler:
        haber_karti(h, context="fav")

with tab3:
    st.header("📈 Güncel Medya ve Sektör Analitiği")
    col_a, col_b = st.columns(2)
    
    with col_a:
        st.subheader("🏢 Kaynak Başına Düşen Haber Yoğunluğu")
        kaynak_sayilari = collections.Counter([h["Kaynak"] for h in tum_haberler])
        df_kaynak = pd.DataFrame(kaynak_sayilari.items(), columns=["Kaynak", "Haber Adedi"]).set_index("Kaynak")
        st.bar_chart(df_kaynak)
        
    with col_b:
        st.subheader("🔥 Gündemdeki Marka & Trendler")
        yasakli = {"yeni", "turkiye", "icin", "kadar", "daha", "olan", "arac", "modeli", "fiyat", "otomobil", "satisa"}
        tum_kelimeler = [
            k.strip(".,!?:\"'") for h in tum_haberler 
            for k in h["Başlık"].lower().split() 
            if len(k) > 3 and k not in yasakli
        ]
        trendler = collections.Counter(tum_kelimeler).most_common(12)
        df_trend = pd.DataFrame(trendler, columns=["Kelime", "Frekans"]).set_index("Kelime")
        st.bar_chart(df_trend)

with tab4:
    st.header("▶️ Otomotiv YouTube Radarı")
    kanallar = {
        "Otomobil Günlüklerim": "UCozWuDDaYMaMUkIy5-NWGwQ",
        "Motor1 Türkiye": "UCIqHQIw_T5YP5EKxKfUQ8pQ",
        "Doğan Kabak": "UCrVNGRw7QCtmAWtg2t7hrjg",
        "Otopark.com": "UCGoi3UGQQUd5sEndnoDmC6Q",
        "Renault Türkiye": "UCfzRCFSR9_UolZ7MSC-u3NQ",
        "Toyota Türkiye": "UC9HpRpGOMDYH6CRi6mZWWyA"
    }
    secilen = st.selectbox("İzlemek İstediğiniz Kanal:", list(kanallar.keys()))
    yt_feed = feedparser.parse(f"https://www.youtube.com/feeds/videos.xml?channel_id={kanallar[secilen]}")
    
    if yt_feed.entries:
        cols = st.columns(3)
        for i, entry in enumerate(yt_feed.entries[:6]):
            with cols[i % 3]:
                st.video(entry.link)
                st.caption(entry.title)
    else:
        st.info("Bu kanala ait son video beslemesi çekilemedi.")
