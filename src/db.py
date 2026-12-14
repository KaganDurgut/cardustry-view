"""Thread-safe SQLite veritabanı yönetimi ve geriye uyumlu şema migrasyonu."""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from src.config import DB_PATH

logger = logging.getLogger(__name__)


@contextmanager
def _connect(db_path: str = DB_PATH) -> Iterator[sqlite3.Connection]:
    """Transaction yönetimli ve çıkışta bağlantıyı kesin olarak kapatan context manager."""
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str = DB_PATH) -> None:
    """Veritabanı tablolarını oluşturur ve eski şemaları veri kaybetmeden migre eder."""
    try:
        with _connect(db_path) as conn:
            cursor = conn.cursor()

            # 1. Favoriler tablosu (mevcut kurulumlarla uyumlu)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS favoriler (
                    link TEXT PRIMARY KEY,
                    kaynak TEXT,
                    baslik TEXT,
                    gorsel TEXT,
                    tarih TEXT,
                    ozet TEXT,
                    eklenme_tarihi TEXT
                )
                """
            )

            # Eski cardustry.db şemasında eklenme_tarihi sütunu yoksa veri kaybetmeden ekle
            cursor.execute("PRAGMA table_info(favoriler)")
            existing_columns = {row["name"] for row in cursor.fetchall()}
            if "eklenme_tarihi" not in existing_columns:
                cursor.execute("ALTER TABLE favoriler ADD COLUMN eklenme_tarihi TEXT")
                now_iso = datetime.now(timezone.utc).isoformat()
                cursor.execute(
                    "UPDATE favoriler SET eklenme_tarihi = ? WHERE eklenme_tarihi IS NULL",
                    (now_iso,),
                )
                logger.info("favoriler tablosuna eklenme_tarihi sütunu migre edildi.")

            # 2. AI analiz önbellek tablosu
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS ai_analiz_cache (
                    link TEXT PRIMARY KEY,
                    ozet_json TEXT NOT NULL,
                    etiketler_json TEXT NOT NULL,
                    duygu TEXT NOT NULL,
                    guncelleme_tarihi TEXT NOT NULL
                )
                """
            )
            conn.commit()
    except sqlite3.Error as exc:
        logger.exception("Veritabanı başlatma/migrasyon hatası: %s", exc)
        raise


def favori_ekle(haber: dict[str, Any], db_path: str = DB_PATH) -> tuple[bool, str | None]:
    """Bir haberi parametreli sorguyla favorilere ekler veya günceller."""
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        with _connect(db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO favoriler
                    (link, kaynak, baslik, gorsel, tarih, ozet, eklenme_tarihi)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    haber.get("Link", ""),
                    haber.get("Kaynak", ""),
                    haber.get("Başlık", ""),
                    haber.get("Görsel", ""),
                    haber.get("Tarih", ""),
                    haber.get("Özet", ""),
                    now_iso,
                ),
            )
            conn.commit()
        return True, None
    except sqlite3.Error as exc:
        logger.exception("Favori ekleme hatası: %s", exc)
        return False, str(exc)


def favori_cikar(link: str, db_path: str = DB_PATH) -> tuple[bool, str | None]:
    """Verilen linki favorilerden parametreli sorguyla siler."""
    try:
        with _connect(db_path) as conn:
            conn.execute("DELETE FROM favoriler WHERE link = ?", (link,))
            conn.commit()
        return True, None
    except sqlite3.Error as exc:
        logger.exception("Favori silme hatası: %s", exc)
        return False, str(exc)


def favorileri_getir(db_path: str = DB_PATH) -> list[dict[str, Any]]:
    """Tüm favori haberleri en son eklenenden başlayarak döndürür."""
    try:
        with _connect(db_path) as conn:
            cursor = conn.execute(
                """
                SELECT link, kaynak, baslik, gorsel, tarih, ozet, eklenme_tarihi
                FROM favoriler
                ORDER BY COALESCE(eklenme_tarihi, '') DESC, rowid DESC
                """
            )
            rows = cursor.fetchall()
            return [
                {
                    "Link": row["link"],
                    "Kaynak": row["kaynak"],
                    "Başlık": row["baslik"],
                    "Görsel": row["gorsel"],
                    "Tarih": row["tarih"],
                    "Özet": row["ozet"],
                    "Eklenme_Tarihi": row["eklenme_tarihi"],
                }
                for row in rows
            ]
    except sqlite3.Error as exc:
        logger.exception("Favorileri okuma hatası: %s", exc)
        return []


def ai_analiz_kaydet(link: str, analiz: dict[str, Any], db_path: str = DB_PATH) -> None:
    """Başarılı AI analiz sonucunu veritabanına önbellekler."""
    if not link or "hata" in analiz:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        with _connect(db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO ai_analiz_cache
                    (link, ozet_json, etiketler_json, duygu, guncelleme_tarihi)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    link,
                    json.dumps(analiz.get("ozet", []), ensure_ascii=False),
                    json.dumps(analiz.get("etiketler", []), ensure_ascii=False),
                    str(analiz.get("duygu", "Nötr")),
                    now_iso,
                ),
            )
            conn.commit()
    except sqlite3.Error as exc:
        logger.warning("AI önbellek yazma hatası: %s", exc)


def ai_analiz_getir(link: str, db_path: str = DB_PATH) -> dict[str, Any] | None:
    """Önceden kaydedilmiş AI analizini döndürür (yoksa None)."""
    if not link:
        return None
    try:
        with _connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT ozet_json, etiketler_json, duygu, guncelleme_tarihi
                FROM ai_analiz_cache
                WHERE link = ?
                """,
                (link,),
            ).fetchone()
            if not row:
                return None
            return {
                "ozet": json.loads(row["ozet_json"]),
                "etiketler": json.loads(row["etiketler_json"]),
                "duygu": row["duygu"],
                "guncelleme_tarihi": row["guncelleme_tarihi"],
                "from_cache": True,
            }
    except (sqlite3.Error, json.JSONDecodeError) as exc:
        logger.warning("AI önbellek okuma hatası: %s", exc)
        return None
