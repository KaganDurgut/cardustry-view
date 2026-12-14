"""Haber havuzu için sektörel analitik ve trend hesaplamaları."""

from __future__ import annotations

import collections
import re
from typing import Any

import pandas as pd

from src.config import BRAND_KEYWORDS, TURKISH_STOPWORDS
from src.utils import tr_lower

_TOKEN_RE = re.compile(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]+")


def build_source_counts_df(haberler: list[dict[str, Any]]) -> pd.DataFrame:
    """Kaynak başına düşen haber adedini DataFrame olarak döndürür."""
    if not haberler:
        return pd.DataFrame(columns=["Haber Adedi"])
    counts = collections.Counter(h.get("Kaynak", "Bilinmiyor") for h in haberler)
    return (
        pd.DataFrame(counts.items(), columns=["Kaynak", "Haber Adedi"])
        .sort_values("Haber Adedi", ascending=False)
        .set_index("Kaynak")
    )


def build_trending_words_df(
    haberler: list[dict[str, Any]],
    top_n: int = 12,
) -> pd.DataFrame:
    """Türkçe stopword temizliğiyle başlık trend kelimelerini hesaplar."""
    if not haberler:
        return pd.DataFrame(columns=["Frekans"])

    kelimeler: list[str] = []
    for haber in haberler:
        baslik = tr_lower(haber.get("Başlık", ""))
        for token in _TOKEN_RE.findall(baslik):
            if len(token) > 2 and not token.isdigit() and token not in TURKISH_STOPWORDS:
                kelimeler.append(token)

    trendler = collections.Counter(kelimeler).most_common(top_n)
    if not trendler:
        return pd.DataFrame(columns=["Frekans"])

    return pd.DataFrame(trendler, columns=["Kelime", "Frekans"]).set_index("Kelime")


def build_brand_radar_df(
    haberler: list[dict[str, Any]],
    top_n: int = 10,
) -> pd.DataFrame:
    """Başlık ve özetlerde en çok geçen otomotiv markalarını sayar."""
    if not haberler:
        return pd.DataFrame(columns=["Haber Sayısı"])

    counts: collections.Counter[str] = collections.Counter()
    for haber in haberler:
        haystack = f" {tr_lower(haber.get('Başlık', ''))} {tr_lower(haber.get('Özet', ''))} "
        for brand, keywords in BRAND_KEYWORDS.items():
            if any(kw in haystack for kw in keywords):
                counts[brand] += 1

    top_brands = counts.most_common(top_n)
    if not top_brands:
        return pd.DataFrame(columns=["Haber Sayısı"])

    return pd.DataFrame(top_brands, columns=["Marka", "Haber Sayısı"]).set_index("Marka")
