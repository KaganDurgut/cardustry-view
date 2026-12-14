"""Google Gemini tabanlı haber analizi ve güvenli makale metin çıkarıcı."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx
import streamlit as st
import trafilatura
from google import genai
from google.genai import types

from src.config import (
    ARTICLE_CACHE_TTL_SECONDS,
    ARTICLE_FETCH_TIMEOUT_SECONDS,
    CONNECT_TIMEOUT_SECONDS,
    GEMINI_MODEL,
    HTTP_HEADERS,
)
from src.utils import is_safe_http_url, sanitize_html_to_text

logger = logging.getLogger(__name__)

_ANALYSIS_SCHEMA = types.Schema(
    type=types.Type.OBJECT,
    properties={
        "ozet": types.Schema(
            type=types.Type.ARRAY,
            items=types.Schema(type=types.Type.STRING),
            description="En fazla 3 maddelik, emojili Türkçe hap özet.",
        ),
        "etiketler": types.Schema(
            type=types.Type.ARRAY,
            items=types.Schema(type=types.Type.STRING),
            description="Haberle ilgili en fazla 3 anahtar kelime.",
        ),
        "duygu": types.Schema(
            type=types.Type.STRING,
            enum=["Olumlu", "Olumsuz", "Nötr"],
            description="Haberin genel tonu.",
        ),
    },
    required=["ozet", "etiketler", "duygu"],
)


def resolve_gemini_api_key(user_input: str | None = None) -> tuple[str | None, str]:
    """API anahtarını sırasıyla kullanıcı girişi, st.secrets ve ortam değişkeninden okur.

    Anahtar tanımlı değilse asla hata fırlatmaz; (None, "none") döner.
    """
    if user_input and user_input.strip():
        return user_input.strip(), "sidebar"

    try:
        secret_key = st.secrets.get("GEMINI_API_KEY") or st.secrets.get("gemini_api_key")
        if secret_key and str(secret_key).strip():
            return str(secret_key).strip(), "secrets"
    except Exception:
        # secrets.toml dosyası yoksa sessizce geç
        pass

    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key, "env"

    return None, "none"


@st.cache_data(ttl=ARTICLE_CACHE_TTL_SECONDS, show_spinner=False)
def fetch_article_text(url: str) -> str | None:
    """Haber tam metnini sıkı timeout ile indirir, trafilatura ile temizler ve önbellekler."""
    if not is_safe_http_url(url):
        return None
    try:
        timeout = httpx.Timeout(ARTICLE_FETCH_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
        resp = httpx.get(url, headers=HTTP_HEADERS, timeout=timeout, follow_redirects=True)
        resp.raise_for_status()
        extracted = trafilatura.extract(
            resp.text,
            include_comments=False,
            include_tables=False,
        )
        if extracted:
            return extracted.strip()
    except (httpx.HTTPError, ValueError, Exception) as exc:
        logger.warning("Tam metin çekilemedi (%s): %s", url, exc)
    return None


def _normalize_analysis_payload(raw: Any) -> dict[str, Any]:
    """LLM JSON çıktısını güvenli ve tutarlı tiplere normalize eder."""
    if not isinstance(raw, dict):
        return {"hata": "Yapay zeka yanıtı beklenen JSON formatında değil."}

    raw_ozet = raw.get("ozet", [])
    if isinstance(raw_ozet, str):
        ozet = [sanitize_html_to_text(raw_ozet)] if raw_ozet.strip() else []
    elif isinstance(raw_ozet, list):
        ozet = [sanitize_html_to_text(str(item)) for item in raw_ozet if str(item).strip()][:5]
    else:
        ozet = []

    raw_etiketler = raw.get("etiketler", [])
    if isinstance(raw_etiketler, str):
        etiketler = [sanitize_html_to_text(raw_etiketler)] if raw_etiketler.strip() else []
    elif isinstance(raw_etiketler, list):
        etiketler = [
            sanitize_html_to_text(str(item)).lstrip("#")
            for item in raw_etiketler
            if str(item).strip()
        ][:5]
    else:
        etiketler = []

    duygu = sanitize_html_to_text(str(raw.get("duygu", "Nötr")))
    if duygu not in {"Olumlu", "Olumsuz", "Nötr"}:
        duygu = "Nötr"

    return {
        "ozet": ozet,
        "etiketler": etiketler,
        "duygu": duygu,
    }


def gemini_ile_analiz_et(api_key: str, metin: str) -> dict[str, Any]:
    """Verilen haber metnini Gemini ile yapılandırılmış JSON şemasında analiz eder."""
    if not api_key:
        return {"hata": "Gemini API anahtarı tanımlı değil."}

    temiz_metin = (metin or "").strip()
    if not temiz_metin:
        return {"hata": "Analiz edilecek yeterli haber metni bulunamadı."}

    try:
        client = genai.Client(api_key=api_key)
        prompt = (
            "Sen uzman bir otomotiv editörüsün. Aşağıdaki haberi Türkçe analiz et:\n"
            "- 'ozet': En fazla 3 maddelik, emojili ve net hap özet.\n"
            "- 'etiketler': Haberle ilgili 3 anahtar kelime (örn: Elektrikli, SUV, Lansman).\n"
            "- 'duygu': 'Olumlu', 'Olumsuz' veya 'Nötr'.\n\n"
            f"Haber Metni:\n{temiz_metin[:8000]}"
        )
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_ANALYSIS_SCHEMA,
            ),
        )
        parsed = json.loads(response.text)
        return _normalize_analysis_payload(parsed)
    except Exception as exc:
        logger.warning("Gemini analiz hatası: %s", exc)
        return {"hata": str(exc)}
