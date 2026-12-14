# 🏎️ Cardustry View

**Yapay Zeka Destekli Otomotiv Haber ve Analitik Merkezi**

Cardustry View, Türkiye'nin önde gelen otomotiv haber kaynaklarını tek bir kontrol panelinde toplayan, verileri analiz eden ve Google Gemini entegrasyonuyla hızlı özetler sunan modern bir Streamlit uygulamasıdır.

![Python](https://img.shields.io/badge/Python-3.12+-blue.svg) ![Streamlit](https://img.shields.io/badge/Streamlit-1.35+-FF4B4B.svg) ![Gemini](https://img.shields.io/badge/AI-Google_Gemini-orange.svg)

---

## ✨ Öne Çıkan Özellikler

* **📰 Asenkron Haber Ağı:** Motor1 TR, NTV Otomobil, Otopark, LOG, ShiftDelete, DonanımHaber ve Webtekno kaynaklarından `asyncio` + `httpx` ile eşzamanlı veri akışı.
* **🤖 Yapay Zeka (AI) Analizi:** Google Gemini (`google-genai`) yapılandırılmış JSON çıktısıyla 3 maddelik hap özet, duygu analizi ve anahtar etiket üretimi.
* **📈 Sektör Analitiği:** Pandas, marka radarı ve Türkçe stopword temizliğiyle kaynak dağılımı ve gündemdeki trend kelimeler.
* **📖 Reklamsız Okuma Modu:** `trafilatura` ve XSS temizleyiciyle haberlerin saf metnini uygulama içinde okuma.
* **⭐ Kalıcı Favoriler ve Önbellek:** SQLite tabanlı favori arşivi ve AI analiz önbelleği.

---

## 📁 Proje Yapısı

```text
Cardustry-View/
├── cardustry.py             # Ana Streamlit giriş noktası
├── requirements.txt         # Python bağımlılıkları
├── .streamlit/
│   └── config.toml          # Tema ve güvenlik (XSRF) ayarları
└── src/
    ├── config.py            # Sabitler, RSS kaynakları, hızlı konular ve timeout sınırları
    ├── utils.py             # XSS temizliği, URL doğrulama, UTC tarih ve Türkçe arama
    ├── db.py                # Parametreli SQLite erişimi ve güvenli şema migrasyonu
    ├── feeds.py             # Asenkron RSS & <head>-only görsel yakalama motoru
    ├── ai_service.py        # Gemini API anahtar çözümleyici ve analiz servisi
    ├── analytics.py         # Sektör analitiği ve marka radarı hesaplamaları
    └── ui/
        ├── styles.py        # KD Works koyu/açık tema uyumlu CSS katmanı
        └── components.py    # Yeniden kullanılabilir kart, okuma modu ve KPI bileşenleri
```

---

## 🚀 Kurulum ve Çalıştırma

```bash
pip install -r requirements.txt
streamlit run cardustry.py
```

### Gemini API Anahtarı (Opsiyonel)
Uygulama API anahtarı olmadan da sorunsuz açılır. Yapay zeka özet özelliğini kullanmak için anahtarınızı aşağıdaki yöntemlerden biriyle tanımlayabilirsiniz:
1. Sol menüdeki **Gemini API Key** alanına girerek,
2. `.streamlit/secrets.toml` dosyasında `GEMINI_API_KEY = "..."` tanımlayarak,
3. `GEMINI_API_KEY` ortam değişkenini ayarlayarak.

---

## 👨‍💻 Geliştirici
**Kağan** | *Yönetim Bilişim Sistemleri (MIS) Öğrencisi*

*"Veri olmayan kontrol paneli, benzini olmayan Ferrari'ye benzer."*
