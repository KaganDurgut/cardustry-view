"""Asenkron RSS besleme ve akıllı <head>-only görsel yakalama motoru."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import feedparser
import httpx
from bs4 import BeautifulSoup

from src.config import (
    CONNECT_TIMEOUT_SECONDS,
    DEFAULT_IMAGE,
    HTTP_HEADERS,
    OG_IMAGE_CACHE_TTL_SECONDS,
    OG_IMAGE_CONCURRENCY,
    OG_IMAGE_MAX_HEAD_BYTES,
    OG_IMAGE_TIMEOUT_SECONDS,
    RSS_SOURCES,
    RSS_TIMEOUT_SECONDS,
    RSSSource,
)
from src.utils import (
    is_safe_http_url,
    normalize_url,
    parse_rss_datetime,
    run_async,
    sanitize_html_to_text,
)

logger = logging.getLogger(__name__)

_DANGEROUS_TAGS = ("script", "style", "iframe", "object", "embed", "form", "noscript")
_OG_CACHE_MAX_ITEMS = 1000
_OG_IMAGE_CACHE: dict[str, tuple[float, str]] = {}


@dataclass
class SourceStatus:
    name: str
    ok: bool
    count: int = 0
    error: str | None = None
    elapsed_ms: int = 0


@dataclass
class FeedBatchResult:
    items: list[dict[str, Any]] = field(default_factory=list)
    statuses: list[SourceStatus] = field(default_factory=list)
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def _get_cached_og_image(link: str) -> str | None:
    """Bellek içi TTL önbelleğinden görsel URL'sini okur."""
    entry = _OG_IMAGE_CACHE.get(link)
    if not entry:
        return None
    expires_at, image_url = entry
    if time.monotonic() < expires_at:
        return image_url
    _OG_IMAGE_CACHE.pop(link, None)
    return None


