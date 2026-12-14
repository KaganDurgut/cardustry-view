"""Uygulama yapılandırma sabitleri ve kaynak tanımları."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

APP_TITLE: Final[str] = "Cardustry View"
APP_SUBTITLE: Final[str] = "Yapay Zeka Destekli Otomotiv Haber ve Sektörel Analiz Merkezi"
APP_ICON: Final[str] = "🏎️"

DB_PATH: Final[str] = "cardustry.db"
DEFAULT_IMAGE: Final[str] = (
    "https://images.unsplash.com/photo-1492144534655-ae79c964c9d7?w=800&q=80"
)

# Ağ zaman aşımı ve güvenlik sınırları (saniye)
RSS_TIMEOUT_SECONDS: Final[float] = 8.0
OG_IMAGE_TIMEOUT_SECONDS: Final[float] = 5.0
ARTICLE_FETCH_TIMEOUT_SECONDS: Final[float] = 8.0
CONNECT_TIMEOUT_SECONDS: Final[float] = 4.0

# Önbellek ve performans sınırları
FEED_CACHE_TTL_SECONDS: Final[int] = 600
OG_IMAGE_CACHE_TTL_SECONDS: Final[int] = 1800
ARTICLE_CACHE_TTL_SECONDS: Final[int] = 1800
OG_IMAGE_CONCURRENCY: Final[int] = 8
OG_IMAGE_MAX_HEAD_BYTES: Final[int] = 65_536  # 64 KB (<head> için yeterli)
DEFAULT_PAGE_SIZE: Final[int] = 12

# Varsayılan AI modeli
GEMINI_MODEL: Final[str] = "gemini-2.5-flash"

# Hızlı konu / marka filtre çipleri (anahtar -> tr_lower eşleşme terimleri)
QUICK_TOPICS: Final[dict[str, tuple[str, ...]]] = {
    "Tümü": (),
    "TOGG": ("togg", "t10x", "t10f"),
    "Elektrikli": ("elektrikli", "batarya", "şarj", "sarj", "menzil", "ev "),
    "SUV": ("suv", "crossover"),
    "Lansman": ("lansman", "tanıtıldı", "tanitildi", "satışa", "satisa", "yeni nesil"),
    "Otomobil Sporları": ("f1", "formula", "wrc", "ralli", "rally", "yarış", "yaris", "motorspor"),
}

DATE_RANGE_OPTIONS: Final[tuple[str, ...]] = (
    "Tümü",
    "Son 24 Saat",
    "Son 7 Gün",
    "Son 30 Gün",
)

BRAND_KEYWORDS: Final[dict[str, tuple[str, ...]]] = {
    "TOGG": ("togg", "t10x", "t10f"),
    "Tesla": ("tesla", "cybertruck", "model y", "model 3"),
    "BYD": ("byd", "atto", "seal", "dolphin"),
    "Renault": ("renault", "clio", "megane", "duster", "austral"),
    "Fiat": ("fiat", "egea", "topolino", "panda", "600e"),
    "Toyota": ("toyota", "corolla", "c-hr", "yaris", "rav4"),
    "Hyundai": ("hyundai", "ioniq", "tucson", "i20", "kona"),
    "BMW": ("bmw", "m3", "m4", "i4", "i5", "ix"),
    "Mercedes": ("mercedes", "amg", "eqs", "eqe"),
    "Volkswagen": ("volkswagen", "golf", "passat", "tiguan", "id."),
    "Audi": ("audi", "q4", "q6", "a3", "a5"),
    "Peugeot": ("peugeot", "2008", "3008", "408", "208"),
    "Opel": ("opel", "corsa", "astra", "mokka", "frontera"),
    "Chery": ("chery", "omoda", "tiggo", "jaecoo"),
    "Ford": ("ford", "puma", "focus", "mustang", "transit"),
    "Volvo": ("volvo", "ex30", "ex90", "xc40", "xc60"),
    "Porsche": ("porsche", "taycan", "911", "macan", "cayenne"),
    "Skoda": ("skoda", "octavia", "superb", "kodiaq", "elroq"),
}

HTTP_HEADERS: Final[dict[str, str]] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}


@dataclass(frozen=True)
class RSSSource:
    name: str
    url: str
    limit: int = 20


RSS_SOURCES: Final[tuple[RSSSource, ...]] = (
    RSSSource("Motor1 TR", "https://tr.motor1.com/rss/news/all/", 25),
    RSSSource("NTV Otomobil", "https://www.ntv.com.tr/otomobil.rss", 25),
    RSSSource("Otopark", "https://otopark.com/feed/", 20),
    RSSSource("LOG", "https://www.log.com.tr/kategori/otomobil/feed/", 20),
    RSSSource("ShiftDelete", "https://shiftdelete.net/otomobil/feed", 20),
    RSSSource("DonanımHaber", "https://www.donanimhaber.com/rss/c/otomobil", 20),
    RSSSource("Webtekno", "https://www.webtekno.com/otomobil/rss.xml", 20),
)

TURKISH_STOPWORDS: Final[frozenset[str]] = frozenset(
    {
        "yeni",
        "türkiye",
        "turkiye",
        "için",
        "icin",
        "kadar",
        "daha",
        "olan",
        "araç",
        "arac",
        "modeli",
        "model",
        "fiyat",
        "fiyatı",
        "fiyati",
        "otomobil",
        "satışa",
        "satisa",
        "oldu",
        "olacak",
        "geliyor",
        "geldi",
        "çıktı",
        "cikti",
        "belli",
        "açıklandı",
        "aciklandi",
        "tanıtıldı",
        "tanitildi",
        "sunuldu",
        "göre",
        "gore",
        "bir",
        "ile",
        "veya",
        "ama",
        "fakat",
        "ancak",
        "nasıl",
        "nasil",
        "neden",
        "nedir",
        "işte",
        "iste",
        "artık",
        "artik",
        "büyük",
        "buyuk",
        "en",
        "de",
        "da",
        "bu",
        "şu",
        "her",
        "çok",
        "cok",
        "son",
        "ilk",
        "özel",
        "ozel",
        "resmen",
        "hakkında",
        "hakkinda",
        "karşınızda",
        "karsinizda",
        "test",
        "sürüş",
        "surus",
    }
)
