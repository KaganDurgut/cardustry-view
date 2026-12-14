"""Yeniden kullanılabilir, @st.fragment izoleli ve KD Works tasarımlı UI bileşenleri."""

from __future__ import annotations

import math
from typing import Any

import streamlit as st

from src.ai_service import fetch_article_text, gemini_ile_analiz_et
from src.config import DEFAULT_IMAGE
from src.db import ai_analiz_getir, ai_analiz_kaydet, favori_cikar, favori_ekle
from src.feeds import SourceStatus
from src.utils import (
    escape_html,
    estimate_reading_minutes,
    format_relative_time,
    is_safe_http_url,
    make_widget_key,
    sanitize_article_paragraphs,
    sanitize_html_to_text,
)


def render_kpi_strip(
    *,
    total_news: int,
    filtered_news: int,
    active_sources: int,
    total_sources: int,
    favorites_count: int,
    last_updated_str: str,
) -> None:
    """Üst bölümde 4 kartlık kompakt KPI özet şeridi çizer."""
    html_block = f"""
    <div class="cv-kpi-grid">
        <div class="cv-kpi-card">
            <span class="cv-kpi-label">Toplam Haber</span>
            <span class="cv-kpi-value">{int(total_news)}</span>
            <span class="cv-kpi-sub">Filtrede {int(filtered_news)} kayıt</span>
        </div>
        <div class="cv-kpi-card">
            <span class="cv-kpi-label">Aktif Kaynak</span>
            <span class="cv-kpi-value">{int(active_sources)} / {int(total_sources)}</span>
            <span class="cv-kpi-sub">RSS &amp; Medya Ağı</span>
        </div>
        <div class="cv-kpi-card">
            <span class="cv-kpi-label">Kayıtlı Favori</span>
            <span class="cv-kpi-value">{int(favorites_count)}</span>
            <span class="cv-kpi-sub">Yerel SQLite Arşivi</span>
        </div>
        <div class="cv-kpi-card">
            <span class="cv-kpi-label">Son Güncelleme</span>
            <span class="cv-kpi-value">{escape_html(last_updated_str)}</span>
            <span class="cv-kpi-sub">10 dk önbellek</span>
        </div>
    </div>
    """
    st.markdown(html_block, unsafe_allow_html=True)


