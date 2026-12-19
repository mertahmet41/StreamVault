# StreamVault

[![Release](https://img.shields.io/github/v/release/mertahmet41/StreamVault?label=Release&color=0284c7)](https://github.com/mertahmet41/StreamVault/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64%20Portable-0f172a)](https://github.com/mertahmet41/StreamVault/releases/latest)
[![Framework](https://img.shields.io/badge/UI-Native%20Qt%206%20(C%2B%2B%20Widgets)-0369a1)](#mimari-yapi)
[![License](https://img.shields.io/badge/License-MIT-059669)](LICENSE)

**StreamVault**, Windows masaustu ortamlari icin gelistirilmis, kurulum gerektirmeyen (portable), yerel Qt 6 C++ arayuzune sahip profesyonel bir medya indirme, ses ayristirma ve cevrimdisi format donusturme uygulamasidir.

Uygulama tamamen yerel masaustu bilesenleriyle calisir; Electron, WebView, yerel web sunucusu veya arka planda calisan herhangi bir gizli tarayici motoru icermez. Tum medya birlestirme ve ses kodlama araclari tek dosya calistirilabilir paket icerisinde gomulu olarak sunulur.

---

## Temel Ozellikler

- **Gercek Yerel Masaustu Arayuzu (Qt 6):** Yuksek DPI ekranlarla tam uyumlu, vektor grafik simgelere sahip, dusuk bellek tuketimli ve hizli acilan karanlik studyo arayuzu.
- **Sifir Dis Bagimlilik ve Tam Tasinabilirlik:** Python, harici FFmpeg veya ek sistem kutuphanesi kurulumu gerektirmez. `StreamVault.exe` tek basina calisir; yapilandirma ve indirme gecmisini kendi dizinindeki `StreamVault_Data/` klasorunde tasinabilir olarak tutar.
- **Medya Analiz ve Onizleme Motoru:** Indirme baslamadan once kaynak basligini, yayinci bilgisini, sureyi, desteklenen cozunurlukleri ve kucuk onizleme gorselini sorgular.
- **Esnek Video ve Ses Profilleri:**
  - Video: Otomatik En Iyi Kalite, 2160p (4K), 1440p (2K), 1080p, 720p, 480p, 360p cozunurluk secenekleri; `MP4`, `MKV` ve `WEBM` kapsayici destegi.
  - Ses: `MP3` (320 / 256 / 192 / 128 kbps), `FLAC`, `WAV`, `M4A` ve `OPUS` cikti profilleri; otomatik ID3 baslik ve sanatci ust veri yazimi.
- **Zaman Araligi (Kesit) Isleme:** Uzun video veya ses kaynaklarinin tamami yerine yalnizca belirlenen baslangic ve bitis zaman damgalari arasindaki bolumu indirme ve kesme.
- **Toplu Liste ve Parametrik URL Serisi:** `.txt` dosyasindan veya panodan toplu baglanti aktarma; ardisik numarali medya adreslerinden otomatik URL serisi uretme ve indirme oncesi tabloda onizleme.
- **Spotify Ust Veri Cozumleyici:** Spotify parca, album ve calma listesi baglantilarini sanatci ve eser bilgisiyle cozumleyerek eslesen ses akislarini toplu halde indirme.
- **Cevrimdisi Yerel Medya Donusturucu:** Internet baglantisi gerektirmeden diskteki mevcut video ve ses dosyalarini yerlesik FFmpeg motoruyla donusturme.
- **Cok Is Parcacikli Kuyruk Yoneticisi:** 1 ile 4 arasinda ayarlanabilir eszamanli indirme motoru, anlik hiz/boyut/sure takibi, aninda islem iptali, hata durumunda yeniden deneme ve kalici indirme gecmisi.

---

## Hizli Baslangic (Tasinabilir EXE)

Herhangi bir kurulum yapmadan dogrudan calistirmak icin en guncel surumu indirin:

- **[StreamVault.exe Indir (En Son Surum)](https://github.com/mertahmet41/StreamVault/releases/latest)**

Indirdiginiz `StreamVault.exe` dosyasini istediginiz bir klasore tasiyip cift tiklayarak baslatabilirsiniz.

---

## Mimari Yapi

```mermaid
flowchart LR
    subgraph DesktopUI ["Yerel Qt 6 Masaustu Katmani"]
        Studio["Medya Analiz Studyosu"]
        Batch["Toplu ve Parametrik Seri"]
        Audio["Ses ve Yerel Donusturucu"]
        Queue["Coklu Gorev Kuyrugu"]
        Settings["Tasinabilir Ayarlar"]
    end

    subgraph Engine ["Arka Plan Is Parcacigi Havuzu"]
        Analyzer["Ust Veri ve Onizleme Cozumleyici"]
        Transfer["yt-dlp + QuickJS Akis Motoru"]
        Transcoder["Gomulu Statik FFmpeg Isleyici"]
    end

    subgraph Storage ["Tasinabilir Dosya Sistemi"]
        Config["StreamVault_Data / settings.json & history.json"]
        Output["Downloads / Videolar & Muzikler"]
    end

    Studio --> Analyzer
    Studio --> Queue
    Batch --> Queue
    Audio --> Queue
    Audio --> Transcoder
    Queue --> Transfer
    Transfer --> Transcoder
    Transcoder --> Output
    Settings --> Config
```

---

## Kaynak Koddan Calistirma ve Derleme

### Gereksinimler
- Python 3.10 veya uzeri (64-bit)
- Windows 10 / 11 (x64)

### Gelistirici Ortami Kurulumu

```powershell
git clone https://github.com/mertahmet41/StreamVault.git
cd StreamVault

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
python main.py
```

### Birim Testlerini Calistirma

```powershell
python -m unittest discover -s tests -v
```

### Tek Dosya Tasinabilir EXE Derleme

Statik FFmpeg motorunu, SSL sertifikalarini ve uygulama ikonunu iceren bagimsiz `dist/StreamVault.exe` paketini uretmek icin:

```powershell
pip install pyinstaller pillow
python build_portable.py
```

---

## Dokumantasyon

- Detayli kullanim ve komut satiri parametreleri: [docs/KULLANIM.md](docs/KULLANIM.md)
- Surum notlari ve teknik degisiklik gunlugu: [docs/CHANGELOG.md](docs/CHANGELOG.md)

---

## Yasal Bilgilendirme ve Lisans

StreamVault, kullanicilarin erisim hakkina sahip olduklari acik medya akislarini arsivlemeleri ve yerel medya dosyalarini donusturmeleri amaciyla gelistirilmistir. DRM (Dijital Haklar Yonetimi) korumali iceriklerin cozulmesini veya telif hakki ihlallerini desteklemez; indirilen iceriklerin kullanim sorumlulugu tamamen kullaniciya aittir.

Bu proje [MIT Lisansi](LICENSE) kosullari altinda lisanslanmistir.

---

## Gelistirici

- **Gelistirici:** Ahmet Mert Celik
- **GitHub:** [github.com/mertahmet41](https://github.com/mertahmet41)
