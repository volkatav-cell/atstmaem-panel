#!/usr/bin/env python3
"""
ATSTMAEM Kırklareli Merkez Arazisi — Dijital Parsel & Uzaktan Algılama İzleme Panosu
Tam otomatik veri güncelleme ve çevrimdışı HTML pano oluşturma betiği.

Kullanım:
    python scripts/update_all.py --base-dir /path/to/remote
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import csv
import datetime as dt
import io
import json
import math
import os
import re
import sys
import time
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd
import pyproj
import rasterio
import requests
from PIL import Image
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from shapely.geometry import Polygon, mapping
from shapely.ops import transform as shapely_transform

# ---------------------------------------------------------------------------
# Sabitler ve Eşlemeler
# ---------------------------------------------------------------------------
STAC_URL = "https://earth-search.aws.element84.com/v1/search"
OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_FORECAST = "https://api.open-meteo.com/v1/forecast"

AGRI_PARCELS = [
    ("1 PARSEL", "P1", "1 No'lu Parsel", "Üretim Parseli", 1),
    ("2 PARSEL", "P2", "2 No'lu Parsel", "Üretim Parseli", 2),
    ("3 PARSEL", "P3", "3 No'lu Parsel", "Üretim Parseli", 3),
    ("4 PARSEL", "P4", "4 No'lu Parsel", "Üretim Parseli", 4),
    ("5 PARSEL", "P5", "5 No'lu Parsel", "Üretim Parseli", 5),
    ("6 PARSEL", "P6", "6 No'lu Parsel", "Üretim Parseli", 6),
    ("7 PARSEL", "P7", "7 No'lu Parsel", "Üretim Parseli", 7),
    ("8 PARSEL", "P8", "8 No'lu Parsel", "Üretim Parseli", 8),
    ("BAĞ", "BAG", "Bağ Alanı", "Bahçe / Bağ", 9),
]

LANDMARK_PARCELS = [
    ("FUTBOL SAHASI", "FUTBOL", "Futbol Sahası", "Yerleşke"),
    ("İDARİ BİNA", "IDARI", "İdari Bina", "Yerleşke"),
    ("DEPO-ATÖLYE", "DEPO", "Depo - Atölye", "Yerleşke"),
    ("LOJMANLAR", "LOJMAN", "Lojmanlar", "Yerleşke"),
    ("GÜVENLİK KULÜBESİ", "GUVENLIK", "Güvenlik", "Yerleşke"),
    ("YEŞİ ALAN", "YESIL", "Yeşil Alan", "Yerleşke"),
]

AGRI_MAP = {raw: (code, name, cat, pid) for raw, code, name, cat, pid in AGRI_PARCELS}
LANDMARK_MAP = {raw: (code, name, cat) for raw, code, name, cat in LANDMARK_PARCELS}

TURKISH_MONTHS = {
    "oca": 1, "şub": 2, "sub": 2, "mar": 3, "nis": 4, "may": 5, "haz": 6,
    "tem": 7, "ağu": 8, "agu": 8, "eyl": 9, "eki": 10, "kas": 11, "ara": 12,
}

SEASON_TARGETS_2026 = [
    ("2026-03-15", "Erken İlkbahar"),
    ("2026-04-20", "İlkbahar / Ekim"),
    ("2026-05-25", "Vejetatif Gelişim"),
    ("2026-07-10", "Yaz Zirvesi"),
    ("2026-08-25", "Olgunlaşma / Hasat"),
]

DEFAULT_SHEET_ID = "1TZEiH9D1zJgaxuo2BIfmQl3MX8ztYbfOxVfEC-5-zQU"
BANNED_ORCHARD_TERMS = ("VISNE", "KAYISI", "MEYVE", "vişne", "kayısı", "meyvelik")


def sync_operations_csv(base_dir: Path, ops_csv_url: str = "") -> Path:
    """Merge optional Google Sheet CSV rows into data/tarimsal_islemler.csv."""
    csv_path = base_dir / "data" / "tarimsal_islemler.csv"
    cols = ["tarih", "alan_kodu", "islem_tipi", "urun", "cesit", "doz_miktar", "aciklama", "yil", "kaynak"]
    existing: list[dict] = []
    seen: set[tuple[str, str, str, str]] = set()

    def _norm_row(r: dict, default_src: str = "Arşiv") -> dict | None:
        t = (r.get("tarih") or "").strip()
        m_tr = re.match(r"^(\d{2})\.(\d{2})\.(\d{4})$", t)
        if m_tr:
            t = f"{m_tr.group(3)}-{m_tr.group(2)}-{m_tr.group(1)}"
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", t):
            return None
        code = (r.get("alan_kodu") or "").strip().upper()
        if not code or any(b in code for b in ("VISNE", "KAYISI", "MEYVE")):
            return None
        itype = (r.get("islem_tipi") or "Diğer").strip()
        desc = (r.get("aciklama") or "").strip()
        row = {
            "tarih": t,
            "alan_kodu": code,
            "islem_tipi": itype,
            "urun": (r.get("urun") or "—").strip(),
            "cesit": (r.get("cesit") or "—").strip(),
            "doz_miktar": (r.get("doz_miktar") or "—").strip(),
            "aciklama": desc,
            "yil": (r.get("yil") or t[:4]).strip() or t[:4],
            "kaynak": (r.get("kaynak") or default_src).strip() or default_src,
        }
        return row

    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                nr = _norm_row(r)
                if nr:
                    key = (nr["tarih"], nr["alan_kodu"], nr["islem_tipi"], nr["aciklama"].lower())
                    if key not in seen:
                        seen.add(key)
                        existing.append(nr)

    url = (ops_csv_url or os.environ.get("OPS_SHEET_CSV_URL", "")).strip()
    if url:
        try:
            resp = requests.get(url, timeout=20)
            resp.raise_for_status()
            text = resp.content.decode("utf-8-sig", errors="replace")
            if "<html" in text[:400].lower():
                print("[OPS] Uyarı: Google E-Tablo HTML döndü (paylaşım kapalı); yerel CSV korunuyor.")
            else:
                added = 0
                for r in csv.DictReader(io.StringIO(text)):
                    nr = _norm_row(r, default_src="Google E-Tablo")
                    if nr:
                        key = (nr["tarih"], nr["alan_kodu"], nr["islem_tipi"], nr["aciklama"].lower())
                        if key not in seen:
                            seen.add(key)
                            existing.append(nr)
                            added += 1
                print(f"[OPS] E-Tablo senkronize edildi (+{added} yeni satır, toplam {len(existing)}).")
        except Exception as exc:
            print(f"[OPS] E-Tablo çekilemedi ({exc}); yerel CSV korunuyor.")

    existing.sort(key=lambda x: (x["tarih"], x["alan_kodu"]), reverse=True)
    if existing:
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(existing)
    return csv_path


def load_parcel_events_from_ops(base_dir: Path) -> dict[str, list[dict]]:
    csv_path = base_dir / "data" / "tarimsal_islemler.csv"
    out: dict[str, list[dict]] = {}
    if not csv_path.exists():
        return out
    seen: dict[str, set[tuple[str, str]]] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            code = (r.get("alan_kodu") or "").strip().upper()
            t = (r.get("tarih") or "").strip()
            itype = (r.get("islem_tipi") or "").strip()
            urun = (r.get("urun") or "").strip()
            if not code or not re.match(r"^\d{4}-\d{2}-\d{2}$", t):
                continue
            s = seen.setdefault(code, set())
            if (t, itype) in s:
                continue
            s.add((t, itype))
            out.setdefault(code, []).append({
                "date": t,
                "year": int(t[:4]),
                "doy": dt.date.fromisoformat(t).timetuple().tm_yday,
                "type": itype,
                "label": f"{itype} ({urun})" if urun and urun != "—" else itype,
            })
    for code in out:
        out[code].sort(key=lambda x: x["date"])
    return out


# ---------------------------------------------------------------------------
# Yardımcı Fonksiyonlar
# ---------------------------------------------------------------------------
def clean_val(v):
    if v is None:
        return None
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, (np.floating,)):
        fv = float(v)
        return None if (math.isnan(fv) or math.isinf(fv)) else fv
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, str):
        s = v.strip()
        return s if s else None
    return v


def parse_events_from_text(text: str, ev_type: str) -> list[dict]:
    if not text:
        return []
    events = []
    # Pattern 1: DD.MM.YYYY or DD/MM/YYYY
    for m in re.finditer(r"(?<!\d)(\d{1,2})[./](\d{1,2})[./](202[1-6])(?!\d)", text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            iso = dt.date(y, mo, d).isoformat()
            events.append({"date": iso, "type": ev_type})
        except ValueError:
            pass
    # Pattern 2: DD-DD/MM/YYYY (e.g. 15-17/04/2026)
    for m in re.finditer(r"(?<!\d)(\d{1,2})-\d{1,2}/(\d{1,2})/(202[1-6])(?!\d)", text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            iso = dt.date(y, mo, d).isoformat()
            events.append({"date": iso, "type": ev_type})
        except ValueError:
            pass
    # Pattern 3: 17 kas 2025
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s+([a-zçğıöşüA-ZÇĞIÖŞÜ]{3,})\s+(202[1-6])(?!\d)", text):
        d, mword, y = int(m.group(1)), m.group(2).lower()[:3], int(m.group(3))
        mo = TURKISH_MONTHS.get(mword)
        if mo:
            try:
                iso = dt.date(y, mo, d).isoformat()
                events.append({"date": iso, "type": ev_type})
            except ValueError:
                pass
    return events


def read_excel_context(raw_dir: Path) -> tuple[dict, dict, dict]:
    """Read optional clean Excel files if present in raw_inputs/."""
    area_info = {}
    crop_history = {}
    soil_summary = {}

    alan_path = raw_dir / "alan_bilgileri_temiz.xlsx"
    if alan_path.exists():
        wb = openpyxl.load_workbook(alan_path, data_only=True)
        ws = wb["Alan_Bilgileri"]
        rows = list(ws.iter_rows(values_only=True))
        headers = [str(h).strip() if h else "" for h in rows[1]]
        idx = {h: i for i, h in enumerate(headers)}
        code_remap = {"VISNE_BAHCESI": "VISNE", "MEYVE_AGACLARI": "MEYVE"}
        for r in rows[2:]:
            if not r or not r[idx.get("alan_kodu", 0)]:
                continue
            code = code_remap.get(str(r[idx["alan_kodu"]]).strip(), str(r[idx["alan_kodu"]]).strip())
            area_info[code] = {
                "alan_buyuklugu_kayit": clean_val(r[idx.get("alan_buyuklugu", 4)]),
                "guncel_durum_kisa": clean_val(r[idx.get("guncel_durum_kisa", 5)]),
            }

    uretim_path = raw_dir / "uretim_kayitlari_2024_2026_temiz.xlsx"
    if uretim_path.exists():
        wb = openpyxl.load_workbook(uretim_path, data_only=True)
        ws = wb["Uretim_Ozet"]
        rows = list(ws.iter_rows(values_only=True))
        headers = [str(h).strip() if h else "" for h in rows[0]]
        idx = {h: i for i, h in enumerate(headers)}
        for r in rows[1:]:
            if not r or not r[idx["yil"]] or not r[idx["alan_kodu"]]:
                continue
            yil = str(r[idx["yil"]]).strip()
            code = str(r[idx["alan_kodu"]]).strip()
            rec = {
                "yil": int(yil) if yil.isdigit() else yil,
                "urunler": clean_val(r[idx["urunler"]]) or "",
                "cesitler": clean_val(r[idx["cesitler"]]) or "",
                "ekim_dikim": clean_val(r[idx["ekim_dikim"]]) or "",
                "gubreleme": clean_val(r[idx["gubreleme"]]) or "",
                "sulama": clean_val(r[idx["sulama"]]) or "",
                "hasat_verim": clean_val(r[idx["hasat_verim"]]) or "",
            }
            crop_history.setdefault(code, {})[yil] = rec

    toprak_path = raw_dir / "toprak_analizleri_temiz_ozet.xlsx"
    if toprak_path.exists():
        wb = openpyxl.load_workbook(toprak_path, data_only=True)
        ws = wb["Toprak_Ozet"]
        rows = list(ws.iter_rows(values_only=True))
        headers = [str(h).strip() if h else "" for h in rows[0]]
        idx = {h: i for i, h in enumerate(headers)}
        for r in rows[1:]:
            if not r or not r[idx["alan_kodu"]]:
                continue
            code = str(r[idx["alan_kodu"]]).strip()
            soil_summary[code] = {
                "analiz_yili": clean_val(r[idx.get("analiz_yili")]),
                "numune_sayisi": clean_val(r[idx.get("numune_sayisi")]),
                "pH": round(float(r[idx["pH"]]), 2) if clean_val(r[idx.get("pH")]) is not None else None,
                "pH_yorum": clean_val(r[idx.get("pH_yorum")]),
                "EC_dS_m": round(float(r[idx["EC_dS_m"]]), 2) if clean_val(r[idx.get("EC_dS_m")]) is not None else None,
                "kirec_yuzde": round(float(r[idx["kirec_yuzde"]]), 2) if clean_val(r[idx.get("kirec_yuzde")]) is not None else None,
                "OM_yuzde": round(float(r[idx["organik_madde_yuzde"]]), 2) if clean_val(r[idx.get("organik_madde_yuzde")]) is not None else None,
                "OM_yorum": clean_val(r[idx.get("OM_yorum")]),
                "P2O5": round(float(r[idx["P2O5_kg_da"]]), 2) if clean_val(r[idx.get("P2O5_kg_da")]) is not None else None,
                "P_yorum": clean_val(r[idx.get("P_yorum")]),
                "K2O": round(float(r[idx["K2O_kg_da"]]), 2) if clean_val(r[idx.get("K2O_kg_da")]) is not None else None,
                "K_yorum": clean_val(r[idx.get("K_yorum")]),
            }

    return area_info, crop_history, soil_summary


# ---------------------------------------------------------------------------
# Aşama 2A: KMZ Parse & GeoJSON Üretimi
# ---------------------------------------------------------------------------
def enrich_parcels_with_master_and_ops(base_dir: Path, fc: dict) -> dict:
    """Ensure GeoJSON events & metadata stay aligned with areas_master.json and tarimsal_islemler.csv."""
    master_path = base_dir / "data" / "areas_master.json"
    ops_events = load_parcel_events_from_ops(base_dir)
    master_by_code = {}
    if master_path.exists():
        master = json.loads(master_path.read_text(encoding="utf-8"))
        master_by_code = {a["code"]: a for a in master.get("areas", [])}

    for f in fc.get("features", []):
        props = f.get("properties", {})
        code = props.get("code", "")
        if not props.get("is_crop"):
            continue
        if code in master_by_code:
            ma = master_by_code[code]
            props["area_info"] = {
                "alan_buyuklugu_kayit": ma.get("area_text", ""),
                "guncel_durum_kisa": ma.get("current_status", ""),
            }
            if ma.get("soil_chemical"):
                props["soil_summary"] = ma["soil_chemical"]
            props["crop_history"] = {r["yil"]: r for r in ma.get("production_history", []) if r.get("yil")}
        if code in ops_events:
            props["events"] = ops_events[code]
    return fc


def build_or_load_parcels(base_dir: Path) -> dict:
    raw_dir = base_dir / "raw_inputs"
    geojson_path = base_dir / "data" / "parcels.geojson"
    kmz_path = raw_dir / "ENSTITU_ARAZI_PLANLI.kmz"

    if not kmz_path.exists():
        if geojson_path.exists():
            print(f"[2A] KMZ bulunamadı; mevcut {geojson_path} yüklenip güncel işlemlerle eşitleniyor...")
            fc = json.loads(geojson_path.read_text(encoding="utf-8"))
            fc = enrich_parcels_with_master_and_ops(base_dir, fc)
            geojson_path.write_text(json.dumps(fc, ensure_ascii=False, indent=2), encoding="utf-8")
            return fc
        raise FileNotFoundError(f"Ne {kmz_path} ne de {geojson_path} bulundu.")

    print("[2A] KMZ ve temiz Excel dosyaları okunuyor...")
    area_info, crop_history, soil_summary = read_excel_context(raw_dir)

    to_utm = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32635", always_xy=True).transform

    with zipfile.ZipFile(kmz_path) as zf:
        kml_name = next(n for n in zf.namelist() if n.endswith(".kml"))
        root = ET.fromstring(zf.read(kml_name))

    features = []
    for pm in root.iter():
        if not pm.tag.endswith("Placemark"):
            continue
        raw_name = next((c.text.strip() for c in pm if c.tag.endswith("name") and c.text), "")
        poly_el = next((c for c in pm.iter() if c.tag.endswith("Polygon")), None)
        if poly_el is None:
            continue
        coord_el = next((c for c in poly_el.iter() if c.tag.endswith("coordinates") and c.text), None)
        if coord_el is None:
            continue
        pts = []
        for tok in coord_el.text.strip().split():
            parts = tok.split(",")
            if len(parts) >= 2:
                pts.append((float(parts[0]), float(parts[1])))
        if len(pts) < 3:
            continue
        if pts[0] != pts[-1]:
            pts.append(pts[0])
        geom_wgs = Polygon(pts)
        if not geom_wgs.is_valid:
            geom_wgs = geom_wgs.buffer(0)
        geom_utm = shapely_transform(to_utm, geom_wgs)
        area_da = round(geom_utm.area / 1000.0, 2)
        c_wgs = geom_wgs.centroid

        if raw_name in AGRI_MAP:
            code, name, cat, pid = AGRI_MAP[raw_name]
            is_crop = True
        elif raw_name in LANDMARK_MAP:
            code, name, cat = LANDMARK_MAP[raw_name]
            pid = 0
            is_crop = False
        else:
            continue

        ch = crop_history.get(code, {})
        # Extract deduplicated events for 2021-2026
        ev_seen = {}
        for yk, rec in ch.items():
            for ev in (
                parse_events_from_text(rec.get("ekim_dikim", ""), "Ekim")
                + parse_events_from_text(rec.get("gubreleme", ""), "Gübreleme")
                + parse_events_from_text(rec.get("hasat_verim", ""), "Hasat")
            ):
                key = (ev["date"], ev["type"])
                if key not in ev_seen:
                    ev_seen[key] = {
                        "date": ev["date"],
                        "year": int(ev["date"][:4]),
                        "doy": dt.date.fromisoformat(ev["date"]).timetuple().tm_yday,
                        "type": ev["type"],
                        "label": f"{ev['type']} ({rec.get('urunler', '')})".strip(),
                    }
        events = sorted(ev_seen.values(), key=lambda x: x["date"])

        props = {
            "parcel_id": pid,
            "code": code,
            "name": name,
            "raw_kmz_name": raw_name,
            "category": cat,
            "is_crop": is_crop,
            "area_da": area_da,
            "centroid_lon": round(c_wgs.x, 6),
            "centroid_lat": round(c_wgs.y, 6),
            "area_info": area_info.get(code, {}),
            "crop_history": ch,
            "soil_summary": soil_summary.get(code, {}),
            "events": events,
        }
        features.append({
            "type": "Feature",
            "properties": props,
            "geometry": mapping(geom_wgs),
        })

    # Sort agricultural parcels first by parcel_id, then landmarks
    features.sort(key=lambda f: (0 if f["properties"]["is_crop"] else 1, f["properties"]["parcel_id"], f["properties"]["code"]))

    fc = {"type": "FeatureCollection", "features": features}
    fc = enrich_parcels_with_master_and_ops(base_dir, fc)
    geojson_path.parent.mkdir(parents=True, exist_ok=True)
    geojson_path.write_text(json.dumps(fc, ensure_ascii=False, indent=2), encoding="utf-8")
    agri_count = sum(1 for f in features if f["properties"]["is_crop"])
    lm_count = sum(1 for f in features if not f["properties"]["is_crop"])
    total_da = sum(f["properties"]["area_da"] for f in features if f["properties"]["is_crop"])
    print(f"[2A] {agri_count} tarımsal parsel ({total_da:.1f} da) + {lm_count} yerleşke yapısı -> {geojson_path}")
    return fc


# ---------------------------------------------------------------------------
# Aşama 2B: Sentinel-2 L2A STAC + COG Okuma + İndeks + Homojenlik
# ---------------------------------------------------------------------------
def stac_search_s2(bbox: list[float], start_date: str, end_date: str) -> list[dict]:
    url = STAC_URL
    body = {
        "collections": ["sentinel-2-l2a"],
        "bbox": bbox,
        "datetime": f"{start_date}T00:00:00Z/{end_date}T23:59:59Z",
        "query": {"eo:cloud_cover": {"lt": 45}},
        "limit": 200,
    }
    all_items = []
    while True:
        r = requests.post(url, json=body, timeout=30)
        r.raise_for_status()
        data = r.json()
        feats = data.get("features", [])
        if not feats:
            break
        all_items.extend(feats)
        nxt = next((l for l in data.get("links", []) if l.get("rel") == "next"), None)
        if not nxt:
            break
        if nxt.get("method", "POST").upper() == "POST":
            if nxt.get("merge"):
                body.update(nxt.get("body", {}))
            else:
                body = nxt.get("body", body)
            url = nxt.get("href", url)
        else:
            break

    # Filter & deduplicate by calendar date, preferring MGRS-35TNG and lowest cloud cover
    needed = {"blue", "red", "rededge1", "nir", "swir16", "scl"}
    by_date = {}
    for item in all_items:
        assets = item.get("assets", {})
        if not needed.issubset(assets.keys()):
            continue
        props = item.get("properties", {})
        date_str = props.get("datetime", "")[:10]
        if not date_str:
            continue
        cloud = float(props.get("eo:cloud_cover", 100.0))
        is_tng = 0 if props.get("grid:code") == "MGRS-35TNG" else 1
        score = (is_tng, cloud)
        if date_str not in by_date or score < by_date[date_str][0]:
            by_date[date_str] = (score, item)

    return [v[1] for _, v in sorted(by_date.items(), key=lambda kv: kv[0])]


def read_cog_window(href: str, transform, width: int, height: int, resampling: Resampling) -> np.ndarray:
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
        GDAL_HTTP_TIMEOUT="30",
        GDAL_HTTP_MAX_RETRY="3",
        GDAL_HTTP_RETRY_DELAY="1",
    ):
        with rasterio.open(href) as src:
            with WarpedVRT(
                src,
                crs="EPSG:32635",
                transform=transform,
                width=width,
                height=height,
                resampling=resampling,
            ) as vrt:
                return vrt.read()


def process_single_s2_item(item: dict, transform, width: int, height: int, agri_mask: np.ndarray):
    props = item["properties"]
    assets = item["assets"]
    date_str = props["datetime"][:10]
    cloud_pct = float(props.get("eo:cloud_cover", 0.0))

    # Step 1: Read SCL only and check clear pixel fraction over agricultural parcels
    try:
        scl = read_cog_window(assets["scl"]["href"], transform, width, height, Resampling.nearest)[0]
    except Exception as exc:
        return ("error", date_str, str(exc))

    clear = np.isin(scl, [4, 5, 6, 7])
    valid_frac = float(clear[agri_mask].mean())
    if valid_frac < 0.85:
        return ("cloudy", date_str, valid_frac)

    # Step 2: Read spectral bands
    band_defs = [
        ("blue", Resampling.nearest),
        ("red", Resampling.nearest),
        ("rededge1", Resampling.bilinear),
        ("nir", Resampling.nearest),
        ("swir16", Resampling.bilinear),
    ]
    raw_bands = {}
    scales = {}
    rb_offsets = {}
    try:
        for bname, resamp in band_defs:
            asset = assets[bname]
            raw_bands[bname] = read_cog_window(asset["href"], transform, width, height, resamp)[0].astype(np.float32)
            rb = (asset.get("raster:bands") or [{}])[0]
            scales[bname] = float(rb.get("scale") if rb.get("scale") is not None else 0.0001)
            rb_offsets[bname] = float(rb.get("offset") if rb.get("offset") is not None else 0.0)
    except Exception as exc:
        return ("error", date_str, str(exc))

    # Element84 COGs often report raster:bands offset=-0.1 even after boa_offset_applied=True already removed +1000 DN
    boa_applied = props.get("earthsearch:boa_offset_applied")
    blue_nz = raw_bands["blue"][raw_bands["blue"] > 0]
    blue_has_offset = (
        (rb_offsets["blue"] == -0.1)
        and (boa_applied is not True)
        and (blue_nz.size > 0 and float(blue_nz.min()) >= 1000.0)
    )
    sr = {}
    for bname, _ in band_defs:
        eff_off = -0.1 if (blue_has_offset and rb_offsets[bname] == -0.1) else 0.0
        raw = raw_bands[bname]
        arr = np.where(raw == 0, np.nan, raw * scales[bname] + eff_off)
        sr[bname] = np.clip(arr, 0.0001, 1.0)

    valid = clear & np.isfinite(sr["blue"]) & np.isfinite(sr["red"]) & np.isfinite(sr["rededge1"]) & np.isfinite(sr["nir"]) & np.isfinite(sr["swir16"])
    with np.errstate(divide="ignore", invalid="ignore"):
        ndvi = np.where(valid, (sr["nir"] - sr["red"]) / (sr["nir"] + sr["red"]), np.nan)
        ndre = np.where(valid, (sr["nir"] - sr["rededge1"]) / (sr["nir"] + sr["rededge1"]), np.nan)
        ndmi = np.where(valid, (sr["nir"] - sr["swir16"]) / (sr["nir"] + sr["swir16"]), np.nan)
        bsi = np.where(
            valid,
            ((sr["swir16"] + sr["red"]) - (sr["nir"] + sr["blue"]))
            / ((sr["swir16"] + sr["red"]) + (sr["nir"] + sr["blue"])),
            np.nan,
        )

    return (
        "ok",
        date_str,
        {
            "item": item,
            "date": date_str,
            "year": int(date_str[:4]),
            "month": int(date_str[5:7]),
            "doy": dt.date.fromisoformat(date_str).timetuple().tm_yday,
            "item_id": item["id"],
            "scene_cloud_pct": round(cloud_pct, 2),
            "valid_frac": round(valid_frac, 4),
            "ndvi": ndvi.astype(np.float32),
            "ndre": ndre.astype(np.float32),
            "ndmi": ndmi.astype(np.float32),
            "bsi": bsi.astype(np.float32),
        },
    )


def fetch_visual_b64(item: dict, transform, width: int, height: int) -> str | None:
    asset = item.get("assets", {}).get("visual")
    if not asset:
        return None
    try:
        arr = read_cog_window(asset["href"], transform, width, height, Resampling.nearest)
        # arr is (3, H, W) uint8
        rgb = np.transpose(arr[:3], (1, 2, 0)).astype(np.float32)
        # Mild 1-99 percentile contrast stretch per channel across non-zero pixels for crisp true-color look
        nz = rgb > 0
        if nz.any():
            p2 = np.percentile(rgb[nz], 2)
            p98 = np.percentile(rgb[nz], 98)
            if p98 > p2 + 10:
                rgb = np.clip((rgb - p2) * 255.0 / (p98 - p2), 0, 255)
        img = Image.fromarray(rgb.astype(np.uint8), mode="RGB")
        img = img.resize((width * 2, height * 2), Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=84, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception as exc:
        print(f"  [Uyarı] RGB görseli alınamadı ({item['id']}): {exc}")
        return None


def run_sentinel2_pipeline(base_dir: Path, fc: dict, incremental: bool = False) -> dict:
    to_utm = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32635", always_xy=True).transform
    to_wgs = pyproj.Transformer.from_crs("EPSG:32635", "EPSG:4326", always_xy=True).transform

    all_geoms_utm = []
    agri_geoms_utm = []
    for f in fc["features"]:
        p_wgs = Polygon(f["geometry"]["coordinates"][0])
        p_utm = shapely_transform(to_utm, p_wgs)
        all_geoms_utm.append((f, p_utm))
        if f["properties"]["is_crop"]:
            agri_geoms_utm.append((f, p_utm))

    minx = min(g.bounds[0] for _, g in all_geoms_utm) - 100.0
    miny = min(g.bounds[1] for _, g in all_geoms_utm) - 100.0
    maxx = max(g.bounds[2] for _, g in all_geoms_utm) + 100.0
    maxy = max(g.bounds[3] for _, g in all_geoms_utm) + 100.0

    # Snap to 10 m multiples
    minx = math.floor(minx / 10.0) * 10.0
    miny = math.floor(miny / 10.0) * 10.0
    maxx = math.ceil(maxx / 10.0) * 10.0
    maxy = math.ceil(maxy / 10.0) * 10.0

    width = int(round((maxx - minx) / 10.0))
    height = int(round((maxy - miny) / 10.0))
    transform = from_origin(minx, maxy, 10.0, 10.0)
    print(f"[2B] Ana 10 m grid (EPSG:32635): {width}x{height} px, bounds=({minx:.0f},{miny:.0f})-({maxx:.0f},{maxy:.0f})")

    # Rasterize 9 agricultural parcels
    shapes_strict = [(g, f["properties"]["parcel_id"]) for f, g in agri_geoms_utm]
    parcel_mask = rasterize(
        shapes_strict,
        out_shape=(height, width),
        transform=transform,
        fill=0,
        dtype=np.uint8,
        all_touched=False,
    )
    # Fallback all_touched=True for any tiny parcel with < 5 px
    for f, g in agri_geoms_utm:
        pid = f["properties"]["parcel_id"]
        if int((parcel_mask == pid).sum()) < 5:
            touched = rasterize(
                [(g, pid)],
                out_shape=(height, width),
                transform=transform,
                fill=0,
                dtype=np.uint8,
                all_touched=True,
            )
            parcel_mask = np.where((parcel_mask == 0) & (touched == pid), pid, parcel_mask)

    agri_mask = parcel_mask > 0
    px_counts = {f["properties"]["code"]: int((parcel_mask == f["properties"]["parcel_id"]).sum()) for f, _ in agri_geoms_utm}
    print(f"[2B] Tarımsal piksel sayıları ({int(agri_mask.sum())} toplam): {px_counts}")

    today_str = dt.date.today().isoformat()
    bbox_wgs = [27.2055, 41.6960, 27.2165, 41.7060]

    dd_path = base_dir / "data" / "dashboard_data.json"
    ts_path = base_dir / "data" / "sentinel2_timeseries.csv"
    if incremental and dd_path.exists() and ts_path.exists():
        print("[2B-INC] Artımlı mod: yalnızca son uydu geçişleri kontrol ediliyor...")
        prev_dd = json.loads(dd_path.read_text(encoding="utf-8"))
        prev_ts_df = pd.read_csv(ts_path)
        existing_dates = set(prev_ts_df["date"].astype(str))
        prev_last_date = str(prev_ts_df["date"].max())
        scan_start = (dt.date.fromisoformat(prev_last_date) - dt.timedelta(days=7)).isoformat()

        new_scenes = []
        try:
            cand_items = stac_search_s2(bbox_wgs, scan_start, today_str)
            fresh_items = [it for it in cand_items if it["properties"]["datetime"][:10] not in existing_dates and it["properties"]["datetime"][:10] > prev_last_date]
            print(f"[2B-INC] Son tarih {prev_last_date}; {len(fresh_items)} yeni aday sahne kontrol ediliyor...")
            if fresh_items:
                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                    for fut in concurrent.futures.as_completed([ex.submit(process_single_s2_item, it, transform, width, height, agri_mask) for it in fresh_items]):
                        st_code, _, payload = fut.result()
                        if st_code == "ok":
                            new_scenes.append(payload)
        except Exception as exc:
            print(f"  [Uyarı] Artımlı STAC kontrolü başarısız ({exc}); mevcut uydu serisi korunuyor.")

        parcel_lookup = [(f["properties"]["parcel_id"], f["properties"]["code"], f["properties"]["name"], f["properties"]["area_da"]) for f, _ in agri_geoms_utm]
        parcel_indices = {pid: np.where(parcel_mask == pid) for pid, _, _, _ in parcel_lookup}
        agri_rows, agri_cols = np.where(agri_mask)

        def q_inc(arr2d: np.ndarray, vmin: float, vmax: float) -> str:
            vals = arr2d[agri_rows, agri_cols]
            scaled = np.clip((vals - vmin) / (vmax - vmin), 0.0, 1.0) * 254.0 + 1.0
            u8 = np.where(np.isfinite(vals), np.round(scaled), 0).astype(np.uint8)
            return base64.b64encode(u8.tobytes()).decode("ascii")

        snapshots = list(prev_dd.get("snapshots_2026", []))
        rgb_backdrops = dict(prev_dd.get("rgb_backdrops", {}))
        ts_df = prev_ts_df
        if new_scenes:
            new_scenes.sort(key=lambda s: s["date"])
            new_rows = []
            for sc in new_scenes:
                for pid, code, _, _ in parcel_lookup:
                    rr, cc = parcel_indices[pid]
                    v_ndvi = sc["ndvi"][rr, cc]
                    m_ok = np.isfinite(v_ndvi)
                    n_ok = int(m_ok.sum())
                    if n_ok < 3:
                        continue
                    vals_ndvi = v_ndvi[m_ok]
                    new_rows.append({
                        "date": sc["date"], "year": sc["year"], "doy": sc["doy"],
                        "item_id": sc["item_id"], "scene_cloud_pct": sc["scene_cloud_pct"],
                        "valid_frac": sc["valid_frac"], "parcel_code": code, "n_valid_px": n_ok,
                        "ndvi_mean": round(float(np.mean(vals_ndvi)), 4),
                        "ndvi_std": round(float(np.std(vals_ndvi)), 4),
                        "ndvi_p10": round(float(np.percentile(vals_ndvi, 10)), 4),
                        "ndvi_p50": round(float(np.percentile(vals_ndvi, 50)), 4),
                        "ndvi_p90": round(float(np.percentile(vals_ndvi, 90)), 4),
                        "ndre_mean": round(float(np.nanmean(sc["ndre"][rr, cc][m_ok])), 4),
                        "ndmi_mean": round(float(np.nanmean(sc["ndmi"][rr, cc][m_ok])), 4),
                        "bsi_mean": round(float(np.nanmean(sc["bsi"][rr, cc][m_ok])), 4),
                    })
            if new_rows:
                ts_df = pd.concat([prev_ts_df, pd.DataFrame(new_rows)], ignore_index=True)
                ts_df = ts_df.drop_duplicates(subset=["date", "parcel_code"], keep="last").sort_values(["date", "parcel_code"])
                ts_df.to_csv(ts_path, index=False)
                newest = new_scenes[-1]
                snap_obj = {
                    "date": newest["date"], "label": "Son Temiz Görüntü",
                    "ndvi": q_inc(newest["ndvi"], -0.2, 0.9), "ndmi": q_inc(newest["ndmi"], -0.5, 0.6),
                    "ndre": q_inc(newest["ndre"], -0.1, 0.7), "bsi": q_inc(newest["bsi"], -0.5, 0.5),
                }
                if snapshots and snapshots[-1].get("label") == "Son Temiz Görüntü":
                    snapshots[-1] = snap_obj
                else:
                    snapshots.append(snap_obj)
                new_rgb = fetch_visual_b64(newest["item"], transform, width, height)
                if new_rgb:
                    rgb_backdrops["latest"] = {"date": newest["date"], "b64": new_rgb}
                print(f"[2B-INC] +{len(new_scenes)} yeni temiz tarih eklendi (güncel: {newest['date']}).")
        else:
            print(f"[2B-INC] {prev_last_date} sonrasında yeni bulutsuz geçiş yok; mevcut {len(existing_dates)} tarih korundu.")

        polygons_render = []
        for f, p_utm in all_geoms_utm:
            ext_utm = list(p_utm.exterior.coords)
            px_poly = [[round((x - minx) / 10.0, 2), round((maxy - y) / 10.0, 2)] for x, y in ext_utm]
            c_utm = p_utm.centroid
            polygons_render.append({
                "code": f["properties"]["code"], "name": f["properties"]["name"],
                "category": f["properties"]["category"], "is_crop": f["properties"]["is_crop"],
                "parcel_id": f["properties"]["parcel_id"], "area_da": f["properties"]["area_da"],
                "centroid_lon": f["properties"]["centroid_lon"], "centroid_lat": f["properties"]["centroid_lat"],
                "centroid_px": [round((c_utm.x - minx) / 10.0, 2), round((maxy - c_utm.y) / 10.0, 2)],
                "px_poly": px_poly, "area_info": f["properties"]["area_info"],
                "crop_history": f["properties"]["crop_history"], "soil_summary": f["properties"]["soil_summary"],
                "events": f["properties"]["events"],
            })

        all_dates = sorted(ts_df["date"].astype(str).unique())
        return {
            "grid": prev_dd["grid"],
            "rgb_backdrops": rgb_backdrops,
            "snapshots_2026": snapshots,
            "homogeneity_layers": prev_dd["homogeneity_layers"],
            "homogeneity_summary": prev_dd["homogeneity_summary"],
            "polygons": polygons_render,
            "timeseries_df": ts_df,
            "meta_s2": {"n_clear_dates": len(all_dates), "first_date": all_dates[0], "latest_date": all_dates[-1]},
        }

    print(f"[2B] Element84 STAC taranıyor (2021-01-01 .. {today_str})...")
    items = stac_search_s2(bbox_wgs, "2021-01-01", today_str)
    print(f"[2B] {len(items)} aday tarih bulundu; SCL bulut maskesi ve bantlar okunuyor...")

    clear_scenes = []
    n_cloudy = 0
    n_err = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(process_single_s2_item, it, transform, width, height, agri_mask) for it in items]
        for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            status, dstr, payload = fut.result()
            if status == "ok":
                clear_scenes.append(payload)
            elif status == "cloudy":
                n_cloudy += 1
            else:
                n_err += 1
            if i % 100 == 0 or i == len(futs):
                print(f"    İlerleme: {i}/{len(futs)} (temiz={len(clear_scenes)}, bulutlu={n_cloudy}, hata={n_err})")

    clear_scenes.sort(key=lambda s: s["date"])
    print(f"[2B] Toplam {len(clear_scenes)} temiz Sentinel-2 tarihi işlendi ({clear_scenes[0]['date']} .. {clear_scenes[-1]['date']}).")

    # Build sentinel2_timeseries.csv
    ts_rows = []
    parcel_lookup = [(f["properties"]["parcel_id"], f["properties"]["code"], f["properties"]["name"], f["properties"]["area_da"]) for f, _ in agri_geoms_utm]
    # Pre-index parcel pixels for fast slicing
    parcel_indices = {pid: np.where(parcel_mask == pid) for pid, _, _, _ in parcel_lookup}

    # For homogeneity: store per-parcel, per-year peak-canopy rel_prod arrays (Mar-Sep)
    rel_primary = {code: {} for _, code, _, _ in parcel_lookup}
    rel_fallback = {code: {} for _, code, _, _ in parcel_lookup}

    for sc in clear_scenes:
        ndvi_g = sc["ndvi"]
        ndre_g = sc["ndre"]
        ndmi_g = sc["ndmi"]
        bsi_g = sc["bsi"]
        is_season = 3 <= sc["month"] <= 9
        yr = sc["year"]

        for pid, code, pname, area_da in parcel_lookup:
            rr, cc = parcel_indices[pid]
            v_ndvi = ndvi_g[rr, cc]
            m_ok = np.isfinite(v_ndvi)
            n_ok = int(m_ok.sum())
            if n_ok < 3:
                continue
            vals_ndvi = v_ndvi[m_ok]
            vals_ndre = ndre_g[rr, cc][m_ok]
            vals_ndmi = ndmi_g[rr, cc][m_ok]
            vals_bsi = bsi_g[rr, cc][m_ok]

            ndvi_mean = float(np.mean(vals_ndvi))
            ndvi_std = float(np.std(vals_ndvi))
            ts_rows.append({
                "date": sc["date"],
                "year": yr,
                "doy": sc["doy"],
                "item_id": sc["item_id"],
                "scene_cloud_pct": sc["scene_cloud_pct"],
                "valid_frac": sc["valid_frac"],
                "parcel_code": code,
                "n_valid_px": n_ok,
                "ndvi_mean": round(ndvi_mean, 4),
                "ndvi_std": round(ndvi_std, 4),
                "ndvi_p10": round(float(np.percentile(vals_ndvi, 10)), 4),
                "ndvi_p50": round(float(np.percentile(vals_ndvi, 50)), 4),
                "ndvi_p90": round(float(np.percentile(vals_ndvi, 90)), 4),
                "ndre_mean": round(float(np.nanmean(vals_ndre)), 4),
                "ndmi_mean": round(float(np.nanmean(vals_ndmi)), 4),
                "bsi_mean": round(float(np.nanmean(vals_bsi)), 4),
            })

            if is_season and ndvi_mean > 0:
                cv_ratio = ndvi_std / ndvi_mean
                rel = np.where(m_ok, np.clip(100.0 * v_ndvi / ndvi_mean, 50.0, 150.0), np.nan)
                if ndvi_mean >= 0.45 and cv_ratio < 0.35:
                    rel_primary[code].setdefault(yr, []).append(rel)
                if ndvi_mean >= 0.30 and cv_ratio < 0.45:
                    rel_fallback[code].setdefault(yr, []).append(rel)

    ts_df = pd.DataFrame(ts_rows)
    ts_path = base_dir / "data" / "sentinel2_timeseries.csv"
    ts_df.to_csv(ts_path, index=False)
    print(f"[2B] Zaman serisi yazıldı: {ts_path} ({len(ts_df)} satır)")

    # Multi-Year Spatial Homogeneity (2021-2026 Mar-Sep Peak-Canopy Inter-Annual Stability)
    mean_rel_grid = np.full((height, width), np.nan, dtype=np.float32)
    temp_sd_grid = np.full((height, width), np.nan, dtype=np.float32)
    zone_grid = np.zeros((height, width), dtype=np.uint8)

    homog_rows = []
    for pid, code, pname, area_da in parcel_lookup:
        rr, cc = parcel_indices[pid]
        n_px = len(rr)
        yr_dict = rel_primary[code]
        if len(yr_dict) < 3 and len(rel_fallback[code]) > len(yr_dict):
            yr_dict = rel_fallback[code]

        n_years = len(yr_dict)
        n_act = sum(len(v) for v in yr_dict.values())
        if n_years == 0 or n_act == 0:
            homog_rows.append({
                "parcel_code": code,
                "parcel_name": pname,
                "area_da": area_da,
                "n_pixels": n_px,
                "n_active_dates": 0,
                "n_years": 0,
                "homogeneity_score_pct": 0.0,
                "strong_pct": 0.0,
                "weak_pct": 0.0,
                "unstable_pct": 0.0,
                "spatial_cv_pct": 0.0,
                "mean_temporal_sd": 0.0,
            })
            continue

        annual_maps = []
        for yr in sorted(yr_dict.keys()):
            yr_stack = np.vstack(yr_dict[yr])  # (n_dates_in_yr, n_px)
            with np.errstate(all="ignore"):
                annual_maps.append(np.nanmedian(yr_stack, axis=0))

        arr_y = np.vstack(annual_maps)  # (n_years, n_px)
        m_rel = np.nanmean(arr_y, axis=0)
        sd_rel = np.nanstd(arr_y, axis=0, ddof=1 if n_years > 1 else 0)
        sd_rel = np.where(np.isfinite(sd_rel), sd_rel, 0.0)

        z = np.zeros(n_px, dtype=np.uint8)
        for k in range(n_px):
            mv = m_rel[k]
            sv = sd_rel[k]
            if not np.isfinite(mv):
                z[k] = 4
            elif 95.0 <= mv <= 105.0 and sv <= 12.0:
                z[k] = 1
            elif mv > 105.0 and sv <= 14.0:
                z[k] = 2
            elif mv < 95.0:
                z[k] = 3
            else:
                z[k] = 4

        mean_rel_grid[rr, cc] = m_rel
        temp_sd_grid[rr, cc] = sd_rel
        zone_grid[rr, cc] = z

        homog_pct = 100.0 * float((z == 1).sum()) / n_px
        strong_pct = 100.0 * float((z == 2).sum()) / n_px
        weak_pct = 100.0 * float((z == 3).sum()) / n_px
        unstable_pct = 100.0 * float((z == 4).sum()) / n_px
        spatial_cv = 100.0 * float(np.nanstd(m_rel)) / max(float(np.nanmean(m_rel)), 1e-6)
        mean_tsd = float(np.nanmean(sd_rel))

        homog_rows.append({
            "parcel_code": code,
            "parcel_name": pname,
            "area_da": area_da,
            "n_pixels": n_px,
            "n_active_dates": n_act,
            "n_years": n_years,
            "homogeneity_score_pct": round(homog_pct, 1),
            "strong_pct": round(strong_pct, 1),
            "weak_pct": round(weak_pct, 1),
            "unstable_pct": round(unstable_pct, 1),
            "spatial_cv_pct": round(spatial_cv, 2),
            "mean_temporal_sd": round(mean_tsd, 2),
        })

    homog_df = pd.DataFrame(homog_rows)
    homog_path = base_dir / "data" / "parcel_homogeneity_summary.csv"
    homog_df.to_csv(homog_path, index=False)
    print(f"[2B] Homojenlik özeti yazıldı: {homog_path}")

    # Select 6 seasonal 2026 dates
    scenes_2026 = [s for s in clear_scenes if s["year"] == 2026]
    if not scenes_2026:
        scenes_2026 = clear_scenes[-6:]

    chosen = []
    chosen_dates = set()
    latest_scene = scenes_2026[-1]
    for target_str, label in SEASON_TARGETS_2026:
        t_date = dt.date.fromisoformat(target_str)
        best = min(
            scenes_2026,
            key=lambda s: abs((dt.date.fromisoformat(s["date"]) - t_date).days),
        )
        if best["date"] not in chosen_dates and best["date"] != latest_scene["date"]:
            chosen.append((best, label))
            chosen_dates.add(best["date"])

    # Always guarantee latest clear scene as final slider step
    chosen.append((latest_scene, "Son Temiz Görüntü"))
    chosen.sort(key=lambda pair: pair[0]["date"])

    # Peak summer 2026 scene for RGB backdrop (closest to 2026-07-10)
    t_july = dt.date(2026, 7, 10)
    summer_scene = min(
        scenes_2026,
        key=lambda s: abs((dt.date.fromisoformat(s["date"]) - t_july).days),
    )

    print(f"[2B] 2 RGB uydu altlığı indiriliyor: Yaz ({summer_scene['date']}) & Son ({latest_scene['date']})...")
    rgb_summer = fetch_visual_b64(summer_scene["item"], transform, width, height)
    rgb_latest = fetch_visual_b64(latest_scene["item"], transform, width, height)

    # Compact pixel extraction in row-major order over agri_mask
    agri_rows, agri_cols = np.where(agri_mask)
    agri_pids = parcel_mask[agri_rows, agri_cols].tolist()

    # Quantize helpers for ultra-compact uint8 arrays (plus exact float range)
    def q_arr(arr2d: np.ndarray, vmin: float, vmax: float) -> str:
        vals = arr2d[agri_rows, agri_cols]
        scaled = np.clip((vals - vmin) / (vmax - vmin), 0.0, 1.0) * 254.0 + 1.0
        u8 = np.where(np.isfinite(vals), np.round(scaled), 0).astype(np.uint8)
        return base64.b64encode(u8.tobytes()).decode("ascii")

    snapshots = []
    for sc, label in chosen:
        snapshots.append({
            "date": sc["date"],
            "label": label,
            "ndvi": q_arr(sc["ndvi"], -0.2, 0.9),
            "ndmi": q_arr(sc["ndmi"], -0.5, 0.6),
            "ndre": q_arr(sc["ndre"], -0.1, 0.7),
            "bsi": q_arr(sc["bsi"], -0.5, 0.5),
        })

    # Convert polygon vertices to both WGS84 & UTM pixel coordinates (col, row on master grid)
    polygons_render = []
    for f, p_utm in all_geoms_utm:
        ext_utm = list(p_utm.exterior.coords)
        px_poly = [[round((x - minx) / 10.0, 2), round((maxy - y) / 10.0, 2)] for x, y in ext_utm]
        c_utm = p_utm.centroid
        polygons_render.append({
            "code": f["properties"]["code"],
            "name": f["properties"]["name"],
            "category": f["properties"]["category"],
            "is_crop": f["properties"]["is_crop"],
            "parcel_id": f["properties"]["parcel_id"],
            "area_da": f["properties"]["area_da"],
            "centroid_lon": f["properties"]["centroid_lon"],
            "centroid_lat": f["properties"]["centroid_lat"],
            "centroid_px": [round((c_utm.x - minx) / 10.0, 2), round((maxy - c_utm.y) / 10.0, 2)],
            "px_poly": px_poly,
            "area_info": f["properties"]["area_info"],
            "crop_history": f["properties"]["crop_history"],
            "soil_summary": f["properties"]["soil_summary"],
            "events": f["properties"]["events"],
        })

    # Precompute pixel center lat/lon step (approx linear over 1 km domain is accurate to < 0.1 m)
    lon00, lat00 = to_wgs(minx + 5.0, maxy - 5.0)
    lon11, lat11 = to_wgs(minx + (width - 0.5) * 10.0, maxy - (height - 0.5) * 10.0)

    return {
        "grid": {
            "width": width,
            "height": height,
            "minx": minx,
            "miny": miny,
            "maxx": maxx,
            "maxy": maxy,
            "res_m": 10,
            "lon_tl": round(lon00, 6),
            "lat_tl": round(lat00, 6),
            "lon_br": round(lon11, 6),
            "lat_br": round(lat11, 6),
            "agri_r": base64.b64encode(agri_rows.astype(np.uint8).tobytes()).decode("ascii"),
            "agri_c": base64.b64encode(agri_cols.astype(np.uint8).tobytes()).decode("ascii"),
            "agri_pid": base64.b64encode(np.array(agri_pids, dtype=np.uint8).tobytes()).decode("ascii"),
            "n_agri_px": len(agri_pids),
        },
        "rgb_backdrops": {
            "summer": {"date": summer_scene["date"], "b64": rgb_summer},
            "latest": {"date": latest_scene["date"], "b64": rgb_latest},
        },
        "snapshots_2026": snapshots,
        "homogeneity_layers": {
            "zone_class": base64.b64encode(zone_grid[agri_rows, agri_cols].astype(np.uint8).tobytes()).decode("ascii"),
            "rel_prod": q_arr(mean_rel_grid, 70.0, 130.0),
            "temp_sd": q_arr(temp_sd_grid, 0.0, 30.0),
        },
        "homogeneity_summary": homog_rows,
        "polygons": polygons_render,
        "timeseries_df": ts_df,
        "meta_s2": {
            "n_clear_dates": len(clear_scenes),
            "first_date": clear_scenes[0]["date"],
            "latest_date": latest_scene["date"],
        },
    }


# ---------------------------------------------------------------------------
# Aşama 2C: Open-Meteo Arşiv & 7 Günlük Tahmin
# ---------------------------------------------------------------------------
def _fetch_json_with_retry(url: str, params: dict, delays=(3, 8, 15)) -> dict:
    last_exc = None
    for attempt in range(len(delays) + 1):
        try:
            r = requests.get(url, params=params, timeout=30)
            if r.status_code in (429, 500, 502, 503, 504) and attempt < len(delays):
                wait_s = delays[attempt]
                print(f"  [Uyarı] Open-Meteo HTTP {r.status_code}, {wait_s} sn sonra yeniden deneniyor...")
                time.sleep(wait_s)
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < len(delays):
                wait_s = delays[attempt]
                print(f"  [Uyarı] Open-Meteo bağlantı hatası ({exc}), {wait_s} sn sonra yeniden deneniyor...")
                time.sleep(wait_s)
            else:
                raise last_exc


def run_weather_pipeline(base_dir: Path, lat: float, lon: float) -> dict:
    today = dt.date.today()
    w_path = base_dir / "data" / "weather_daily_2021_2026.csv"
    fields = ",".join([
        "temperature_2m_max",
        "temperature_2m_min",
        "temperature_2m_mean",
        "precipitation_sum",
        "et0_fao_evapotranspiration",
        "wind_speed_10m_max",
        "shortwave_radiation_sum",
    ])
    print(f"[2C] Open-Meteo arşiv + 7 günlük tahmin çekiliyor ({lat:.4f}K, {lon:.4f}D)...")

    wdf = None
    try:
        arch_params = {
            "latitude": round(lat, 5),
            "longitude": round(lon, 5),
            "start_date": "2021-01-01",
            "end_date": today.isoformat(),
            "daily": fields,
            "timezone": "Europe/Istanbul",
        }
        arch = _fetch_json_with_retry(OPEN_METEO_ARCHIVE, arch_params)["daily"]

        fc_params = {
            "latitude": round(lat, 5),
            "longitude": round(lon, 5),
            "daily": fields,
            "timezone": "Europe/Istanbul",
            "past_days": 14,
            "forecast_days": 7,
        }
        fc = _fetch_json_with_retry(OPEN_METEO_FORECAST, fc_params)["daily"]

        by_date = {}
        keys = [
            "temperature_2m_max", "temperature_2m_min", "temperature_2m_mean",
            "precipitation_sum", "et0_fao_evapotranspiration",
            "wind_speed_10m_max", "shortwave_radiation_sum",
        ]

        for i, d in enumerate(arch["time"]):
            rec = {"date": d, "source": "archive"}
            all_ok = True
            for k in keys:
                val = arch[k][i]
                rec[k] = val
                if val is None:
                    all_ok = False
            if all_ok:
                by_date[d] = rec

        for i, d in enumerate(fc["time"]):
            rec = {"date": d, "source": "forecast" if d > today.isoformat() else "recent"}
            for k in keys:
                rec[k] = fc[k][i]
            if d not in by_date or d > today.isoformat():
                by_date[d] = rec

        rows = []
        for d in sorted(by_date.keys()):
            r = by_date[d]
            tmax = float(r["temperature_2m_max"] or 0.0)
            tmin = float(r["temperature_2m_min"] or 0.0)
            tmean = float(r["temperature_2m_mean"] if r["temperature_2m_mean"] is not None else (tmax + tmin) / 2.0)
            precip = float(r["precipitation_sum"] or 0.0)
            et0 = float(r["et0_fao_evapotranspiration"] or 0.0)
            wind = float(r["wind_speed_10m_max"] or 0.0)
            rad = float(r["shortwave_radiation_sum"] or 0.0)
            wb = round(precip - et0, 2)
            gdd = round(max(0.0, tmean - 8.0), 2)
            if d >= today.isoformat():
                spray = "Yağışlı" if precip >= 1.0 else ("Rüzgârlı" if wind >= 18.0 else "Uygun")
            else:
                spray = ""
            rows.append({
                "date": d,
                "year": int(d[:4]),
                "month": int(d[5:7]),
                "source": r["source"],
                "temperature_2m_max": round(tmax, 1),
                "temperature_2m_min": round(tmin, 1),
                "temperature_2m_mean": round(tmean, 1),
                "precipitation_sum": round(precip, 2),
                "et0_fao_evapotranspiration": round(et0, 2),
                "water_balance_mm": wb,
                "wind_speed_10m_max": round(wind, 1),
                "shortwave_radiation_sum": round(rad, 2),
                "gdd_base8": gdd,
                "spray_status": spray,
            })

        wdf = pd.DataFrame(rows)
        wdf.to_csv(w_path, index=False)
        print(f"[2C] Meteoroloji verisi yazıldı: {w_path} ({len(wdf)} gün, {wdf['date'].min()} .. {wdf['date'].max()})")
    except Exception as exc:
        if w_path.exists():
            print(f"  [Uyarı] Open-Meteo alınamadı ({exc}); mevcut yerel {w_path} kullanılıyor.")
            wdf = pd.read_csv(w_path)
            wdf["spray_status"] = wdf["spray_status"].fillna("")
        else:
            raise

    # Summaries for dashboard JSON
    obs = wdf[wdf["source"] != "forecast"].copy()
    last14 = obs.tail(14)
    w_2026 = obs[obs["year"] == 2026]
    w_2025 = obs[obs["year"] == 2025]
    # Same YTD window in 2025 for fair annual comparison
    last_obs_md = obs["date"].max()[5:]
    w_2025_ytd = w_2025[w_2025["date"].str.slice(5) <= last_obs_md]

    monthly = {}
    for y in [2024, 2025, 2026]:
        sub = obs[obs["year"] == y]
        m_list = []
        cum_wb = 0.0
        for m in range(1, 13):
            ms = sub[sub["month"] == m]
            if len(ms) == 0:
                m_list.append({"month": m, "precip": 0.0, "et0": 0.0, "wb": 0.0, "cum_wb": round(cum_wb, 1), "gdd": 0.0})
            else:
                p = float(ms["precipitation_sum"].sum())
                e = float(ms["et0_fao_evapotranspiration"].sum())
                wb = p - e
                cum_wb += wb
                m_list.append({
                    "month": m,
                    "precip": round(p, 1),
                    "et0": round(e, 1),
                    "wb": round(wb, 1),
                    "cum_wb": round(cum_wb, 1),
                    "gdd": round(float(ms["gdd_base8"].sum()), 0),
                })
        monthly[str(y)] = m_list

    forecast_7d = wdf[wdf["date"] >= today.isoformat()].head(7).copy()
    for idx_r, row_r in forecast_7d.iterrows():
        if not row_r["spray_status"]:
            p_v = float(row_r["precipitation_sum"])
            w_v = float(row_r["wind_speed_10m_max"])
            forecast_7d.at[idx_r, "spray_status"] = "Yağışlı" if p_v >= 1.0 else ("Rüzgârlı" if w_v >= 18.0 else "Uygun")
    forecast_7d = forecast_7d.to_dict(orient="records")

    return {
        "kpis": {
            "obs_end_date": obs["date"].max(),
            "last14_precip_mm": round(float(last14["precipitation_sum"].sum()), 1),
            "last14_et0_mm": round(float(last14["et0_fao_evapotranspiration"].sum()), 1),
            "last14_wb_mm": round(float(last14["water_balance_mm"].sum()), 1),
            "ytd_2026_precip_mm": round(float(w_2026["precipitation_sum"].sum()), 1),
            "ytd_2025_precip_mm": round(float(w_2025_ytd["precipitation_sum"].sum()), 1),
            "ytd_2026_et0_mm": round(float(w_2026["et0_fao_evapotranspiration"].sum()), 1),
            "ytd_2026_gdd": round(float(w_2026["gdd_base8"].sum()), 0),
        },
        "monthly": monthly,
        "last30_daily": obs.tail(30)[["date", "precipitation_sum", "et0_fao_evapotranspiration", "temperature_2m_mean", "water_balance_mm"]].to_dict(orient="records"),
        "forecast_7d": forecast_7d,
    }


# ---------------------------------------------------------------------------
# Aşama 2D: Çevrimdışı Tek-Dosya HTML Pano Üretimi
# ---------------------------------------------------------------------------
def build_dashboard_json(s2_out: dict, weather_out: dict) -> dict:
    ts_df: pd.DataFrame = s2_out["timeseries_df"]

    # Organize timeseries cleanly for fast JS lookup:
    # 1) All dates per parcel for 2024-2026
    # 2) Historical 2021-2023 DOY envelope (15-day bins) per parcel & index
    ts_by_parcel = {}
    all_codes = ["ALL"] + [p[1] for p in AGRI_PARCELS]
    metrics = ["ndvi", "ndmi", "ndre", "bsi"]

    # Compute weighted/mean ALL series across all 12 agri parcels per date
    all_agg = (
        ts_df.groupby(["date", "year", "doy"], as_index=False)
        .agg({
            "ndvi_mean": "mean",
            "ndmi_mean": "mean",
            "ndre_mean": "mean",
            "bsi_mean": "mean",
            "ndvi_std": "mean",
        })
    )
    all_agg["parcel_code"] = "ALL"

    combined_df = pd.concat([ts_df, all_agg], ignore_index=True)

    for code in all_codes:
        sub = combined_df[combined_df["parcel_code"] == code].sort_values("date")
        years_24_26 = {}
        for y in [2024, 2025, 2026]:
            sy = sub[sub["year"] == y]
            years_24_26[str(y)] = [
                {
                    "d": r["date"],
                    "doy": int(r["doy"]),
                    "ndvi": round(float(r["ndvi_mean"]), 3),
                    "ndmi": round(float(r["ndmi_mean"]), 3),
                    "ndre": round(float(r["ndre_mean"]), 3),
                    "bsi": round(float(r["bsi_mean"]), 3),
                }
                for _, r in sy.iterrows()
            ]
        # 2021-2023 DOY binned envelope (16-day bins)
        hist = sub[sub["year"].isin([2021, 2022, 2023])]
        env = {}
        for m in metrics:
            col = f"{m}_mean"
            bins = []
            for start_doy in range(1, 366, 15):
                end_doy = min(366, start_doy + 14)
                hb = hist[(hist["doy"] >= start_doy) & (hist["doy"] <= end_doy)][col].dropna()
                if len(hb) > 0:
                    bins.append([
                        start_doy + 7,
                        round(float(hb.min()), 3),
                        round(float(hb.mean()), 3),
                        round(float(hb.max()), 3),
                    ])
            env[m] = bins

        # Latest vs previous pass & same DOY 2025
        sub_26 = sub[sub["year"] == 2026]
        latest_row = sub.iloc[-1] if len(sub) else None
        prev_row = sub.iloc[-2] if len(sub) >= 2 else None
        y25_same = None
        if latest_row is not None:
            sub_25 = sub[sub["year"] == 2025]
            if len(sub_25):
                idx25 = (sub_25["doy"] - int(latest_row["doy"])).abs().idxmin()
                cand = sub_25.loc[idx25]
                if abs(int(cand["doy"]) - int(latest_row["doy"])) <= 25:
                    y25_same = cand

        summary_stats = {}
        if latest_row is not None:
            summary_stats = {
                "latest_date": latest_row["date"],
                "ndvi": round(float(latest_row["ndvi_mean"]), 3),
                "ndmi": round(float(latest_row["ndmi_mean"]), 3),
                "ndre": round(float(latest_row["ndre_mean"]), 3),
                "bsi": round(float(latest_row["bsi_mean"]), 3),
                "ndvi_std": round(float(latest_row["ndvi_std"]), 3) if pd.notna(latest_row["ndvi_std"]) else None,
                "d_prev_ndvi": round(float(latest_row["ndvi_mean"] - prev_row["ndvi_mean"]), 3) if prev_row is not None else None,
                "d_prev_ndmi": round(float(latest_row["ndmi_mean"] - prev_row["ndmi_mean"]), 3) if prev_row is not None else None,
                "d_2025_ndvi": round(float(latest_row["ndvi_mean"] - y25_same["ndvi_mean"]), 3) if y25_same is not None else None,
                "d_2025_ndmi": round(float(latest_row["ndmi_mean"] - y25_same["ndmi_mean"]), 3) if y25_same is not None else None,
                "y25_ref_date": y25_same["date"] if y25_same is not None else None,
            }

        ts_by_parcel[code] = {
            "years": years_24_26,
            "env_21_23": env,
            "latest": summary_stats,
        }

    return {
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "meta": {
            "institute": "ATSTMAEM · Kırklareli Merkez Arazisi",
            "n_clear_dates": s2_out["meta_s2"]["n_clear_dates"],
            "first_s2_date": s2_out["meta_s2"]["first_date"],
            "latest_s2_date": s2_out["meta_s2"]["latest_date"],
            "n_agri_parcels": len(AGRI_PARCELS),
            "total_agri_da": round(sum(p["area_da"] for p in s2_out["polygons"] if p["is_crop"]), 1),
        },
        "grid": s2_out["grid"],
        "rgb_backdrops": s2_out["rgb_backdrops"],
        "snapshots_2026": s2_out["snapshots_2026"],
        "homogeneity_layers": s2_out["homogeneity_layers"],
        "homogeneity_summary": s2_out["homogeneity_summary"],
        "polygons": s2_out["polygons"],
        "timeseries": ts_by_parcel,
        "weather": weather_out,
    }


OFFLINE_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>ATSTMAEM · Merkez Arazi Dijital Parsel &amp; Uzaktan Algılama Panosu</title>
<style>
  :root {
    --bg: #0b120d;
    --card: #121b14;
    --card-2: #17231a;
    --border: #223326;
    --text: #ecf3ec;
    --muted: #92a696;
    --lime: #a3e635;
    --lime-dim: rgba(163, 230, 53, 0.14);
    --emerald: #34d399;
    --amber: #fbbf24;
    --red: #f87171;
    --blue: #38bdf8;
    --purple: #c084fc;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    font-size: 13.5px;
    line-height: 1.45;
  }
  .wrap { max-width: 1420px; margin: 0 auto; padding: 14px 18px 36px; }
  header.topbar {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end;
    gap: 12px; padding-bottom: 12px; border-bottom: 1px solid var(--border);
  }
  .brand-kicker {
    font-size: 11px; letter-spacing: .12em; text-transform: uppercase;
    color: var(--lime); font-weight: 700; margin-bottom: 2px;
  }
  h1 {
    margin: 0; font-family: Georgia, "Times New Roman", serif;
    font-size: 24px; font-weight: 600; letter-spacing: -.01em;
  }
  .meta-strip { display: flex; flex-wrap: wrap; gap: 8px; font-size: 12px; color: var(--muted); }
  .pill-meta {
    background: var(--card); border: 1px solid var(--border);
    padding: 4px 10px; border-radius: 999px; font-variant-numeric: tabular-nums;
  }
  .pill-meta b { color: var(--text); }
  .parcel-bar {
    display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
    padding: 10px 0; border-bottom: 1px solid var(--border);
  }
  .parcel-btn {
    background: var(--card); color: var(--muted); border: 1px solid var(--border);
    padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 600;
    cursor: pointer; transition: all .15s;
  }
  .parcel-btn:hover { border-color: var(--lime); color: var(--text); }
  .parcel-btn.active {
    background: var(--lime-dim); color: var(--lime); border-color: var(--lime);
  }
  .tabs {
    display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 14px;
  }
  .tab-btn {
    background: var(--card); color: var(--muted); border: 1px solid var(--border);
    padding: 8px 15px; border-radius: 10px; font-size: 13px; font-weight: 600;
    cursor: pointer; transition: all .15s;
  }
  .tab-btn:hover { color: var(--text); border-color: #36523d; }
  .tab-btn.active {
    background: var(--lime); color: #0a140b; border-color: var(--lime);
  }
  .tab-pane { display: none; }
  .tab-pane.active { display: block; }
  .grid-main {
    display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(320px, 0.95fr); gap: 14px;
  }
  @media (max-width: 980px) { .grid-main { grid-template-columns: 1fr; } }
  .card {
    background: var(--card); border: 1px solid var(--border);
    border-radius: 12px; padding: 14px;
  }
  .card-title {
    font-size: 12px; text-transform: uppercase; letter-spacing: .08em;
    color: var(--lime); font-weight: 700; margin: 0 0 8px;
  }
  .controls-row {
    display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 10px;
  }
  select, input[type=range] {
    background: var(--card-2); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 5px 9px; font-size: 12px;
  }
  .btn-sm {
    background: var(--card-2); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 5px 10px; font-size: 12px; cursor: pointer;
  }
  .btn-sm:hover { border-color: var(--lime); color: var(--lime); }
  .btn-sm.active { background: var(--lime-dim); border-color: var(--lime); color: var(--lime); }
  .map-box {
    position: relative; background: #070c08; border: 1px solid var(--border);
    border-radius: 10px; overflow: hidden;
  }
  canvas.map-canvas {
    display: block; width: 100%; height: 470px; cursor: grab;
  }
  canvas.map-canvas:active { cursor: grabbing; }
  .tooltip {
    position: absolute; pointer-events: none; z-index: 20;
    background: rgba(11, 18, 13, 0.94); border: 1px solid var(--lime);
    color: var(--text); padding: 7px 10px; border-radius: 8px;
    font-size: 12px; box-shadow: 0 8px 24px rgba(0,0,0,.5);
    display: none; min-width: 175px;
  }
  .legend-bar {
    display: flex; align-items: center; gap: 8px; margin-top: 8px;
    font-size: 11.5px; color: var(--muted); flex-wrap: wrap;
  }
  .legend-grad {
    height: 10px; width: 170px; border-radius: 999px; border: 1px solid var(--border);
  }
  .slider-wrap {
    display: flex; align-items: center; gap: 10px; margin-top: 10px;
    padding: 8px 10px; background: var(--card-2); border-radius: 9px;
    border: 1px solid var(--border);
  }
  .slider-wrap input[type=range] { flex: 1; padding: 0; accent-color: var(--lime); }
  .kpi-grid {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-bottom: 10px;
  }
  .kpi-grid-4 {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-bottom: 12px;
  }
  @media (max-width: 780px) { .kpi-grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  .kpi-box {
    background: var(--card-2); border: 1px solid var(--border);
    border-radius: 9px; padding: 9px 11px;
  }
  .kpi-lbl { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }
  .kpi-val { font-size: 20px; font-weight: 700; font-variant-numeric: tabular-nums; margin: 2px 0; }
  .kpi-sub { font-size: 11.5px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .pos { color: var(--emerald); }
  .neg { color: var(--red); }
  .warn { color: var(--amber); }
  .note-box {
    background: rgba(163, 230, 53, 0.08); border: 1px solid rgba(163, 230, 53, 0.28);
    border-radius: 9px; padding: 10px 12px; font-size: 12.5px; margin-bottom: 10px;
  }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
  .chip {
    background: var(--card-2); border: 1px solid var(--border); border-radius: 7px;
    padding: 4px 8px; font-size: 11.5px;
  }
  .chip b { color: var(--lime); }
  .table-wrap { overflow-x: auto; margin-top: 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
  th, td {
    text-align: left; padding: 7px 9px; border-bottom: 1px solid var(--border); white-space: nowrap;
  }
  th { color: var(--muted); font-weight: 600; font-size: 11.5px; cursor: pointer; user-select: none; }
  th:hover { color: var(--lime); }
  tbody tr { cursor: pointer; transition: background .12s; }
  tbody tr:hover { background: var(--card-2); }
  tbody tr.selected-row { background: var(--lime-dim); }
  .bar-track { background: #0c140e; height: 9px; border-radius: 999px; overflow: hidden; display: flex; width: 160px; border: 1px solid var(--border); }
  .forecast-grid {
    display: grid; grid-template-columns: repeat(7, minmax(110px, 1fr)); gap: 8px; overflow-x: auto;
  }
  .fc-card {
    background: var(--card-2); border: 1px solid var(--border);
    border-radius: 9px; padding: 9px; text-align: center;
  }
  .badge {
    display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700;
  }
  .badge-ok { background: rgba(52, 211, 153, .16); color: var(--emerald); }
  .badge-wind { background: rgba(251, 191, 36, .16); color: var(--amber); }
  .badge-rain { background: rgba(56, 189, 248, .18); color: var(--blue); }
  svg.chart-svg { width: 100%; height: auto; display: block; }
  .split-2 { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(300px, 0.85fr); gap: 14px; }
  @media (max-width: 960px) { .split-2 { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<div class="wrap">
  <header class="topbar">
    <div>
      <div class="brand-kicker">ATSTMAEM · Kırklareli Merkez Arazisi</div>
      <h1>Dijital Parsel &amp; Uzaktan Algılama İzleme Panosu</h1>
    </div>
    <div class="meta-strip" id="metaStrip"></div>
  </header>

  <div class="parcel-bar" id="parcelBar"></div>

  <div class="tabs">
    <button class="tab-btn active" data-tab="map">1. Canlı Harita &amp; Parsel Durumu</button>
    <button class="tab-btn" data-tab="homog">2. Homojenlik &amp; Deneme Yeri Haritası</button>
    <button class="tab-btn" data-tab="season">3. Sezon Eğrisi &amp; Hava / Su Dengesi</button>
  </div>

  <!-- TAB 1 -->
  <section id="tab-map" class="tab-pane active">
    <div class="grid-main">
      <div class="card">
        <div class="controls-row">
          <span class="card-title" style="margin:0;margin-right:6px;">Uydu Katmanı</span>
          <select id="selIndex">
            <option value="ndvi">NDVI — Bitki Canlılığı</option>
            <option value="ndmi">NDMI — Su Stresi / Nem</option>
            <option value="ndre">NDRE — Klorofil / Azot</option>
            <option value="bsi">BSI — Çıplak Toprak</option>
          </select>
          <select id="selBackdrop">
            <option value="summer">Altlık: Yaz 2026 Uydu RGB</option>
            <option value="latest">Altlık: Son Tarih Uydu RGB</option>
            <option value="dark">Altlık: Sade Koyu Harita</option>
          </select>
          <label style="font-size:12px;color:var(--muted);display:flex;align-items:center;gap:6px;">
            Opaklık <input id="rngOpacity" type="range" min="0" max="100" value="82" style="width:76px;padding:0;" />
          </label>
          <button class="btn-sm" id="btnResetMap">Haritayı Sıfırla</button>
        </div>

        <div class="map-box">
          <canvas id="canvasMap" class="map-canvas"></canvas>
          <div id="tipMap" class="tooltip"></div>
        </div>

        <div class="slider-wrap">
          <span style="font-size:12px;color:var(--lime);font-weight:700;white-space:nowrap;">2026 Tarih:</span>
          <input id="rngDate" type="range" min="0" max="0" value="0" />
          <span id="lblDate" style="font-size:12.5px;font-weight:600;min-width:175px;text-align:right;"></span>
        </div>

        <div class="legend-bar" id="legendMap"></div>
      </div>

      <div class="card" id="parcelCard"></div>
    </div>

    <div class="card" style="margin-top:14px;">
      <div class="card-title">Tüm Parseller Karşılaştırma Tablosu (Son Temiz Geçiş &amp; Sezon Özeti)</div>
      <div class="table-wrap">
        <table id="tblParcels">
          <thead>
            <tr>
              <th data-sort="code">Kod</th>
              <th data-sort="name">Alan Adı</th>
              <th data-sort="area_da">Alan (da)</th>
              <th data-sort="crop26">2026 Ürün</th>
              <th data-sort="ndvi">Son NDVI</th>
              <th data-sort="d_prev">Önceki Geçiş Δ</th>
              <th data-sort="d_2025">2025 Aynı Dönem Δ</th>
              <th data-sort="ndmi">Son NDMI (Su)</th>
              <th data-sort="homog">Homojenlik %</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 2 -->
  <section id="tab-homog" class="tab-pane">
    <div class="split-2">
      <div class="card">
        <div class="controls-row">
          <span class="card-title" style="margin:0;margin-right:6px;">Çok Yıllık Stabilite (2021–2026 Mar–Eyl Zirve Örtü, Yıllar-Arası)</span>
          <button class="btn-sm active" data-hmode="zone">Deneme Zonları (4 Sınıf)</button>
          <button class="btn-sm" data-hmode="rel">Kalıcı Verimlilik Farkı (%)</button>
          <button class="btn-sm" data-hmode="sd">Yıllar Arası Dalgalanma (SD%)</button>
          <button class="btn-sm" id="btnResetHomog">Sıfırla</button>
        </div>
        <div class="map-box">
          <canvas id="canvasHomog" class="map-canvas"></canvas>
          <div id="tipHomog" class="tooltip"></div>
        </div>
        <div class="legend-bar" id="legendHomog"></div>
      </div>

      <div class="card">
        <div class="card-title">Deneme Yeri Seçimi &amp; Parsel Homojenlik Sıralaması</div>
        <div id="homogInsight" class="note-box"></div>
        <div class="table-wrap" style="margin-top:6px;">
          <table id="tblHomog">
            <thead>
              <tr>
                <th>Parsel</th>
                <th>Alan</th>
                <th>Homojen %</th>
                <th>Zon Dağılımı</th>
                <th>CV%</th>
                <th>Aktif Tarih</th>
              </tr>
            </thead>
            <tbody></tbody>
          </table>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 3 -->
  <section id="tab-season" class="tab-pane">
    <div class="card" style="margin-bottom:14px;">
      <div class="controls-row" style="justify-content:space-between;">
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
          <span class="card-title" style="margin:0;">Yıllar Arası Uydu Gelişim Eğrisi (2024–2026 vs. 2021–2023 Bandı)</span>
          <select id="selSeasonIdx">
            <option value="ndvi">NDVI — Bitki Canlılığı</option>
            <option value="ndmi">NDMI — Su Stresi</option>
            <option value="ndre">NDRE — Klorofil / Azot</option>
            <option value="bsi">BSI — Çıplak Toprak</option>
          </select>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:10px;font-size:12px;color:var(--muted);">
          <span><span style="color:#a3e635;">━━</span> 2026</span>
          <span><span style="color:#38bdf8;">━━</span> 2025</span>
          <span><span style="color:#fbbf24;">━━</span> 2024</span>
          <span><span style="color:#4b6352;">■</span> 2021–2023 Min–Maks</span>
        </div>
      </div>
      <div id="seasonChartWrap" style="position:relative;"></div>
      <div id="eventLegend" class="chips" style="margin-top:8px;"></div>
    </div>

    <div class="kpi-grid-4" id="weatherKpis"></div>

    <div class="card" style="margin-bottom:14px;">
      <div class="controls-row" style="justify-content:space-between;">
        <span class="card-title" style="margin:0;">Aylık Yağış vs. ET₀ ve Kümülatif Su Dengesi (Open-Meteo)</span>
        <div style="display:flex;gap:6px;">
          <button class="btn-sm" data-wyear="2024">2024</button>
          <button class="btn-sm" data-wyear="2025">2025</button>
          <button class="btn-sm active" data-wyear="2026">2026</button>
        </div>
      </div>
      <div id="weatherChartWrap"></div>
    </div>

    <div class="card">
      <div class="card-title">Önümüzdeki 7 Gün Saha &amp; İlaçlama Takvimi (Kırklareli Merkez)</div>
      <div class="forecast-grid" id="forecastGrid"></div>
    </div>
  </section>
</div>

<script>
const DATA = __DASHBOARD_JSON__;

// Decode base64 uint8 helpers
function b64ToU8(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
function dequant(u8, vmin, vmax) {
  const out = new Float32Array(u8.length);
  for (let i = 0; i < u8.length; i++) {
    out[i] = u8[i] === 0 ? NaN : vmin + ((u8[i] - 1) / 254.0) * (vmax - vmin);
  }
  return out;
}

const G = DATA.grid;
const agriR = b64ToU8(G.agri_r);
const agriC = b64ToU8(G.agri_c);
const agriPid = b64ToU8(G.agri_pid);
const N_PX = G.n_agri_px;

// Build (r,c) -> pixel index lookup for fast hover
const rcToIdx = new Int32Array(G.width * G.height).fill(-1);
for (let i = 0; i < N_PX; i++) {
  rcToIdx[agriR[i] * G.width + agriC[i]] = i;
}

const RANGES = {
  ndvi: [-0.2, 0.9],
  ndmi: [-0.5, 0.6],
  ndre: [-0.1, 0.7],
  bsi:  [-0.5, 0.5],
};

// Pre-decode snapshots & homogeneity layers
const snapshots = DATA.snapshots_2026.map(s => ({
  date: s.date,
  label: s.label,
  ndvi: dequant(b64ToU8(s.ndvi), -0.2, 0.9),
  ndmi: dequant(b64ToU8(s.ndmi), -0.5, 0.6),
  ndre: dequant(b64ToU8(s.ndre), -0.1, 0.7),
  bsi:  dequant(b64ToU8(s.bsi), -0.5, 0.5),
}));
const homZone = b64ToU8(DATA.homogeneity_layers.zone_class);
const homRel  = dequant(b64ToU8(DATA.homogeneity_layers.rel_prod), 70, 130);
const homSd   = dequant(b64ToU8(DATA.homogeneity_layers.temp_sd), 0, 30);

const rgbImgs = {};
for (const k of ["summer", "latest"]) {
  if (DATA.rgb_backdrops[k] && DATA.rgb_backdrops[k].b64) {
    const img = new Image();
    img.src = "data:image/jpeg;base64," + DATA.rgb_backdrops[k].b64;
    img.onload = () => { drawMap(); drawHomog(); };
    rgbImgs[k] = img;
  }
}

const PARCEL_BY_ID = {};
const PARCEL_BY_CODE = {};
DATA.polygons.forEach(p => {
  PARCEL_BY_CODE[p.code] = p;
  if (p.is_crop) PARCEL_BY_ID[p.parcel_id] = p;
});
const HOMOG_BY_CODE = {};
DATA.homogeneity_summary.forEach(h => { HOMOG_BY_CODE[h.parcel_code] = h; });

// State
const state = {
  selectedParcel: "ALL",
  activeTab: "map",
  mapIdx: "ndvi",
  backdrop: "summer",
  opacity: 0.82,
  snapIdx: snapshots.length - 1,
  homogMode: "zone",
  seasonIdx: "ndvi",
  weatherYear: "2026",
  sortCol: "code",
  sortAsc: true,
};

// Color ramps
function lerpRGB(stops, t) {
  t = Math.max(0, Math.min(1, t));
  const n = stops.length - 1;
  const pos = t * n;
  const i = Math.min(n - 1, Math.floor(pos));
  const f = pos - i;
  const a = stops[i], b = stops[i + 1];
  return [
    Math.round(a[0] + (b[0] - a[0]) * f),
    Math.round(a[1] + (b[1] - a[1]) * f),
    Math.round(a[2] + (b[2] - a[2]) * f),
  ];
}
const RAMPS = {
  ndvi: [[140, 65, 35], [220, 185, 65], [140, 210, 75], [22, 145, 58]],
  ndmi: [[180, 60, 45], [235, 190, 75], [90, 200, 185], [20, 105, 195]],
  ndre: [[120, 75, 45], [230, 195, 70], [120, 205, 85], [16, 130, 80]],
  bsi:  [[25, 135, 75], [165, 200, 110], [215, 155, 75], [165, 75, 40]],
  rel:  [[210, 65, 55], [240, 210, 90], [163, 230, 53], [34, 197, 94]],
  sd:   [[34, 197, 94], [250, 204, 21], [239, 68, 68]],
};
const ZONE_COLORS = {
  1: [52, 211, 153],  // Kararlı / Homojen
  2: [56, 189, 248],  // Sürekli Güçlü
  3: [248, 113, 113], // Sürekli Zayıf
  4: [251, 191, 36],  // Değişken
};
const ZONE_NAMES = {
  1: "Kararlı / Homojen (Deneme İçin Uygun)",
  2: "Sürekli Güçlü Bölge",
  3: "Sürekli Zayıf / Kenar Etkisi",
  4: "Yıllara Göre Değişken",
};

function idxToColor(kind, val) {
  if (!Number.isFinite(val)) return [80, 95, 85, 90];
  if (kind === "ndvi") return [...lerpRGB(RAMPS.ndvi, (val - 0.1) / 0.75), 255];
  if (kind === "ndmi") return [...lerpRGB(RAMPS.ndmi, (val + 0.3) / 0.75), 255];
  if (kind === "ndre") return [...lerpRGB(RAMPS.ndre, (val - 0.05) / 0.55), 255];
  if (kind === "bsi")  return [...lerpRGB(RAMPS.bsi,  (val + 0.35) / 0.65), 255];
  if (kind === "rel")  return [...lerpRGB(RAMPS.rel,  (val - 82) / 36), 255];
  if (kind === "sd")   return [...lerpRGB(RAMPS.sd,   (val - 2) / 18), 255];
  return [128, 128, 128, 255];
}

// Offscreen raster canvas (grid width x height)
const offCanvas = document.createElement("canvas");
offCanvas.width = G.width;
offCanvas.height = G.height;
const offCtx = offCanvas.getContext("2d");
offCtx.imageSmoothingEnabled = false;

function buildOverlayBitmap(mode, snapObj) {
  const imgData = offCtx.createImageData(G.width, G.height);
  const d = imgData.data;
  const selId = state.selectedParcel === "ALL" ? 0 : (PARCEL_BY_CODE[state.selectedParcel]?.parcel_id || 0);

  for (let i = 0; i < N_PX; i++) {
    const off = (agriR[i] * G.width + agriC[i]) * 4;
    let rgba;
    if (mode === "zone") {
      const z = homZone[i];
      const rgb = ZONE_COLORS[z] || [140, 140, 140];
      rgba = [rgb[0], rgb[1], rgb[2], 240];
    } else if (mode === "rel") {
      rgba = idxToColor("rel", homRel[i]);
    } else if (mode === "sd") {
      rgba = idxToColor("sd", homSd[i]);
    } else {
      rgba = idxToColor(mode, snapObj[mode][i]);
    }
    const dim = (selId !== 0 && agriPid[i] !== selId) ? 0.35 : 1.0;
    d[off]     = rgba[0];
    d[off + 1] = rgba[1];
    d[off + 2] = rgba[2];
    d[off + 3] = Math.round(rgba[3] * dim);
  }
  offCtx.putImageData(imgData, 0, 0);
}

// Interactive Pan & Zoom controller per canvas
function attachPanZoom(canvasId, tooltipId, drawFn, hoverFn) {
  const cv = document.getElementById(canvasId);
  const tip = document.getElementById(tooltipId);
  const view = { zoom: 1, panX: 0, panY: 0, dragging: false, sx: 0, sy: 0, moved: false };

  function fitTransform() {
    const rect = cv.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const cw = Math.max(300, Math.round(rect.width * dpr));
    const ch = Math.max(300, Math.round(rect.height * dpr));
    if (cv.width !== cw || cv.height !== ch) { cv.width = cw; cv.height = ch; }
    const pad = 18 * dpr;
    const baseScale = Math.min((cw - pad * 2) / G.width, (ch - pad * 2) / G.height);
    const scale = baseScale * view.zoom;
    const ox = (cw - G.width * scale) / 2 + view.panX * dpr;
    const oy = (ch - G.height * scale) / 2 + view.panY * dpr;
    return { cw, ch, dpr, scale, ox, oy };
  }

  cv.addEventListener("wheel", e => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.18 : 0.85;
    const newZ = Math.max(0.85, Math.min(8, view.zoom * factor));
    view.zoom = newZ;
    drawFn();
  }, { passive: false });

  cv.addEventListener("mousedown", e => {
    view.dragging = true;
    view.moved = false;
    view.sx = e.clientX;
    view.sy = e.clientY;
  });
  window.addEventListener("mousemove", e => {
    if (!view.dragging) return;
    const dx = e.clientX - view.sx;
    const dy = e.clientY - view.sy;
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) view.moved = true;
    view.panX += dx;
    view.panY += dy;
    view.sx = e.clientX;
    view.sy = e.clientY;
    drawFn();
  });
  window.addEventListener("mouseup", () => { view.dragging = false; });

  cv.addEventListener("click", e => {
    if (view.moved) return;
    const rect = cv.getBoundingClientRect();
    const ft = fitTransform();
    const gx = (e.clientX - rect.left) * ft.dpr;
    const gy = (e.clientY - rect.top) * ft.dpr;
    const col = Math.floor((gx - ft.ox) / ft.scale);
    const row = Math.floor((gy - ft.oy) / ft.scale);
    if (col >= 0 && col < G.width && row >= 0 && row < G.height) {
      const pi = rcToIdx[row * G.width + col];
      if (pi >= 0) {
        const p = PARCEL_BY_ID[agriPid[pi]];
        if (p) selectParcel(p.code === state.selectedParcel ? "ALL" : p.code);
      }
    }
  });

  cv.addEventListener("mousemove", e => {
    if (view.dragging) { tip.style.display = "none"; return; }
    const rect = cv.getBoundingClientRect();
    const ft = fitTransform();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const col = Math.floor((mx * ft.dpr - ft.ox) / ft.scale);
    const row = Math.floor((my * ft.dpr - ft.oy) / ft.scale);
    if (col < 0 || col >= G.width || row < 0 || row >= G.height) {
      tip.style.display = "none";
      return;
    }
    const pi = rcToIdx[row * G.width + col];
    if (pi < 0) {
      tip.style.display = "none";
      return;
    }
    const lon = G.lon_tl + (col / (G.width - 1)) * (G.lon_br - G.lon_tl);
    const lat = G.lat_tl + (row / (G.height - 1)) * (G.lat_br - G.lat_tl);
    const p = PARCEL_BY_ID[agriPid[pi]];
    tip.innerHTML = hoverFn(pi, p, lat, lon);
    tip.style.display = "block";
    tip.style.left = Math.min(rect.width - 195, mx + 14) + "px";
    tip.style.top = Math.min(rect.height - 125, Math.max(8, my - 10)) + "px";
  });
  cv.addEventListener("mouseleave", () => { tip.style.display = "none"; });

  return {
    fitTransform,
    reset() { view.zoom = 1; view.panX = 0; view.panY = 0; drawFn(); }
  };
}

function drawVectorPolygons(ctx, ox, oy, scale, dpr) {
  ctx.save();
  DATA.polygons.forEach(p => {
    ctx.beginPath();
    p.px_poly.forEach(([px, py], idx) => {
      const sx = ox + px * scale;
      const sy = oy + py * scale;
      if (idx === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
    });
    ctx.closePath();

    const isSel = state.selectedParcel === p.code;
    if (p.is_crop) {
      ctx.strokeStyle = isSel ? "#a3e635" : "rgba(236, 243, 236, 0.72)";
      ctx.lineWidth = (isSel ? 2.6 : 1.2) * dpr;
      if (isSel) {
        ctx.fillStyle = "rgba(163, 230, 53, 0.08)";
        ctx.fill();
      }
      ctx.stroke();
    } else {
      ctx.setLineDash([4 * dpr, 3 * dpr]);
      ctx.strokeStyle = "rgba(146, 166, 150, 0.45)";
      ctx.lineWidth = 1.0 * dpr;
      ctx.fillStyle = "rgba(255,255,255,0.03)";
      ctx.fill();
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Label
    const [cx, cy] = p.centroid_px;
    const lx = ox + cx * scale;
    const ly = oy + cy * scale;
    ctx.font = `${p.is_crop ? "700" : "500"} ${(p.is_crop ? 11.5 : 9.5) * dpr}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const lbl = p.is_crop ? p.code : p.name;
    ctx.fillStyle = "rgba(7, 12, 8, 0.78)";
    ctx.fillText(lbl, lx + 1 * dpr, ly + 1 * dpr);
    ctx.fillStyle = isSel ? "#a3e635" : (p.is_crop ? "#ffffff" : "rgba(185, 200, 188, 0.75)");
    ctx.fillText(lbl, lx, ly);
  });
  ctx.restore();
}

let mapCtl, homogCtl;

function drawMap() {
  if (!mapCtl) return;
  const cv = document.getElementById("canvasMap");
  const ctx = cv.getContext("2d");
  const { cw, ch, dpr, scale, ox, oy } = mapCtl.fitTransform();
  ctx.clearRect(0, 0, cw, ch);
  ctx.fillStyle = "#080e09";
  ctx.fillRect(0, 0, cw, ch);

  if (state.backdrop !== "dark" && rgbImgs[state.backdrop] && rgbImgs[state.backdrop].complete) {
    ctx.save();
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(rgbImgs[state.backdrop], ox, oy, G.width * scale, G.height * scale);
    ctx.fillStyle = "rgba(8, 14, 9, 0.22)";
    ctx.fillRect(ox, oy, G.width * scale, G.height * scale);
    ctx.restore();
  }

  const snap = snapshots[state.snapIdx];
  buildOverlayBitmap(state.mapIdx, snap);
  ctx.save();
  ctx.globalAlpha = state.opacity;
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(offCanvas, ox, oy, G.width * scale, G.height * scale);
  ctx.restore();

  drawVectorPolygons(ctx, ox, oy, scale, dpr);
}

function drawHomog() {
  if (!homogCtl) return;
  const cv = document.getElementById("canvasHomog");
  const ctx = cv.getContext("2d");
  const { cw, ch, dpr, scale, ox, oy } = homogCtl.fitTransform();
  ctx.clearRect(0, 0, cw, ch);
  ctx.fillStyle = "#080e09";
  ctx.fillRect(0, 0, cw, ch);

  if (rgbImgs.summer && rgbImgs.summer.complete) {
    ctx.save();
    ctx.globalAlpha = 0.65;
    ctx.drawImage(rgbImgs.summer, ox, oy, G.width * scale, G.height * scale);
    ctx.restore();
  }

  buildOverlayBitmap(state.homogMode, snapshots[snapshots.length - 1]);
  ctx.save();
  ctx.globalAlpha = 0.88;
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(offCanvas, ox, oy, G.width * scale, G.height * scale);
  ctx.restore();

  drawVectorPolygons(ctx, ox, oy, scale, dpr);
}

function renderLegends() {
  const lMap = document.getElementById("legendMap");
  const gradMap = {
    ndvi: ["linear-gradient(90deg, #8c4123, #dcb941, #8cd24b, #16913a)", "0.10 (Toprak)", "0.85+ (Yoğun Bitki)"],
    ndmi: ["linear-gradient(90deg, #b43c2d, #ebbe4b, #5ac8b9, #1469c3)", "-0.30 (Kuru / Stres)", "+0.45 (Nemli)"],
    ndre: ["linear-gradient(90deg, #784b2d, #e6c346, #78cd55, #108250)", "0.05 (Düşük Klorofil)", "0.60+ (Yüksek Azot)"],
    bsi:  ["linear-gradient(90deg, #19874b, #a5c86e, #d79b4b, #a54b28)", "-0.35 (Kapalı Örtü)", "+0.30 (Çıplak Toprak)"],
  }[state.mapIdx];
  lMap.innerHTML = `<span>${gradMap[1]}</span><span class="legend-grad" style="background:${gradMap[0]};"></span><span>${gradMap[2]}</span><span style="margin-left:auto;">Piksel: 10×10 m · Tıklayınca parsel seçilir</span>`;

  const lHom = document.getElementById("legendHomog");
  if (state.homogMode === "zone") {
    lHom.innerHTML = `
      <span><b style="color:#34d399;">■</b> Kararlı / Homojen (Deneme İçin Uygun)</span>
      <span><b style="color:#38bdf8;">■</b> Sürekli Güçlü</span>
      <span><b style="color:#f87171;">■</b> Sürekli Zayıf / Kenar</span>
      <span><b style="color:#fbbf24;">■</b> Yıllara Göre Değişken</span>
    `;
  } else if (state.homogMode === "rel") {
    lHom.innerHTML = `<span>%82 (Parsel ort. altı)</span><span class="legend-grad" style="background:linear-gradient(90deg,#d24137,#f0d25a,#a3e635,#22c55e);"></span><span>%118 (Parsel ort. üstü)</span>`;
  } else {
    lHom.innerHTML = `<span>%2 (Çok Kararlı)</span><span class="legend-grad" style="background:linear-gradient(90deg,#22c55e,#facc15,#ef4444);"></span><span>%20+ (Yıllara Göre Dalgalı)</span>`;
  }
}

function interpretStatus(code, st) {
  if (!st || st.ndvi === undefined) return "Uydu verisi bulunamadı.";
  const parts = [];
  if (st.ndvi >= 0.55) parts.push("Güçlü ve yoğun yeşil bitki örtüsü");
  else if (st.ndvi >= 0.30) parts.push("Orta düzey aktif gelişim / seyrek örtü");
  else parts.push("Çıplak toprak, anız veya yeni ekim dönemi");

  if (st.ndmi >= 0.15) parts.push("su durumu dengeli");
  else if (st.ndmi >= 0.0) parts.push("nem orta-düşük sınırda");
  else parts.push("yüzey nemi düşük / kurak koşul");

  if (st.d_2025_ndvi !== null) {
    if (st.d_2025_ndvi >= 0.04) parts.push(`geçen yılın aynı dönemine (${st.y25_ref_date}) göre belirgin daha canlı (+${st.d_2025_ndvi.toFixed(2)})`);
    else if (st.d_2025_ndvi <= -0.04) parts.push(`geçen yılın aynı dönemine (${st.y25_ref_date}) göre daha zayıf (${st.d_2025_ndvi.toFixed(2)})`);
    else parts.push(`geçen yılın aynı dönemiyle (${st.y25_ref_date}) benzer seyirde`);
  }
  return parts.join("; ") + ".";
}

function fmtDelta(v) {
  if (v === null || v === undefined) return "—";
  const sign = v > 0 ? "+" : "";
  const cls = v > 0.015 ? "pos" : (v < -0.015 ? "neg" : "");
  return `<span class="${cls}">${sign}${v.toFixed(3)}</span>`;
}

function renderParcelCard() {
  const code = state.selectedParcel;
  const card = document.getElementById("parcelCard");
  const ts = DATA.timeseries[code];
  const st = ts?.latest || {};
  const p = code === "ALL" ? null : PARCEL_BY_CODE[code];
  const hg = code === "ALL" ? null : HOMOG_BY_CODE[code];

  const title = p ? `${p.code} — ${p.name}` : `Merkez Arazisi Geneli (${DATA.meta.n_agri_parcels} Parsel Ortalaması)`;
  const sub = p ? `${p.category} · ${p.area_da} dekar (KMZ)` : `Toplam ${DATA.meta.total_agri_da} dekar · P1–P8 + Bağ Alanı`;

  let cropHtml = "";
  if (p && p.crop_history && Object.keys(p.crop_history).length) {
    const yrs = Object.keys(p.crop_history).sort().reverse();
    cropHtml = `<div style="margin-top:10px;"><div class="card-title">2024–2026 Üretim Kaydı</div><div class="chips">` +
      yrs.map(y => {
        const ch = p.crop_history[y];
        return `<div class="chip"><b>${y}:</b> ${ch.urunler || "Kayıt yok"}${ch.cesitler ? " (" + ch.cesitler + ")" : ""}</div>`;
      }).join("") + `</div></div>`;
  } else if (p && p.area_info?.guncel_durum_kisa) {
    cropHtml = `<div style="margin-top:10px;"><div class="card-title">Alan Durumu</div><div class="chip">${p.area_info.guncel_durum_kisa}</div></div>`;
  }

  let soilHtml = "";
  if (p && p.soil_summary && p.soil_summary.pH !== undefined) {
    const s = p.soil_summary;
    soilHtml = `<div style="margin-top:10px;"><div class="card-title">Toprak Analiz Özeti (${s.analiz_yili || ""})</div><div class="chips">
      <div class="chip"><b>pH:</b> ${s.pH} (${s.pH_yorum || ""})</div>
      <div class="chip"><b>OM:</b> %${s.OM_yuzde} (${s.OM_yorum || ""})</div>
      <div class="chip"><b>Kireç:</b> %${s.kirec_yuzde}</div>
      <div class="chip"><b>P₂O₅:</b> ${s.P2O5 ?? "—"} kg/da</div>
      <div class="chip"><b>K₂O:</b> ${s.K2O ?? "—"} kg/da</div>
    </div></div>`;
  }

  card.innerHTML = `
    <div class="card-title">Seçili Parsel Kartı</div>
    <h2 style="margin:0 0 2px;font-size:19px;">${title}</h2>
    <div style="font-size:12px;color:var(--muted);margin-bottom:10px;">${sub}</div>

    <div class="kpi-grid">
      <div class="kpi-box">
        <div class="kpi-lbl">Son NDVI (${st.latest_date || "—"})</div>
        <div class="kpi-val">${st.ndvi !== undefined ? st.ndvi.toFixed(3) : "—"}</div>
        <div class="kpi-sub">Önceki: ${fmtDelta(st.d_prev_ndvi)} · 2025: ${fmtDelta(st.d_2025_ndvi)}</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-lbl">Son NDMI (Su / Nem)</div>
        <div class="kpi-val">${st.ndmi !== undefined ? st.ndmi.toFixed(3) : "—"}</div>
        <div class="kpi-sub">Önceki: ${fmtDelta(st.d_prev_ndmi)} · 2025: ${fmtDelta(st.d_2025_ndmi)}</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-lbl">Klorofil (NDRE) / Toprak (BSI)</div>
        <div class="kpi-val" style="font-size:16px;">${st.ndre !== undefined ? st.ndre.toFixed(3) : "—"} / ${st.bsi !== undefined ? st.bsi.toFixed(3) : "—"}</div>
        <div class="kpi-sub">Parsel içi σ(NDVI): ${st.ndvi_std !== null && st.ndvi_std !== undefined ? st.ndvi_std.toFixed(3) : "—"}</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-lbl">Deneme Homojenlik Skoru</div>
        <div class="kpi-val">${hg ? hg.homogeneity_score_pct.toFixed(1) + "%" : "—"}</div>
        <div class="kpi-sub">${hg ? `Mekânsal CV: %${hg.spatial_cv_pct} · Zayıf: %${hg.weak_pct}` : "Bir parsel seçin"}</div>
      </div>
    </div>

    <div class="note-box"><b>Tarımsal Yorum:</b> ${interpretStatus(code, st)}</div>
    ${cropHtml}
    ${soilHtml}
  `;
}

function renderParcelsTable() {
  const tbody = document.querySelector("#tblParcels tbody");
  const rows = DATA.polygons.filter(p => p.is_crop).map(p => {
    const st = DATA.timeseries[p.code]?.latest || {};
    const hg = HOMOG_BY_CODE[p.code] || {};
    const crop26 = p.crop_history?.["2026"]?.urunler || p.area_info?.guncel_durum_kisa || "—";
    return {
      code: p.code,
      name: p.name,
      area_da: p.area_da,
      crop26: crop26.length > 26 ? crop26.slice(0, 24) + "…" : crop26,
      ndvi: st.ndvi ?? -99,
      d_prev: st.d_prev_ndvi ?? -99,
      d_2025: st.d_2025_ndvi ?? -99,
      ndmi: st.ndmi ?? -99,
      homog: hg.homogeneity_score_pct ?? -99,
      _st: st,
    };
  });

  rows.sort((a, b) => {
    const va = a[state.sortCol], vb = b[state.sortCol];
    const cmp = (typeof va === "number" && typeof vb === "number")
      ? va - vb
      : String(va).localeCompare(String(vb), "tr");
    return state.sortAsc ? cmp : -cmp;
  });

  tbody.innerHTML = rows.map(r => `
    <tr class="${state.selectedParcel === r.code ? "selected-row" : ""}" data-code="${r.code}">
      <td><b>${r.code}</b></td>
      <td>${r.name}</td>
      <td>${r.area_da.toFixed(1)}</td>
      <td title="${r.crop26}">${r.crop26}</td>
      <td><b>${r._st.ndvi !== undefined ? r._st.ndvi.toFixed(3) : "—"}</b></td>
      <td>${fmtDelta(r._st.d_prev_ndvi)}</td>
      <td>${fmtDelta(r._st.d_2025_ndvi)}</td>
      <td>${r._st.ndmi !== undefined ? r._st.ndmi.toFixed(3) : "—"}</td>
      <td><b>${r.homog >= 0 ? r.homog.toFixed(1) + "%" : "—"}</b></td>
    </tr>
  `).join("");

  tbody.querySelectorAll("tr").forEach(tr => {
    tr.addEventListener("click", () => selectParcel(tr.dataset.code));
  });
}

function renderHomogPanel() {
  const sorted = [...DATA.homogeneity_summary].sort((a, b) => b.homogeneity_score_pct - a.homogeneity_score_pct);
  const p18 = sorted.filter(h => /^P\d+$/.test(h.parcel_code));
  const best = p18.slice(0, 2).map(h => `<b>${h.parcel_code}</b> (%${h.homogeneity_score_pct})`).join(" ve ");
  const low  = p18.slice(-2).reverse().map(h => `<b>${h.parcel_code}</b> (%${h.homogeneity_score_pct} homojen, %${h.weak_pct} zayıf zon)`).join(" ve ");

  document.getElementById("homogInsight").innerHTML = `
    <b>Deneme Yeri Seçim Özeti (2021–2026 Mar–Eyl Zirve Örtü, Yıllar-Arası):</b><br/>
    Tarla denemesi kurulumu açısından parsel içi gelişimi yıllar boyu en dengeli kalan parseller ${best}.
    Buna karşılık ${low} daha yüksek mekânsal farklılık veya kalıcı kenar/zayıf zon oranı göstermektedir.
    Haritada <span style="color:#34d399;">yeşil</span> pikseller blok yerleştirmek için en kararlı alanlardır.
  `;

  const tbody = document.querySelector("#tblHomog tbody");
  tbody.innerHTML = sorted.map(h => `
    <tr class="${state.selectedParcel === h.parcel_code ? "selected-row" : ""}" data-code="${h.parcel_code}">
      <td><b>${h.parcel_code}</b> · ${h.parcel_name}</td>
      <td>${h.area_da.toFixed(1)} da</td>
      <td><b>%${h.homogeneity_score_pct.toFixed(1)}</b></td>
      <td>
        <div class="bar-track" title="Homojen %${h.homogeneity_score_pct} | Güçlü %${h.strong_pct} | Zayıf %${h.weak_pct} | Değişken %${h.unstable_pct}">
          <div style="width:${h.homogeneity_score_pct}%;background:#34d399;"></div>
          <div style="width:${h.strong_pct}%;background:#38bdf8;"></div>
          <div style="width:${h.weak_pct}%;background:#f87171;"></div>
          <div style="width:${h.unstable_pct}%;background:#fbbf24;"></div>
        </div>
      </td>
      <td>%${h.spatial_cv_pct.toFixed(1)}</td>
      <td>${h.n_active_dates} (${h.n_years || "-"}y)</td>
    </tr>
  `).join("");

  tbody.querySelectorAll("tr").forEach(tr => {
    tr.addEventListener("click", () => selectParcel(tr.dataset.code));
  });
}

function renderSeasonChart() {
  const wrap = document.getElementById("seasonChartWrap");
  const idx = state.seasonIdx;
  const code = state.selectedParcel;
  const ts = DATA.timeseries[code];
  if (!ts) { wrap.innerHTML = ""; return; }

  const W = 960, H = 295, ml = 48, mr = 18, mt = 18, mb = 32;
  const pw = W - ml - mr, ph = H - mt - mb;
  const [ymin, ymax] = RANGES[idx];
  const xPos = doy => ml + ((doy - 1) / 365) * pw;
  const yPos = v => mt + (1 - (Math.max(ymin, Math.min(ymax, v)) - ymin) / (ymax - ymin)) * ph;

  // Grid lines & month labels
  const months = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
  const mDoys  = [1, 32, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335];
  let gridSvg = "";
  for (let i = 0; i <= 4; i++) {
    const val = ymin + (ymax - ymin) * (i / 4);
    const y = yPos(val);
    gridSvg += `<line x1="${ml}" y1="${y}" x2="${W - mr}" y2="${y}" stroke="#223326" stroke-dasharray="3 3"/>`;
    gridSvg += `<text x="${ml - 6}" y="${y + 4}" text-anchor="end" fill="#92a696" font-size="11">${val.toFixed(2)}</text>`;
  }
  mDoys.forEach((d, i) => {
    const x = xPos(d);
    gridSvg += `<line x1="${x}" y1="${mt}" x2="${x}" y2="${H - mb}" stroke="#19271d"/>`;
    gridSvg += `<text x="${x + 12}" y="${H - 10}" fill="#92a696" font-size="11">${months[i]}</text>`;
  });

  // 2021-2023 band
  const env = ts.env_21_23[idx] || [];
  let bandSvg = "";
  if (env.length >= 2) {
    const upper = env.map(b => `${xPos(b[0]).toFixed(1)},${yPos(b[3]).toFixed(1)}`);
    const lower = [...env].reverse().map(b => `${xPos(b[0]).toFixed(1)},${yPos(b[1]).toFixed(1)}`);
    bandSvg = `<polygon points="${upper.concat(lower).join(" ")}" fill="rgba(146, 166, 150, 0.16)" />`;
    const meanPts = env.map(b => `${xPos(b[0]).toFixed(1)},${yPos(b[2]).toFixed(1)}`).join(" ");
    bandSvg += `<polyline points="${meanPts}" fill="none" stroke="rgba(146,166,150,0.45)" stroke-width="1.2" stroke-dasharray="4 3"/>`;
  }

  // 2024, 2025, 2026 lines
  const yCols = { "2024": "#fbbf24", "2025": "#38bdf8", "2026": "#a3e635" };
  let linesSvg = "";
  let ptsSvg = "";
  for (const y of ["2024", "2025", "2026"]) {
    const arr = ts.years[y] || [];
    if (!arr.length) continue;
    const poly = arr.map(r => `${xPos(r.doy).toFixed(1)},${yPos(r[idx]).toFixed(1)}`).join(" ");
    linesSvg += `<polyline points="${poly}" fill="none" stroke="${yCols[y]}" stroke-width="${y === "2026" ? 2.6 : 1.7}" opacity="${y === "2026" ? 1 : 0.82}"/>`;
    if (y === "2026") {
      arr.forEach(r => {
        ptsSvg += `<circle cx="${xPos(r.doy).toFixed(1)}" cy="${yPos(r[idx]).toFixed(1)}" r="3.1" fill="#a3e635" stroke="#0b120d" stroke-width="1"><title>${r.d}: ${idx.toUpperCase()} = ${r[idx].toFixed(3)}</title></circle>`;
      });
    }
  }

  // Crop events for selected parcel
  const p = code === "ALL" ? null : PARCEL_BY_CODE[code];
  let evSvg = "";
  const evChips = [];
  if (p && p.events) {
    p.events.forEach(ev => {
      const col = yCols[String(ev.year)] || "#c084fc";
      const x = xPos(ev.doy);
      evSvg += `<line x1="${x.toFixed(1)}" y1="${mt}" x2="${x.toFixed(1)}" y2="${H - mb}" stroke="${col}" stroke-width="1" stroke-dasharray="2 3" opacity="0.65"/>`;
      evChips.push(`<span class="chip"><b style="color:${col};">${ev.date}</b> · ${ev.label}</span>`);
    });
  }
  document.getElementById("eventLegend").innerHTML = evChips.length
    ? evChips.join("")
    : `<span style="font-size:12px;color:var(--muted);">Seçili parselin bireysel ekim/gübreleme/hasat çizgilerini görmek için üstten P1–P8 seçebilirsiniz.</span>`;

  wrap.innerHTML = `<svg class="chart-svg" viewBox="0 0 ${W} ${H}">${gridSvg}${bandSvg}${evSvg}${linesSvg}${ptsSvg}</svg>`;
}

function renderWeatherSection() {
  const k = DATA.weather.kpis;
  const wbCls = k.last14_wb_mm >= 0 ? "pos" : "neg";
  document.getElementById("weatherKpis").innerHTML = `
    <div class="kpi-box"><div class="kpi-lbl">Son 14 Gün Yağış</div><div class="kpi-val">${k.last14_precip_mm.toFixed(1)} mm</div><div class="kpi-sub">Bitiş: ${k.obs_end_date}</div></div>
    <div class="kpi-box"><div class="kpi-lbl">Son 14 Gün ET₀</div><div class="kpi-val">${k.last14_et0_mm.toFixed(1)} mm</div><div class="kpi-sub">Referans bitki su tüketimi</div></div>
    <div class="kpi-box"><div class="kpi-lbl">Net Su Dengesi (14g)</div><div class="kpi-val ${wbCls}">${k.last14_wb_mm >= 0 ? "+" : ""}${k.last14_wb_mm.toFixed(1)} mm</div><div class="kpi-sub">Yağış − ET₀</div></div>
    <div class="kpi-box"><div class="kpi-lbl">2026 Yıllık Yağış vs. 2025</div><div class="kpi-val">${k.ytd_2026_precip_mm.toFixed(0)} mm</div><div class="kpi-sub">2025 aynı dönem: ${k.ytd_2025_precip_mm.toFixed(0)} mm · GDD: ${k.ytd_2026_gdd}</div></div>
  `;

  // Monthly Precip vs ET0 chart
  const mArr = DATA.weather.monthly[state.weatherYear] || [];
  const W = 960, H = 260, ml = 46, mr = 46, mt = 20, mb = 32;
  const pw = W - ml - mr, ph = H - mt - mb;
  const maxVal = Math.max(120, ...mArr.map(m => Math.max(m.precip, m.et0)));
  const minCum = Math.min(-50, ...mArr.map(m => m.cum_wb));
  const maxCum = Math.max(50, ...mArr.map(m => m.cum_wb));
  const mNames = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];

  const yBar = v => mt + ph - (v / maxVal) * ph;
  const yCum = v => mt + ph - ((v - minCum) / Math.max(1, maxCum - minCum)) * ph;

  let svg = "";
  for (let i = 0; i <= 4; i++) {
    const v = maxVal * (i / 4);
    const y = yBar(v);
    svg += `<line x1="${ml}" y1="${y}" x2="${W - mr}" y2="${y}" stroke="#223326" stroke-dasharray="3 3"/>`;
    svg += `<text x="${ml - 6}" y="${y + 4}" text-anchor="end" fill="#92a696" font-size="11">${v.toFixed(0)}</text>`;
  }
  const slotW = pw / 12;
  const bw = slotW * 0.34;
  const cumPts = [];
  mArr.forEach((m, i) => {
    const x0 = ml + i * slotW + slotW * 0.14;
    const yp = yBar(m.precip), ye = yBar(m.et0);
    svg += `<rect x="${x0}" y="${yp}" width="${bw}" height="${mt + ph - yp}" fill="#38bdf8" rx="2"><title>${mNames[i]} Yağış: ${m.precip} mm</title></rect>`;
    svg += `<rect x="${x0 + bw + 3}" y="${ye}" width="${bw}" height="${mt + ph - ye}" fill="#fbbf24" rx="2"><title>${mNames[i]} ET₀: ${m.et0} mm</title></rect>`;
    svg += `<text x="${ml + (i + 0.5) * slotW}" y="${H - 10}" text-anchor="middle" fill="#92a696" font-size="11">${mNames[i]}</text>`;
    cumPts.push(`${(ml + (i + 0.5) * slotW).toFixed(1)},${yCum(m.cum_wb).toFixed(1)}`);
  });
  svg += `<polyline points="${cumPts.join(" ")}" fill="none" stroke="#a3e635" stroke-width="2.2"/>`;
  mArr.forEach((m, i) => {
    const cx = ml + (i + 0.5) * slotW, cy = yCum(m.cum_wb);
    svg += `<circle cx="${cx}" cy="${cy}" r="3.2" fill="#a3e635"><title>${mNames[i]} Kümülatif Su Dengesi: ${m.cum_wb} mm</title></circle>`;
  });
  svg += `<text x="${W - mr + 5}" y="${yCum(maxCum) + 10}" fill="#a3e635" font-size="10.5">${maxCum.toFixed(0)}</text>`;
  svg += `<text x="${W - mr + 5}" y="${yCum(minCum)}" fill="#a3e635" font-size="10.5">${minCum.toFixed(0)}</text>`;

  document.getElementById("weatherChartWrap").innerHTML = `
    <div style="font-size:12px;color:var(--muted);margin-bottom:6px;display:flex;gap:14px;flex-wrap:wrap;">
      <span><b style="color:#38bdf8;">■</b> Aylık Yağış (mm)</span>
      <span><b style="color:#fbbf24;">■</b> Aylık ET₀ (mm)</span>
      <span><b style="color:#a3e635;">━</b> Kümülatif Su Dengesi (mm, sağ eksen)</span>
    </div>
    <svg class="chart-svg" viewBox="0 0 ${W} ${H}">${svg}</svg>
  `;

  // 7-day forecast cards
  document.getElementById("forecastGrid").innerHTML = DATA.weather.forecast_7d.map(f => {
    const bCls = f.spray_status === "Uygun" ? "badge-ok" : (f.spray_status === "Rüzgârlı" ? "badge-wind" : "badge-rain");
    return `
      <div class="fc-card">
        <div style="font-weight:700;font-size:12.5px;">${f.date.slice(5)}</div>
        <div style="font-size:16px;font-weight:700;margin:4px 0;">${f.temperature_2m_min.toFixed(0)}° / ${f.temperature_2m_max.toFixed(0)}°</div>
        <div style="font-size:11.5px;color:var(--muted);">Yağış: <b style="color:var(--text);">${f.precipitation_sum.toFixed(1)} mm</b></div>
        <div style="font-size:11.5px;color:var(--muted);">Rüzgâr: <b style="color:var(--text);">${f.wind_speed_10m_max.toFixed(0)} km/sa</b></div>
        <div style="font-size:11.5px;color:var(--muted);margin-bottom:6px;">ET₀: ${f.et0_fao_evapotranspiration.toFixed(1)} mm</div>
        <span class="badge ${bCls}">${f.spray_status}</span>
      </div>
    `;
  }).join("");
}

function selectParcel(code) {
  state.selectedParcel = code;
  document.querySelectorAll(".parcel-btn").forEach(b => b.classList.toggle("active", b.dataset.code === code));
  drawMap();
  drawHomog();
  renderParcelCard();
  renderParcelsTable();
  renderHomogPanel();
  renderSeasonChart();
}

function init() {
  // Meta strip
  document.getElementById("metaStrip").innerHTML = `
    <span class="pill-meta">Son Uydu: <b>${DATA.meta.latest_s2_date}</b></span>
    <span class="pill-meta">Temiz Geçiş (2021–2026): <b>${DATA.meta.n_clear_dates}</b></span>
    <span class="pill-meta">Merkez Alan: <b>${DATA.meta.total_agri_da} da</b> (${DATA.meta.n_agri_parcels} parsel)</span>
    <span class="pill-meta">Güncelleme: <b>${DATA.generated_at}</b></span>
  `;

  // Parcel bar
  const bar = document.getElementById("parcelBar");
  const btns = [{ code: "ALL", label: "Tümü (Merkez)" }]
    .concat(DATA.polygons.filter(p => p.is_crop).map(p => ({ code: p.code, label: p.code === "BAG" ? "Bağ" : p.code })));
  bar.innerHTML = `<span style="font-size:12px;color:var(--muted);margin-right:4px;">Parsel:</span>` +
    btns.map(b => `<button class="parcel-btn ${b.code === "ALL" ? "active" : ""}" data-code="${b.code}">${b.label}</button>`).join("");
  bar.querySelectorAll(".parcel-btn").forEach(b => b.addEventListener("click", () => selectParcel(b.dataset.code)));

  // Tabs
  document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      state.activeTab = btn.dataset.tab;
      document.querySelectorAll(".tab-btn").forEach(x => x.classList.toggle("active", x === btn));
      document.querySelectorAll(".tab-pane").forEach(x => x.classList.toggle("active", x.id === "tab-" + state.activeTab));
      requestAnimationFrame(() => { drawMap(); drawHomog(); });
    });
  });

  // Slider
  const rng = document.getElementById("rngDate");
  rng.max = String(snapshots.length - 1);
  rng.value = String(state.snapIdx);
  const updDateLabel = () => {
    const s = snapshots[state.snapIdx];
    document.getElementById("lblDate").textContent = `${s.date} (${s.label})`;
  };
  updDateLabel();
  rng.addEventListener("input", () => { state.snapIdx = Number(rng.value); updDateLabel(); drawMap(); });

  document.getElementById("selIndex").addEventListener("change", e => { state.mapIdx = e.target.value; renderLegends(); drawMap(); });
  document.getElementById("selBackdrop").addEventListener("change", e => { state.backdrop = e.target.value; drawMap(); });
  document.getElementById("rngOpacity").addEventListener("input", e => { state.opacity = Number(e.target.value) / 100.0; drawMap(); });

  document.querySelectorAll("[data-hmode]").forEach(btn => {
    btn.addEventListener("click", () => {
      state.homogMode = btn.dataset.hmode;
      document.querySelectorAll("[data-hmode]").forEach(x => x.classList.toggle("active", x === btn));
      renderLegends();
      drawHomog();
    });
  });

  document.getElementById("selSeasonIdx").addEventListener("change", e => { state.seasonIdx = e.target.value; renderSeasonChart(); });
  document.querySelectorAll("[data-wyear]").forEach(btn => {
    btn.addEventListener("click", () => {
      state.weatherYear = btn.dataset.wyear;
      document.querySelectorAll("[data-wyear]").forEach(x => x.classList.toggle("active", x === btn));
      renderWeatherSection();
    });
  });

  document.querySelectorAll("#tblParcels th[data-sort]").forEach(th => {
    th.addEventListener("click", () => {
      const col = th.dataset.sort;
      if (state.sortCol === col) state.sortAsc = !state.sortAsc;
      else { state.sortCol = col; state.sortAsc = col === "code" || col === "name"; }
      renderParcelsTable();
    });
  });

  mapCtl = attachPanZoom("canvasMap", "tipMap", drawMap, (pi, p, lat, lon) => {
    const s = snapshots[state.snapIdx];
    const f = v => Number.isFinite(v) ? v.toFixed(3) : "—";
    return `
      <b>${p.code} · ${p.name}</b><br/>
      <span style="color:#92a696;">${lat.toFixed(5)}°K, ${lon.toFixed(5)}°D</span><br/>
      NDVI: <b>${f(s.ndvi[pi])}</b> · NDMI: <b>${f(s.ndmi[pi])}</b><br/>
      NDRE: <b>${f(s.ndre[pi])}</b> · BSI: <b>${f(s.bsi[pi])}</b><br/>
      <span style="color:#a3e635;">${ZONE_NAMES[homZone[pi]] || ""}</span>
    `;
  });

  homogCtl = attachPanZoom("canvasHomog", "tipHomog", drawHomog, (pi, p, lat, lon) => {
    const f = (v, u) => Number.isFinite(v) ? v.toFixed(1) + u : "—";
    return `
      <b>${p.code} · ${p.name}</b><br/>
      <span style="color:#92a696;">${lat.toFixed(5)}°K, ${lon.toFixed(5)}°D</span><br/>
      Zon: <b>${ZONE_NAMES[homZone[pi]] || "—"}</b><br/>
      Göreli Verimlilik: <b>${f(homRel[pi], "%")}</b><br/>
      Yıllar Arası SD: <b>${f(homSd[pi], "%")}</b>
    `;
  });

  document.getElementById("btnResetMap").addEventListener("click", () => mapCtl.reset());
  document.getElementById("btnResetHomog").addEventListener("click", () => homogCtl.reset());
  window.addEventListener("resize", () => { drawMap(); drawHomog(); });

  renderLegends();
  renderParcelCard();
  renderParcelsTable();
  renderHomogPanel();
  renderSeasonChart();
  renderWeatherSection();
  drawMap();
  drawHomog();
}

init();
</script>
</body>
</html>
"""


