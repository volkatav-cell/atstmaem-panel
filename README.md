# ATSTMAEM · Birleşik Üretim, İşletme & Uzaktan Algılama Bilgi Paneli

Kırklareli Atatürk Toprak Su ve Tarımsal Meteoroloji Araştırma Enstitüsü (ATSTMAEM) için hazırlanmış birleşik karar destek platformu:
- **Merkez Parseller (Uydu Aktif):** `P1`–`P8` + `Bağ Alanı` (`9` parsel · toplam `232,2 da`) — 10 m Sentinel-2 NDVI / NDRE / NDMI / BSI haritaları, 2021–2026 zaman serisi, çok yıllık homojenlik zonları, toprak kimyasal + fiziksel analizleri ve saha galerisi.
- **Özel & Dış Alanlar:** `Keşan / Orhaniye` (`270 da`), `Seralar`, `Lavanta Alanı`, `Yapay Mera`, `Depo / Atölye` — toplam **14 aktif alan kartı** ve **`502,2 da`** aktif üretim sahası *(kaldırılan vişne/kayısı/karışık meyvelik hariç tutulmuştur)*.
- **Meteoroloji & İlaçlama:** Open-Meteo Kırklareli Merkez günlük yağış, sıcaklık, ET₀, su dengesi, GDD ve rüzgâr/yağışa göre 7 günlük ilaçlama uygunluk penceresi.
- **Tarımsal İşlem Günlüğü:** Drive’daki [`Tarimsal_Islemler`](https://docs.google.com/spreadsheets/d/1TZEiH9D1zJgaxuo2BIfmQl3MX8ztYbfOxVfEC-5-zQU/edit) Google E-Tablosu veya prompt üzerinden kolayca güncellenir; tarihler uydu grafiklerinin üzerine işaretlenir.

---

## Klasör Yapısı (`remote/`)

- **`docs/`** — **GitHub Pages** yayın klasörü (`index.html`, `robots.txt` / `noindex`, `data/`, `media/`, `downloads/`).
- **`ATSTMAEM_Dijital_Parsel_Panosu.html`** — Kurum PC’sinde internet veya kurulum gerektirmeden doğrudan tarayıcıda çalışan **tek-dosya çevrimdışı** pano.
- **`Tarimsal_Islemler`** *(Google E-Tablo)* — Yeni ekim, gübreleme, ilaçlama, hasat satırlarının eklendiği ana işlem tablosu.
- **`ATSTMAEM_Dijital_Parsel_Panosu.ipynb`** — Google Colab üzerinden hızlı güncelleme defteri.
- **`scripts/`**
  - `update_all.py` — Element84 STAC (Sentinel-2), Open-Meteo ve `tarimsal_islemler.csv` güncelleme motoru (`--incremental` hızlı mod destekli).
  - `build_site.py` — Hem web (`docs/`) hem çevrimdışı tek-dosya HTML panosunu tek kaynaktan üreten derleyici.
  - `sync_media.py` — Drive saha fotoğraflarını web için optimize eden medya betiği.
- **`data/`** — `areas_master.json`, `tarimsal_islemler.csv`, `parcels.geojson`, `sentinel2_timeseries.csv`, `parcel_homogeneity_summary.csv`, `weather_daily_2021_2026.csv`.
- **`.github/workflows/weekly-update.yml`** — GitHub’a bağlandığında her Pazartesi 06:00’da ücretsiz otomatik güncelleme çalıştıran iş akışı.

---

## İş Yerindeki Bilgisayarda Nasıl Açılır?

1. **Web Üzerinden (GitHub Pages aktif edildiğinde):** Tek web bağlantısıyla doğrudan açılır; arama motorlarına kapalıdır (`noindex, nofollow`).
2. **Çevrimdışı Dosyayla (Hemen Kullanım):** Drive `remote/` klasöründeki `ATSTMAEM_Dijital_Parsel_Panosu.html` dosyasına sağ tıklayıp **İndir** deyin (veya Google Drive Masaüstü klasöründen açın) ve çift tıklayın — Chrome/Edge’de anında açılır.

---

## Yeni Tarımsal İşlem Nasıl Eklenir?

1. Drive `remote/` klasöründeki **`Tarimsal_Islemler`** Google E-Tablosunu açıp yeni satır ekleyin (`tarih`, `alan_kodu`, `islem_tipi`, `urun`, `cesit`, `doz_miktar`, `aciklama`, `yil`, `kaynak`), **veya**
2. Bu sohbete *"Bugün P4’e 20 kg/da üre atıldı, ekle"* şeklinde yazın.
3. E-Tabloyu tarayıcıda anlık görmek isterseniz E-Tablo paylaşımını **"Bağlantıya sahip olan herkes görüntüleyebilir"** yapıp paneldeki **E-Tablodan Canlı Yenile** düğmesine tıklayabilirsiniz (veya haftalık otomatik güncelleme otomatik çeker).