def _set_cached_og_image(link: str, image_url: str) -> None:
    """Bellek içi TTL önbelleğine görsel URL'si yazar (boyut korumalı)."""
    now = time.monotonic()
    if len(_OG_IMAGE_CACHE) >= _OG_CACHE_MAX_ITEMS:
        expired_keys = [k for k, (exp, _) in _OG_IMAGE_CACHE.items() if exp <= now]
        for k in expired_keys:
            _OG_IMAGE_CACHE.pop(k, None)
        if len(_OG_IMAGE_CACHE) >= _OG_CACHE_MAX_ITEMS:
            # En eski kayıtların yarısını temizle
            for k in list(_OG_IMAGE_CACHE.keys())[: _OG_CACHE_MAX_ITEMS // 2]:
                _OG_IMAGE_CACHE.pop(k, None)
    _OG_IMAGE_CACHE[link] = (now + OG_IMAGE_CACHE_TTL_SECONDS, image_url)


def clear_og_image_cache() -> None:
    """Test veya manuel yenileme için og:image önbelleğini temizler."""
    _OG_IMAGE_CACHE.clear()


def _extract_image_and_summary(raw_html: str) -> tuple[str | None, str]:
    """Tek BeautifulSoup geçişiyle ilk güvenli görseli ve temizlenmiş özeti çıkarır."""
    if not raw_html:
        return None, ""

    soup = BeautifulSoup(raw_html, "html.parser")

    img_url: str | None = None
    img_tag = soup.find("img")
    if img_tag and img_tag.get("src"):
        candidate = str(img_tag["src"]).strip()
        if is_safe_http_url(candidate):
            img_url = candidate

    for tag in soup.find_all(_DANGEROUS_TAGS):
        tag.decompose()

    clean_text = " ".join(soup.get_text(separator=" ", strip=True).split())
    summary = clean_text[:300].rstrip() + "..." if len(clean_text) > 300 else clean_text
    return img_url, summary


def extract_og_image_from_head(html_fragment: str) -> str | None:
    """Yalnızca HTML <head> parçasından og:image veya twitter:image URL'sini çıkarır."""
    if not html_fragment:
        return None
    lower = html_fragment.lower()
    head_end = lower.find("</head>")
    head_slice = html_fragment[: head_end + 7] if head_end != -1 else html_fragment

    soup = BeautifulSoup(head_slice, "html.parser")
    og_img = (
        soup.find("meta", property="og:image")
        or soup.find("meta", attrs={"name": "twitter:image"})
        or soup.find("meta", attrs={"property": "twitter:image"})
    )
    if og_img and og_img.get("content"):
        candidate = str(og_img["content"]).strip()
        if is_safe_http_url(candidate):
            return candidate
    return None


async def fetch_og_image(
    client: httpx.AsyncClient,
    link: str,
    semaphore: asyncio.Semaphore,
) -> tuple[str, str]:
    """Eksik görseli Semaphore kontrollü ve yalnızca <head> stream ederek çeker."""
    if not is_safe_http_url(link):
        return link, DEFAULT_IMAGE

    cached = _get_cached_og_image(link)
    if cached is not None:
        return link, cached

    result_image = DEFAULT_IMAGE
    async with semaphore:
        try:
            timeout = httpx.Timeout(OG_IMAGE_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
            async with client.stream(
                "GET",
                link,
                headers=HTTP_HEADERS,
                timeout=timeout,
                follow_redirects=True,
            ) as resp:
                if resp.status_code == 200:
                    chunks: list[bytes] = []
                    total_bytes = 0
                    async for chunk in resp.aiter_bytes(chunk_size=8192):
                        chunks.append(chunk)
                        total_bytes += len(chunk)
                        if b"</head>" in chunk.lower() or total_bytes >= OG_IMAGE_MAX_HEAD_BYTES:
                            break
                    raw_head = b"".join(chunks).decode(resp.encoding or "utf-8", errors="ignore")
                    extracted = extract_og_image_from_head(raw_head)
                    if extracted:
                        result_image = extracted
        except (httpx.HTTPError, ValueError, Exception) as exc:
            logger.debug("OG görsel çekilemedi (%s): %s", link, exc)

    _set_cached_og_image(link, result_image)
    return link, result_image


async def parse_single_feed(
    client: httpx.AsyncClient,
    source: RSSSource,
    og_semaphore: asyncio.Semaphore,
) -> tuple[list[dict[str, Any]], SourceStatus]:
    """Tek bir RSS kaynağını güvenli zaman aşımı ve hata izolasyonuyla ayrıştırır."""
    started = time.perf_counter()
    try:
        timeout = httpx.Timeout(RSS_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
        resp = await client.get(
            source.url,
            headers=HTTP_HEADERS,
            timeout=timeout,
            follow_redirects=True,
        )
        resp.raise_for_status()
        feed = feedparser.parse(resp.text)
    except (httpx.HTTPError, ValueError, Exception) as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        logger.warning("RSS kaynağı alınamadı (%s): %s", source.name, exc)
        return [], SourceStatus(
            name=source.name,
            ok=False,
            count=0,
            error=str(exc),
            elapsed_ms=elapsed,
        )

    haberler: list[dict[str, Any]] = []
    resimsiz_linkler: list[str] = []

    for entry in getattr(feed, "entries", [])[: source.limit]:
        try:
            raw_link = str(entry.get("link", "")).strip()
            if not is_safe_http_url(raw_link):
                continue

            raw_title = str(entry.get("title", "")).strip()
            baslik = sanitize_html_to_text(raw_title) or "Başlıksız Haber"

            gorsel_url: str | None = None

            # 1. Enclosures
            for enc in entry.get("enclosures", []) or []:
                if "image" in str(enc.get("type", "")):
                    candidate = str(enc.get("href", "")).strip()
                    if is_safe_http_url(candidate):
                        gorsel_url = candidate
                        break

            # 2. Media content
            if not gorsel_url:
                media_content = entry.get("media_content") or []
                if media_content and isinstance(media_content, list):
                    candidate = str(media_content[0].get("url", "")).strip()
                    if is_safe_http_url(candidate):
                        gorsel_url = candidate

            # 3. İçerikten tek geçişle görsel + temiz özet
            content_list = entry.get("content")
            if content_list and isinstance(content_list, list) and content_list[0].get("value"):
                icerik_metni = str(content_list[0]["value"])
            else:
                icerik_metni = str(entry.get("summary", "") or "")

            inline_img, temiz_ozet = _extract_image_and_summary(icerik_metni)
            if not gorsel_url and inline_img:
                gorsel_url = inline_img

            tarih_objesi, tarih_metni = parse_rss_datetime(entry.get("published"))

            haber_item: dict[str, Any] = {
                "Kaynak": source.name,
                "Başlık": baslik,
                "Link": raw_link,
                "Görsel": gorsel_url,
                "Tarih": tarih_metni,
                "Tarih_Objesi": tarih_objesi,
                "Özet": temiz_ozet,
            }

            if not gorsel_url:
                resimsiz_linkler.append(raw_link)

            haberler.append(haber_item)
        except Exception as exc:
            logger.debug("RSS girdisi atlandı (%s): %s", source.name, exc)
            continue

    if resimsiz_linkler:
        tasks = [fetch_og_image(client, url, og_semaphore) for url in resimsiz_linkler]
        sonuclar = dict(await asyncio.gather(*tasks))
        for haber in haberler:
            if not haber["Görsel"]:
                haber["Görsel"] = sonuclar.get(haber["Link"], DEFAULT_IMAGE)

    elapsed = int((time.perf_counter() - started) * 1000)
    return haberler, SourceStatus(
        name=source.name,
        ok=True,
        count=len(haberler),
        elapsed_ms=elapsed,
    )


async def fetch_all_sources(
    sources: tuple[RSSSource, ...] = RSS_SOURCES,
) -> FeedBatchResult:
    """Tüm RSS kaynaklarını asenkron çeker, tekilleştirir ve sağlık durumunu raporlar."""
    og_semaphore = asyncio.Semaphore(OG_IMAGE_CONCURRENCY)
    limits = httpx.Limits(max_keepalive_connections=16, max_connections=32)
    async with httpx.AsyncClient(limits=limits) as client:
        tasks = [parse_single_feed(client, src, og_semaphore) for src in sources]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    seen_links: set[str] = set()
    tum_liste: list[dict[str, Any]] = []
    statuses: list[SourceStatus] = []

    for src, result in zip(sources, results):
        if isinstance(result, Exception):
            logger.warning("Kaynak görevinde beklenmeyen hata (%s): %s", src.name, result)
            statuses.append(SourceStatus(name=src.name, ok=False, count=0, error=str(result)))
            continue

        haberler, status = result
        statuses.append(status)
        for haber in haberler:
            norm = normalize_url(haber["Link"])
            if norm and norm not in seen_links:
                seen_links.add(norm)
                tum_liste.append(haber)

    return FeedBatchResult(
        items=tum_liste,
        statuses=statuses,
        fetched_at=datetime.now(timezone.utc),
    )


def load_all_feeds() -> FeedBatchResult:
    """Senkron bağlamdan tüm RSS kaynaklarını güvenli şekilde yükler."""
    return run_async(fetch_all_sources())
