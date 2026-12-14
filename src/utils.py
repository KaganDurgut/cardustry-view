"""Metin temizleme, XSS koruması, tarih normalizasyonu ve yardımcı fonksiyonlar."""

from __future__ import annotations

import asyncio
import hashlib
import html
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Coroutine, TypeVar
from urllib.parse import urlparse

from bs4 import BeautifulSoup

T = TypeVar("T")

_WHITESPACE_RE = re.compile(r"\s+")
_TR_LOWER_MAP = str.maketrans({"İ": "i", "I": "ı"})
_DANGEROUS_TAGS = ("script", "style", "iframe", "object", "embed", "form", "noscript")


def tr_lower(text: str | None) -> str:
    """Türkçe karakter kurallarına uygun (İ->i, I->ı) küçük harf dönüşümü."""
    if not text:
        return ""
    return text.translate(_TR_LOWER_MAP).lower()


def is_safe_http_url(url: str | None) -> bool:
    """Yalnızca geçerli http/https URL'lerine izin verir (javascript:/data: engellenir)."""
    if not url or not isinstance(url, str):
        return False
    cleaned = url.strip()
    if not cleaned:
        return False
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def normalize_url(url: str | None) -> str:
    """Tekilleştirme (deduplication) için URL'yi normalize eder."""
    if not url:
        return ""
    return url.strip().rstrip("/")


def sanitize_html_to_text(raw_html: str | None, max_length: int | None = None) -> str:
    """Harici HTML içeriğindeki script/style/iframe etiketlerini temizleyip düz metin döner."""
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup.find_all(_DANGEROUS_TAGS):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    text = html.unescape(text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    if max_length is not None and len(text) > max_length:
        return text[:max_length].rstrip() + "..."
    return text


def escape_html(text: str | None) -> str:
    """unsafe_allow_html bağlamlarında kullanılmak üzere HTML karakterlerini kaçırır."""
    return html.escape(text or "", quote=True)


def parse_rss_datetime(published_str: str | None) -> tuple[datetime | None, str]:
    """RSS tarih metnini UTC-aware datetime objesine ve okunabilir metne çevirir."""
    if not published_str:
        return None, "Tarih Belirtilmemiş"
    try:
        dt = parsedate_to_datetime(published_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        # Türkiye yerel gösterimi için UTC+3 veya doğrudan biçimli gösterim
        formatted = dt.strftime("%d %b %Y - %H:%M UTC")
        return dt, formatted
    except Exception:
        cleaned = sanitize_html_to_text(str(published_str), max_length=40)
        return None, cleaned or "Tarih Belirtilmemiş"


def datetime_sort_key(dt: datetime | None) -> float:
    """UTC-aware datetime objeleri için Windows güvenli sıralama anahtarı üretir."""
    if dt is None:
        return 0.0
    try:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (OSError, OverflowError, ValueError):
        return 0.0


def format_relative_time(dt: datetime | None, fallback: str = "Tarih Belirtilmemiş") -> str:
    """UTC datetime bilgisini Türkçe göreceli zaman ifadesine çevirir (örn: '2 saat önce')."""
    if dt is None:
        return fallback
    try:
        aware_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        delta_seconds = int((datetime.now(timezone.utc) - aware_dt).total_seconds())
        if delta_seconds < 0:
            return "Yeni"
        if delta_seconds < 60:
            return "Az önce"
        minutes = delta_seconds // 60
        if minutes < 60:
            return f"{minutes} dk önce"
        hours = minutes // 60
        if hours < 24:
            return f"{hours} saat önce"
        days = hours // 24
        if days < 30:
            return f"{days} gün önce"
        return aware_dt.strftime("%d %b %Y")
    except Exception:
        return fallback


def estimate_reading_minutes(text: str | None) -> int:
    """Ortalama 200 kelime/dakika hızına göre tahmini okuma süresini (dk) hesaplar."""
    if not text:
        return 1
    words = len(text.split())
    return max(1, round(words / 200))


def sanitize_article_paragraphs(raw_text: str | None) -> list[str]:
    """Harici makale metnini paragraf bazlı sanitize eder; HTML/script kalıntısı bırakmaz."""
    if not raw_text:
        return []
    paragraphs: list[str] = []
    for block in re.split(r"\n{2,}|\r\n\r\n", raw_text):
        cleaned = sanitize_html_to_text(block)
        if cleaned:
            paragraphs.append(cleaned)
    return paragraphs


def make_widget_key(prefix: str, context: str, identifier: str, index: int = 0) -> str:
    """Streamlit widget'ları için çakışmasız, deterministik anahtar üretir."""
    digest = hashlib.sha1(f"{context}:{identifier}".encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{context}_{index}_{digest}"


def run_async(coro: Coroutine[Any, Any, T]) -> T:
    """Aktif bir event loop olsa bile coroutine'i güvenli şekilde çalıştırır."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coro).result()
