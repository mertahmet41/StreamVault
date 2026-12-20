# StreamVault Kullanım Kılavuzu

StreamVault, **Wumpus** tarafından Windows masaüstü sistemleri için geliştirilmiş, arka planda herhangi bir web arayüzü veya tarayıcı motoru çalıştırmayan yerel (native Qt 6 C++) medya indirme ve çevrimdışı FFmpeg stüdyo uygulamasıdır.

---

## 1. Kurulumsuz Taşınabilir (Portable) Başlatma

1. [GitHub Releases](https://github.com/mertahmet41/StreamVault/releases/latest) sayfasından `StreamVault.exe` dosyasını indirin.
2. Dosyayı istediğiniz bir klasöre veya USB belleğe yerleştirip çift tıklayarak çalıştırın.
3. Uygulama tüm ayarlarını ve indirme geçmişini kendi yanındaki `StreamVault_Data/` dizininde, indirilen medyaları ise `Downloads/` dizininde saklar.
4. Sol menünün altındaki dil seçiciden **Türkçe, English, Deutsch, Español, Français, Português, Русский, 简体中文, 日本語** dilleri arasında yeniden başlatmadan geçiş yapabilirsiniz.

---

## 2. Sürükle-Bırak Kısayolları

- Pencere üzerine bir **`.txt` dosyası** sürüklediğinizde içindeki tüm bağlantılar Toplu İndirme listesine aktarılır.
- Pencere üzerine **yerel bir video veya ses dosyası** (`.mp4`, `.mkv`, `.webm`, `.mov`, `.mp3`, `.wav`, `.flac`) sürüklediğinizde Çevrimdışı FFmpeg Medya Araçları sekmesi o dosyayla hazır olarak açılır.
- Pencere üzerine bir **medya bağlantısı** sürüklediğinizde Medya İndirme Stüdyosu giriş alanına yerleşir.

---

## 3. Komut Satırı (CLI) Kullanımı

```powershell
# Sistem ve gömülü FFmpeg tanılama raporu
StreamVault.exe --diag

# SponsorBlock etkinleştirilmiş 1080p MP4 video indirme
StreamVault.exe --cli --url "https://ornek.org/medya" --quality 1080 --container mp4 --sponsorblock

# 320 kbps MP3 ses ayrıştırma
StreamVault.exe --cli --url "https://ornek.org/medya" --audio --codec mp3 --bitrate 320

# Çevrimdışı yerel video sıkıştırma ve kesit alma
StreamVault.exe --cli --convert "C:\Medya\kayit.mkv" --preset "Video Compress - Balanced (CRF 25)" --trim-start 00:00:10 --trim-end 00:02:00
```
