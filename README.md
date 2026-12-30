# Uzak Ekran

iPhone'dan **internet üzerinden her yerden** Windows bilgisayarının ekranını görüp kontrol etmeni sağlar.

- **Windows tarafı:** `UzakEkran_vX.Y.Z.exe` ([Releases](https://github.com/Celal84/UzakEkran/releases/latest))
- **iPhone tarafı:** https://celal84.github.io/UzakEkran/ (Safari → Paylaş → Ana Ekrana Ekle)

## Kurulum (bir kez)
1. Bilgisayarda en son release'teki `UzakEkran_vX.Y.Z.exe` dosyasını indir ve çalıştır.
   Windows "bilgisayarınız korundu" derse **Ek bilgi → Yine de çalıştır** de (imzasız uygulama uyarısı).
2. Açılan penceredeki **QR kodu** iPhone kamerasıyla okut, açılan sayfada **Paylaş → Ana Ekrana Ekle**.
3. Pencerede **"Windows açılınca otomatik başlat"** kutusunu işaretle. Pencereyi kapatınca uygulama saat yanındaki simgede çalışmaya devam eder.

## Kullanım
| | Touchpad modu (varsayılan) | Dokunmatik mod |
|---|---|---|
| Tık | Dokun | Noktaya dokun |
| Sağ tık | 2 parmakla dokun | Basılı tut |
| İmleç | 1 parmak kaydır | — |
| Kaydırma | 2 parmak kaydır | 1 parmak kaydır |
| Sürükle | Basılı tut + kaydır | Basılı tut + kaydır |
| Yakınlaştır | 2 parmak aç/kapa | 2 parmak aç/kapa (yakınken 2 parmak = gezin) |
| Klavye | ⌨︎ butonu veya 3 parmakla dokun | aynı |

Ekrandaki **Büyüteç** düğmesi imlecin çevresini büyütür. **Sağ tık** düğmesi (touchpad: imlecin yerine; dokunmatik: sonraki dokunuş) ve touchpad modunda sağ kenardaki (dikey) ve alttaki (yatay) **kaydırma şeritleri** de kullanılabilir; Ayarlar'dan gizlenebilir.

Alt menü: **Klavye** (Ctrl/Alt/Win/Fn tuş çubuğuyla), **Kısayol** (kopyala/yapıştır, Alt+Tab, ses, medya, kilitle, uyku, yeniden başlat…), **Dosya** (telefondan PC'ye gönder → `İndirilenler\UzakEkran`; PC'den telefona indir), **Ayarlar** (kalite, monitör, imleç hızı, ücretsiz araçların kalan hakkı, güncelle).

## Nasıl çalışır / güvenlik
- PC uygulaması yalnızca kendi içinde (`127.0.0.1`) dinler; dışarıya **Cloudflare hızlı tüneli** (hesap gerekmez, HTTPS) ile açılır. Tünel aracı `cloudflared.exe` ilk açılışta Cloudflare'in GitHub sayfasından `%APPDATA%\UzakEkran` içine indirilir.
- Tünel adresi her açılışta değişir; PC yeni adresi gizli bir **ntfy.sh** konusuna yazar, telefon oradan bulur.
- Her istek, QR koddaki **gizli eşleşme anahtarıyla** doğrulanır. Anahtar yalnızca PC'deki `%APPDATA%\UzakEkran\config.json` dosyasında ve telefonda durur; koda/repoya gömülmez. 10 hatalı denemede o adres 10 dk engellenir.
- Telefon kaybolursa: PC penceresinde **Eşleşmeyi sıfırla** → eski telefonlar bağlanamaz.

## Sınırlamalar
- Bilgisayar açık (uykuda değil) ve internete bağlı olmalı; uzaktan açılamaz.
- PC yeniden açıldıktan sonra bağlantı birkaç dakika (bazen 15 dk) gecikebilir: Cloudflare hızlı tünel adresi geç yayılabiliyor.
- Yönetici izni isteyen pencerelere (UAC) ve Windows giriş ekranına uzaktan tıklanamaz (Windows güvenlik kuralı).
- Ses aktarımı yoktur.

## Geliştirme
- Sürüm tek yerde: `VERSION`. `main`'e push → GitHub Actions web'i Pages'e yayınlar; `UzakEkran_vX.Y.Z` release'i yoksa exe'yi derleyip release açar.
- PC uygulamasındaki **Güncelle** butonu ve telefondaki **Ayarlar → PC uygulamasını güncelle** son release'i indirip kurar.
