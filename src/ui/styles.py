"""KD Works görsel tasarım sistemi — koyu tema öncelikli, açık tema uyumlu modüler CSS."""

from __future__ import annotations

import streamlit as st

_KD_WORKS_CSS = """
<style>
:root {
    --cv-accent: #E11D48;
    --cv-accent-soft: rgba(225, 29, 72, 0.14);
    --cv-accent-border: rgba(225, 29, 72, 0.42);
    --cv-metallic: #D4A373;
    --cv-metallic-soft: rgba(212, 163, 115, 0.15);
    --cv-border: rgba(148, 163, 184, 0.18);
    --cv-radius-card: 16px;
    --cv-radius-inner: 12px;
}

/* Genel sayfa ferahlığı */
.block-container {
    padding-top: 1.6rem !important;
    padding-bottom: 2.5rem !important;
    max-width: 1320px;
}

/* Başlık bloğu */
.cv-hero {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    margin-bottom: 1rem;
}
.cv-hero-title {
    font-size: clamp(1.55rem, 2.5vw, 2.1rem);
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.2;
    margin: 0;
    color: var(--text-color);
}
.cv-hero-accent {
    color: var(--cv-accent);
}
.cv-hero-sub {
    font-size: 0.94rem;
    opacity: 0.74;
    margin: 0;
    color: var(--text-color);
}

/* KPI şeridi */
.cv-kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.75rem;
    margin: 0.75rem 0 1.1rem 0;
}
.cv-kpi-card {
    background: var(--secondary-background-color);
    border: 1px solid var(--cv-border);
    border-radius: 14px;
    padding: 0.85rem 1rem;
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    transition: border-color 0.2s ease, transform 0.2s ease;
}
.cv-kpi-card:hover {
    border-color: var(--cv-accent-border);
    transform: translateY(-1px);
}
.cv-kpi-label {
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    opacity: 0.68;
    color: var(--text-color);
}
.cv-kpi-value {
    font-size: 1.32rem;
    font-weight: 700;
    line-height: 1.2;
    color: var(--text-color);
}
.cv-kpi-sub {
    font-size: 0.76rem;
    color: var(--cv-metallic);
    opacity: 0.92;
}

/* Streamlit bordered container -> KD Works kart stili */
div[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: var(--cv-radius-card) !important;
    border: 1px solid var(--cv-border) !important;
    background: var(--secondary-background-color) !important;
    transition: border-color 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
}
div[data-testid="stVerticalBlockBorderWrapper"]:hover {
    border-color: var(--cv-accent-border) !important;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.16);
}

/* Sabit 16:9 görsel konteyneri + kırık görsel fallback */
.cv-thumb-wrap {
    position: relative;
    width: 100%;
    aspect-ratio: 16 / 9;
    border-radius: var(--cv-radius-inner);
    overflow: hidden;
    background: linear-gradient(135deg, rgba(225, 29, 72, 0.16) 0%, rgba(15, 23, 42, 0.75) 55%, rgba(212, 163, 115, 0.18) 100%);
    border: 1px solid var(--cv-border);
    display: flex;
    align-items: center;
    justify-content: center;
    margin-bottom: 0.45rem;
}
.cv-thumb-fallback-label {
    position: absolute;
    font-size: 0.82rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    opacity: 0.65;
    color: var(--text-color);
    pointer-events: none;
    z-index: 1;
}
.cv-thumb-img {
    position: relative;
    z-index: 2;
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
    transition: transform 0.3s ease;
}
div[data-testid="stVerticalBlockBorderWrapper"]:hover .cv-thumb-img {
    transform: scale(1.02);
}

/* Meta rozetleri (pills / badges) */
.cv-meta-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.45rem;
    margin-bottom: 0.45rem;
}
.cv-badge-source {
    display: inline-flex;
    align-items: center;
    padding: 0.18rem 0.62rem;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0.01em;
    background: var(--cv-accent-soft);
    border: 1px solid var(--cv-accent-border);
    color: var(--text-color);
}
.cv-badge-time {
    display: inline-flex;
    align-items: center;
    padding: 0.18rem 0.56rem;
    border-radius: 999px;
    font-size: 0.74rem;
    background: var(--cv-metallic-soft);
    border: 1px solid rgba(212, 163, 115, 0.32);
    color: var(--text-color);
    opacity: 0.9;
}

/* Kart başlık ve özet tipografisi */
.cv-card-title {
    font-size: 1.08rem;
    font-weight: 650;
    line-height: 1.35;
    margin: 0 0 0.45rem 0;
    color: var(--text-color);
}
.cv-card-summary {
    font-size: 0.9rem;
    line-height: 1.55;
    opacity: 0.82;
    margin: 0 0 0.65rem 0;
    color: var(--text-color);
}

/* Boş durum (Empty State) */
.cv-empty-box {
    border: 1px dashed var(--cv-border);
    border-radius: var(--cv-radius-card);
    background: var(--secondary-background-color);
    padding: 2.2rem 1.5rem;
    text-align: center;
    margin: 1rem 0;
}
.cv-empty-icon {
    font-size: 2rem;
    margin-bottom: 0.4rem;
}
.cv-empty-title {
    font-size: 1.1rem;
    font-weight: 650;
    margin: 0 0 0.3rem 0;
    color: var(--text-color);
}
.cv-empty-desc {
    font-size: 0.9rem;
    opacity: 0.74;
    margin: 0;
    color: var(--text-color);
}

/* Okuma modu tipografisi */
.cv-reader-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-bottom: 0.85rem;
}
.cv-reader-title {
    font-size: 1.38rem;
    font-weight: 700;
    line-height: 1.3;
    margin: 0 0 0.7rem 0;
    color: var(--text-color);
}

/* Minimal KD Works marka imzası */
.cv-brand-footer {
    margin-top: 2rem;
    padding-top: 1rem;
    border-top: 1px solid var(--cv-border);
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.5rem;
    font-size: 0.78rem;
    opacity: 0.68;
    color: var(--text-color);
}
.cv-brand-mark {
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--cv-metallic);
}
.cv-sidebar-brand {
    font-size: 0.74rem;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    opacity: 0.7;
    text-align: center;
    padding-top: 0.35rem;
}

/* Responsive kırılımlar */
@media (max-width: 900px) {
    .cv-kpi-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}
@media (max-width: 600px) {
    .block-container {
        padding-top: 1rem !important;
        padding-left: 0.75rem !important;
        padding-right: 0.75rem !important;
    }
    .cv-kpi-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.55rem;
    }
    .cv-kpi-value {
        font-size: 1.12rem;
    }
    .cv-card-title {
        font-size: 1rem;
    }
}

/* Hareket hassasiyeti uyumu */
@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
        transition: none !important;
        transform: none !important;
    }
}
</style>
"""


def inject_custom_styles() -> None:
    """KD Works görsel stil katmanını sayfaya güvenli biçimde enjekte eder."""
    st.markdown(_KD_WORKS_CSS, unsafe_allow_html=True)
