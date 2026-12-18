"""Cardustry View — Streamlit ana giriş noktası.

Çalıştırma:
    streamlit run cardustry.py
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import streamlit as st

from src.ai_service import resolve_gemini_api_key
from src.analytics import (
    build_brand_radar_df,
    build_source_counts_df,
    build_trending_words_df,
)
from src.config import (
    APP_ICON,
    APP_SUBTITLE,
    APP_TITLE,
    DATE_RANGE_OPTIONS,
    DEFAULT_PAGE_SIZE,
    FEED_CACHE_TTL_SECONDS,
    QUICK_TOPICS,
)
from src.db import favorileri_getir, init_db
from src.feeds import (
    FeedBatchResult,
    clear_og_image_cache,
    load_all_feeds,
)
from src.ui.components import (
    haber_karti,
    paginate_items,
    render_brand_footer,
    render_empty_state,
    render_kpi_strip,
    render_pagination_controls,
    render_source_health,
)
from src.ui.styles import inject_custom_styles
from src.utils import datetime_sort_key, escape_html, tr_lower

# --- SAYFA YAPILANDIRMASI ---
st.set_page_config(
    page_title=APP_TITLE,
    page_icon=APP_ICON,
    layout="wide",
    initial_sidebar_state="auto",
)


@st.cache_resource
def _ensure_db_initialized() -> bool:
    init_db()
    return True


@st.cache_data(ttl=FEED_CACHE_TTL_SECONDS, show_spinner=False)
def _verileri_yukle() -> FeedBatchResult:
    return load_all_feeds()


def _sync_favoriler_state() -> list[dict[str, Any]]:
    """Favori listesini DB'den okur ve session_state set'iyle eşitler."""
    favori_haberler = favorileri_getir()
    st.session_state["favori_linkler"] = {str(f["Link"]) for f in favori_haberler}
    return favori_haberler


def _apply_pending_resets(all_sources: list[str]) -> None:
    """Widget'lar oluşmadan önce bekleyen filtre sıfırlama veya sekme geçişini uygular."""
    if st.session_state.pop("pending_filter_reset", False):
        st.session_state["search_query"] = ""
        st.session_state["selected_sources"] = all_sources
        st.session_state["quick_topic"] = "Tümü"
        st.session_state["date_range"] = "Tümü"
        st.session_state["sort_order"] = "En Yeni"
        st.session_state["feed_page"] = 1

    target_nav = st.session_state.pop("pending_nav", None)
    if target_nav in {"feed", "fav", "analytics"}:
        st.session_state["active_nav"] = target_nav


def _matches_date_range(dt: datetime | None, date_range: str, now_utc: datetime) -> bool:
    """Seçilen tarih aralığı filtresini UTC-aware datetime ile kontrol eder."""
    if date_range == "Tümü":
        return True
    if dt is None:
        return False
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    if date_range == "Son 24 Saat":
        return (now_utc - aware) <= timedelta(hours=24)
    if date_range == "Son 7 Gün":
        return (now_utc - aware) <= timedelta(days=7)
    if date_range == "Son 30 Gün":
        return (now_utc - aware) <= timedelta(days=30)
    return True


def _matches_quick_topic(haber: dict[str, Any], topic: str) -> bool:
    """Hızlı konu/marka çipine göre başlık + özet eşleşmesi yapar."""
    terms = QUICK_TOPICS.get(topic, ())
    if not terms:
        return True
    haystack = f"{tr_lower(haber.get('Başlık', ''))} {tr_lower(haber.get('Özet', ''))}"
    return any(term in haystack for term in terms)


