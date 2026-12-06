#!/usr/bin/env python3
"""Download and optimize all active ATSTMAEM field/site photos from Drive (read-only)."""

from __future__ import annotations

import base64
import io
import json
import shutil
import subprocess
from pathlib import Path
from PIL import Image, ImageOps

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = Path("/tmp/raw_media_sync")
DOCS_MEDIA = BASE_DIR / "docs" / "media"
DATA_DIR = BASE_DIR / "data"

TOP_FOLDER_ID = "1m1KCFglBgLFyDlGmsjU0Cqn_xwbqhYrj"
GENERAL_FOLDER_ID = "1hBgqBUIDmgtsmv_jAY_XQ3Ige8b0xJ_J"

PARCEL_FOLDERS = {
    "P1": ("p1", "1mJJa6halzFXnYFzrxlRt6Qfq3JXLSc4_", "y1_sayfa31_foto01.jpg"),
    "P2": ("p2", "1z8SHjyt4pWVZoVhF8yRaPxRAq7vZgfIo", "y1_sayfa25_foto01.jpg"),
    "P3": ("p3", "1qyRiaKdfBNMT1gvQ0ubIvzbLFdfyQgDa", "10.jpeg"),
    "P4": ("p4", "1dBXpJ13GGRF3P-mnJA71epZezgJO7gFR", "3.jpeg"),
    "P5": ("p5", "1uIvHIvSfLCaoPvt4VXsCDpiDJCFqfUNf", "13.jpeg"),
    "P6": ("p6", "1BOzD9qfKnyfUC7Echz770iQUmDg8dIkg", "22.jpeg"),
    "P7": ("p7", "1JTxqWUqZG37g4-8f31WdJ7a7XKGOsaZc", "31.jpeg"),
    "P8": ("p8", "1vmBGWowGq15k78GSCfr_5rNC1i5WWZLZ", "14.jpeg"),
    "BAG": ("bag", "1SyZHvHl8l2pn8R5Qp2JCttIrXkpHITNt", "bag_sayfa84_foto01.jpg"),
    "KESAN": ("kesan", "1Hun5F7RbkGNtPgUAWSqv9aZkGKCFql7w", "whatsapp image 2026-06-24 at 09.14.24 (1).jpeg"),
    "SERA": ("sera", "1L-zQbXRd39BEBsQf6Zfgxt2ABettTMAt", "y1_sayfa13_foto01.jpg"),
    "LAVANTA": ("lavanta", "14Z30DR1zo29lq1X9MgKQ5uakRdKLnMjb", "54.jpeg"),
    "DEPO": ("depo", "19LBmde3vaEzi0fZgyJ0IylfrtsGr4pja", "y3_sayfa69_foto01.jpg"),
}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def gdrive_ls(folder_id: str) -> list[dict]:
    out = subprocess.check_output(
        ["gdrive", "readonly", "ls", folder_id, "--max", "100", "--json"],
        text=True,
    )
    items = json.loads(out)
    return [
        it for it in items
        if Path(it["name"]).suffix.lower() in IMAGE_EXTS
    ]