def write_outputs(base_dir: Path, dashboard_data: dict, sheet_id: str = DEFAULT_SHEET_ID) -> Path:
    json_path = base_dir / "data" / "dashboard_data.json"
    json_path.write_text(json.dumps(dashboard_data, ensure_ascii=False), encoding="utf-8")

    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import build_site

    res = build_site.build_all(base_dir, dashboard_data, sheet_id=sheet_id)
    html_path = Path(res["offline_html"])
    print(f"[2D] Birleşik Web + Çevrimdışı HTML üretildi: {html_path} ({html_path.stat().st_size / 1024:.1f} KB)")
    return html_path


def main():
    parser = argparse.ArgumentParser(description="ATSTMAEM Birleşik Üretim & Uzaktan Algılama Güncelleyici")
    parser.add_argument(
        "--base-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Proje kök dizini (varsayılan: scripts üst klasörü)",
    )
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Yalnızca son uydu geçişlerini kontrol et (haftalık hızlı güncelleme)",
    )
    parser.add_argument(
        "--ops-csv-url",
        default="",
        help="Google E-Tablo CSV dışa aktarma bağlantısı (opsiyonel)",
    )
    parser.add_argument(
        "--sheet-id",
        default=DEFAULT_SHEET_ID,
        help="Google E-Tablo ID",
    )
    args = parser.parse_args()
    base_dir = args.base_dir.resolve()
    (base_dir / "data").mkdir(parents=True, exist_ok=True)

    sync_operations_csv(base_dir, args.ops_csv_url)
    fc = build_or_load_parcels(base_dir)
    agri_feats = [f for f in fc["features"] if f["properties"]["is_crop"]]
    mean_lat = float(np.mean([f["properties"]["centroid_lat"] for f in agri_feats]))
    mean_lon = float(np.mean([f["properties"]["centroid_lon"] for f in agri_feats]))

    s2_out = run_sentinel2_pipeline(base_dir, fc, incremental=args.incremental)
    weather_out = run_weather_pipeline(base_dir, mean_lat, mean_lon)
    dashboard_data = build_dashboard_json(s2_out, weather_out)
    write_outputs(base_dir, dashboard_data, sheet_id=args.sheet_id)
    print("[TAMAMLANDI] Tüm veri, web sitesi (docs/) ve çevrimdışı pano güncellendi.")


if __name__ == "__main__":
    main()
