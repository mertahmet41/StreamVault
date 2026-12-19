# Degisiklik Gunlugu (Changelog)

Bu belgede StreamVault projesinin surum gecmisi, mimari degisiklikleri ve hata duzeltmeleri kayit altina alinmistir.

---

## [7.0.0] - 2026-12-20

### Mimari Yeniden Yapilandirma ve Marka Donusumu
- Proje adi ve yazilim mimarisi profesyonel masaustu standartlarina uygun olarak **StreamVault** adini aldi.
- Eski CustomTkinter arayuzu ve arka planda gizli Chromium tarayicisi baslatan Playwright bagimliligi tamamen kaldirildi.
- Yerel C++ widget mimarisine dayanan **Qt 6 (PySide6)** masaustu arayuzune gecildi; arka planda hicbir web sunucusu, WebView veya gizli tarayici calismaz.
- Uygulama genelinde, kaynak kodlarda ve dokumantasyonda sifir-emoji politikasi uygulandi; tum arayuz simgeleri `QPainter` ile cizilen yuksek DPI uyumlu vektor grafiklerle yenilendi.

### Kalici Olarak Giderilen Hatalar
- **Eksik FFmpeg Kaynakli MP3 ve Yuksek Cozunurluk Hatalari:** Onceki tasinabilir surumlerde sistemde harici FFmpeg kurulu olmadiginda yasanan 1080p/4K birlestirme ve MP3 donusturme hatalari, statik FFmpeg motorunun dogrudan `StreamVault.exe` icine gomulmesiyle cozuldu.
- **Playwright Tarayici Cokmeleri:** Tasinabilir ortamda Chromium bulunamadigi icin olusan baslatma ve tarama hatalari, tarayicisiz dogrudan HTTP/akilli akis cozumleyiciye gecilerek tamamen ortadan kaldirildi.
- **YouTube Imza Cozucu ve Istemci Uyumsuzluklari:** Eskiyen sabit `player_client` zorlamalari kaldirildi; yerlesik `yt-dlp-ejs` ve hafif `QuickJS` imza cozucu motoru entegre edilerek tum cozunurluklerin eksiksiz listelenmesi saglandi.
- **Bozuk Bagimlilik Bildirimi:** PyPI uzerinde mevcut olmayan paket surum tanimi (`customtkinter>=6.0.0`) duzeltilerek temiz ve dogrulanabilir `requirements.txt` yapisina gecildi.
- **Calismayan Ayar Anahtarlari ve Iptal Sorunlari:** Onceki surumde arayuzde yer alip diske kaydedilmeyen alt klasorleme ayari, eszamanli indirme sayisi, hiz siniri ve `cookies.txt` ayarlari tam islevsel hale getirildi. Aktif indirme ve FFmpeg alt sureclerini aninda sonlandiran gercek zamanli iptal mekanizmasi eklendi.
- **Penceresiz EXE Standart Akis Cokmesi:** `--windowed` derlemelerde `sys.stdout` nesnesinin `None` olmasindan kaynaklanan beklenmedik cokmeler korumali akis yonlendirmesiyle giderildi.

### Yeni Ozellikler
- **Medya Analiz Studyosu:** Indirme oncesi baslik, kanal, sure, mevcut cozunurlukler ve onizleme gorseli sorgulama.
- **Zaman Araligi (Kesit) Indirme:** Baslangic ve bitis zaman damgasi belirterek yalnizca istenen video/ses kesitini indirme.
- **Cevrimdisi Yerel Medya Donusturucu:** Internet baglantisi olmadan yerel video ve ses dosyalarini MP4, MKV, MP3, FLAC, WAV, M4A ve OPUS formatlarina donusturme.
- **Coklu Spotify Koleksiyon Cozumleme:** Tekil parcalarin yani sira Spotify album ve calma listelerindeki parcalari sanatci-baslik eslesmesiyle ayri gorevler halinde kuyruga aktarma.
- **Gercek Tasinabilir (Portable) Depolama:** Tum ayar ve gecmis verilerini calistirilabilir dosyanin yanindaki `StreamVault_Data/` dizininde saklama.
- **MIT Lisansi ve Otomatik Test Paketi:** Resmi `LICENSE` dosyasi ve sifir-emoji / tarayicisiz mimari denetimi iceren birim test paketi eklendi.

---

## [6.0.1] - 2026-10-15
- URL ayristirici duzeltmeleri ve tek dosya tasinabilir prototip iyilestirmeleri.

## [6.0.0] - 2026-10-14
- Ilk masaustu grafik arayuz gecisi ve arka plan is parcacigi destegi.

## [5.0.0] - 2026-10-14
- Dosya adi temizleme, ilerleme kancasi ve karakter kodlama duzeltmeleri.

## [4.5.0] - 2026-05-31
- Ilk komut satiri tabanli surum.