def gdrive_download(file_id: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return
    subprocess.run(
        ["gdrive", "readonly", "download", file_id, "--out", str(dest)],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def optimize_jpeg(src: Path, dest: Path, max_dim: int = 1100, quality: int = 78) -> tuple[int, int]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", im.size, (9, 17, 13))
            if im.mode == "P":
                im = im.convert("RGBA")
            if im.mode in ("RGBA", "LA"):
                bg.paste(im, mask=im.split()[-1])
                im = bg
            else:
                im = im.convert("RGB")
        else:
            im = im.convert("RGB")
        im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        im.save(dest, "JPEG", quality=quality, optimize=True, progressive=True)
        return im.size


def make_thumb_data_uri(src: Path, max_dim: int = 480, quality: int = 66) -> str:
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if DOCS_MEDIA.exists():
        shutil.rmtree(DOCS_MEDIA)
    DOCS_MEDIA.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    thumbs: dict[str, str] = {}
    manifest: dict = {"top": {}, "general": [], "areas": {}}
    failures: list[str] = []

    # 1. Top photos
    top_items = gdrive_ls(TOP_FOLDER_ID)
    for it in top_items:
        raw_p = RAW_DIR / "top" / it["name"]
        try:
            gdrive_download(it["id"], raw_p)
            lname = it["name"].lower()
            if "anime" in lname:
                rel = "media/top/alan-haritasi.jpg"
                key = "alan_haritasi"
            elif "drone" in lname:
                rel = "media/top/drone-merkez-2026.jpg"
                key = "drone_merkez"
            else:
                continue
            out_p = BASE_DIR / "docs" / rel
            w, h = optimize_jpeg(raw_p, out_p, max_dim=1440, quality=80)
            thumbs[rel] = make_thumb_data_uri(out_p, max_dim=560, quality=68)
            manifest["top"][key] = rel
            print(f"[TOP] {it['name']} -> {rel} ({w}x{h}, {out_p.stat().st_size//1024} KB)")
        except Exception as exc:
            failures.append(f"top/{it['name']}: {exc}")

    # 2. General photos
    gen_items = sorted(gdrive_ls(GENERAL_FOLDER_ID), key=lambda x: x["name"].lower())
    for idx, it in enumerate(gen_items, 1):
        raw_p = RAW_DIR / "general" / it["name"]
        rel = f"media/general/genel-{idx:02d}.jpg"
        out_p = BASE_DIR / "docs" / rel
        try:
            gdrive_download(it["id"], raw_p)
            w, h = optimize_jpeg(raw_p, out_p, max_dim=1100, quality=78)
            manifest["general"].append(rel)
            if idx <= 3:
                thumbs[rel] = make_thumb_data_uri(out_p, max_dim=400, quality=64)
            print(f"[GENEL] {it['name']} -> {rel} ({w}x{h}, {out_p.stat().st_size//1024} KB)")
        except Exception as exc:
            failures.append(f"general/{it['name']}: {exc}")

    # 3. Parcel photos
    for code, (slug, folder_id, hero_pref) in PARCEL_FOLDERS.items():
        items = sorted(gdrive_ls(folder_id), key=lambda x: (x["name"].lower() != hero_pref.lower(), x["name"].lower()))
        area_list = []
        for idx, it in enumerate(items, 1):
            raw_p = RAW_DIR / slug / it["name"]
            rel = f"media/areas/{slug}/{slug}-{idx:02d}.jpg"
            out_p = BASE_DIR / "docs" / rel
            try:
                gdrive_download(it["id"], raw_p)
                w, h = optimize_jpeg(raw_p, out_p, max_dim=1100, quality=78)
                area_list.append(rel)
                if idx == 1:
                    thumbs[rel] = make_thumb_data_uri(out_p, max_dim=460, quality=66)
                print(f"[{code}] {it['name']} -> {rel} ({w}x{h}, {out_p.stat().st_size//1024} KB)")
            except Exception as exc:
                failures.append(f"{code}/{it['name']}: {exc}")
        manifest["areas"][code] = area_list

    (DATA_DIR / "media_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA_DIR / "cover_thumbs.json").write_text(json.dumps(thumbs, ensure_ascii=False), encoding="utf-8")

    total_bytes = sum(p.stat().st_size for p in DOCS_MEDIA.rglob("*.jpg"))
    total_files = sum(1 for _ in DOCS_MEDIA.rglob("*.jpg"))
    thumb_kb = (DATA_DIR / "cover_thumbs.json").stat().st_size / 1024
    print(f"[DONE] {total_files} JPG files in docs/media/ ({total_bytes / (1024*1024):.2f} MB), cover_thumbs={thumb_kb:.1f} KB, failures={len(failures)}")
    if failures:
        print("FAILURES:", failures)
        if len(failures) > 5:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