def main() -> None:
    inject_custom_styles()
    _ensure_db_initialized()

    with st.spinner("🚀 Motorlar çalışıyor, güncel otomotiv beslemeleri taranıyor..."):
        feed_batch = _verileri_yukle()

    tum_haberler = feed_batch.items
    kaynaklar = sorted({h["Kaynak"] for h in tum_haberler})
    _apply_pending_resets(kaynaklar)

    favori_haberler = _sync_favoriler_state()
    favori_sayisi = len(st.session_state["favori_linkler"])

    # --- YAN MENÜ ---
    with st.sidebar:
        st.markdown(
            f'<h2 style="margin-bottom:0.2rem;">{APP_ICON} {escape_html(APP_TITLE)}</h2>',
            unsafe_allow_html=True,
        )

        sidebar_api_key = st.text_input(
            "🔑 Gemini API Key (Opsiyonel)",
            type="password",
            placeholder="AIzaSy...",
            help=(
                "Boş bırakılırsa sırasıyla st.secrets ve "
                "GEMINI_API_KEY ortam değişkeni kontrol edilir."
            ),
        )
        api_key, key_source = resolve_gemini_api_key(sidebar_api_key)
        if key_source == "secrets":
            st.caption("✅ API anahtarı `st.secrets` üzerinden yüklendi.")
        elif key_source == "env":
            st.caption("✅ API anahtarı `GEMINI_API_KEY` ortam değişkeninden yüklendi.")
        elif key_source == "sidebar":
            st.caption("✅ API anahtarı manuel girişten aktif.")

        st.divider()
        aranan_kelime = st.text_input(
            "🔍 Haberlerde Ara...",
            placeholder="Örn: TOGG, Renault, Hibrit",
            key="search_query",
        )

        if "selected_sources" not in st.session_state:
            st.session_state["selected_sources"] = kaynaklar
        else:
            # Yeni/eksik kaynaklara karşı güvenli senkronizasyon
            valid_selected = [s for s in st.session_state["selected_sources"] if s in kaynaklar]
            if not valid_selected and kaynaklar:
                st.session_state["selected_sources"] = kaynaklar

        secilen_kaynaklar = st.multiselect(
            "📰 Kaynak Filtresi",
            options=kaynaklar,
            key="selected_sources",
        )
        siralama = st.radio(
            "⏱️ Tarihe Göre",
            ["En Yeni", "En Eski"],
            horizontal=True,
            key="sort_order",
        )

        st.divider()
        if st.button("🔄 Beslemeleri Yenile", width="stretch"):
            _verileri_yukle.clear()
            clear_og_image_cache()
            st.toast("Haber beslemeleri yenileniyor...", icon="🔄")
            st.rerun()

        render_source_health(feed_batch.statuses)

        st.divider()
        st.markdown(
            '<div class="cv-sidebar-brand">KD Works · Cardustry View</div>',
            unsafe_allow_html=True,
        )

    # --- ANA BAŞLIK ---
    st.markdown(
        f"""
        <div class="cv-hero">
            <h1 class="cv-hero-title">{APP_ICON} Cardustry <span class="cv-hero-accent">View</span></h1>
            <p class="cv-hero-sub">{escape_html(APP_SUBTITLE)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- ÜST HIZLI FİLTRE DEĞERLERİ (KPI öncesi tutarlı sayım için session_state'ten oku) ---
    secili_konu = st.session_state.get("quick_topic", "Tümü") or "Tümü"
    secili_tarih = st.session_state.get("date_range", "Tümü") or "Tümü"

    # --- FİLTRELEME VE SIRALAMA ---
    aranan_norm = tr_lower(aranan_kelime).strip()
    secilen_kaynak_set = set(secilen_kaynaklar)
    now_utc = datetime.now(timezone.utc)

    filtrelenmis = [
        h
        for h in tum_haberler
        if h["Kaynak"] in secilen_kaynak_set
        and _matches_quick_topic(h, secili_konu)
        and _matches_date_range(h.get("Tarih_Objesi"), secili_tarih, now_utc)
        and (
            not aranan_norm
            or aranan_norm in tr_lower(h.get("Başlık", ""))
            or aranan_norm in tr_lower(h.get("Özet", ""))
        )
    ]
    filtrelenmis.sort(
        key=lambda x: datetime_sort_key(x.get("Tarih_Objesi")),
        reverse=(siralama == "En Yeni"),
    )

    # --- ÜST KPI ŞERİDİ ---
    active_source_count = sum(1 for s in feed_batch.statuses if s.ok)
    fetched_str = feed_batch.fetched_at.strftime("%H:%M UTC")
    render_kpi_strip(
        total_news=len(tum_haberler),
        filtered_news=len(filtrelenmis),
        active_sources=active_source_count,
        total_sources=len(feed_batch.statuses) or len(kaynaklar),
        favorites_count=favori_sayisi,
        last_updated_str=fetched_str,
    )

    # --- LAZY NAVİGASYON ---
    nav_options = ["feed", "fav", "analytics"]
    nav_labels = {
        "feed": f"📰 Haber Akışı ({len(filtrelenmis)})",
        "fav": f"⭐ Favorilerim ({favori_sayisi})",
        "analytics": "📈 Sektör Analitiği",
    }

    if "active_nav" not in st.session_state:
        st.session_state["active_nav"] = "feed"

    aktif_sekme = st.segmented_control(
        "Görünüm",
        options=nav_options,
        format_func=lambda k: nav_labels[k],
        key="active_nav",
        label_visibility="collapsed",
        width="stretch",
    )
    if aktif_sekme is None:
        aktif_sekme = "feed"

    # --- AKTİF GÖRÜNÜM ---
    if aktif_sekme == "feed":
        # Hızlı konu/marka çipleri + tarih aralığı + görünüm geçişi
        if "quick_topic" not in st.session_state:
            st.session_state["quick_topic"] = "Tümü"
        if "view_mode" not in st.session_state:
            st.session_state["view_mode"] = "list"

        col_pills, col_date, col_view = st.columns([5.5, 2.2, 2.3], vertical_alignment="center")
        with col_pills:
            selected_pill = st.pills(
                "Hızlı Konular",
                options=list(QUICK_TOPICS.keys()),
                key="quick_topic",
                label_visibility="collapsed",
            )
            if selected_pill is None:
                selected_pill = "Tümü"
        with col_date:
            selected_date = st.selectbox(
                "Tarih Aralığı",
                options=list(DATE_RANGE_OPTIONS),
                key="date_range",
                label_visibility="collapsed",
            )
        with col_view:
            view_mode = st.segmented_control(
                "Yerleşim",
                options=["list", "grid"],
                format_func=lambda m: "☰ Liste" if m == "list" else "▦ Grid",
                key="view_mode",
                label_visibility="collapsed",
                width="stretch",
            )
            if view_mode is None:
                view_mode = "list"

        # Hızlı çip veya tarih aralığı bu turda değiştiyse filtreyi güncel değerle uygula
        if selected_pill != secili_konu or selected_date != secili_tarih:
            filtrelenmis = [
                h
                for h in tum_haberler
                if h["Kaynak"] in secilen_kaynak_set
                and _matches_quick_topic(h, selected_pill)
                and _matches_date_range(h.get("Tarih_Objesi"), selected_date, now_utc)
                and (
                    not aranan_norm
                    or aranan_norm in tr_lower(h.get("Başlık", ""))
                    or aranan_norm in tr_lower(h.get("Özet", ""))
                )
            ]
            filtrelenmis.sort(
                key=lambda x: datetime_sort_key(x.get("Tarih_Objesi")),
                reverse=(siralama == "En Yeni"),
            )

        if not filtrelenmis:
            if render_empty_state(
                icon="🔍",
                title="Eşleşen haber bulunamadı",
                description=(
                    "Seçtiğiniz arama kelimesi, konu etiketi veya tarih aralığı için "
                    "güncel haber kaydı yok. Filtreleri sıfırlayarak tüm akışı görebilirsiniz."
                ),
                action_label="🔄 Filtreleri Sıfırla",
                action_key="reset_filters_btn",
            ):
                st.session_state["pending_filter_reset"] = True
                st.rerun()
        else:
            filter_sig = (
                aranan_norm,
                tuple(sorted(secilen_kaynaklar)),
                siralama,
                selected_pill,
                selected_date,
            )
            page_items, current_page, total_pages = paginate_items(
                filtrelenmis,
                page_size=DEFAULT_PAGE_SIZE,
                filter_signature=filter_sig,
                state_prefix="feed",
            )

            render_pagination_controls(
                current_page=current_page,
                total_pages=total_pages,
                total_items=len(filtrelenmis),
                page_size=DEFAULT_PAGE_SIZE,
                state_prefix="feed",
                position="top",
            )

            page_offset = (current_page - 1) * DEFAULT_PAGE_SIZE
            if view_mode == "grid":
                for row_start in range(0, len(page_items), 2):
                    cols = st.columns(2, gap="medium")
                    for col_idx, haber in enumerate(page_items[row_start : row_start + 2]):
                        with cols[col_idx]:
                            haber_karti(
                                haber,
                                api_key=api_key,
                                context="feed",
                                index=page_offset + row_start + col_idx,
                                view_mode="grid",
                            )
            else:
                for idx, haber in enumerate(page_items):
                    haber_karti(
                        haber,
                        api_key=api_key,
                        context="feed",
                        index=page_offset + idx,
                        view_mode="list",
                    )

            if total_pages > 1:
                render_pagination_controls(
                    current_page=current_page,
                    total_pages=total_pages,
                    total_items=len(filtrelenmis),
                    page_size=DEFAULT_PAGE_SIZE,
                    state_prefix="feed",
                    position="bottom",
                )

    elif aktif_sekme == "fav":
        if not favori_haberler:
            if render_empty_state(
                icon="⭐",
                title="Henüz favori haberiniz yok",
                description=(
                    "Haber akışında beğendiğiniz içerikleri 'Favori' butonuyla "
                    "kalıcı arşivinize ekleyebilirsiniz."
                ),
                action_label="📰 Haber Akışına Dön",
                action_key="go_to_feed_btn",
            ):
                st.session_state["pending_nav"] = "feed"
                st.rerun()
        else:
            fav_items, fav_page, fav_total_pages = paginate_items(
                favori_haberler,
                page_size=DEFAULT_PAGE_SIZE,
                filter_signature=(len(favori_haberler),),
                state_prefix="fav",
            )
            page_offset = (fav_page - 1) * DEFAULT_PAGE_SIZE
            for idx, haber in enumerate(fav_items):
                haber_karti(
                    haber,
                    api_key=api_key,
                    context="fav",
                    index=page_offset + idx,
                    view_mode="list",
                )
            if fav_total_pages > 1:
                render_pagination_controls(
                    current_page=fav_page,
                    total_pages=fav_total_pages,
                    total_items=len(favori_haberler),
                    page_size=DEFAULT_PAGE_SIZE,
                    state_prefix="fav",
                    position="bottom",
                )

    elif aktif_sekme == "analytics":
        st.subheader("📈 Güncel Medya ve Sektör Analitiği")
        col_a, col_b = st.columns(2, gap="large")

        with col_a:
            st.markdown("##### 🏢 Kaynak Başına Haber Yoğunluğu")
            df_kaynak = build_source_counts_df(tum_haberler)
            if not df_kaynak.empty:
                st.bar_chart(df_kaynak, horizontal=True, color="#E11D48")
            else:
                st.info("Grafik için yeterli kaynak verisi yok.")

        with col_b:
            st.markdown("##### 🏷️ Gündemdeki Marka Radarı")
            df_brand = build_brand_radar_df(tum_haberler, top_n=10)
            if not df_brand.empty:
                st.bar_chart(df_brand, horizontal=True, color="#D4A373")
            else:
                st.info("Marka analizi için yeterli eşleşme bulunamadı.")

        st.divider()
        st.markdown("##### 🔥 En Çok Geçen Trend Kelimeler (Türkçe Stopword Temizlenmiş)")
        df_trend = build_trending_words_df(tum_haberler, top_n=14)
        if not df_trend.empty:
            st.bar_chart(df_trend, color="#E11D48")
        else:
            st.info("Trend analizi için yeterli veri yok.")

    render_brand_footer()


if __name__ == "__main__":
    main()
