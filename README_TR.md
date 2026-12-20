# StreamVault

**Dil / Language:** **[English (README.md)](README.md)** | **Türkçe**

[![Release](https://img.shields.io/github/v/release/mertahmet41/StreamVault?label=Surum&color=0284c7)](https://github.com/mertahmet41/StreamVault/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64%20Portable-0f172a)](https://github.com/mertahmet41/StreamVault/releases/latest)
[![Framework](https://img.shields.io/badge/Arayuz-Yerel%20Qt%206%20(C%2B%2B%20Widgets)-0369a1)](#mimari-yapi)
[![Languages](https://img.shields.io/badge/Diller-9%20Yerlesik%20Dil-0284c7)](#coklu-dil-destegi)
[![License](https://img.shields.io/badge/Lisans-MIT-059669)](LICENSE)

**StreamVault**, Windows masaüstü ortamları için **Wumpus** tarafından geliştirilmiş; kurulum gerektirmeyen (portable), yerel Qt 6 C++ arayüzüne sahip yüksek hızlı bir medya indirme, ses ayrıştırma ve çevrimdışı FFmpeg medya işleme stüdyosudur.

Uygulama tamamen yerel C++ masaüstü bileşenleriyle çalışır; Electron, WebView, yerel web sunucusu veya arka planda çalışan herhangi bir gizli tarayıcı motoru içermez. Tüm akış çözümleme, imza doğrulama ve statik FFmpeg medya işleme motorları tek dosya çalıştırılabilir paket içerisinde gömülü olarak gelir.

---

## Temel Özellikler

- **Gerçek Yerel Masaüstü Arayüzü (Qt 6):** Yüksek DPI ekranlarla tam uyumlu `QPainter` vektör simgeler, sürükle-bırak dosya/bağlantı desteği ve anlık geçiş yapılabilen **Stüdyo Koyu (Dark)** ve **Profesyonel Açık (Light)** temalar.
- **Sıfır Dış Bağımlılık ve Tam Taşınabilirlik:** Python veya harici FFmpeg kurulumu gerektirmez. `StreamVault.exe` herhangi bir klasörden veya USB bellekten doğrudan çalışır; ayarlarını ve geçmişini kendi yanındaki `StreamVault_Data/` dizininde saklar.
- **9 Yerleşik Arayüz Dili (Yeniden Başlatmadan Anlık Geçiş):** **Türkçe**, **İngilizce**, **Almanca**, **İspanyolca**, **Fransızca**, **Portekizce**, **Rusça**, **Basitleştirilmiş Çince** ve **Japonca** arasında tek tıkla canlı dil değişimi.
- **Medya Analiz ve Önizleme Stüdyosu:** İndirme öncesinde medya başlığını, yayıncıyı, süreyi, mevcut çözünürlükleri, oynatma listesi öğe sayısını ve küçük önizleme görselini sorgular.
- **Gelişmiş Video, Ses ve SponsorBlock İşleme Hattı:**
  - **Video:** Otomatik En İyi Kalite, 2160p (4K), 1440p (2K), 1080p, 720p, 480p, 360p çözünürlük seçenekleri; `MP4`, `MKV` ve `WEBM` kapsayıcı desteği.
  - **Ses:** `MP3` (320 / 256 / 192 / 128 kbps), `FLAC` (kayıpsız), `WAV`, `M4A` ve `OPUS` profilleri; otomatik ID3 başlık/sanatçı üst verisi ve gömülü albüm kapağı görseli.
  - **SponsorBlock ve Kesit Alma:** Videolardaki sponsorlu bölümleri SponsorBlock ile otomatik temizleme veya yalnızca belirtilen `SS:DD:SN` başlangıç-bitiş aralığını indirme.
- **Toplu Kuyruk ve Akıllı Çok Sezonlu Parametrik URL Serisi:** `.txt` dosyasından bağlantı içe aktarma, pano izleyici ve karmaşık sonekli adreslerden (`.../arsiv-6/sezon-1/bolum-4-hd/`, `s01e01`, `[01-12]`) düzenlenebilir `{sezon}`/`{bolum}` şablonu üretme. Ara sezonlardaki bölüm sayısı bilinmese bile bölüm bittiğinde otomatik bir sonraki sezonun 1. bölümüne geçen **Akıllı Sezon/Grup Geçişi** desteği.
- **Standart HTML5 ve HLS/DASH Akış Keşfi:** Standart `<video>`, `<source>`, OpenGraph video etiketleri, göreceli/mutlak `.m3u8` (HLS) ve `.mpd` (DASH) akışları ile standart gömülü `<iframe src>` oynatıcılarını tarayıcısız saf HTTP ile algılama ve `Origin`/`Referer` başlıklarını otomatik iletme.
- **Spotify Koleksiyon Çözümleyici:** Tekil Spotify parçalarının yanı sıra albüm ve çalma listelerinin tamamını sanatçı-eser eşleşmesiyle yüksek kaliteli ses olarak indirme.
- **Çevrimdışı Yerel FFmpeg Medya Araçları:** İnternet bağlantısı olmadan yerel medya dosyalarını işleme:
  - Format dönüştürme ve kayıpsız kapsayıcı kopyalama (`MKV <-> MP4`, videodan `MP3`/`FLAC`/`WAV`/`M4A`/`OPUS`)
  - Video boyut sıkıştırma (`H.264 CRF 25` dengeli ve `720p CRF 28` yüksek sıkıştırma)
  - Yayın standardında ses seviyesi dengeleme (`EBU R128 loudnorm` ses ve video)
  - Videodan ses kanalını kaldırma (`Sessiz Video`), hareketli `GIF` üretimi ve yerel zaman aralığı kesme.
- **Çok İş Parçacıklı Kuyruk ve Otomasyon:** 1-4 eşzamanlı indirme işçisi, hız sınırı, `cookies.txt` ve proxy desteği, CSV geçmiş dışa aktarma ve kuyruk tamamlandığında otomatik eylem (klasörü açma, sesli bildirim veya uygulamayı kapatma).

---

## Hızlı Başlangıç (Taşınabilir EXE)

Kurulum gerektirmeyen tek dosya taşınabilir sürümü doğrudan indirin:

- **[StreamVault.exe İndir (En Son Sürüm)](https://github.com/mertahmet41/StreamVault/releases/latest)**

İndirdiğiniz `StreamVault.exe` dosyasını istediğiniz bir klasöre taşıyıp çift tıklayarak çalıştırabilirsiniz.

---

## Çoklu Dil Desteği

Sol menüdeki hızlı dil seçiciden veya Ayarlar sekmesinden uygulamayı yeniden başlatmadan 9 dil arasında geçiş yapabilirsiniz:

| Kod | Dil | Yerel Görünüm |
| :--- | :--- | :--- |
| `tr` | Türkçe | Türkçe |
| `en` | İngilizce | English |
| `de` | Almanca | Deutsch |
| `es` | İspanyolca | Español |
| `fr` | Fransızca | Français |
| `pt` | Portekizce | Português |
| `ru` | Rusça | Русский |
| `zh` | Basitleştirilmiş Çince | 简体中文 |
| `ja` | Japonca | 日本語 |

---

## Mimari Yapı

```mermaid
flowchart LR
    subgraph YerelUI ["Qt 6 Yerel Masaustu Katmani (9 Dil | Koyu & Acik Tema)"]
        Studio["Indirme Studyosu ve Analiz"]
        Batch["Toplu Liste ve Parametrik Seri"]
        Toolbox["Ses ve Cevrimdisi FFmpeg Araclari"]
        Queue["Coklu Kuyruk ve CSV Gecmis"]
        ConfigUI["Tasinabilir Ayarlar ve Tanilama"]
    end

    subgraph Cekirdek ["Arka Plan Is Parcacigi Havuzu"]
        Meta["Ust Veri, Onizleme ve Spotify Cozumleyici"]
        Stream["yt-dlp + QuickJS + SponsorBlock"]
        FFmpeg["Gomulu Statik FFmpeg Isleyici"]
    end

    subgraph DosyaSistemi ["Tasinabilir Dosya Sistemi"]
        DataDir["StreamVault_Data / settings.json & history.json"]
        OutDir["Downloads / Videos, Music & Processed"]
    end

    Studio --> Meta
    Studio --> Queue
    Batch --> Queue
    Toolbox --> Queue
    Toolbox --> FFmpeg
    Queue --> Stream
    Stream --> FFmpeg
    FFmpeg --> OutDir
    ConfigUI --> DataDir
```

---

## Kaynak Koddan Çalıştırma ve Derleme

### Gereksinimler
- Python 3.10 veya üzeri (64-bit)
- Windows 10 / 11 (x64)

### Geliştirici Kurulumu

```powershell
git clone https://github.com/mertahmet41/StreamVault.git
cd StreamVault

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
python main.py
```

### Otomatik Testleri Çalıştırma

```powershell
python -m unittest discover -s tests -v
```

### Tek Dosya Taşınabilir EXE Derleme

```powershell
pip install pyinstaller pillow
python build_portable.py
```

Derlenen bağımsız `StreamVault.exe` paketi `dist/StreamVault.exe` konumuna üretilir.

---

## Dokümantasyon

- Türkçe Kullanım Kılavuzu: [docs/KULLANIM.md](docs/KULLANIM.md)
- İngilizce Kullanım Kılavuzu (English Usage Guide): [docs/USAGE.md](docs/USAGE.md)
- Sürüm Geçmişi ve Değişiklik Günlüğü: [docs/CHANGELOG.md](docs/CHANGELOG.md)

---

## Yasal Bilgilendirme ve Lisans

StreamVault, kullanıcıların erişim hakkına sahip oldukları açık medya akışlarını arşivlemeleri ve yerel medya dosyalarını dönüştürmeleri amacıyla geliştirilmiştir. DRM (Dijital Haklar Yönetimi) korumalı içeriklerin çözülmesini desteklemez; indirilen içeriklerin kullanım sorumluluğu tamamen kullanıcıya aittir.

Bu proje [MIT Lisansı](LICENSE) altında lisanslanmıştır. Copyright (c) 2026 **Wumpus**.

---

## Geliştirici

- **Geliştirici:** Wumpus
- **GitHub:** [github.com/mertahmet41](https://github.com/mertahmet41)