def render_thumbnail(image_url: str | None, alt_text: str) -> None:
    """Sabit 16:9 oranlı, kırık görselde gradient yer tutucu gösteren güvenli görsel kutusu."""
    safe_src = image_url if is_safe_http_url(image_url) else DEFAULT_IMAGE
    safe_alt = escape_html(sanitize_html_to_text(alt_text, max_length=120) or "Otomotiv haberi")
    st.markdown(
        f"""
        <div class="cv-thumb-wrap">
            <span class="cv-thumb-fallback-label">🏎️ CARDUSTRY VIEW</span>
            <img class="cv-thumb-img" src="{escape_html(safe_src)}" alt="{safe_alt}"
                 loading="lazy" referrerpolicy="no-referrer" />
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_ai_result(analiz: dict[str, Any]) -> None:
    """Yapay zeka analiz sonucunu güvenli biçimde ekrana basar."""
    if "hata" in analiz:
        st.error(f"Analiz sırasında hata oluştu: {analiz['hata']}")
        return

    st.markdown("##### 📝 Hap Özet")
    ozet_maddeleri = analiz.get("ozet", [])
    if ozet_maddeleri:
        for madde in ozet_maddeleri:
            st.markdown(f"- {madde}")
    else:
        st.caption("Özet oluşturulamadı.")

    duygu = analiz.get("duygu", "Nötr")
    st.markdown(f"**Duygu / Ton:** `{duygu}`")

    etiketler = analiz.get("etiketler", [])
    if etiketler:
        etiket_str = " ".join(f"`#{etiket}`" for etiket in etiketler)
        st.markdown(f"**Etiketler:** {etiket_str}")


@st.dialog("📖 Reklamsız Okuma Modu", width="large")
def open_reader_dialog(haber: dict[str, Any]) -> None:
    """Harici makalenin sanitize edilmiş saf metnini modal okuma penceresinde sunar."""
    link = str(haber.get("Link", ""))
    baslik = sanitize_html_to_text(str(haber.get("Başlık", "Başlıksız Haber")))
    kaynak = sanitize_html_to_text(str(haber.get("Kaynak", "Bilinmiyor")))
    tarih = sanitize_html_to_text(str(haber.get("Tarih", "Tarih Belirtilmemiş")))
    ozet = sanitize_html_to_text(str(haber.get("Özet", "")))

    with st.spinner("Haberin reklamsız metni hazırlanıyor..."):
        raw_article = fetch_article_text(link) if is_safe_http_url(link) else None

    paragraphs = sanitize_article_paragraphs(raw_article)
    full_clean_text = "\n\n".join(paragraphs) if paragraphs else ozet
    read_min = estimate_reading_minutes(full_clean_text)

    st.markdown(
        f"""
        <div class="cv-reader-meta">
            <span class="cv-badge-source">{escape_html(kaynak)}</span>
            <span class="cv-badge-time">🕒 {escape_html(tarih)}</span>
            <span class="cv-badge-time">📖 ~{read_min} dk okuma</span>
        </div>
        <h2 class="cv-reader-title">{escape_html(baslik)}</h2>
        """,
        unsafe_allow_html=True,
    )

    render_thumbnail(haber.get("Görsel"), baslik)
    st.divider()

    if paragraphs:
        for para in paragraphs:
            st.write(para)
    else:
        st.info(
            "Bu kaynağın tam metni otomatik çekilemedi; haberin temizlenmiş özeti gösteriliyor."
        )
        if ozet:
            st.write(ozet)

    st.divider()
    if is_safe_http_url(link):
        st.link_button("🌐 Orijinal Habere Git", link, width="stretch")


@st.fragment
def _ai_analiz_fragment(
    *,
    link: str,
    ozet: str,
    api_key: str | None,
    context: str,
    index: int,
) -> None:
    """Yalnızca ilgili kartın AI analiz alanını tam sayfa rerun olmadan günceller."""
    ai_cache: dict[str, dict[str, Any]] = st.session_state.setdefault("ai_results", {})

    with st.expander("🤖 Yapay Zeka Özeti ve Analiz"):
        analiz = ai_cache.get(link)
        if analiz is None:
            db_cached = ai_analiz_getir(link)
            if db_cached is not None:
                ai_cache[link] = db_cached
                analiz = db_cached

        if analiz:
            _render_ai_result(analiz)
            if analiz.get("from_cache"):
                st.caption("💾 Kayıtlı analiz gösteriliyor.")

        btn_label = "🔄 Analizi Yenile" if analiz else "✨ Haberi Derinlemesine Analiz Et"
        if st.button(btn_label, key=make_widget_key("ai", context, link, index)):
            if not api_key:
                st.warning(
                    "Yapay zeka analizi için Gemini API anahtarı gerekli. "
                    "Sol menüden anahtarınızı girebilir veya `GEMINI_API_KEY` "
                    "ortam değişkeni / `.streamlit/secrets.toml` dosyası tanımlayabilirsiniz."
                )
            else:
                with st.spinner("AI haberi okuyor ve analiz çıkarıyor..."):
                    tam_metin = fetch_article_text(link) or ozet
                    yeni_analiz = gemini_ile_analiz_et(api_key, tam_metin)
                    if "hata" not in yeni_analiz:
                        ai_analiz_kaydet(link, yeni_analiz)
                        ai_cache[link] = yeni_analiz
                        st.rerun(scope="fragment")
                    else:
                        _render_ai_result(yeni_analiz)


@st.fragment
def _kart_aksiyon_fragment(
    *,
    haber: dict[str, Any],
    context: str,
    index: int,
) -> None:
    """Oku, Orijinal Kaynak ve Favori aksiyonlarını tam sayfa rerun olmadan yönetir."""
    link = str(haber.get("Link", ""))
    favori_linkler: set[str] = st.session_state.setdefault("favori_linkler", set())

    c_read, c_ext, c_fav = st.columns([1, 1, 1])

    with c_read:
        if st.button(
            "📖 Oku",
            key=make_widget_key("read", context, link, index),
            width="stretch",
        ):
            open_reader_dialog(haber)

    with c_ext:
        if is_safe_http_url(link):
            st.link_button("🌐 Kaynak", link, width="stretch")

    with c_fav:
        if link in favori_linkler:
            if st.button(
                "🗑️ Çıkar",
                key=make_widget_key("del", context, link, index),
                width="stretch",
            ):
                ok, err = favori_cikar(link)
                if ok:
                    favori_linkler.discard(link)
                    st.toast("Favorilerden çıkarıldı.", icon="🗑️")
                    st.rerun(scope="fragment")
                else:
                    st.error(f"Favoriden çıkarılırken hata: {err}")
        else:
            btn_text = "↩️ Geri Al" if context == "fav" else "⭐ Favori"
            if st.button(
                btn_text,
                key=make_widget_key("add", context, link, index),
                width="stretch",
            ):
                ok, err = favori_ekle(haber)
                if ok:
                    favori_linkler.add(link)
                    st.toast("Favorilere eklendi.", icon="⭐")
                    st.rerun(scope="fragment")
                else:
                    st.error(f"Favoriye eklenirken hata: {err}")


def haber_karti(
    haber: dict[str, Any],
    *,
    api_key: str | None,
    context: str = "feed",
    index: int = 0,
    view_mode: str = "list",
) -> None:
    """KD Works tasarımlı, sabit 16:9 görselli ve fragment izoleli haber kartı."""
    link = str(haber.get("Link", ""))
    baslik = sanitize_html_to_text(str(haber.get("Başlık", "Başlıksız Haber")))
    kaynak = sanitize_html_to_text(str(haber.get("Kaynak", "Bilinmiyor")))
    tarih_fallback = sanitize_html_to_text(str(haber.get("Tarih", "Tarih Belirtilmemiş")))
    tarih_label = format_relative_time(haber.get("Tarih_Objesi"), fallback=tarih_fallback)
    ozet = sanitize_html_to_text(str(haber.get("Özet", "")))

    meta_html = (
        f'<div class="cv-meta-row">'
        f'<span class="cv-badge-source">{escape_html(kaynak)}</span>'
        f'<span class="cv-badge-time">🕒 {escape_html(tarih_label)}</span>'
        f"</div>"
        f'<h3 class="cv-card-title">{escape_html(baslik)}</h3>'
    )

    with st.container(border=True):
        if view_mode == "grid":
            render_thumbnail(haber.get("Görsel"), baslik)
            st.markdown(meta_html, unsafe_allow_html=True)
            if ozet:
                short_ozet = ozet[:160].rstrip() + "..." if len(ozet) > 160 else ozet
                st.markdown(
                    f'<p class="cv-card-summary">{escape_html(short_ozet)}</p>',
                    unsafe_allow_html=True,
                )
            _kart_aksiyon_fragment(haber=haber, context=context, index=index)
            _ai_analiz_fragment(
                link=link,
                ozet=ozet,
                api_key=api_key,
                context=context,
                index=index,
            )
        else:
            col_img, col_body = st.columns([2.8, 7.2], gap="medium")
            with col_img:
                render_thumbnail(haber.get("Görsel"), baslik)
            with col_body:
                st.markdown(meta_html, unsafe_allow_html=True)
                if ozet:
                    st.markdown(
                        f'<p class="cv-card-summary">{escape_html(ozet)}</p>',
                        unsafe_allow_html=True,
                    )
                _kart_aksiyon_fragment(haber=haber, context=context, index=index)
                _ai_analiz_fragment(
                    link=link,
                    ozet=ozet,
                    api_key=api_key,
                    context=context,
                    index=index,
                )


def render_empty_state(
    *,
    icon: str,
    title: str,
    description: str,
    action_label: str | None = None,
    action_key: str | None = None,
) -> bool:
    """Yönlendirici boş durum kutusu çizer; aksiyon butonuna tıklandıysa True döner."""
    st.markdown(
        f"""
        <div class="cv-empty-box">
            <div class="cv-empty-icon">{escape_html(icon)}</div>
            <p class="cv-empty-title">{escape_html(title)}</p>
            <p class="cv-empty-desc">{escape_html(description)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if action_label and action_key:
        _, col_mid, _ = st.columns([2, 2, 2])
        with col_mid:
            return st.button(action_label, key=action_key, width="stretch")
    return False


def paginate_items(
    items: list[dict[str, Any]],
    *,
    page_size: int,
    filter_signature: tuple[Any, ...],
    state_prefix: str = "feed",
) -> tuple[list[dict[str, Any]], int, int]:
    """Filtre değişiminde 1. sayfaya sıfırlanan güvenli sayfalama dilimleyici."""
    page_key = f"{state_prefix}_page"
    sig_key = f"{state_prefix}_filter_sig"

    if st.session_state.get(sig_key) != filter_signature:
        st.session_state[sig_key] = filter_signature
        st.session_state[page_key] = 1

    total_items = len(items)
    total_pages = max(1, math.ceil(total_items / page_size))
    current_page = int(st.session_state.get(page_key, 1))
    current_page = max(1, min(current_page, total_pages))
    st.session_state[page_key] = current_page

    start = (current_page - 1) * page_size
    end = start + page_size
    return items[start:end], current_page, total_pages


def render_pagination_controls(
    *,
    current_page: int,
    total_pages: int,
    total_items: int,
    page_size: int,
    state_prefix: str = "feed",
    position: str = "bottom",
) -> None:
    """Önceki / Sonraki sayfa kontrollerini ve gösterilen aralık bilgisini çizer."""
    if total_items == 0:
        return

    page_key = f"{state_prefix}_page"
    start_idx = (current_page - 1) * page_size + 1
    end_idx = min(current_page * page_size, total_items)

    col_prev, col_mid, col_next = st.columns([1.5, 3, 1.5])
    with col_prev:
        if st.button(
            "◀ Önceki",
            key=f"{state_prefix}_prev_{position}",
            disabled=(current_page <= 1),
            width="stretch",
        ):
            st.session_state[page_key] = max(1, current_page - 1)
            st.rerun()

    with col_mid:
        st.markdown(
            f"<div style='text-align:center; padding-top:0.35rem; font-size:0.88rem;'>"
            f"Sayfa <b>{current_page} / {total_pages}</b> · "
            f"{start_idx}–{end_idx} / {total_items} haber"
            f"</div>",
            unsafe_allow_html=True,
        )

    with col_next:
        if st.button(
            "Sonraki ▶",
            key=f"{state_prefix}_next_{position}",
            disabled=(current_page >= total_pages),
            width="stretch",
        ):
            st.session_state[page_key] = min(total_pages, current_page + 1)
            st.rerun()


def render_source_health(statuses: list[SourceStatus]) -> None:
    """RSS kaynaklarının başarı/hata durumunu ve yanıt süresini özetler."""
    if not statuses:
        return

    ok_count = sum(1 for s in statuses if s.ok)
    total = len(statuses)
    label = f"📡 Kaynak Durumu ({ok_count}/{total} Aktif)"

    with st.expander(label, expanded=(ok_count < total)):
        for s in statuses:
            if s.ok:
                st.caption(f"🟢 **{s.name}** — {s.count} haber · {s.elapsed_ms} ms")
            else:
                short_err = (s.error or "Bağlantı hatası")[:80]
                st.caption(f"🔴 **{s.name}** — Hata ({short_err})")


def render_brand_footer() -> None:
    """Sayfa altında minimal KD Works marka imzasını gösterir."""
    st.markdown(
        """
        <div class="cv-brand-footer">
            <span>🏎️ Cardustry View · Yapay Zeka Destekli Otomotiv Masası</span>
            <span class="cv-brand-mark">KD Works</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
