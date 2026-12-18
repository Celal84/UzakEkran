# Claude Code Talimatları

> **Eşitleme:** Bu repoda yeni güncelleme ya da yeni sürüm istendiğinde, işe başlamadan önce bu dosyanın ortak kısmını `Celal84/SABLON` reposundaki güncel CLAUDE.md ile eşitle. Repoya özel bölümleri koru; kontrol dosyalarını (check.sh, hook, settings) ekleme.

## 1. Genel kurallar (her işte geçerli, promptta yazmasa bile)
1. Token kullanımını en aza indir. Promptta gereksiz ifade varsa önce düzeltilmiş halini öner.
2. İşi adım adım yap.
3. İşe başlamadan önce tüm adımları planla ve gereken bütün soruları tek seferde, en başta sor. İş başladıktan sonra yeni soru sorma; zorunluysa tek kısa soru sor.
4. Fazlar arasında geçerken 1 dakika bekle, sonra onay beklemeden devam et.
5. 5 saatlik kullanım limiti dolarsa, limit sıfırlandığında kaldığın adımdan devam et.

## 2. Sürüm yayınlama
Ne zaman: Uygulamanın yeni sürümü hazır olduğunda veya APK istendiğinde/üretildiğinde.
Nasıl: Ayrıca söylenmesini bekleme, izin sorma, adımlar arasında bekleme yapma (1. bölümdeki 1 dk bekleme burada uygulanmaz).

### Tüm uygulamalar
1. Değişikliklerin GitHub'a commit/push edildiğini kontrol et; edilmemişse önce commit/push et.
2. Repodaki mevcut sürüm numarasını oku (package.json, build.gradle, version dosyası vb.).
3. Sürümü artır:
   - Hata düzeltme → son rakam (1.2.3 → 1.2.4)
   - Yeni özellik → ortadaki rakam, son rakam sıfırlanır (1.2.3 → 1.3.0)
   - Emin değilsen tek kısa soru sor.
4. Yeni sürüm numarasını repodaki sürüm dosyasına yaz.
5. Adlandırma her zaman: `UygulamaAdı_vX.Y.Z`

### Web uygulamaları
6. Sürüm numarasını uygulama ekranındaki başlıkta göster (ör. "Emsal Hesabı v1.3.0").
7. GitHub'da `UygulamaAdı_vX.Y.Z` adıyla release/tag aç.
8. Drive'a hiçbir kopya veya yedek koyma; web uygulamaları yalnızca GitHub'da durur.

### APK uygulamaları
6. APK'yı `UygulamaAdı_vX.Y.Z.apk` adıyla üret.
7. Google Drive'daki "Claude Apk" klasörüne yükle.
8. Yükleme başarılıysa: aynı uygulamanın klasördeki eski sürüm dosyasını çöpe at.
   - Yalnızca aynı uygulama adıyla başlayan dosyaya dokun; başka uygulamaların dosyalarına dokunma.
   - "Silme" = Drive çöp kutusuna atma, kalıcı silme yok.
9. Yükleme başarısızsa: eski sürümü silme, durumu bildir.
10. Klasörde o uygulamadan yalnızca yeni sürümün kaldığını doğrula.

### Android APK kuralları
- **Sabit keystore:** Uygulama başına tek, kalıcı bir imza anahtarı üret ve o uygulamanın özel reposunda sakla; her sürüm aynı anahtarla imzalanır (anahtar değişirse güncelleme üstüne kurulamaz). Keystore içeren repo açık (public) yapılmaz; bunu README'ye yaz.
- **Release derleme:** Dağıtılan APK her zaman imzalı `release` derlemesidir (`assembleRelease`, debuggable değil); debug APK dağıtma.
- **En az izin:** Manifest'te yalnızca gerçekten kullanılan izinler bulunsun; kullanılmayanı çıkar.
- **Hassas izin öncesi bilgilendirme:** Erişilebilirlik, bildirim erişimi, konum, kamera gibi hassas bir izin istenmeden önce ne için kullanıldığını ve verinin nereye gittiğini anlatan açık bir ekran göster, onay al.
- **Rapor:** Paket adını (applicationId) ve imza sertifikasının SHA-256 parmak izini, Android Developer Console kaydı için kullanıcıya bildir ve README'ye yaz.

### Bildirim
- İş bitince tek cümleyle bildir: uygulama adı, eski sürüm → yeni sürüm, kayıt yeri (web: GitHub, APK: Drive "Claude Apk").

