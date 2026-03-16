import streamlit as st
import feedparser
from bs4 import BeautifulSoup
from email.utils import parsedate_to_datetime
from datetime import datetime
import trafilatura
import concurrent.futures
import google.generativeai as genai
import sqlite3
import pandas as pd
import collections
import cloudscraper # YENİ: Hayalet Modu Kütüphanesi

st.set_page_config(page_title="Cardustry View", page_icon="🏎️", layout="wide")

# --- VERİTABANI (SQLite) ---
def init_db():
    conn = sqlite3.connect('cardustry.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS favoriler
                 (link TEXT PRIMARY KEY, kaynak TEXT, baslik TEXT, gorsel TEXT, tarih TEXT, ozet TEXT)''')
    conn.commit()
    return conn

conn = init_db()

def favori_ekle(haber):
    c = conn.cursor()
    try:
        c.execute("INSERT INTO favoriler VALUES (?,?,?,?,?,?)", 
                  (haber['Link'], haber['Kaynak'], haber['Başlık'], haber['Görsel'], haber['Tarih'], haber['Özet']))
        conn.commit()
    except:
        pass

def favori_cikar(link):
    c = conn.cursor()
    c.execute("DELETE FROM favoriler WHERE link=?", (link,))
    conn.commit()

def favorileri_getir():
    c = conn.cursor()
    c.execute("SELECT link, kaynak, baslik, gorsel, tarih, ozet FROM favoriler")
    rows = c.fetchall()
    return [{"Link": r[0], "Kaynak": r[1], "Başlık": r[2], "Görsel": r[3], "Tarih": r[4], "Özet": r[5]} for r in rows]

favori_haberler = favorileri_getir()
favori_linkler = [f['Link'] for f in favori_haberler]

# --- V8 MOTORU VE HAYALET GÖRSEL ÇEKİCİ ---
def hizli_gorsel_cek(link):
    try:
        # Normal requests yerine cloudscraper kullanıyoruz
        scraper = cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'desktop': True})
        res = scraper.get(link, timeout=5)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, 'html.parser')
            og_image = soup.find('meta', property='og:image')
            if og_image and og_image.get('content'):
                return link, og_image['content']
    except:
        pass
    return link, None

def rss_haberleri_getir(kaynak_adi, rss_url, limit=20):
    feed = feedparser.parse(rss_url)
    haberler = []
    resimsiz_linkler = []
    
    for entry in feed.entries[:limit]:
        gorsel_url = None
        if 'enclosures' in entry and len(entry.enclosures) > 0:
            for enc in entry.enclosures:
                if 'type' in enc and 'image' in enc.type:
                    gorsel_url = enc.href
                    break
        
        if not gorsel_url and 'media_content' in entry and len(entry.media_content) > 0:
            gorsel_url = entry.media_content[0]['url']
            
        icerik_metni = entry.content[0].value if 'content' in entry else entry.summary if 'summary' in entry else ""
            
        if not gorsel_url and icerik_metni:
            soup = BeautifulSoup(icerik_metni, 'html.parser')
            img_tag = soup.find('img')
            if img_tag and img_tag.get('src'):
                gorsel_url = img_tag['src']
                
        if not gorsel_url:
            resimsiz_linkler.append(entry.link)
            
        tarih_objesi = datetime.min
        if 'published' in entry:
            try:
                tarih_objesi = parsedate_to_datetime(entry.published)
                tarih_metni = tarih_objesi.strftime("%d %B %Y - %H:%M")
            except:
                tarih_metni = entry.published
        else:
            tarih_metni = "Tarih Belirtilmemiş"

        temiz_icerik = BeautifulSoup(icerik_metni, "html.parser").get_text(separator="\n", strip=True)

        haberler.append({
            "Kaynak": kaynak_adi, "Başlık": entry.title, "Link": entry.link,
            "Görsel": gorsel_url, "Tarih": tarih_metni, "Tarih_Objesi": tarih_objesi, "Özet": temiz_icerik 
        })
        
    if resimsiz_linkler:
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            sonuclar = dict(executor.map(hizli_gorsel_cek, resimsiz_linkler))
        for haber in haberler:
            if haber['Görsel'] is None:
                haber['Görsel'] = sonuclar.get(haber['Link'])
                if not haber['Görsel']:
                    haber['Görsel'] = "https://images.unsplash.com/photo-1492144534655-ae79c964c9d7?w=500&q=80"
    return haberler

@st.cache_data(ttl=900)
def tum_verileri_cek():
    motor1 = rss_haberleri_getir("Motor1 TR", "https://tr.motor1.com/rss/news/all/", limit=30)
    ntv = rss_haberleri_getir("NTV Otomobil", "https://www.ntv.com.tr/otomobil.rss", limit=30)
    otopark = rss_haberleri_getir("Otopark", "https://otopark.com/feed/", limit=30)
    log = rss_haberleri_getir("LOG", "https://www.log.com.tr/kategori/otomobil/feed/", limit=20)
    shiftdelete = rss_haberleri_getir("ShiftDelete", "https://shiftdelete.net/otomobil/feed", limit=20)
    donanimhaber = rss_haberleri_getir("DonanımHaber", "https://www.donanimhaber.com/rss/c/otomobil", limit=25)
    webtekno = rss_haberleri_getir("Webtekno", "https://www.webtekno.com/otomobil/rss.xml", limit=20)
    
    return motor1 + ntv + otopark + log + shiftdelete + donanimhaber + webtekno

with st.spinner('📡 Veriler ve analitik sistemler hazırlanıyor...'):
    tum_haberler = tum_verileri_cek()

# --- YAN MENÜ ---
st.sidebar.title("⚙️ Cardustry Ayarları")
api_key = st.sidebar.text_input("🔑 Gemini API Key", type="password")
aranan_kelime = st.sidebar.text_input("🔍 Kelime veya Marka Ara...")
kaynak_listesi = list(set([h["Kaynak"] for h in tum_haberler]))
secilen_kaynaklar = st.sidebar.multiselect("📰 Kaynak Filtrele", kaynak_listesi, default=kaynak_listesi)
siralama_secimi = st.sidebar.radio("⏱️ Tarihe Göre Sırala", ["En Yeni", "En Eski"])
st.sidebar.divider()
st.sidebar.caption("Geliştirici: Kağan")

filtrelenmis_haberler = [
    haber for haber in tum_haberler 
    if (aranan_kelime.lower() in haber["Başlık"].lower() or aranan_kelime == "") 
    and haber["Kaynak"] in secilen_kaynaklar
]

if siralama_secimi == "En Yeni":
    filtrelenmis_haberler.sort(key=lambda x: x["Tarih_Objesi"].timestamp() if x["Tarih_Objesi"] != datetime.min else 0, reverse=True)
else:
    filtrelenmis_haberler.sort(key=lambda x: x["Tarih_Objesi"].timestamp() if x["Tarih_Objesi"] != datetime.min else 0, reverse=False)

st.title("🏎️ Cardustry View")
st.markdown("Yapay Zeka Destekli Otomotiv Haber ve Analitik Merkezi.")

tab1, tab2, tab3, tab4 = st.tabs([
    "📰 Haber Akışı", 
    f"⭐ Favorilerim ({len(favori_haberler)})", 
    "📈 Sektör Analitiği", 
    "▶️ YouTube Gündemi"
])

def haber_karti_olustur(haber, favori_sekmesi_mi=False):
    sekme_etiketi = "fav" if favori_sekmesi_mi else "akis"
    with st.container():
        col1, col2, col3 = st.columns([2, 5, 2]) 
        with col1:
            st.image(haber["Görsel"], use_container_width=True)
        with col2:
            st.markdown(f"#### {haber['Başlık']}")
            st.caption(f"**Kaynak:** {haber['Kaynak']} | 📅 {haber['Tarih']}")
            
            with st.expander("📖 Haberi Oku / 🤖 AI Özet Çıkar"):
                st.markdown(f"*{haber['Özet']}*") 
                st.divider()
                col_oku, col_ai = st.columns(2)
                
                if col_oku.button("📥 Siteden Tam Metni Çek", key=f"oku_{haber['Link']}_{sekme_etiketi}"):
                    with st.spinner("Metin avcısı devrede..."):
                        indirilen = trafilatura.fetch_url(haber['Link'])
                        tam_metin = trafilatura.extract(indirilen) if indirilen else None
                        
                        if not tam_metin:
                            try:
                                # Hayalet Modu: Motor1 vb. siteler için Cloudflare atlatıcı
                                scraper = cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'desktop': True})
                                res = scraper.get(haber['Link'], timeout=8)
                                soup = BeautifulSoup(res.text, 'html.parser')
                                article = soup.find('article') or soup.find('div', class_='postContent')
                                if article:
                                    tam_metin = "\n\n".join([p.text for p in article.find_all('p') if p.text.strip()])
                            except:
                                pass
                        if tam_metin:
                            st.write(tam_metin)
                        else:
                            st.error("Site üst düzey güvenlik duvarı ile engelledi. Orijinal siteye gidin.")

                if col_ai.button("✨ AI ile Özetle", key=f"ai_{haber['Link']}_{sekme_etiketi}"):
                    if not api_key:
                        st.error("Lütfen sol menüden Gemini API anahtarınızı girin!")
                    else:
                        with st.spinner("🤖 Yapay Zeka haberi okuyup özetliyor..."):
                            try:
                                # Özet için önce tam metni çekmeyi hayalet mod ile deneyelim
                                indirilen = trafilatura.fetch_url(haber['Link'])
                                tam_metin = trafilatura.extract(indirilen) if indirilen else None
                                
                                if not tam_metin:
                                    try:
                                        scraper = cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'desktop': True})
                                        res = scraper.get(haber['Link'], timeout=8)
                                        soup = BeautifulSoup(res.text, 'html.parser')
                                        article = soup.find('article') or soup.find('div', class_='postContent')
                                        if article:
                                            tam_metin = "\n\n".join([p.text for p in article.find_all('p') if p.text.strip()])
                                    except:
                                        pass
                                
                                islenecek_metin = tam_metin if tam_metin else haber['Özet']
                                
                                if islenecek_metin and len(islenecek_metin) > 15:
                                    genai.configure(api_key=api_key)
                                    aktif_modeller = [m.name for m in genai.list_models() if 'generateContent' in m.supported_generation_methods]
                                    if aktif_modeller:
                                        secilen_model = aktif_modeller[0].replace('models/', '')
                                        model = genai.GenerativeModel(secilen_model)
                                        prompt = f"Sen profesyonel bir otomotiv editörüsün. Aşağıdaki metni okuyup, en önemli detaylarını en fazla 3 maddelik hap özet haline getir. Emojiler kullan:\n\n{islenecek_metin}"
                                        cevap = model.generate_content(prompt)
                                        
                                        if not tam_metin:
                                            st.warning("Bu site tam metni çok sert koruyor. Elimizdeki özet veri üzerinden analiz yapıldı.")
                                        st.success(f"🤖 Yapay Zeka Özeti:")
                                        st.info(cevap.text)
                                else:
                                    st.error("Haber metni çok kısa.")
                            except Exception as e:
                                st.error(f"Yapay zeka hatası: {e}")
                                
        with col3:
            st.link_button("🔗 Orijinal Siteye Git", haber['Link'], use_container_width=True)
            is_favori = haber['Link'] in favori_linkler
            if is_favori:
                if st.button("❌ Favorilerden Çıkar", key=f"fav_del_{haber['Link']}_{sekme_etiketi}", use_container_width=True):
                    favori_cikar(haber['Link'])
                    st.rerun()
            else:
                if st.button("⭐ Favoriye Ekle", key=f"fav_add_{haber['Link']}_{sekme_etiketi}", use_container_width=True):
                    favori_ekle(haber)
                    st.rerun()
        st.divider()

with tab1:
    for haber in filtrelenmis_haberler:
        haber_karti_olustur(haber)

with tab2:
    if not favori_haberler:
        st.info("Henüz favorilere eklediğiniz bir haber yok. Haber Akışı sekmesinden yıldız butonuna basarak ekleyebilirsiniz.")
    else:
        for haber in favori_haberler:
            haber_karti_olustur(haber, favori_sekmesi_mi=True)

with tab3:
    st.header("📈 Sektör Analitiği")
    st.markdown("Güncel otomotiv haberlerinin anlık veri analizi.")
    
    col_grafik1, col_grafik2 = st.columns(2)
    
    with col_grafik1:
        st.subheader("📊 Haberlerin Kaynak Dağılımı")
        kaynak_frekans = collections.Counter([h["Kaynak"] for h in tum_haberler])
        df_kaynak = pd.DataFrame(kaynak_frekans.items(), columns=["Kaynak", "Haber Sayısı"]).set_index("Kaynak")
        st.bar_chart(df_kaynak)
        
    with col_grafik2:
        st.subheader("🔥 Trend Kelimeler (Gündem)")
        tum_basliklar = " ".join([h["Başlık"] for h in tum_haberler]).lower()
        yasakli = ["ve", "ile", "için", "bir", "bu", "da", "de", "mi", "yeni", "ilk", "en", "çok", "neden", "nasıl", "ne", "hangi", "var", "içerik", "daha"]
        kelimeler = [k for k in tum_basliklar.split() if len(k) > 3 and k not in yasakli]
        en_cok_gecenler = collections.Counter(kelimeler).most_common(10)
        
        df_trend = pd.DataFrame(en_cok_gecenler, columns=["Kelime", "Geçme Sayısı"]).set_index("Kelime")
        st.bar_chart(df_trend)

with tab4:
    st.header("▶️ Otomotiv YouTube Gündemi")
    st.markdown("Türkiye'de otomobil satan resmi markaların ve popüler kanalların güncel videoları.")
    
    youtube_kanallari = {
        "Otomobil Günlüklerim": "UCozWuDDaYMaMUkIy5-NWGwQ",
        "Motor1 Türkiye": "UCIqHQIw_T5YP5EKxKfUQ8pQ",
        "Doğan Kabak": "UCrVNGRw7QCtmAWtg2t7hrjg",
        "Otopark.com": "UCGoi3UGQQUd5sEndnoDmC6Q",
        "Renault Türkiye": "UCfzRCFSR9_UolZ7MSC-u3NQ",
        "Ford Türkiye": "UC4YqncdmjwYgPGW1nQTRUMA",
        "Opel Türkiye": "UCkk_N5fIvEor3645LTeXaAQ",
        "Fiat Türkiye": "UCAgLPLVlegZT5qtg11ZmABg",
        "Toyota Türkiye": "UC9HpRpGOMDYH6CRi6mZWWyA",
        "Hyundai Türkiye": "UCW8GoqUKAP2NPykYunCcGrw",
        "Peugeot Türkiye": "UC-UXFRfXo5QHm13Dm9HlNUg"
    }

    secilen_kanal = st.selectbox("📺 İzlemek İstediğiniz Kanalı Seçin:", list(youtube_kanallari.keys()))
    st.divider()
    
    kanal_id = youtube_kanallari[secilen_kanal]
    
    st.subheader(f"En Güncel {secilen_kanal} Videoları")
    
    yt_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={kanal_id}"
    try:
        yt_feed = feedparser.parse(yt_url)
        
        if len(yt_feed.entries) > 0:
            cols = st.columns(3)
            for i, entry in enumerate(yt_feed.entries[:6]): 
                col_index = i % 3
                with cols[col_index]:
                    st.video(entry.link)
                    st.caption(entry.title)
        else:
            st.warning("Bu kanala ait video bulunamadı veya RSS dışa aktarımı kapalı.")
            
    except Exception as e:
        st.error(f"Videolar yüklenirken bir hata oluştu: {e}")
