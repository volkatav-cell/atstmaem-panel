#!/usr/bin/env python3
"""Build unified web site (docs/) and self-contained offline HTML (ATSTMAEM_Dijital_Parsel_Panosu.html)."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

DEFAULT_SHEET_ID = "1TZEiH9D1zJgaxuo2BIfmQl3MX8ztYbfOxVfEC-5-zQU"


def load_operations(data_dir: Path) -> list[dict]:
    csv_path = data_dir / "tarimsal_islemler.csv"
    if not csv_path.exists():
        return []
    rows = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            rows.append({
                "tarih": (r.get("tarih") or "").strip(),
                "alan_kodu": (r.get("alan_kodu") or "").strip(),
                "islem_tipi": (r.get("islem_tipi") or "").strip(),
                "urun": (r.get("urun") or "").strip(),
                "cesit": (r.get("cesit") or "").strip(),
                "doz_miktar": (r.get("doz_miktar") or "").strip(),
                "aciklama": (r.get("aciklama") or "").strip(),
                "yil": (r.get("yil") or "").strip(),
                "kaynak": (r.get("kaynak") or "").strip(),
            })
    rows.sort(key=lambda x: (x["tarih"], x["alan_kodu"]), reverse=True)
    return rows


HTML_SHELL = r"""<!DOCTYPE html>
<html lang="tr" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="noindex, nofollow" />
  <title>ATSTMAEM · Üretim, İşletme & Uzaktan Algılama Bilgi Paneli</title>
  <style>
    :root, [data-theme="dark"] {
      --bg: #09110d;
      --sidebar: #0c1510;
      --panel: #111c16;
      --panel-2: #17251d;
      --panel-3: #1d2e24;
      --line: #25372c;
      --line-soft: rgba(164, 186, 170, 0.16);
      --green: #a8d36f;
      --green-strong: #c3e991;
      --sand: #cfb786;
      --ink: #f3f6f2;
      --muted: #aab4ac;
      --ok: #6ad394;
      --warn: #e5b869;
      --bad: #e37b72;
      --info: #78b7e6;
      --shadow: 0 18px 42px rgba(0, 0, 0, 0.34);
    }
    [data-theme="light"] {
      --bg: #f3f6f1;
      --sidebar: #ebf0e8;
      --panel: #ffffff;
      --panel-2: #f7faf5;
      --panel-3: #edf3ea;
      --line: #d4dfd0;
      --line-soft: rgba(34, 62, 42, 0.12);
      --green: #3c7c3b;
      --green-strong: #2b612a;
      --sand: #946c2a;
      --ink: #162319;
      --muted: #526356;
      --ok: #1d7a47;
      --warn: #9f6315;
      --bad: #b4392e;
      --info: #1d649b;
      --shadow: 0 10px 26px rgba(20, 40, 24, 0.08);
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: Inter, 'Segoe UI', system-ui, -apple-system, Arial, sans-serif;
      font-size: 14px;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }
    h1, h2, h3, .serif {
      font-family: Georgia, 'Times New Roman', serif;
      letter-spacing: -0.015em;
    }
    a { color: var(--green-strong); text-decoration: none; }
    a:hover { text-decoration: underline; }
    button, select, input { font-family: inherit; font-size: inherit; color: inherit; }

    /* Layout */
    .shell { display: flex; min-height: 100vh; }
    .sidebar {
      width: 268px;
      flex: 0 0 268px;
      background: var(--sidebar);
      border-right: 1px solid var(--line);
      display: flex;
      flex-direction: column;
      position: sticky;
      top: 0;
      height: 100vh;
      z-index: 40;
      transition: transform 0.2s ease;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 11px;
      padding: 18px 16px 14px;
      border-bottom: 1px solid var(--line);
      cursor: pointer;
    }
    .brand-mark {
      width: 36px;
      height: 36px;
      border-radius: 10px;
      background: linear-gradient(135deg, var(--green), #5f8f45);
      color: #09110d;
      font-family: Georgia, serif;
      font-weight: 700;
      font-size: 18px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .brand-title { font-size: 15px; font-weight: 700; color: var(--ink); line-height: 1.15; }
    .brand-sub { font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); margin-top: 2px; }
    .nav-scroll { flex: 1; overflow-y: auto; padding: 10px 10px 18px; }
    .nav-group-label {
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.09em;
      text-transform: uppercase;
      color: var(--muted);
      padding: 12px 10px 6px;
    }
    .nav-btn {
      width: 100%;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 8px 10px;
      border-radius: 10px;
      border: 1px solid transparent;
      background: transparent;
      color: var(--muted);
      cursor: pointer;
      text-align: left;
      font-size: 13px;
      transition: background 0.14s, color 0.14s, border-color 0.14s;
      margin-bottom: 2px;
    }
    .nav-btn:hover { background: var(--panel-2); color: var(--ink); }
    .nav-btn.active {
      background: var(--panel-2);
      color: var(--ink);
      border-color: var(--line);
      font-weight: 600;
    }
    .nav-left { display: flex; align-items: center; gap: 8px; min-width: 0; }
    .nav-code {
      font-size: 11px;
      font-weight: 700;
      color: var(--green);
      min-width: 24px;
      font-variant-numeric: tabular-nums;
    }
    .nav-name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .nav-pill {
      font-size: 11px;
      padding: 1px 6px;
      border-radius: 999px;
      background: var(--panel);
      border: 1px solid var(--line);
      color: var(--green-strong);
      font-variant-numeric: tabular-nums;
      flex-shrink: 0;
    }
    .nav-dot { width: 6px; height: 6px; border-radius: 999px; background: var(--green); flex-shrink: 0; opacity: 0.55; }
    .nav-btn.active .nav-dot { opacity: 1; }

    .sidebar-foot {
      padding: 12px 14px;
      border-top: 1px solid var(--line);
      font-size: 12px;
      color: var(--muted);
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .foot-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .btn-sm {
      padding: 6px 10px;
      border-radius: 8px;
      border: 1px solid var(--line);
      background: var(--panel-2);
      color: var(--ink);
      cursor: pointer;
      font-size: 12px;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: background 0.14s, border-color 0.14s;
    }
    .btn-sm:hover { background: var(--panel-3); border-color: var(--green); text-decoration: none; }
    .btn-accent {
      background: rgba(168, 211, 111, 0.16);
      border-color: rgba(168, 211, 111, 0.45);
      color: var(--green-strong);
      font-weight: 600;
    }
    .btn-accent:hover { background: rgba(168, 211, 111, 0.25); }

    /* Mobile topbar */
    .mobile-bar {
      display: none;
      position: sticky;
      top: 0;
      z-index: 35;
      background: var(--sidebar);
      border-bottom: 1px solid var(--line);
      padding: 10px 14px;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .backdrop {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.55);
      z-index: 38;
    }
    .backdrop.show { display: block; }

    /* Main content */
    .main { flex: 1; min-width: 0; padding: 26px 28px 56px; max-width: 1320px; margin: 0 auto; width: 100%; }
    .eyebrow {
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--green);
      margin-bottom: 6px;
    }
    .page-title { font-size: 32px; line-height: 1.15; margin: 0 0 8px; font-weight: 700; color: var(--ink); }
    .page-sub { color: var(--muted); font-size: 15px; margin: 0 0 22px; max-width: 820px; }

    /* Cards & Grids */
    .card {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 18px 20px;
      box-shadow: var(--shadow);
      margin-bottom: 18px;
      min-width: 0;
    }
    .main .nav-btn { min-width: 0; max-width: 100%; }
    .main .nav-left > span:last-child { white-space: normal; line-height: 1.35; }
    .card-header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 12px; }
    .card-title { font-size: 20px; margin: 0; font-family: Georgia, 'Times New Roman', serif; color: var(--ink); }
    .card-note { font-size: 12px; color: var(--muted); }
    .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
    .grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
    .grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
    .kpi-card {
      background: linear-gradient(155deg, var(--panel-2), var(--panel));
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 14px 16px;
    }
    .kpi-label { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
    .kpi-val { font-size: 26px; font-weight: 700; font-family: Georgia, serif; color: var(--ink); margin: 4px 0 2px; font-variant-numeric: tabular-nums; }
    .kpi-sub { font-size: 12px; color: var(--muted); }

    /* Media figures */
    .figure-card {
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 14px;
      overflow: hidden;
      cursor: pointer;
      transition: transform 0.15s, border-color 0.15s;
    }
    .figure-card:hover { transform: translateY(-2px); border-color: var(--green); }
    .figure-card img { width: 100%; height: 245px; object-fit: cover; display: block; background: #0c1510; }
    .figure-cap { padding: 10px 14px; display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; }

    /* Quick parcel tiles */
    .parcel-tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(175px, 1fr)); gap: 10px; }
    .parcel-tile {
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 12px 13px;
      text-align: left;
      cursor: pointer;
      transition: border-color 0.15s, transform 0.15s;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .parcel-tile:hover { border-color: var(--green); transform: translateY(-1px); }
    .parcel-tile-top { display: flex; justify-content: space-between; align-items: center; }
    .parcel-tile-code { font-family: Georgia, serif; font-size: 18px; font-weight: 700; color: var(--green-strong); }
    .parcel-tile-meta { font-size: 12px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

    /* Area hero */
    .area-hero {
      background: linear-gradient(135deg, var(--panel-2), var(--panel));
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 20px;
      display: grid;
      grid-template-columns: 1.35fr 0.9fr;
      gap: 20px;
      align-items: center;
      margin-bottom: 18px;
    }
    .area-hero img {
      width: 100%;
      height: 220px;
      object-fit: cover;
      border-radius: 12px;
      border: 1px solid var(--line);
      cursor: pointer;
      display: block;
    }
    .chip-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
    .chip {
      font-size: 12px;
      padding: 4px 10px;
      border-radius: 999px;
      background: var(--panel);
      border: 1px solid var(--line);
      color: var(--ink);
      font-variant-numeric: tabular-nums;
    }
    .chip-green { border-color: rgba(168, 211, 111, 0.45); color: var(--green-strong); }
    .chip-sand { border-color: rgba(207, 183, 134, 0.45); color: var(--sand); }

    /* Info key-value grid */
    .info-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
    .info-box { background: var(--panel-2); border: 1px solid var(--line-soft); border-radius: 12px; padding: 11px 13px; }
    .info-box.wide { grid-column: span 2; }
    .info-k { font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); margin-bottom: 4px; }
    .info-v { font-size: 14px; color: var(--ink); }

    /* Tables */
    .tbl-wrap { width: 100%; overflow-x: auto; border: 1px solid var(--line); border-radius: 12px; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; min-width: 680px; }
    th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
    th {
      background: var(--panel-2);
      color: var(--green-strong);
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.03em;
      white-space: nowrap;
    }
    tr:last-child td { border-bottom: none; }
    tr:hover td { background: rgba(168, 211, 111, 0.04); }

    /* Control strips */
    .ctrl-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; }
    .seg { display: inline-flex; background: var(--panel-2); border: 1px solid var(--line); border-radius: 10px; padding: 3px; flex-wrap: wrap; }
    .seg button {
      border: none;
      background: transparent;
      color: var(--muted);
      padding: 5px 11px;
      border-radius: 7px;
      cursor: pointer;
      font-size: 12px;
      font-weight: 600;
    }
    .seg button.active { background: var(--panel); color: var(--green-strong); box-shadow: 0 1px 4px rgba(0, 0, 0, 0.25); }
    .inp, .sel {
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 9px;
      padding: 6px 10px;
      font-size: 13px;
      color: var(--ink);
    }

    /* Canvases */
    .canvas-box { position: relative; width: 100%; background: var(--panel-2); border: 1px solid var(--line); border-radius: 14px; padding: 10px; }
    canvas { display: block; width: 100%; height: auto; border-radius: 8px; }
    .tooltip {
      position: fixed;
      z-index: 60;
      pointer-events: none;
      background: rgba(9, 17, 13, 0.94);
      color: #f3f6f2;
      border: 1px solid var(--green);
      border-radius: 10px;
      padding: 7px 10px;
      font-size: 12px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
      display: none;
      max-width: 260px;
    }

    /* Photo gallery */
    .gallery-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 12px; }
    .gal-item {
      border-radius: 12px;
      overflow: hidden;
      border: 1px solid var(--line);
      background: var(--panel-2);
      cursor: pointer;
      aspect-ratio: 4/3;
    }
    .gal-item img { width: 100%; height: 100%; object-fit: cover; display: block; transition: transform 0.2s; }
    .gal-item:hover img { transform: scale(1.03); }

    /* Lightbox */
    .lightbox {
      display: none;
      position: fixed;
      inset: 0;
      z-index: 100;
      background: rgba(4, 8, 6, 0.92);
      align-items: center;
      justify-content: center;
      flex-direction: column;
      padding: 20px;
    }
    .lightbox.open { display: flex; }
    .lightbox img { max-width: 92vw; max-height: 78vh; border-radius: 12px; border: 1px solid var(--line); object-fit: contain; }
    .lb-bar { display: flex; align-items: center; gap: 12px; margin-top: 14px; color: #f3f6f2; font-size: 13px; }

    /* Stacked bar & badges */
    .stack-bar { display: flex; height: 12px; border-radius: 999px; overflow: hidden; background: var(--panel-2); border: 1px solid var(--line); }
    .badge {
      display: inline-block;
      font-size: 11px;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 999px;
      border: 1px solid var(--line);
      white-space: nowrap;
    }
    .b-ok { background: rgba(106, 211, 148, 0.16); color: var(--ok); border-color: rgba(106, 211, 148, 0.35); }
    .b-warn { background: rgba(229, 184, 105, 0.16); color: var(--warn); border-color: rgba(229, 184, 105, 0.35); }
    .b-bad { background: rgba(227, 123, 114, 0.16); color: var(--bad); border-color: rgba(227, 123, 114, 0.35); }
    .b-info { background: rgba(120, 183, 230, 0.16); color: var(--info); border-color: rgba(120, 183, 230, 0.35); }

    .site-footer {
      margin-top: 28px;
      padding-top: 14px;
      border-top: 1px solid var(--line);
      color: var(--muted);
      font-size: 12px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 10px;
    }

    @media (max-width: 960px) {
      .sidebar {
        position: fixed;
        left: 0;
        top: 0;
        transform: translateX(-100%);
      }
      .sidebar.open { transform: translateX(0); }
      .mobile-bar { display: flex; }
      .main { padding: 16px 14px 44px; }
      .page-title { font-size: 25px; }
      .grid-2, .grid-3, .grid-4, .area-hero, .info-grid { grid-template-columns: minmax(0, 1fr); }
      .info-box.wide { grid-column: span 1; }
      .area-hero img { height: 190px; }
    }
  </style>
</head>
<body>
  <div class="mobile-bar">
    <div style="display:flex;align-items:center;gap:10px;">
      <button id="menuToggle" class="btn-sm" aria-label="Menü">☰ Menü</button>
      <strong style="font-size:14px;">ATSTMAEM Panel</strong>
    </div>
    <span id="mobileDateChip" class="nav-pill">—</span>
  </div>
  <div id="sidebarBackdrop" class="backdrop"></div>

  <div class="shell">
    <aside id="sidebar" class="sidebar">
      <div class="brand" onclick="goHash('ana-sayfa')">
        <div class="brand-mark">A</div>
        <div>
          <div class="brand-title">ATSTMAEM Paneli</div>
          <div class="brand-sub">Üretim &amp; Uydu İzleme</div>
        </div>
      </div>

      <div id="navContainer" class="nav-scroll"></div>

      <div class="sidebar-foot">
        <div class="foot-row">
          <span>Son Uydu</span>
          <strong id="footLatestS2" style="color:var(--green-strong);">—</strong>
        </div>
        <div class="foot-row">
          <a id="sheetQuickLink" href="#" target="_blank" rel="noopener" class="btn-sm btn-accent" style="flex:1;justify-content:center;">E-Tablo ↗</a>
          <button id="themeToggle" class="btn-sm" title="Açık / Koyu Tema">◐ Tema</button>
        </div>
        <div style="font-size:11px;line-height:1.35;">
          Linki bilen erişir (<code>noindex</code>) · Salt okunur birleşik bilgi paneli
        </div>
      </div>
    </aside>

    <main id="appMain" class="main">
      <div class="card" style="text-align:center;padding:42px 20px;">
        <div class="eyebrow">Yükleniyor</div>
        <p style="color:var(--muted);margin:0;">Veri katmanları hazırlanıyor…</p>
      </div>
    </main>
  </div>

  <div id="mapTooltip" class="tooltip"></div>
  <div id="lightbox" class="lightbox" onclick="if(event.target===this) closeLightbox()">
    <div id="lbImgHost" style="display:contents"></div>
    <div class="lb-bar">
      <button class="btn-sm" onclick="stepLightbox(-1)">← Önceki</button>
      <span id="lbCounter">1 / 1</span>
      <button class="btn-sm" onclick="stepLightbox(1)">Sonraki →</button>
      <button class="btn-sm" onclick="closeLightbox()">Kapat (Esc)</button>
    </div>
  </div>

  <script>
    __INLINE_BOOT__
  </script>

  <script>
    let SITE = null;
    let GRID = null;
    let THUMBS = (typeof window.__INLINE_THUMBS__ !== "undefined") ? window.__INLINE_THUMBS__ : {};
    const IS_OFFLINE = (typeof window.__INLINE_SITE_DATA__ !== "undefined");

    const STATE = {
      route: "ana-sayfa",
      areaCode: "P1",
      uydu: { metric: "ndvi", snapIdx: -1, showRgb: true, showLabels: true, focusCode: "ALL", chartYear: "all" },
      homog: { focusCode: "ALL" },
      hava: { year: "2026" },
      islemler: { area: "ALL", year: "ALL", type: "ALL", q: "" },
      areaCharts: {},
      lbList: [],
      lbIdx: 0,
    };

    const ZONE_META = {
      1: { name: "Dengeli / İdeal Deneme Zonu", color: [72, 187, 120] },
      2: { name: "Sürekli Güçlü Gelişme", color: [49, 130, 206] },
      3: { name: "Sürekli Zayıf Gelişme", color: [229, 138, 60] },
      4: { name: "Yıllar Arası Değişken", color: [229, 85, 85] },
    };

    const OP_COLORS = {
      "Ekim": "#a8d36f",
      "Gübreleme": "#cfb786",
      "İlaçlama": "#78b7e6",
      "Hasat": "#e59866",
      "Bakım": "#c3a6e0",
      "Sulama": "#6ad3c5",
      "Toprak İşleme": "#d4a373",
      "Gözlem": "#aab4ac",
    };

    function esc(s) {
      if (s === null || s === undefined) return "—";
      const t = String(s).trim();
      if (!t) return "—";
      return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }

    function fmtNum(v, d = 1) {
      if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
      return Number(v).toLocaleString("tr-TR", { minimumFractionDigits: d, maximumFractionDigits: d });
    }

    function resolveImg(rel) {
      if (!rel) return "";
      if (IS_OFFLINE) return THUMBS[rel] || "";
      return rel;
    }

    function filterAvailablePhotos(list) {
      if (!Array.isArray(list)) return [];
      if (!IS_OFFLINE) return list;
      return list.filter(p => Boolean(THUMBS[p]));
    }

    function goHash(h) {
      window.location.hash = "#" + h;
      closeMobileMenu();
    }

    function parseHash() {
      const h = (window.location.hash || "#ana-sayfa").replace(/^#/, "");
      if (h.startsWith("alan/")) {
        const code = h.slice(5).toUpperCase();
        const exists = SITE && SITE.areas_master.areas.some(a => a.code === code);
        STATE.route = "alan";
        STATE.areaCode = exists ? code : "P1";
      } else if (["ana-sayfa", "uydu", "homojenlik", "hava", "islemler"].includes(h)) {
        STATE.route = h;
      } else {
        STATE.route = "ana-sayfa";
      }
    }

    function openMobileMenu() {
      document.getElementById("sidebar").classList.add("open");
      document.getElementById("sidebarBackdrop").classList.add("show");
    }
    function closeMobileMenu() {
      document.getElementById("sidebar").classList.remove("open");
      document.getElementById("sidebarBackdrop").classList.remove("show");
    }

    function toggleTheme() {
      const html = document.documentElement;
      const cur = html.getAttribute("data-theme") || "dark";
      const next = cur === "dark" ? "light" : "dark";
      html.setAttribute("data-theme", next);
      try { localStorage.setItem("atstmaem_theme", next); } catch (e) {}
      redrawVisibleCanvases();
    }

    function themeVars() {
      const cs = getComputedStyle(document.documentElement);
      return {
        bg: cs.getPropertyValue("--bg").trim() || "#09110d",
        panel: cs.getPropertyValue("--panel").trim() || "#111c16",
        panel2: cs.getPropertyValue("--panel-2").trim() || "#17251d",
        line: cs.getPropertyValue("--line").trim() || "#25372c",
        ink: cs.getPropertyValue("--ink").trim() || "#f3f6f2",
        muted: cs.getPropertyValue("--muted").trim() || "#aab4ac",
        green: cs.getPropertyValue("--green").trim() || "#a8d36f",
        greenStrong: cs.getPropertyValue("--green-strong").trim() || "#c3e991",
        sand: cs.getPropertyValue("--sand").trim() || "#cfb786",
        info: cs.getPropertyValue("--info").trim() || "#78b7e6",
        bad: cs.getPropertyValue("--bad").trim() || "#e37b72",
      };
    }

    function decodeB64Bytes(b64) {
      const bin = atob(b64);
      const arr = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      return arr;
    }

    function colorRamp(metric, t) {
      // Returns [r,g,b] for normalized value t in [0,1]
      const c = Math.max(0, Math.min(1, t));
      if (metric === "bsi") {
        // low=green vegetation -> mid=beige -> high=brown bare soil
        if (c < 0.5) {
          const k = c * 2;
          return [Math.round(58 + 150 * k), Math.round(145 + 50 * k), Math.round(78 + 45 * k)];
        }
        const k = (c - 0.5) * 2;
        return [Math.round(208 - 40 * k), Math.round(195 - 88 * k), Math.round(123 - 65 * k)];
      }
      if (metric === "ndmi") {
        // dry amber -> pale -> deep cyan-blue moisture
        if (c < 0.5) {
          const k = c * 2;
          return [Math.round(196 + 22 * k), Math.round(108 + 98 * k), Math.round(62 + 95 * k)];
        }
        const k = (c - 0.5) * 2;
        return [Math.round(218 - 172 * k), Math.round(206 - 50 * k), Math.round(157 + 76 * k)];
      }
      // NDVI & NDRE: brown/tan -> lime -> emerald green
      if (c < 0.45) {
        const k = c / 0.45;
        return [Math.round(166 + 44 * k), Math.round(102 + 92 * k), Math.round(62 + 28 * k)];
      }
      const k = (c - 0.45) / 0.55;
      return [Math.round(210 - 154 * k), Math.round(194 - 16 * k), Math.round(90 - 12 * k)];
    }

    function metricRange(m) {
      if (m === "ndmi") return [-0.5, 0.6];
      if (m === "ndre") return [-0.1, 0.7];
      if (m === "bsi") return [-0.5, 0.5];
      return [-0.2, 0.9];
    }

    function renderSidebar() {
      const nav = document.getElementById("navContainer");
      const r = STATE.route;
      const ac = STATE.areaCode;
      const areas = SITE.areas_master.areas;
      const merkez = areas.filter(a => a.group === "merkez");
      const ozel = areas.filter(a => a.group === "ozel");

      const topLinks = [
        { id: "ana-sayfa", label: "Ana Sayfa", badge: "Özet" },
        { id: "uydu", label: "Uydu Haritası & İndeksler", badge: `${SITE.meta.n_clear_dates}` },
        { id: "homojenlik", label: "Homojenlik & Deneme Yeri", badge: "9" },
        { id: "hava", label: "Hava Durumu & İlaçlama", badge: "7g" },
        { id: "islemler", label: "Tarımsal İşlem Günlüğü", badge: `${SITE.operations.length}` },
      ];

      let html = `<div class="nav-group-label">Panel &amp; Uzaktan Algılama</div>`;
      topLinks.forEach(item => {
        const active = r === item.id ? "active" : "";
        html += `<button class="nav-btn ${active}" onclick="goHash('${item.id}')">
          <span class="nav-left"><span class="nav-dot"></span><span class="nav-name">${item.label}</span></span>
          <span class="nav-pill">${item.badge}</span>
        </button>`;
      });

      html += `<div class="nav-group-label">Merkez Parseller (Uydu Aktif)</div>`;
      merkez.forEach(a => {
        const active = (r === "alan" && ac === a.code) ? "active" : "";
        const tsLatest = SITE.timeseries[a.code]?.latest?.ndvi;
        const badge = tsLatest !== undefined ? Number(tsLatest).toFixed(2) : "—";
        html += `<button class="nav-btn ${active}" onclick="goHash('alan/${a.code}')">
          <span class="nav-left"><span class="nav-code">${a.code}</span><span class="nav-name">${esc(a.name)}</span></span>
          <span class="nav-pill" title="Son NDVI (${SITE.meta.latest_s2_date})">${badge}</span>
        </button>`;
      });

      html += `<div class="nav-group-label">Özel &amp; Dış Alanlar</div>`;
      ozel.forEach(a => {
        const active = (r === "alan" && ac === a.code) ? "active" : "";
        const tsLatest = SITE.timeseries[a.code]?.latest?.ndvi;
        const pill = a.has_satellite && tsLatest !== undefined ? Number(tsLatest).toFixed(2) : (a.area_da ? `${Math.round(a.area_da)} da` : "Özel");
        html += `<button class="nav-btn ${active}" onclick="goHash('alan/${a.code}')">
          <span class="nav-left"><span class="nav-dot"></span><span class="nav-name">${esc(a.short_label)}</span></span>
          <span class="nav-pill">${pill}</span>
        </button>`;
      });

      nav.innerHTML = html;
      document.getElementById("footLatestS2").textContent = SITE.meta.latest_s2_date;
      document.getElementById("mobileDateChip").textContent = SITE.meta.latest_s2_date;
      const sl = document.getElementById("sheetQuickLink");
      if (SITE.sheet_url) sl.href = SITE.sheet_url;
    }

    function openLightbox(photos, idx) {
      const avail = filterAvailablePhotos(photos);
      if (!avail.length) return;
      STATE.lbList = avail;
      STATE.lbIdx = Math.max(0, Math.min(idx, avail.length - 1));
      updateLightbox();
      document.getElementById("lightbox").classList.add("open");
    }
    function updateLightbox() {
      if (!STATE.lbList.length) return;
      const host = document.getElementById("lbImgHost");
      if (host) {
        host.innerHTML = `<img id="lbImg" src="${resolveImg(STATE.lbList[STATE.lbIdx])}" alt="Saha fotoğrafı" />`;
      }
      document.getElementById("lbCounter").textContent = `${STATE.lbIdx + 1} / ${STATE.lbList.length}`;
    }
    function stepLightbox(dir) {
      if (!STATE.lbList.length) return;
      STATE.lbIdx = (STATE.lbIdx + dir + STATE.lbList.length) % STATE.lbList.length;
      updateLightbox();
    }
    function closeLightbox() {
      document.getElementById("lightbox").classList.remove("open");
      const host = document.getElementById("lbImgHost");
      if (host) host.innerHTML = "";
    }

    function renderHome() {
      const am = SITE.areas_master;
      const kpi = am.kpi_totals;
      const wKpi = SITE.weather.kpis;
      const topHarita = resolveImg(am.top_photos.alan_haritasi);
      const topDrone = resolveImg(am.top_photos.drone_merkez);
      const topList = [am.top_photos.alan_haritasi, am.top_photos.drone_merkez].filter(Boolean);
      const genPhotos = filterAvailablePhotos(am.home_general_photos);
      const recentOps = SITE.operations.slice(0, 6);

      const quickAreas = am.areas.filter(a => ["P1","P2","P3","P4","P5","P6","P7","P8","BAG","KESAN","SERA"].includes(a.code));

      return `
        <div class="eyebrow">Kırklareli ATSTMAEM · 2021–2026 Birleşik Platform</div>
        <h1 class="page-title">Üretim, İşletme &amp; Uzaktan Algılama Bilgi Paneli</h1>
        <p class="page-sub">
          Enstitü merkez parselleri (<strong>9 parsel · 232,2 da</strong>) ve dış/özel üretim alanları (<strong>Keşan 270 da</strong>, Sera, Lavanta, Yapay Mera, Depo) için
          üretim kayıtları, toprak analizleri, <strong>${SITE.meta.n_clear_dates} bulutsuz Sentinel-2 uydu geçişi</strong> ve Open-Meteo (ERA5/ECMWF model tabanlı) Kırklareli tarımsal meteoroloji verileri tek ekranda.
        </p>

        <div class="grid-2" style="margin-bottom:18px;">
          ${topHarita ? `<div class="figure-card" onclick='openLightbox(${JSON.stringify(topList)}, 0)'>
            <img src="${topHarita}" alt="Merkez Parseller Kroki Haritası" />
            <div class="figure-cap"><strong>Merkez Yerleşke &amp; Parsel Krokisi</strong><span style="color:var(--muted);">Büyüt ↗</span></div>
          </div>` : ""}
          ${topDrone ? `<div class="figure-card" onclick='openLightbox(${JSON.stringify(topList)}, 1)'>
            <img src="${topDrone}" alt="2026 Drone Görünümü" />
            <div class="figure-cap"><strong>Merkez Arazi Drone Görünümü · 2026</strong><span style="color:var(--muted);">Büyüt ↗</span></div>
          </div>` : ""}
        </div>

        <div class="grid-4" style="margin-bottom:18px;">
          <div class="kpi-card">
            <div class="kpi-label">Merkez Üretim (Uydu)</div>
            <div class="kpi-val">${fmtNum(kpi.merkez_da)} da</div>
            <div class="kpi-sub">${kpi.merkez_parsel} aktif parsel (P1–P8 + Bağ)</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Keşan / Orhaniye</div>
            <div class="kpi-val">${fmtNum(kpi.kesan_da, 0)} da</div>
            <div class="kpi-sub">2026: 33,0 ton ayçiçeği + Bora buğday</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Toplam Aktif Alan</div>
            <div class="kpi-val">${fmtNum(kpi.toplam_da)} da</div>
            <div class="kpi-sub">${kpi.toplam_alan_karti} alan kartı · 2024–2026</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Son Uydu &amp; Hava</div>
            <div class="kpi-val" style="font-size:21px;">${SITE.meta.latest_s2_date}</div>
            <div class="kpi-sub">Open-Meteo (model): ${wKpi.obs_end_date} · 2026 Yağış ${fmtNum(wKpi.ytd_2026_precip_mm, 0)} mm</div>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Hızlı Alan Seçimi</h2>
            <span class="card-note">Detaylı üretim, toprak, fotoğraf ve uydu grafiği için bir alana tıklayın</span>
          </div>
          <div class="parcel-tiles">
            ${quickAreas.map(a => {
              const nd = SITE.timeseries[a.code]?.latest?.ndvi;
              const y26 = (a.production_history || []).find(p => p.yil === "2026");
              const crop = y26 ? y26.urunler : a.type;
              return `<button class="parcel-tile" onclick="goHash('alan/${a.code}')">
                <div class="parcel-tile-top">
                  <span class="parcel-tile-code">${esc(a.short_label)}</span>
                  <span class="nav-pill">${nd !== undefined ? `NDVI ${Number(nd).toFixed(2)}` : esc(a.area_da ? a.area_da + " da" : "Özel")}</span>
                </div>
                <div style="font-size:13px;font-weight:600;color:var(--ink);">${esc(a.name)}</div>
                <div class="parcel-tile-meta">${esc(crop)}</div>
              </button>`;
            }).join("")}
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <h2 class="card-title">Uzaktan Algılama &amp; Karar Araçları</h2>
            </div>
            <div style="display:flex;flex-direction:column;gap:10px;">
              <button class="nav-btn active" onclick="goHash('uydu')">
                <span class="nav-left"><span class="nav-dot"></span><span>10 m Uydu İndeks Haritası (NDVI · NDRE · NDMI · BSI)</span></span>
                <span class="nav-pill">Aç →</span>
              </button>
              <button class="nav-btn active" onclick="goHash('homojenlik')">
                <span class="nav-left"><span class="nav-dot"></span><span>Deneme Yeri Homojenlik Sıralaması (En stabil: Bağ %80, P7 %69,7)</span></span>
                <span class="nav-pill">Aç →</span>
              </button>
              <button class="nav-btn active" onclick="goHash('hava')">
                <span class="nav-left"><span class="nav-dot"></span><span>Hava Durumu, ET₀ Su Dengesi &amp; İlaçlama (Open-Meteo Model)</span></span>
                <span class="nav-pill">Aç →</span>
              </button>
              <button class="nav-btn active" onclick="goHash('islemler')">
                <span class="nav-left"><span class="nav-dot"></span><span>Tarımsal İşlem Günlüğü &amp; Google E-Tablo Senkronizasyonu</span></span>
                <span class="nav-pill">Aç →</span>
              </button>
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <h2 class="card-title">Son Tarımsal İşlemler</h2>
              <button class="btn-sm" onclick="goHash('islemler')">Tümünü Gör (${SITE.operations.length}) →</button>
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${recentOps.map(op => `<div style="display:flex;justify-content:space-between;gap:10px;padding:7px 10px;background:var(--panel-2);border:1px solid var(--line-soft);border-radius:10px;">
                <div style="min-width:0;">
                  <div style="font-size:12px;font-weight:700;color:var(--green-strong);">${esc(op.tarih)} · <a href="#alan/${esc(op.alan_kodu)}">${esc(op.alan_kodu)}</a> · ${esc(op.islem_tipi)}</div>
                  <div style="font-size:12px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(op.urun)}${op.cesit && op.cesit !== "—" ? " (" + esc(op.cesit) + ")" : ""} — ${esc(op.aciklama)}</div>
                </div>
              </div>`).join("")}
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">İndirilebilir Veri Arşivi (CSV &amp; GeoJSON)</h2>
            <span class="card-note">R, Python, QGIS ve Excel ile doğrudan açılabilir açık veriler</span>
          </div>
          <div class="ctrl-bar" style="margin-bottom:0;">
            ${downloadButtonsHtml()}
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Veri Kaynakları &amp; Metodoloji Notu</h2>
            <span class="badge b-warn">Şeffaf Kaynak Bildirimi</span>
          </div>
          <div class="grid-2" style="gap:12px;">
            <div class="info-box">
              <strong style="color:var(--warn);">Meteoroloji &amp; İklim (Kurum İstasyonu Değildir)</strong>
              <p style="margin:6px 0 0;font-size:12.5px;line-height:1.55;color:var(--muted);">
                Merkez arazi koordinatı (<strong>41,701°K, 27,212°D</strong>) için <strong>Open-Meteo Historical Weather API</strong>
                (ECMWF <strong>ERA5 / ERA5-Land</strong> grid reanaliz modeli, 2021–günümüz) ve <strong>Open-Meteo Forecast API</strong>
                (ECMWF IFS / DWD ICON / GFS sayısal hava tahmini, son 14 gün + 7 günlük tahmin) verileridir; ET₀ (FAO-56) modelden türetilir.
                Enstitü yerel istasyonundan veya MGM yer ölçümünden alınmamıştır; resmî/deneme düzeyinde ölçümler için kurum istasyonu esas alınmalıdır.
              </p>
            </div>
            <div class="info-box">
              <strong style="color:var(--green-strong);">Uydu, Toprak &amp; Üretim Kayıtları</strong>
              <p style="margin:6px 0 0;font-size:12.5px;line-height:1.55;color:var(--muted);">
                <strong>Uydu &amp; Homojenlik:</strong> ESA Copernicus <strong>Sentinel-2 L2A</strong> (10 m yüzey yansıması) görüntüleri <strong>Element84 Earth Search STAC API</strong> üzerinden bulut maskeli (&lt; %45) işlenmiştir.<br/>
                <strong>Toprak, Parsel &amp; İşlemler:</strong> Kırklareli ATSTMAEM laboratuvar analizleri, parsel krokileri, saha fotoğrafları ve kurumsal tarımsal işlem kayıtlarıdır.
              </p>
            </div>
          </div>
        </div>

        ${genPhotos.length ? `<div class="card">
          <div class="card-header">
            <h2 class="card-title">Genel Saha Galerisi</h2>
            <span class="card-note">${IS_OFFLINE ? "Çevrimdışı özet görseller (tam galeri web sürümünde)" : genPhotos.length + " saha fotoğrafı"}</span>
          </div>
          <div class="gallery-grid">
            ${genPhotos.map((p, i) => `<div class="gal-item" onclick='openLightbox(${JSON.stringify(genPhotos)}, ${i})'><img src="${resolveImg(p)}" alt="Genel saha görseli ${i + 1}" /></div>`).join("")}
          </div>
        </div>` : ""}
      `;
    }

    function downloadButtonsHtml() {
      const files = [
        ["sentinel2_timeseries.csv", "Sentinel-2 Zaman Serisi (CSV)"],
        ["weather_daily_2021_2026.csv", "Open-Meteo Günlük Model Verisi 2021–2026 (CSV)"],
        ["parcel_homogeneity_summary.csv", "Homojenlik Özeti (CSV)"],
        ["tarimsal_islemler.csv", "Tarımsal İşlemler (CSV)"],
        ["parcels.geojson", "Parsel Sınırları (GeoJSON)"],
      ];
      if (!IS_OFFLINE) {
        return files.map(([f, lbl]) => `<a class="btn-sm" href="downloads/${f}" download="${f}">⬇ ${lbl}</a>`).join("");
      }
      return `<button class="btn-sm" onclick="downloadOfflineOps()">⬇ Tarımsal İşlemler (CSV)</button>
              <button class="btn-sm" onclick="downloadOfflineJson()">⬇ Tüm Özet Veriler (JSON)</button>`;
    }

    function downloadOfflineOps() {
      const cols = ["tarih","alan_kodu","islem_tipi","urun","cesit","doz_miktar","aciklama","yil","kaynak"];
      const lines = [cols.join(",")].concat(SITE.operations.map(o => cols.map(c => `"${String(o[c]||"").replace(/"/g,'""')}"`).join(",")));
      triggerBlobDownload("\ufeff" + lines.join("\n"), "tarimsal_islemler.csv", "text/csv;charset=utf-8");
    }
    function downloadOfflineJson() {
      triggerBlobDownload(JSON.stringify(SITE, null, 2), "atstmaem_ozet_veri.json", "application/json;charset=utf-8");
    }
    function triggerBlobDownload(text, filename, mime) {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([text], { type: mime }));
      a.download = filename;
      a.click();
    }

    function renderUydu() {
      if (!GRID) return `<div class="card"><p>Uydu grid verisi yükleniyor…</p></div>`;
      const snaps = GRID.snapshots_2026;
      if (STATE.uydu.snapIdx < 0 || STATE.uydu.snapIdx >= snaps.length) STATE.uydu.snapIdx = snaps.length - 1;
      const curSnap = snaps[STATE.uydu.snapIdx];
      const metric = STATE.uydu.metric;
      const focus = STATE.uydu.focusCode;
      const cropPolys = GRID.polygons.filter(p => p.is_crop);
      const tsInfo = SITE.timeseries[focus] || SITE.timeseries["ALL"];
      const latest = tsInfo.latest || {};

      return `
        <div class="eyebrow">Element84 STAC · Sentinel-2 L2A (10 m)</div>
        <h1 class="page-title">Uydu Haritası &amp; Vejetasyon İndeksleri</h1>
        <p class="page-sub">
          Kırklareli Merkez Arazisi (<strong>9 parsel · 232,2 da · ${GRID.grid.n_agri_px.toLocaleString("tr-TR")} piksel</strong>) için
          2021–2026 arası <strong>${SITE.meta.n_clear_dates} bulutsuz geçiş</strong>. Haritada parsel üzerine tıklayarak odaklanabilir veya parsele gidebilirsiniz.
        </p>

        <div class="grid-4" style="margin-bottom:16px;">
          <div class="kpi-card">
            <div class="kpi-label">Seçili Parsel / Özet</div>
            <div class="kpi-val" style="font-size:22px;">${focus === "ALL" ? "Tüm Merkez (9)" : esc(focus)}</div>
            <div class="kpi-sub">Son tarih: ${esc(latest.latest_date || SITE.meta.latest_s2_date)}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">NDVI (Bitki Canlılığı)</div>
            <div class="kpi-val" style="color:var(--green-strong);">${latest.ndvi !== undefined ? fmtNum(latest.ndvi, 3) : "—"}</div>
            <div class="kpi-sub">Önceki geçişe göre: ${latest.d_prev_ndvi !== undefined ? (latest.d_prev_ndvi >= 0 ? "+" : "") + fmtNum(latest.d_prev_ndvi, 3) : "—"}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">NDMI (Su / Nem Stresi)</div>
            <div class="kpi-val" style="color:var(--info);">${latest.ndmi !== undefined ? fmtNum(latest.ndmi, 3) : "—"}</div>
            <div class="kpi-sub">2025 aynı dönem farkı: ${latest.d_2025_ndmi !== undefined ? (latest.d_2025_ndmi >= 0 ? "+" : "") + fmtNum(latest.d_2025_ndmi, 3) : "—"}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">NDRE (Klorofil / Azot)</div>
            <div class="kpi-val" style="color:var(--sand);">${latest.ndre !== undefined ? fmtNum(latest.ndre, 3) : "—"}</div>
            <div class="kpi-sub">BSI (Çıplak Toprak): ${latest.bsi !== undefined ? fmtNum(latest.bsi, 3) : "—"}</div>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <h2 class="card-title">10 m Piksel Haritası</h2>
              <span class="chip chip-green">${esc(curSnap.date)} · ${esc(curSnap.label)}</span>
            </div>
            <div class="ctrl-bar">
              <div class="seg">
                ${[["ndvi","NDVI"],["ndre","NDRE"],["ndmi","NDMI"],["bsi","BSI"],["rgb","RGB"]].map(([k,lbl]) =>
                  `<button class="${metric===k?"active":""}" onclick="STATE.uydu.metric='${k}';render()">${lbl}</button>`
                ).join("")}
              </div>
              <button class="btn-sm ${STATE.uydu.showRgb?"btn-accent":""}" onclick="STATE.uydu.showRgb=!STATE.uydu.showRgb;drawMap()">RGB Altlık</button>
              <button class="btn-sm ${STATE.uydu.showLabels?"btn-accent":""}" onclick="STATE.uydu.showLabels=!STATE.uydu.showLabels;drawMap()">Etiketler</button>
            </div>
            <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
              <span style="font-size:12px;color:var(--muted);white-space:nowrap;">2026 Tarihi:</span>
              <input type="range" min="0" max="${snaps.length-1}" value="${STATE.uydu.snapIdx}" style="flex:1;accent-color:var(--green);"
                oninput="STATE.uydu.snapIdx=Number(this.value);render()" />
            </div>
            <div class="canvas-box">
              <canvas id="mapCanvas" width="760" height="720"></canvas>
            </div>
            <div id="mapLegend" style="display:flex;justify-content:space-between;align-items:center;margin-top:8px;font-size:12px;color:var(--muted);"></div>
          </div>

          <div class="card">
            <div class="card-header">
              <h2 class="card-title">Çok Yıllık İndeks &amp; İşlem Grafiği</h2>
              ${focus !== "ALL" ? `<button class="btn-sm btn-accent" onclick="goHash('alan/${focus}')">${focus} Kartını Aç →</button>` : ""}
            </div>
            <div class="ctrl-bar">
              <select class="sel" onchange="STATE.uydu.focusCode=this.value;render()">
                <option value="ALL" ${focus==="ALL"?"selected":""}>Tüm Merkez Parseller Ortalaması</option>
                ${cropPolys.map(p => `<option value="${p.code}" ${focus===p.code?"selected":""}>${p.code} — ${esc(p.name)} (${p.area_da} da)</option>`).join("")}
              </select>
              <div class="seg">
                ${[["all","2024–2026"],["2026","2026"],["2025","2025"],["2024","2024"]].map(([y,l]) =>
                  `<button class="${STATE.uydu.chartYear===y?"active":""}" onclick="STATE.uydu.chartYear='${y}';render()">${l}</button>`
                ).join("")}
              </div>
            </div>
            <div class="canvas-box">
              <canvas id="tsCanvas" width="680" height="390"></canvas>
            </div>
            <div style="margin-top:10px;font-size:12px;color:var(--muted);line-height:1.5;">
              <span style="color:var(--green-strong);">■</span> 2026 &nbsp;|&nbsp;
              <span style="color:var(--info);">■</span> 2025 &nbsp;|&nbsp;
              <span style="color:var(--sand);">■</span> 2024 &nbsp;|&nbsp;
              <span style="opacity:0.7;">▓</span> 2021–2023 tarihsel bant &nbsp;|&nbsp;
              <span style="border-left:2px dashed var(--sand);padding-left:5px;">Kesikli çizgiler: Tarımsal İşlem Günlüğü</span>
            </div>
          </div>
        </div>
      `;
    }

    function renderHomojenlik() {
      if (!GRID) return `<div class="card"><p>Homojenlik verisi yükleniyor…</p></div>`;
      const focus = STATE.homog.focusCode;
      const ranked = [...SITE.homogeneity_summary].sort((a,b) => b.homogeneity_score_pct - a.homogeneity_score_pct);

      return `
        <div class="eyebrow">2021–2026 Mart–Eylül · Çok Yıllık Piksel Stabilitesi</div>
        <h1 class="page-title">Parsel İçi Homojenlik &amp; Deneme Yeri Seçimi</h1>
        <p class="page-sub">
          Deneme alanı kurmadan önce hangi parselde ve hangi alt bölgede toprak-bitki homojenliğinin en yüksek olduğunu belirler.
          Her 10 m piksel, çok yıllık nispi verimlilik ve yıllar arası standart sapmasına göre 4 yönetim zonuna ayrılır.
        </p>

        <div class="grid-3" style="margin-bottom:16px;">
          <div class="kpi-card">
            <div class="kpi-label">En Homojen Alanlar</div>
            <div class="kpi-val" style="font-size:22px;color:var(--ok);">Bağ (%80) · P7 (%69,7) · P8 (%54,7)</div>
            <div class="kpi-sub">Tekerrürlü deneme kurulumu için en dengeli parseller</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Değişkenlik Yüksek</div>
            <div class="kpi-val" style="font-size:22px;color:var(--bad);">P5 (%2,5) · P4 (%3,2)</div>
            <div class="kpi-sub">Parsel içi ürün bölünmesi / kenar farkı belirgin</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Analiz Kapsamı</div>
            <div class="kpi-val" style="font-size:22px;">${GRID.grid.n_agri_px.toLocaleString("tr-TR")} piksel</div>
            <div class="kpi-sub">10 m × 10 m · 9 aktif tarımsal parsel (${SITE.meta.total_agri_da} da)</div>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <h2 class="card-title">Yönetim Zonları Haritası</h2>
              <select class="sel" onchange="STATE.homog.focusCode=this.value;drawHomog()">
                <option value="ALL" ${focus==="ALL"?"selected":""}>Tüm Merkez Parseller</option>
                ${ranked.map(r => `<option value="${r.parcel_code}" ${focus===r.parcel_code?"selected":""}>${r.parcel_code} — ${esc(r.parcel_name)}</option>`).join("")}
              </select>
            </div>
            <div class="canvas-box">
              <canvas id="homogCanvas" width="760" height="720"></canvas>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:12px;margin-top:10px;font-size:12px;">
              ${Object.entries(ZONE_META).map(([k,v]) => `<span><span style="display:inline-block;width:11px;height:11px;border-radius:3px;background:rgb(${v.color.join(",")});vertical-align:middle;margin-right:5px;"></span>${v.name}</span>`).join("")}
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <h2 class="card-title">Parsel Homojenlik Sıralaması</h2>
              <span class="card-note">Satıra tıklayarak haritada vurgulayın</span>
            </div>
            <div class="tbl-wrap">
              <table style="min-width:520px;">
                <thead>
                  <tr>
                    <th>Parsel</th>
                    <th>Alan</th>
                    <th>Dengeli (%)</th>
                    <th>Zon Dağılımı</th>
                    <th>CV (%)</th>
                  </tr>
                </thead>
                <tbody>
                  ${ranked.map(r => `<tr style="cursor:pointer;" onclick="STATE.homog.focusCode='${r.parcel_code}';drawHomog()">
                    <td><strong><a href="#alan/${r.parcel_code}" onclick="event.stopPropagation()">${r.parcel_code}</a></strong><div style="font-size:11px;color:var(--muted);">${esc(r.parcel_name)}</div></td>
                    <td>${fmtNum(r.area_da,1)} da</td>
                    <td><strong style="color:var(--green-strong);">${fmtNum(r.homogeneity_score_pct,1)}%</strong></td>
                    <td style="min-width:140px;">
                      <div class="stack-bar">
                        <div style="width:${r.homogeneity_score_pct}%;background:rgb(72,187,120);" title="Dengeli %${r.homogeneity_score_pct}"></div>
                        <div style="width:${r.strong_pct}%;background:rgb(49,130,206);" title="Güçlü %${r.strong_pct}"></div>
                        <div style="width:${r.weak_pct}%;background:rgb(229,138,60);" title="Zayıf %${r.weak_pct}"></div>
                        <div style="width:${r.unstable_pct}%;background:rgb(229,85,85);" title="Değişken %${r.unstable_pct}"></div>
                      </div>
                      <div style="font-size:11px;color:var(--muted);margin-top:3px;">G:${r.strong_pct}% · Z:${r.weak_pct}% · D:${r.unstable_pct}%</div>
                    </td>
                    <td>${fmtNum(r.spatial_cv_pct,1)}%</td>
                  </tr>`).join("")}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    }

    function renderHava() {
      const w = SITE.weather;
      const k = w.kpis;
      const fc = w.forecast_7d || [];
      const yr = STATE.hava.year;
      const mRows = w.monthly[yr] || [];
      const mNames = ["Oca","Şub","Mar","Nis","May","Haz","Tem","Ağu","Eyl","Eki","Kas","Ara"];

      return `
        <div class="eyebrow">Open-Meteo API (ERA5 / ECMWF Model Verisi) · Kurum İstasyonu Değildir</div>
        <h1 class="page-title">Hava Durumu, ET₀ Su Dengesi &amp; İlaçlama Penceresi</h1>
        <p class="page-sub">
          Enstitü merkez parselleri koordinatı (<strong>41,701°K, 27,212°D</strong>) için <strong>Open-Meteo</strong> üzerinden çekilen grid/model tabanlı
          günlük yağış, sıcaklık, FAO-56 referans evapotranspirasyon (ET₀), büyüme derece günleri (GDD taban 8 °C) ve 7 günlük ilaçlama uygunluk özetleri.
        </p>

        <div class="card" style="background:var(--panel-2);border-color:rgba(229,184,105,0.42);margin-bottom:16px;">
          <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:6px;">
            <span class="badge b-warn">Veri Kaynağı Uyarısı</span>
            <strong style="font-size:13px;color:var(--ink);">Bu veriler kurumumuzun meteoroloji istasyonundan (veya MGM yer istasyonundan) alınmamıştır.</strong>
          </div>
          <p style="margin:0;font-size:12.5px;line-height:1.55;color:var(--muted);">
            <strong>Geçmiş seri (2021–günümüz):</strong> Open-Meteo Historical Weather API (<em>archive-api.open-meteo.com</em>) üzerinden
            <strong>ECMWF ERA5 / ERA5-Land</strong> reanaliz modelleriyle üretilen grid tabanlı günlük seridir.<br/>
            <strong>Son 14 gün ve 7 günlük tahmin:</strong> Open-Meteo Forecast API (<em>api.open-meteo.com</em>) sayısal hava tahmin modellerinden (ECMWF IFS / DWD ICON / GFS) sağlanır;
            ET₀ değeri FAO-56 Penman-Monteith formülüyle model verilerinden türetilir.
            Ön izleme ve tarımsal planlama amaçlıdır; resmî veya deneme bazlı iklim analizlerinde <strong>ATSTMAEM yerel meteoroloji istasyonu / MGM ölçümleri</strong> esas alınmalıdır.
          </p>
        </div>

        <div class="grid-4" style="margin-bottom:16px;">
          <div class="kpi-card">
            <div class="kpi-label">Son Model Veri Tarihi</div>
            <div class="kpi-val" style="font-size:22px;">${esc(k.obs_end_date)}</div>
            <div class="kpi-sub">Open-Meteo (ERA5 + tahmin akışı)</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Son 14 Gün Yağış / ET₀</div>
            <div class="kpi-val" style="font-size:22px;">${fmtNum(k.last14_precip_mm,1)} / ${fmtNum(k.last14_et0_mm,1)} mm</div>
            <div class="kpi-sub">Su dengesi: ${k.last14_wb_mm >= 0 ? "+" : ""}${fmtNum(k.last14_wb_mm,1)} mm</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">2026 Toplam Yağış</div>
            <div class="kpi-val" style="font-size:22px;color:var(--info);">${fmtNum(k.ytd_2026_precip_mm,0)} mm</div>
            <div class="kpi-sub">2025 aynı dönem: ${fmtNum(k.ytd_2025_precip_mm,0)} mm</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">2026 Toplam GDD / ET₀</div>
            <div class="kpi-val" style="font-size:22px;color:var(--sand);">${fmtNum(k.ytd_2026_gdd,0)} °C·gün</div>
            <div class="kpi-sub">Kümülatif ET₀: ${fmtNum(k.ytd_2026_et0_mm,0)} mm</div>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Önümüzdeki Günler &amp; İlaçlama Uygunluğu</h2>
            <span class="card-note">Rüzgâr &lt; 18 km/sa ve yağış &lt; 1 mm ise &ldquo;Uygun&rdquo;</span>
          </div>
          <div class="parcel-tiles" style="grid-template-columns:repeat(auto-fill,minmax(165px,1fr));">
            ${fc.map(d => {
              const bcls = d.spray_status === "Uygun" ? "b-ok" : (d.spray_status === "Yağışlı" ? "b-info" : "b-warn");
              return `<div class="info-box">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                  <strong>${esc(d.date)}</strong>
                  <span class="badge ${bcls}">${esc(d.spray_status)}</span>
                </div>
                <div style="font-size:16px;font-weight:700;">${fmtNum(d.temperature_2m_min,0)}° / ${fmtNum(d.temperature_2m_max,0)}°C</div>
                <div style="font-size:12px;color:var(--muted);margin-top:4px;">
                  Yağış: ${fmtNum(d.precipitation_sum,1)} mm<br/>
                  Rüzgâr: ${fmtNum(d.wind_speed_10m_max,0)} km/sa<br/>
                  ET₀: ${fmtNum(d.et0_fao_evapotranspiration,1)} mm
                </div>
              </div>`;
            }).join("")}
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <h2 class="card-title">Aylık Yağış vs ET₀ (${yr})</h2>
              <div class="seg">
                ${["2024","2025","2026"].map(y => `<button class="${yr===y?"active":""}" onclick="STATE.hava.year='${y}';render()">${y}</button>`).join("")}
              </div>
            </div>
            <div class="canvas-box">
              <canvas id="weatherCanvas" width="640" height="320"></canvas>
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <h2 class="card-title">Aylık Su Dengesi Tablosu (${yr})</h2>
            </div>
            <div class="tbl-wrap">
              <table style="min-width:440px;">
                <thead><tr><th>Ay</th><th>Yağış (mm)</th><th>ET₀ (mm)</th><th>Denge (mm)</th><th>GDD</th></tr></thead>
                <tbody>
                  ${mRows.filter(r => r.precip > 0 || r.et0 > 0).map(r => `<tr>
                    <td><strong>${mNames[r.month - 1]}</strong></td>
                    <td>${fmtNum(r.precip,1)}</td>
                    <td>${fmtNum(r.et0,1)}</td>
                    <td style="color:${r.wb>=0?"var(--ok)":"var(--warn)"};">${r.wb>=0?"+":""}${fmtNum(r.wb,1)}</td>
                    <td>${fmtNum(r.gdd,0)}</td>
                  </tr>`).join("")}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    }

    function renderIslemler() {
      const f = STATE.islemler;
      const areas = SITE.areas_master.areas;
      const types = [...new Set(SITE.operations.map(o => o.islem_tipi))].sort();
      const filtered = SITE.operations.filter(o => {
        if (f.area !== "ALL" && o.alan_kodu !== f.area) return false;
        if (f.year !== "ALL" && o.yil !== f.year) return false;
        if (f.type !== "ALL" && o.islem_tipi !== f.type) return false;
        if (f.q) {
          const needle = f.q.toLowerCase();
          const hay = `${o.tarih} ${o.alan_kodu} ${o.islem_tipi} ${o.urun} ${o.cesit} ${o.doz_miktar} ${o.aciklama}`.toLowerCase();
          if (!hay.includes(needle)) return false;
        }
        return true;
      });

      return `
        <div class="eyebrow">2024–2026 Uygulama Kayıtları &amp; Canlı E-Tablo Bağlantısı</div>
        <h1 class="page-title">Tarımsal İşlem Günlüğü</h1>
        <p class="page-sub">
          Yeni ekim, gübreleme, ilaçlama veya hasat işlemlerini Drive’daki <strong>Tarimsal_Islemler</strong> Google E-Tablosuna satır ekleyerek veya sohbette
          prompt yazarak güncelleyebilirsiniz. Eklenen her tarih ilgili parsel kartına ve uydu grafiğine otomatik yansır.
        </p>

        <div class="card">
          <div class="ctrl-bar" style="justify-content:space-between;">
            <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
              <a href="${esc(SITE.sheet_url)}" target="_blank" rel="noopener" class="btn-sm btn-accent">Google E-Tabloyu Aç (Tarimsal_Islemler) ↗</a>
              <button class="btn-sm" onclick="syncFromGoogleSheet()">E-Tablodan Canlı Yenile ↻</button>
            </div>
            <span id="sheetSyncMsg" style="font-size:12px;color:var(--muted);">Toplam ${filtered.length} / ${SITE.operations.length} işlem gösteriliyor</span>
          </div>

          <div class="ctrl-bar">
            <select class="sel" onchange="STATE.islemler.area=this.value;render()">
              <option value="ALL">Tüm Alanlar (14)</option>
              ${areas.map(a => `<option value="${a.code}" ${f.area===a.code?"selected":""}>${a.code} — ${esc(a.name)}</option>`).join("")}
            </select>
            <select class="sel" onchange="STATE.islemler.year=this.value;render()">
              <option value="ALL" ${f.year==="ALL"?"selected":""}>Tüm Yıllar</option>
              <option value="2026" ${f.year==="2026"?"selected":""}>2026</option>
              <option value="2025" ${f.year==="2025"?"selected":""}>2025</option>
              <option value="2024" ${f.year==="2024"?"selected":""}>2024</option>
            </select>
            <select class="sel" onchange="STATE.islemler.type=this.value;render()">
              <option value="ALL">Tüm İşlemler</option>
              ${types.map(t => `<option value="${esc(t)}" ${f.type===t?"selected":""}>${esc(t)}</option>`).join("")}
            </select>
            <input class="inp" type="search" placeholder="Ürün, çeşit, ilaç veya not ara…" value="${esc(f.q)}"
              oninput="STATE.islemler.q=this.value;renderPreserveSearch(this.selectionStart)" id="opsSearchInput" style="flex:1;min-width:190px;" />
          </div>

          <div class="tbl-wrap">
            <table>
              <thead>
                <tr><th>Tarih</th><th>Alan</th><th>İşlem</th><th>Ürün &amp; Çeşit</th><th>Doz / Miktar</th><th>Açıklama</th></tr>
              </thead>
              <tbody>
                ${filtered.length ? filtered.map(o => {
                  const clr = OP_COLORS[o.islem_tipi] || "var(--muted)";
                  return `<tr>
                    <td style="white-space:nowrap;font-variant-numeric:tabular-nums;"><strong>${esc(o.tarih)}</strong></td>
                    <td style="white-space:nowrap;"><a href="#alan/${esc(o.alan_kodu)}"><strong>${esc(o.alan_kodu)}</strong></a></td>
                    <td style="white-space:nowrap;"><span class="badge" style="color:${clr};border-color:${clr}55;background:${clr}1a;">${esc(o.islem_tipi)}</span></td>
                    <td><strong>${esc(o.urun)}</strong>${o.cesit && o.cesit !== "—" ? `<div style="font-size:11px;color:var(--muted);">${esc(o.cesit)}</div>` : ""}</td>
                    <td>${esc(o.doz_miktar)}</td>
                    <td>${esc(o.aciklama)}</td>
                  </tr>`;
                }).join("") : `<tr><td colspan="6" style="text-align:center;color:var(--muted);padding:24px;">Filtreye uygun işlem bulunamadı.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    function renderPreserveSearch(pos) {
      render();
      const inp = document.getElementById("opsSearchInput");
      if (inp) { inp.focus(); try { inp.setSelectionRange(pos, pos); } catch (e) {} }
    }

    async function syncFromGoogleSheet() {
      const msg = document.getElementById("sheetSyncMsg");
      if (!SITE.sheet_id) return;
      if (msg) msg.textContent = "E-Tablo kontrol ediliyor…";
      const url = `https://docs.google.com/spreadsheets/d/${SITE.sheet_id}/export?format=csv`;
      try {
        const res = await fetch(url);
        if (!res.ok) throw new Error("HTTP " + res.status);
        const text = await res.text();
        if (text.trim().startsWith("<")) throw new Error("E-Tablo paylaşım ayarı kapalı (HTML döndü)");
        const parsed = parseCsv(text);
        if (parsed.length < 2) throw new Error("Geçerli satır okunamadı");
        const hdr = parsed[0].map(h => h.trim().replace(/^\ufeff/, ""));
        const idx = col => hdr.indexOf(col);
        const ops = [];
        for (let i = 1; i < parsed.length; i++) {
          const r = parsed[i];
          const t = (r[idx("tarih")] || "").trim();
          const a = (r[idx("alan_kodu")] || "").trim().toUpperCase();
          if (!t || !a) continue;
          ops.push({
            tarih: t,
            alan_kodu: a,
            islem_tipi: (r[idx("islem_tipi")] || "Diğer").trim(),
            urun: (r[idx("urun")] || "—").trim(),
            cesit: (r[idx("cesit")] || "—").trim(),
            doz_miktar: (r[idx("doz_miktar")] || "—").trim(),
            aciklama: (r[idx("aciklama")] || "").trim(),
            yil: (r[idx("yil")] || t.slice(0, 4)).trim(),
            kaynak: (r[idx("kaynak")] || "Google E-Tablo").trim(),
          });
        }
        ops.sort((x, y) => y.tarih.localeCompare(x.tarih));
        SITE.operations = ops;
        render();
        const m2 = document.getElementById("sheetSyncMsg");
        if (m2) m2.textContent = `✓ Google E-Tablodan ${ops.length} işlem canlı yüklendi.`;
      } catch (e) {
        if (msg) {
          msg.innerHTML = `<span style="color:var(--warn);">Canlı çekim için E-Tabloyu &ldquo;Bağlantıya sahip olan herkes görüntüleyebilir&rdquo; yapabilir veya Haftalık / Colab güncellemesini kullanabilirsiniz.</span>`;
        }
      }
    }

    function parseCsv(text) {
      const rows = [];
      let row = [], cell = "", inQ = false;
      for (let i = 0; i < text.length; i++) {
        const ch = text[i], nx = text[i + 1];
        if (inQ) {
          if (ch === '"' && nx === '"') { cell += '"'; i++; }
          else if (ch === '"') inQ = false;
          else cell += ch;
        } else {
          if (ch === '"') inQ = true;
          else if (ch === ",") { row.push(cell); cell = ""; }
          else if (ch === "\n" || ch === "\r") {
            if (ch === "\r" && nx === "\n") i++;
            row.push(cell);
            if (row.some(c => c.length)) rows.push(row);
            row = []; cell = "";
          } else cell += ch;
        }
      }
      if (cell.length || row.length) { row.push(cell); rows.push(row); }
      return rows;
    }

    function renderArea(code) {
      const area = SITE.areas_master.areas.find(a => a.code === code) || SITE.areas_master.areas[0];
      const ts = SITE.timeseries[area.code];
      const latest = ts?.latest || {};
      const hom = (SITE.homogeneity_summary || []).find(h => h.parcel_code === area.code);
      const areaOps = SITE.operations.filter(o => o.alan_kodu === area.code || (area.code === "P4" && o.alan_kodu === "YAPAY_MERA"));
      const photos = filterAvailablePhotos(area.photos || []);
      const cover = resolveImg(area.cover_photo) || (photos.length ? resolveImg(photos[0]) : "");
      const chem = area.soil_chemical || {};
      const phys = area.soil_physical || [];
      const chartState = STATE.areaCharts[area.code] || (STATE.areaCharts[area.code] = { metric: "ndvi", year: "all" });

      return `
        <div class="area-hero">
          <div>
            <div class="eyebrow">${esc(area.type)}</div>
            <h1 class="page-title">${esc(area.short_label)} — ${esc(area.name)}</h1>
            <p style="color:var(--muted);margin:0 0 8px;">${esc(area.current_status)}</p>
            <div class="chip-row">
              <span class="chip">${esc(area.area_text)}</span>
              ${area.has_satellite && latest.ndvi !== undefined ? `<span class="chip chip-green">Son NDVI (${SITE.meta.latest_s2_date}): ${fmtNum(latest.ndvi,3)}</span>` : ""}
              ${area.has_satellite && latest.ndmi !== undefined ? `<span class="chip">NDMI: ${fmtNum(latest.ndmi,3)}</span>` : ""}
              ${hom ? `<span class="chip chip-sand">Homojenlik: %${fmtNum(hom.homogeneity_score_pct,1)}</span>` : ""}
              ${chem.analiz_yili ? `<span class="chip">Toprak Analizi: ${esc(chem.analiz_yili)}</span>` : ""}
            </div>
          </div>
          ${cover ? `<img src="${cover}" alt="${esc(area.name)}" onclick='openLightbox(${JSON.stringify(photos)}, 0)' />` :
            `<div style="height:180px;border-radius:12px;border:1px dashed var(--line);display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:13px;">Bu alan için saha fotoğrafı eklenmemiş</div>`}
        </div>

        <div class="card">
          <div class="card-header"><h2 class="card-title">Alan Kartı &amp; Genel Bilgiler</h2></div>
          <div class="info-grid">
            <div class="info-box"><div class="info-k">Alan Adı</div><div class="info-v">${esc(area.name)}</div></div>
            <div class="info-box"><div class="info-k">Alan Tipi</div><div class="info-v">${esc(area.type)}</div></div>
            <div class="info-box"><div class="info-k">Alan Büyüklüğü</div><div class="info-v">${esc(area.area_text)}</div></div>
            <div class="info-box wide"><div class="info-k">Güncel Durum</div><div class="info-v">${esc(area.current_status)}</div></div>
            <div class="info-box"><div class="info-k">Notlar</div><div class="info-v">${esc(area.notes)}</div></div>
          </div>
        </div>

        ${area.has_satellite && ts ? `
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Uydu Gelişim Eğrisi &amp; Homojenlik (${esc(area.code)})</h2>
            <div class="ctrl-bar" style="margin-bottom:0;">
              <button class="btn-sm btn-accent" onclick="STATE.uydu.focusCode='${area.code}';goHash('uydu')">10 m Haritada Gör →</button>
              <button class="btn-sm" onclick="STATE.homog.focusCode='${area.code}';goHash('homojenlik')">Homojenlik Zonları →</button>
            </div>
          </div>
          <div class="ctrl-bar">
            <div class="seg">
              ${[["ndvi","NDVI"],["ndre","NDRE"],["ndmi","NDMI"],["bsi","BSI"]].map(([m,l]) =>
                `<button class="${chartState.metric===m?"active":""}" onclick="STATE.areaCharts['${area.code}'].metric='${m}';render()">${l}</button>`
              ).join("")}
            </div>
            <div class="seg">
              ${[["all","2024–2026"],["2026","2026"],["2025","2025"],["2024","2024"]].map(([y,l]) =>
                `<button class="${chartState.year===y?"active":""}" onclick="STATE.areaCharts['${area.code}'].year='${y}';render()">${l}</button>`
              ).join("")}
            </div>
          </div>
          <div class="canvas-box">
            <canvas id="areaTsCanvas" width="840" height="320"></canvas>
          </div>
          ${hom ? `<div style="margin-top:12px;">
            <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:5px;">
              <span><strong>Çok Yıllık Piksel Stabilitesi</strong> (${hom.n_pixels} piksel · ${hom.n_years} yıl · CV %${hom.spatial_cv_pct})</span>
              <span style="color:var(--green-strong);">Dengeli %${hom.homogeneity_score_pct} · Güçlü %${hom.strong_pct} · Zayıf %${hom.weak_pct} · Değişken %${hom.unstable_pct}</span>
            </div>
            <div class="stack-bar">
              <div style="width:${hom.homogeneity_score_pct}%;background:rgb(72,187,120);"></div>
              <div style="width:${hom.strong_pct}%;background:rgb(49,130,206);"></div>
              <div style="width:${hom.weak_pct}%;background:rgb(229,138,60);"></div>
              <div style="width:${hom.unstable_pct}%;background:rgb(229,85,85);"></div>
            </div>
          </div>` : ""}
        </div>` : area.code === "KESAN" ? `
        <div class="card" style="background:var(--panel-2);">
          <div class="eyebrow">Uydu Entegrasyonu — 2. Aşama Planlı</div>
          <p style="margin:0;color:var(--muted);">Keşan / Orhaniye 270 da üretim alanı için tüm üretim kayıtları, toprak analizleri ve saha fotoğrafları entegre edilmiştir. Sentinel-2 poligon katmanı isteğiniz üzerine 2. aşamada eklenecektir.</p>
        </div>` : ""}

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Son İşlemler &amp; Saha Kayıtları (${areaOps.length})</h2>
            <button class="btn-sm" onclick="STATE.islemler.area='${area.code}';goHash('islemler')">İşlem Günlüğünde Aç →</button>
          </div>
          ${areaOps.length ? `<div class="tbl-wrap">
            <table style="min-width:560px;">
              <thead><tr><th>Tarih</th><th>İşlem</th><th>Ürün / Çeşit</th><th>Doz / Miktar</th><th>Açıklama</th></tr></thead>
              <tbody>
                ${areaOps.slice(0, 12).map(o => `<tr>
                  <td style="white-space:nowrap;"><strong>${esc(o.tarih)}</strong></td>
                  <td><span class="badge">${esc(o.islem_tipi)}</span></td>
                  <td>${esc(o.urun)}${o.cesit && o.cesit !== "—" ? " (" + esc(o.cesit) + ")" : ""}</td>
                  <td>${esc(o.doz_miktar)}</td>
                  <td>${esc(o.aciklama)}</td>
                </tr>`).join("")}
              </tbody>
            </table>
          </div>` : `<p style="color:var(--muted);margin:0;">Bu alan için tarihli işlem kaydı henüz eklenmemiş.</p>`}
        </div>

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">2024–2026 Üretim / Faaliyet Özeti</h2>
            <span class="card-note">${(area.production_history || []).length} sezon kaydı</span>
          </div>
          ${(area.production_history || []).length ? `<div class="tbl-wrap">
            <table>
              <thead>
                <tr><th>Yıl</th><th>Ürünler</th><th>Çeşitler</th><th>Alan</th><th>Ekim / Dikim</th><th>Gübreleme</th><th>İlaçlama</th><th>Hasat / Verim</th><th>Not</th></tr>
              </thead>
              <tbody>
                ${area.production_history.map(r => `<tr>
                  <td><strong>${esc(r.yil)}</strong></td>
                  <td><strong>${esc(r.urunler)}</strong></td>
                  <td>${esc(r.cesitler)}</td>
                  <td>${esc(r.alan_kaydi)}</td>
                  <td>${esc(r.ekim_dikim)}</td>
                  <td>${esc(r.gubreleme)}</td>
                  <td>${esc(r.ilaclama)}</td>
                  <td>${esc(r.hasat_verim)}</td>
                  <td>${esc(r.genel_not)}</td>
                </tr>`).join("")}
              </tbody>
            </table>
          </div>` : `<p style="color:var(--muted);margin:0;">Bu alan için üretim veya faaliyet kaydı bulunmuyor.</p>`}
        </div>

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Toprak Analizi Özeti (Kimyasal)</h2>
            ${chem.analiz_yili ? `<span class="chip">Analiz Yılı: ${esc(chem.analiz_yili)} · Numune: ${esc(chem.numune_sayisi)}</span>` : ""}
          </div>
          ${chem.analiz_yili ? `
          <div class="grid-3" style="margin-bottom:10px;">
            <div class="info-box"><div class="info-k">pH</div><div class="info-v"><strong>${fmtNum(chem.pH,2)}</strong> · ${esc(chem.pH_yorum)}</div></div>
            <div class="info-box"><div class="info-k">EC (Tuzluluk)</div><div class="info-v"><strong>${fmtNum(chem.EC_dS_m,2)} dS/m</strong> · ${esc(chem.EC_yorum)}</div></div>
            <div class="info-box"><div class="info-k">Kireç</div><div class="info-v"><strong>%${fmtNum(chem.kirec_yuzde,2)}</strong> ${chem.kirec_yorum ? "· " + esc(chem.kirec_yorum) : ""}</div></div>
            <div class="info-box"><div class="info-k">Organik Madde</div><div class="info-v"><strong>%${fmtNum(chem.OM_yuzde,2)}</strong> · ${esc(chem.OM_yorum)}</div></div>
            <div class="info-box"><div class="info-k">Fosfor (P₂O₅)</div><div class="info-v"><strong>${fmtNum(chem.P2O5,2)} kg/da</strong> · ${esc(chem.P_yorum)}</div></div>
            <div class="info-box"><div class="info-k">Potasyum (K₂O)</div><div class="info-v"><strong>${fmtNum(chem.K2O,2)} kg/da</strong> · ${esc(chem.K_yorum)}</div></div>
          </div>
          <div style="font-size:12px;color:var(--muted);">${esc(chem.ozet)}</div>`
          : `<p style="color:var(--muted);margin:0;">Bu alan için toprak kimyasal analiz bilgisi girilmemiştir.</p>`}
        </div>

        ${phys.length ? `<div class="card">
          <div class="card-header">
            <h2 class="card-title">Ek Fiziksel Analiz — Toprak Bünyesi &amp; Nem Sabiteleri</h2>
            <span class="card-note">0–90 cm derinlik profili</span>
          </div>
          <div class="tbl-wrap">
            <table style="min-width:600px;">
              <thead><tr><th>Lab No</th><th>Derinlik (cm)</th><th>Kil %</th><th>Silt %</th><th>Kum %</th><th>Bünye Dağılımı</th><th>Bünye Sınıfı</th><th>Tarla Kap. %</th><th>Solma Nok. %</th></tr></thead>
              <tbody>
                ${phys.map(p => `<tr>
                  <td>${esc(p.lab_no)}</td>
                  <td><strong>${esc(p.derinlik_cm)}</strong></td>
                  <td>${fmtNum(p.kil_pct,2)}</td>
                  <td>${fmtNum(p.silt_pct,2)}</td>
                  <td>${fmtNum(p.kum_pct,2)}</td>
                  <td style="min-width:130px;">
                    <div class="stack-bar" title="Kil ${p.kil_pct}% / Silt ${p.silt_pct}% / Kum ${p.kum_pct}%">
                      <div style="width:${p.kil_pct}%;background:#c97b5d;"></div>
                      <div style="width:${p.silt_pct}%;background:#cfb786;"></div>
                      <div style="width:${p.kum_pct}%;background:#87a878;"></div>
                    </div>
                  </td>
                  <td><strong>${esc(p.bunye_sinifi)}</strong></td>
                  <td>${fmtNum(p.tarla_kapasitesi_pct,2)}</td>
                  <td>${fmtNum(p.solma_noktasi_pct,2)}</td>
                </tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>` : ""}

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Saha Fotoğrafları (${photos.length})</h2>
            ${IS_OFFLINE ? `<span class="card-note">Çevrimdışı tek-dosya sürümünde kapak görseli gömülüdür; tam galeri web sürümündedir</span>` : ""}
          </div>
          ${photos.length ? `<div class="gallery-grid">
            ${photos.map((p, i) => `<div class="gal-item" onclick='openLightbox(${JSON.stringify(photos)}, ${i})'><img src="${resolveImg(p)}" alt="${esc(area.name)} fotoğraf ${i+1}" /></div>`).join("")}
          </div>` : `<p style="color:var(--muted);margin:0;">Bu alan için fotoğraf bulunmuyor.</p>`}
        </div>
      `;
    }

    function drawMap() {
      const canvas = document.getElementById("mapCanvas");
      if (!canvas || !GRID) return;
      const tv = themeVars();
      const ctx = canvas.getContext("2d");
      const g = GRID.grid;
      const snap = GRID.snapshots_2026[STATE.uydu.snapIdx] || GRID.snapshots_2026[GRID.snapshots_2026.length - 1];
      const metric = STATE.uydu.metric;
      const focus = STATE.uydu.focusCode;

      const pad = 16;
      const scale = Math.min((canvas.width - 2 * pad) / g.width, (canvas.height - 2 * pad) / g.height);
      const ox = (canvas.width - g.width * scale) / 2;
      const oy = (canvas.height - g.height * scale) / 2;

      ctx.fillStyle = tv.panel2;
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      const drawOverlayAndPolys = () => {
        if (metric !== "rgb") {
          const rows = decodeB64Bytes(g.agri_r);
          const cols = decodeB64Bytes(g.agri_c);
          const pids = decodeB64Bytes(g.agri_pid);
          const vals = decodeB64Bytes(snap[metric]);
          const focusPoly = GRID.polygons.find(p => p.code === focus);
          const focusPid = focusPoly ? focusPoly.parcel_id : 0;

          for (let i = 0; i < vals.length; i++) {
            const v = vals[i];
            if (v === 0) continue;
            const [r, gr, b] = colorRamp(metric, (v - 1) / 254);
            const alpha = (focus === "ALL" || pids[i] === focusPid) ? 0.92 : 0.25;
            ctx.fillStyle = `rgba(${r},${gr},${b},${alpha})`;
            ctx.fillRect(ox + cols[i] * scale, oy + rows[i] * scale, Math.ceil(scale), Math.ceil(scale));
          }
        }

        // Parcel & landmark polygons
        GRID.polygons.forEach(p => {
          const pts = p.px_poly;
          ctx.beginPath();
          pts.forEach(([x, y], idx) => idx === 0 ? ctx.moveTo(ox + x * scale, oy + y * scale) : ctx.lineTo(ox + x * scale, oy + y * scale));
          ctx.closePath();
          if (p.is_crop) {
            const isSel = (p.code === focus);
            ctx.strokeStyle = isSel ? "#ffffff" : "rgba(243,246,242,0.78)";
            ctx.lineWidth = isSel ? 2.8 : 1.4;
            ctx.stroke();
          } else {
            ctx.strokeStyle = "rgba(170,180,172,0.45)";
            ctx.setLineDash([4, 3]);
            ctx.lineWidth = 1;
            ctx.stroke();
            ctx.setLineDash([]);
          }
          if (STATE.uydu.showLabels) {
            const [cx, cy] = p.centroid_px;
            ctx.font = p.is_crop ? "bold 12px Inter, sans-serif" : "11px Inter, sans-serif";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            const px = ox + cx * scale, py = oy + cy * scale;
            const lbl = p.is_crop ? p.code : p.name;
            ctx.fillStyle = "rgba(9,17,13,0.72)";
            const tw = ctx.measureText(lbl).width + 8;
            ctx.fillRect(px - tw / 2, py - 9, tw, 18);
            ctx.fillStyle = p.is_crop ? "#f3f6f2" : "#aab4ac";
            ctx.fillText(lbl, px, py);
          }
        });
      };

      if (STATE.uydu.showRgb || metric === "rgb") {
        const rgbKey = (snap.date >= "2026-06-01" && snap.date <= "2026-08-31") ? "summer" : "latest";
        const b64 = (GRID.rgb_backdrops[rgbKey] || GRID.rgb_backdrops.latest).b64;
        const img = new Image();
        img.onload = () => {
          ctx.fillStyle = tv.panel2;
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(img, ox, oy, g.width * scale, g.height * scale);
          drawOverlayAndPolys();
        };
        img.src = "data:image/jpeg;base64," + b64;
      } else {
        drawOverlayAndPolys();
      }

      const leg = document.getElementById("mapLegend");
      if (leg) {
        const [mn, mx] = metricRange(metric);
        leg.innerHTML = metric === "rgb"
          ? `<span>Gerçek Renkli Sentinel-2 RGB Uydu Altlığı</span><span>10 m çözünürlük</span>`
          : `<span>Düşük (${mn})</span><span style="flex:1;height:9px;margin:0 10px;border-radius:999px;background:linear-gradient(90deg,rgb(${colorRamp(metric,0).join(",")}),rgb(${colorRamp(metric,0.45).join(",")}),rgb(${colorRamp(metric,1).join(",")}));"></span><span>Yüksek (${mx})</span>`;
      }

      canvas.onmousemove = ev => handleMapHover(ev, canvas, ox, oy, scale, snap, metric);
      canvas.onmouseleave = () => { document.getElementById("mapTooltip").style.display = "none"; };
      canvas.onclick = ev => {
        const hit = hitParcel(ev, canvas, ox, oy, scale);
        if (hit && hit.is_crop) {
          STATE.uydu.focusCode = (STATE.uydu.focusCode === hit.code) ? "ALL" : hit.code;
          render();
        }
      };
    }

    function hitParcel(ev, canvas, ox, oy, scale) {
      if (!GRID) return null;
      const rect = canvas.getBoundingClientRect();
      const gx = ((ev.clientX - rect.left) * (canvas.width / rect.width) - ox) / scale;
      const gy = ((ev.clientY - rect.top) * (canvas.height / rect.height) - oy) / scale;
      for (const p of GRID.polygons) {
        if (!p.is_crop) continue;
        if (pointInPoly(gx, gy, p.px_poly)) return { ...p, gx: Math.floor(gx), gy: Math.floor(gy) };
      }
      return null;
    }

    function pointInPoly(x, y, poly) {
      let inside = false;
      for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
        const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
        if (((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi)) inside = !inside;
      }
      return inside;
    }

    function handleMapHover(ev, canvas, ox, oy, scale, snap, metric) {
      const tip = document.getElementById("mapTooltip");
      const hit = hitParcel(ev, canvas, ox, oy, scale);
      if (!hit) { tip.style.display = "none"; return; }
      const g = GRID.grid;
      const rows = decodeB64Bytes(g.agri_r), cols = decodeB64Bytes(g.agri_c);
      let pxIdx = -1;
      for (let i = 0; i < rows.length; i++) {
        if (rows[i] === hit.gy && cols[i] === hit.gx) { pxIdx = i; break; }
      }
      let extra = "";
      if (pxIdx >= 0 && metric !== "rgb") {
        const u8 = decodeB64Bytes(snap[metric])[pxIdx];
        if (u8 > 0) {
          const [mn, mx] = metricRange(metric);
          const val = mn + ((u8 - 1) / 254) * (mx - mn);
          extra = `<br/>Piksel ${metric.toUpperCase()}: <strong>${val.toFixed(3)}</strong>`;
        }
      }
      const pMean = SITE.timeseries[hit.code]?.latest?.[metric === "rgb" ? "ndvi" : metric];
      tip.innerHTML = `<strong>${hit.code} — ${esc(hit.name)}</strong> (${hit.area_da} da)<br/>Son Ortalama: <strong>${pMean !== undefined ? Number(pMean).toFixed(3) : "—"}</strong>${extra}`;
      tip.style.left = (ev.clientX + 14) + "px";
      tip.style.top = (ev.clientY + 14) + "px";
      tip.style.display = "block";
    }

    function drawHomog() {
      const canvas = document.getElementById("homogCanvas");
      if (!canvas || !GRID) return;
      const tv = themeVars();
      const ctx = canvas.getContext("2d");
      const g = GRID.grid;
      const pad = 16;
      const scale = Math.min((canvas.width - 2 * pad) / g.width, (canvas.height - 2 * pad) / g.height);
      const ox = (canvas.width - g.width * scale) / 2;
      const oy = (canvas.height - g.height * scale) / 2;

      ctx.fillStyle = tv.panel2;
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      const rows = decodeB64Bytes(g.agri_r);
      const cols = decodeB64Bytes(g.agri_c);
      const pids = decodeB64Bytes(g.agri_pid);
      const zones = decodeB64Bytes(GRID.homogeneity_layers.zone_class);
      const focusPoly = GRID.polygons.find(p => p.code === STATE.homog.focusCode);
      const focusPid = focusPoly ? focusPoly.parcel_id : 0;

      for (let i = 0; i < zones.length; i++) {
        const z = ZONE_META[zones[i]] || ZONE_META[4];
        const alpha = (STATE.homog.focusCode === "ALL" || pids[i] === focusPid) ? 0.92 : 0.22;
        ctx.fillStyle = `rgba(${z.color[0]},${z.color[1]},${z.color[2]},${alpha})`;
        ctx.fillRect(ox + cols[i] * scale, oy + rows[i] * scale, Math.ceil(scale), Math.ceil(scale));
      }

      GRID.polygons.forEach(p => {
        ctx.beginPath();
        p.px_poly.forEach(([x, y], idx) => idx === 0 ? ctx.moveTo(ox + x * scale, oy + y * scale) : ctx.lineTo(ox + x * scale, oy + y * scale));
        ctx.closePath();
        ctx.strokeStyle = p.is_crop ? (p.code === STATE.homog.focusCode ? "#ffffff" : "rgba(243,246,242,0.8)") : "rgba(170,180,172,0.35)";
        ctx.lineWidth = (p.code === STATE.homog.focusCode) ? 2.6 : 1.2;
        ctx.stroke();
        if (p.is_crop) {
          const [cx, cy] = p.centroid_px;
          ctx.font = "bold 12px Inter, sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillStyle = "#f3f6f2";
          ctx.fillText(p.code, ox + cx * scale, oy + cy * scale);
        }
      });
    }

    function drawTsChart(canvasId, code, metric, yearSel) {
      const canvas = document.getElementById(canvasId);
      if (!canvas || !SITE) return;
      const ts = SITE.timeseries[code] || SITE.timeseries["ALL"];
      if (!ts) return;
      const tv = themeVars();
      const ctx = canvas.getContext("2d");
      const W = canvas.width, H = canvas.height;
      ctx.fillStyle = tv.panel2;
      ctx.fillRect(0, 0, W, H);

      const pad = { l: 46, r: 16, t: 24, b: 30 };
      const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
      const [ymin, ymax] = metricRange(metric === "rgb" ? "ndvi" : metric);
      const mKey = metric === "rgb" ? "ndvi" : metric;
      const xOfDoy = d => pad.l + ((d - 1) / 365) * pw;
      const yOfVal = v => pad.t + (1 - Math.max(0, Math.min(1, (v - ymin) / (ymax - ymin)))) * ph;

      // Grid
      ctx.strokeStyle = tv.line;
      ctx.lineWidth = 1;
      for (let i = 0; i <= 4; i++) {
        const v = ymin + (i / 4) * (ymax - ymin);
        const y = yOfVal(v);
        ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W - pad.r, y); ctx.stroke();
        ctx.fillStyle = tv.muted; ctx.font = "11px Inter, sans-serif"; ctx.textAlign = "right";
        ctx.fillText(v.toFixed(1), pad.l - 6, y + 4);
      }

      const mNames = ["Oca","Şub","Mar","Nis","May","Haz","Tem","Ağu","Eyl","Eki","Kas","Ara"];
      mNames.forEach((m, i) => {
        const x = xOfDoy(i * 30.4 + 1);
        ctx.fillStyle = tv.muted; ctx.font = "11px Inter, sans-serif"; ctx.textAlign = "left";
        ctx.fillText(m, x + 2, H - 9);
      });

      // 2021-2023 historical envelope
      const env = (ts.env_21_23 && ts.env_21_23[mKey]) || [];
      if (env.length > 2) {
        ctx.beginPath();
        env.forEach(([doy, mn, mean, mx], i) => i === 0 ? ctx.moveTo(xOfDoy(doy), yOfVal(mx)) : ctx.lineTo(xOfDoy(doy), yOfVal(mx)));
        for (let i = env.length - 1; i >= 0; i--) ctx.lineTo(xOfDoy(env[i][0]), yOfVal(env[i][1]));
        ctx.closePath();
        ctx.fillStyle = "rgba(164, 186, 170, 0.14)";
        ctx.fill();
      }

      // Operation markers from tarimsal_islemler (for specific parcel or filtered)
      const ops = (code === "ALL") ? [] : SITE.operations.filter(o => o.alan_kodu === code && (yearSel === "all" || o.yil === yearSel));
      ops.forEach(op => {
        const dt = new Date(op.tarih + "T00:00:00");
        if (Number.isNaN(dt.getTime())) return;
        const start = new Date(dt.getFullYear(), 0, 0);
        const doy = Math.floor((dt - start) / 86400000);
        const x = xOfDoy(doy);
        ctx.save();
        ctx.strokeStyle = OP_COLORS[op.islem_tipi] || tv.sand;
        ctx.setLineDash([4, 3]);
        ctx.lineWidth = 1.3;
        ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t + ph); ctx.stroke();
        ctx.restore();
      });

      const yrStyles = {
        "2024": { color: tv.sand, lw: 1.8 },
        "2025": { color: tv.info, lw: 2.0 },
        "2026": { color: tv.greenStrong, lw: 2.8 },
      };
      ["2024","2025","2026"].forEach(y => {
        if (yearSel !== "all" && yearSel !== y) return;
        const pts = (ts.years && ts.years[y]) || [];
        if (!pts.length) return;
        ctx.strokeStyle = yrStyles[y].color;
        ctx.lineWidth = yrStyles[y].lw;
        ctx.beginPath();
        pts.forEach((pt, idx) => {
          const x = xOfDoy(pt.doy), yv = yOfVal(pt[mKey]);
          idx === 0 ? ctx.moveTo(x, yv) : ctx.lineTo(x, yv);
        });
        ctx.stroke();
      });
    }

    function drawWeather() {
      const canvas = document.getElementById("weatherCanvas");
      if (!canvas || !SITE) return;
      const rows = SITE.weather.monthly[STATE.hava.year] || [];
      const tv = themeVars();
      const ctx = canvas.getContext("2d");
      const W = canvas.width, H = canvas.height;
      ctx.fillStyle = tv.panel2;
      ctx.fillRect(0, 0, W, H);
      const pad = { l: 42, r: 16, t: 24, b: 28 };
      const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
      const maxV = Math.max(160, ...rows.map(r => Math.max(r.precip, r.et0))) * 1.08;
      const mNames = ["O","Ş","M","N","M","H","T","A","E","E","K","A"];

      ctx.strokeStyle = tv.line;
      for (let i = 0; i <= 4; i++) {
        const y = pad.t + (i / 4) * ph;
        ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W - pad.r, y); ctx.stroke();
        ctx.fillStyle = tv.muted; ctx.font = "11px Inter, sans-serif"; ctx.textAlign = "right";
        ctx.fillText(Math.round(maxV * (1 - i / 4)), pad.l - 6, y + 4);
      }
      const bw = pw / 12;
      rows.forEach((r, idx) => {
        const x0 = pad.l + idx * bw;
        const hp = (r.precip / maxV) * ph;
        const he = (r.et0 / maxV) * ph;
        ctx.fillStyle = tv.info;
        ctx.fillRect(x0 + bw * 0.16, pad.t + ph - hp, bw * 0.3, hp);
        ctx.fillStyle = tv.sand;
        ctx.fillRect(x0 + bw * 0.52, pad.t + ph - he, bw * 0.3, he);
        ctx.fillStyle = tv.muted; ctx.textAlign = "center"; ctx.font = "11px Inter, sans-serif";
        ctx.fillText(mNames[idx], x0 + bw / 2, H - 8);
      });
      ctx.textAlign = "left";
      ctx.fillStyle = tv.info; ctx.fillText("■ Yağış (mm)", pad.l + 4, 15);
      ctx.fillStyle = tv.sand; ctx.fillText("■ ET₀ (mm)", pad.l + 94, 15);
    }

    function redrawVisibleCanvases() {
      if (STATE.route === "uydu") {
        drawMap();
        drawTsChart("tsCanvas", STATE.uydu.focusCode, STATE.uydu.metric, STATE.uydu.chartYear);
      } else if (STATE.route === "homojenlik") {
        drawHomog();
      } else if (STATE.route === "hava") {
        drawWeather();
      } else if (STATE.route === "alan") {
        const cs = STATE.areaCharts[STATE.areaCode] || { metric: "ndvi", year: "all" };
        drawTsChart("areaTsCanvas", STATE.areaCode, cs.metric, cs.year);
      }
    }

    function render() {
      if (!SITE) return;
      renderSidebar();
      const main = document.getElementById("appMain");
      let html = "";
      if (STATE.route === "ana-sayfa") html = renderHome();
      else if (STATE.route === "uydu") html = renderUydu();
      else if (STATE.route === "homojenlik") html = renderHomojenlik();
      else if (STATE.route === "hava") html = renderHava();
      else if (STATE.route === "islemler") html = renderIslemler();
      else if (STATE.route === "alan") html = renderArea(STATE.areaCode);

      html += `<footer class="site-footer">
        <span>ATSTMAEM Birleşik Üretim, İşletme &amp; Uzaktan Algılama Paneli · Üretilme: ${esc(SITE.generated_at)}</span>
        <span>${IS_OFFLINE ? "Çevrimdışı Tek-Dosya Sürümü" : "Web Sürümü (noindex)"} · ${SITE.areas_master.areas.length} Aktif Alan</span>
      </footer>`;

      main.innerHTML = html;
      requestAnimationFrame(redrawVisibleCanvases);
    }

    async function boot() {
      try {
        const saved = localStorage.getItem("atstmaem_theme");
        if (saved === "light" || saved === "dark") document.documentElement.setAttribute("data-theme", saved);
      } catch (e) {}

      document.getElementById("menuToggle").onclick = openMobileMenu;
      document.getElementById("sidebarBackdrop").onclick = closeMobileMenu;
      document.getElementById("themeToggle").onclick = toggleTheme;
      window.addEventListener("hashchange", () => { parseHash(); render(); window.scrollTo(0, 0); });
      document.addEventListener("keydown", ev => {
        if (!document.getElementById("lightbox").classList.contains("open")) return;
        if (ev.key === "Escape") closeLightbox();
        else if (ev.key === "ArrowLeft") stepLightbox(-1);
        else if (ev.key === "ArrowRight") stepLightbox(1);
      });

      if (IS_OFFLINE) {
        SITE = window.__INLINE_SITE_DATA__;
        GRID = window.__INLINE_REMOTE_GRID__;
        parseHash();
        render();
      } else {
        const siteRes = await fetch("data/site_data.json");
        SITE = await siteRes.json();
        parseHash();
        render();
        const gridRes = await fetch("data/remote_grid.json");
        GRID = await gridRes.json();
        render();
      }
    }

    boot();
  </script>
</body>
</html>
"""


def _safe_script_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def build_all(base_dir: Path, dashboard_data: dict, sheet_id: str = DEFAULT_SHEET_ID) -> dict:
    data_dir = base_dir / "data"
    docs_dir = base_dir / "docs"
    docs_data = docs_dir / "data"
    docs_dl = docs_dir / "downloads"
    docs_data.mkdir(parents=True, exist_ok=True)
    docs_dl.mkdir(parents=True, exist_ok=True)

    areas_master = json.loads((data_dir / "areas_master.json").read_text(encoding="utf-8"))
    operations = load_operations(data_dir)
    cover_thumbs_path = data_dir / "cover_thumbs.json"
    cover_thumbs = json.loads(cover_thumbs_path.read_text(encoding="utf-8")) if cover_thumbs_path.exists() else {}

    site_data = {
        "generated_at": dashboard_data["generated_at"],
        "sheet_id": sheet_id,
        "sheet_url": f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit",
        "meta": dashboard_data["meta"],
        "areas_master": areas_master,
        "operations": operations,
        "timeseries": dashboard_data["timeseries"],
        "homogeneity_summary": dashboard_data["homogeneity_summary"],
        "weather": dashboard_data["weather"],
    }

    remote_grid = {
        "grid": dashboard_data["grid"],
        "polygons": dashboard_data["polygons"],
        "snapshots_2026": dashboard_data["snapshots_2026"],
        "rgb_backdrops": dashboard_data["rgb_backdrops"],
        "homogeneity_layers": dashboard_data["homogeneity_layers"],
    }

    # 1. Write web artifacts under docs/
    (docs_data / "site_data.json").write_text(json.dumps(site_data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (docs_data / "remote_grid.json").write_text(json.dumps(remote_grid, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (docs_dir / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    for fname in [
        "sentinel2_timeseries.csv",
        "weather_daily_2021_2026.csv",
        "parcel_homogeneity_summary.csv",
        "tarimsal_islemler.csv",
        "parcels.geojson",
    ]:
        src = data_dir / fname
        if src.exists():
            shutil.copy2(src, docs_dl / fname)

    web_boot = "/* Web mode fetches data/site_data.json and data/remote_grid.json */"
    web_html = HTML_SHELL.replace("__INLINE_BOOT__", web_boot)
    docs_index = docs_dir / "index.html"
    docs_index.write_text(web_html, encoding="utf-8")

    # 2. Write self-contained offline HTML
    offline_boot = (
        f"window.__INLINE_SITE_DATA__={_safe_script_json(site_data)};\n"
        f"window.__INLINE_REMOTE_GRID__={_safe_script_json(remote_grid)};\n"
        f"window.__INLINE_THUMBS__={_safe_script_json(cover_thumbs)};"
    )
    offline_html_text = HTML_SHELL.replace("__INLINE_BOOT__", offline_boot)
    offline_path = base_dir / "ATSTMAEM_Dijital_Parsel_Panosu.html"
    offline_path.write_text(offline_html_text, encoding="utf-8")

    print(
        f"[BUILD_SITE] Web docs/index.html ({docs_index.stat().st_size/1024:.1f} KB), "
        f"site_data.json ({(docs_data/'site_data.json').stat().st_size/1024:.1f} KB), "
        f"remote_grid.json ({(docs_data/'remote_grid.json').stat().st_size/1024:.1f} KB), "
        f"Offline HTML ({offline_path.stat().st_size/1024:.1f} KB)"
    )
    return {
        "docs_index": str(docs_index),
        "offline_html": str(offline_path),
        "site_data_kb": round((docs_data / "site_data.json").stat().st_size / 1024, 1),
        "remote_grid_kb": round((docs_data / "remote_grid.json").stat().st_size / 1024, 1),
    }


if __name__ == "__main__":
    bdir = Path(__file__).resolve().parent.parent
    dd = json.loads((bdir / "data" / "dashboard_data.json").read_text(encoding="utf-8"))
    build_all(bdir, dd)
