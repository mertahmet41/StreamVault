# StreamVault Kullanim Kilavuzu

StreamVault, Windows masaustu sistemleri icin gelistirilmis, arka planda herhangi bir web arayuzu veya tarayici motoru calistirmayan yerel (native Qt6 C++) medya indirme ve cevrimdisi format donusturme uygulamasidir.

---

## 1. Kurulumsuz Tasinabilir (Portable) Baslatma

1. [GitHub Releases](https://github.com/mertahmet41/StreamVault/releases/latest) sayfasindan `StreamVault.exe` dosyasini indirin.
2. Dosyayi istediginiz bir klasore veya tasinabilir USB bellege yerlestirin ve cift tiklayarak calistirin.
3. Python, FFmpeg veya ek bir sistem bileseni kurmaniza gerek yoktur; tum medya isleme ve ses donusturme motorlari calistirilabilir dosya icerisinde yerlesik olarak gelir.
4. Uygulama, bulundugu klasor yazilabilir oldugu surece tum yapilandirma ve gecmis kayitlarini `StreamVault_Data/` alt dizininde, indirilen dosyalari ise `Downloads/` alt dizininde saklar.

---

## 2. Masaustu Arayuzu Modulleri

### Medya Indir
- **Analiz Et:** Baglantiyi yapistirdiktan sonra `Analiz Et` dugmesine tiklayarak medya basligini, yayinci adini, suresini, mevcut cozunurlukleri ve kucuk onizleme gorselini inceleyebilirsiniz.
- **Format ve Kalite Secimi:** `Video + Ses` modunda Otomatik En Iyi Kalite, 2160p (4K), 1440p (2K), 1080p, 720p, 480p veya 360p secenekleriyle `MP4`, `MKV` ve `WEBM` kapsayicilarini kullanabilirsiniz.
- **Zaman Araligi (Kesit) Indirme:** Videonun yalnizca belirli bir bolumunu almak icin baslangic ve bitis alanlarina `SS:DD:SN` (ornegin `00:01:15` - `00:03:45`) degerlerini girin.
- **Altyazi ve Oynatma Listesi:** Mevcut Turkce/Ingilizce altyazilari indirebilir veya oynatma listesi baglantilarinin tamamini tek tikla kuyruga ekleyebilirsiniz.

### Toplu ve Sirali Indirme
- **Coklu Baglanti Listesi:** Her satira bir URL gelecek sekilde toplu liste yapistirabilir veya `.txt` dosyasindan iceri aktarabilirsiniz.
- **Parametrik URL Serisi:** Ardisik numarali arsiv veya egitim baglantilarini (`modul-01/ders-01.mp4`, `s01e01`, `track-[01-12].mp3` vb.) otomatik olarak sablona donusturur. Kuyruga eklemeden once `Seriyi Tabloda Onizle` dugmesiyle uretilen tum adresleri kontrol edebilirsiniz.

### Ses ve Donusturucu
- **Cevrimici Ses Ayristirici:** Video baglantilarini, oynatma listelerini ve Spotify parca, album veya calmalistesi baglantilarini `MP3` (128-320 kbps), `FLAC`, `WAV`, `M4A` ve `OPUS` formatlarina donusturerek indirir. Baslik ve sanatci ust verileri (ID3 etiketleri) otomatik yazilir.
- **Yerel Medya Donusturucu:** Internet baglantisi gerektirmeden, bilgisayarinizdaki mevcut video ve ses dosyalarini yerlesik FFmpeg motoruyla farkli formatlara donusturur.

### Kuyruk ve Gecmis
- **Aktif Kuyruk:** Eszamanli indirmelerin anlik hizini (MB/s), dosya boyutunu, tahmini kalan suresini ve ilerleme yuzdesini gosterir. Gorevleri tekil veya toplu olarak aninda durdurabilir, hatali gorevleri yeniden deneyebilir ve tamamlanan dosyalara cift tiklayarak dogrudan acabilirsiniz.
- **Indirme Gecmisi:** Tamamlanan tum indirme ve donusturme kayitlarini tarih ve dosya yolu bilgileriyle kalici olarak listeler.

### Ayarlar ve Sistem
- Varsayilan indirme klasoru, kategori bazli alt klasorleme (`Videolar`, `Muzikler`, `Donusturulenler`), eszamanli indirme is parcacigi sayisi (1-4), bant genisligi hiz siniri (KB/s), proxy adresi, `cookies.txt` oturum dosyasi, pano izleyici ve dosya adlandirma sablonu buradan yonetilir.
- Sayfanin altindaki **Sistem ve Gomulu Motor Tanilama** panelinden yerlesik `yt-dlp` ve `FFmpeg` motorlarinin surum ve calisma durumlarini dogrulayabilirsiniz.

---

## 3. Komut Satiri (CLI) Kullanimi

Gelismis otomasyon senaryolari icin uygulama komut satirindan da calistirilabilir:

```powershell
# Sistem ve yerlesik motor tanilama raporu
StreamVault.exe --diag

# Dogrudan 1080p MP4 video indirme
StreamVault.exe --cli --url "https://ornek.org/medya.mp4" --quality 1080 --container mp4

# 320 kbps MP3 ses ayristirma
StreamVault.exe --cli --url "https://ornek.org/medya" --audio --codec mp3 --bitrate 320

# Cevrimdisi yerel dosya donusturme
StreamVault.exe --cli --convert "C:\Medya\kayit.mkv" --preset "MP4 (H.264 + AAC Uyumlu)"
```