## 3. Yeni repo
1. "Yeni repo aç" talimatı geldiğinde repoyu bu dosyayı (CLAUDE.md) içerecek şekilde oluştur.
2. Bu kural yalnızca yeni açılan repolar için geçerlidir; mevcut repolara CLAUDE.md ekleme.

## 4. Platformlar arası eşitleme (GitHub Gist)
Ne zaman: Kullanıcı verisi saklayan her uygulamada (kayıt, ayar, liste, hesap sonucu vb.). Veri tutmayan uygulamalarda gerekmez; emin değilsen başta sor.
Amaç: Aynı uygulamanın Web, APK (Android), iOS ve Windows sürümleri aynı veriyi görsün.

### Kullanıcının yapacağı (uygulama başına bir kez)
- GitHub'da **gizli (secret) Gist** oluşturur, içine `UygulamaAdı_sync.json` dosyası koyar (içerik: `{}`).
- Uygulama için ayrı bir **token** oluşturur (fine-grained, yalnızca "Gists: Read and write" izni).
- Her cihazda uygulamanın Ayarlar ekranına **Gist ID** ve **token** girer.

### Güvenlik (zorunlu)
1. Token ve Gist ID'yi asla koda, repoya, commit'e, release'e veya APK/IPA/EXE içine gömme; yalnızca kullanıcı ekrandan girer.
2. Token'ı cihazın güvenli deposunda sakla:
   - Web: localStorage (Ayarlar'da "ortak bilgisayarda kullanma" uyarısı göster)
   - Android: EncryptedSharedPreferences / Keystore
   - iOS: Keychain
   - Windows: Credential Manager (DPAPI)
3. Token'ı log'a, hata mesajına veya ekrana açık yazma (yalnızca son 4 karakter).

### Veri formatı (tüm platformlarda aynı)
```json
{
  "app": "UygulamaAdı",
  "schemaVersion": 1,
  "updatedAt": "2026-12-05T10:00:00Z",
  "updatedBy": "cihazId",
  "records": [
    { "id": "uuid", "updatedAt": "ISO-8601 UTC", "deleted": false, "data": {} }
  ],
  "settings": { "updatedAt": "ISO-8601 UTC", "data": {} }
}
```
- Her kaydın benzersiz `id` (UUID) ve `updatedAt` (UTC) alanı olur.
- Silinen kayıt listeden çıkarılmaz, `deleted: true` yapılır (yoksa başka cihaz onu geri getirir). 90 günden eski silinmiş kayıtlar temizlenebilir.
- Her cihaz ilk açılışta kalıcı bir `cihazId` üretir.
- Format değişirse `schemaVersion` artırılır ve eski formatı dönüştüren kod yazılır.

### Eşitleme akışı
1. **Çek:** `GET https://api.github.com/gists/{gistId}` (başlık: `Authorization: Bearer {token}`). Dosya `truncated: true` ise içeriği `raw_url`'den oku.
2. **Birleştir:** Kayıt bazında; aynı `id` için `updatedAt`'i yeni olan kazanır. Yalnızca bir tarafta olan kayıt diğerine eklenir.
3. **Gönder:** Sonuç uzaktakinden farklıysa `PATCH https://api.github.com/gists/{gistId}` ile yaz.
4. **Yerelde kaydet:** Birleşmiş veriyi yerel depoya yaz, son eşitleme zamanını sakla.

### Ne zaman eşitlenir
- Uygulama açılışında ve tekrar öne geldiğinde.
- Her değişiklikten ~5 sn sonra (art arda değişiklikler tek gönderimde toplanır).
- Ayarlar'daki **"Şimdi eşitle"** butonuyla.
- İnternet yoksa uygulama yerelde çalışmaya devam eder; değişiklikler kuyrukta bekler, bağlantı gelince gönderilir.

### Arayüz
- Ayarlar ekranında: Gist ID, token, "Bağlantıyı test et", "Şimdi eşitle", son eşitleme zamanı, durum (✓ eşit / ⏳ bekliyor / ⚠ hata).
- Hata mesajları Türkçe: 401 → "Token geçersiz", 404 → "Gist bulunamadı", 403/429 → "GitHub limiti, sonra tekrar denenecek", ağ hatası → "Çevrimdışı".

### Sınırlar ve kod yapısı
- Gist yalnızca metin/JSON içindir; fotoğraf, PDF gibi dosyaları Gist'e koyma.
- Dosyayı ~1 MB altında tut; büyürse kayıtları birden fazla dosyaya böl (`UygulamaAdı_sync_1.json` …).
- Eşitleme tek bir modülde (`sync` servisi) toplansın; Web/Android/iOS/Windows aynı formatı ve aynı birleştirme kuralını kullansın.
