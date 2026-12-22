# Tanıtım videosu

Yaklaşık iki buçuk dakika, 1920×1080, 30 fps. Ses İngilizce ve sentetik (Kokoro TTS, `af_heart` sesi); altyazılar İngilizce ve Türkçe. Ekrandaki her şey mağaza demosunun (`archguard demo --storefront`) gerçek bir çalıştırmasından geliyor; tek istisna telefon sahnesi. Oradaki ekranlar cihaz kaydı değil: Android uygulamasının kendi metinleri, renkleri, ölçüleri ve örnek raporuyla yeniden kuruldu (`tools/demo_video/viewer.js`). Sahnede bu ekranda da yazıyor.

## Erişilebilirlik

- **Altyazı:** MP4 içinde iki altyazı izi (İngilizce, Türkçe); web sayfaları ve oynatıcılar için ayrıca `.vtt` ve `.srt` dosyaları.
- **Anlatım:** ses ekranda olanı söyler; video izlemeden de takip edilebilir. Tam metin ve her sahnenin betimlemesi aşağıda.
- **Hız:** yavaş, her cümleden sonra duraklama. Sesin altında müzik yok.
- **Hareket:** yanıp sönme yok. Sahneler 0,35 saniyede açılıp kapanır, yakınlaşmalar yavaştır.
- **Okunabilirlik:** 1080p'de en az 19 px yazı, koyu zemin üzerinde açık yazı (WCAG AA karşıtlığının üstünde). Karenin altında altyazıya yer bırakılmıştır.

## Yeniden üretme

```
python tools/demo_video/render.py --voice-dir SES --out ÇIKTI [--fonts YAZITIPLERİ] [--preview]
```

- `SES` Kokoro modelidir (`kokoro-v1.0.int8.onnx`, `voices-v1.0.bin`, Apache-2.0); elle indirilir.
- `YAZITIPLERİ` isteğe bağlıdır; JetBrains Mono, Roboto ve Roboto Mono `woff2` dosyalarını içerir.
- Gerekenler: `kokoro-onnx`, `soundfile`, Chromium ile Playwright ve ffmpeg.
- `--preview` video yerine her sahneden durağan kareler kaydeder.
- Videonun kendisi depoda tutulmaz.

## Metin ve sahneler

### 1. Açılış

*Ekranda:* ArchGuard AI kalkanı ve adı; desteklenen diller küçük etiketler halinde.

> Bu, ArchGuard AI. Bozucu sözleşme ve mimari değişikliklerini birleştirilmeden önce yakalar.

### 2. Sistem

*Ekranda:* Bir şema: soldaki checkout (Go), ortadaki orders.placed Kafka konusuna yayımlıyor; sağdaki billing (Python), shipping (TypeScript) ve loyalty (Kotlin) onu okuyor. Her okuyucunun altında okuduğu alanlar.

> Küçük bir mağaza düşünün. Go, Python, TypeScript ve Kotlin ile yazılmış dört servis tek bir Kafka konusunu paylaşıyor: orders.placed.
>
> Checkout olayı yayımlıyor. Billing, shipping ve loyalty onu okuyor.

### 3. Değişiklik

*Ekranda:* PR'ın contracts/asyncapi.yaml farkı. Ses her değişikliği söylerken o satırlar çerçeveleniyor: totalAmount sayıdan desenli metne, currency'den TRY çıkarılıyor, postalCode zorunlu listesinden çıkıyor. Yanında PR kartı; derleme, birim testleri ve inceleme yeşile dönüyor.

> Checkout ekibinden bir geliştirici bir PR açıyor. Toplam tutar metne dönüşüyor, Türk lirası para birimi listesinden çıkıyor ve posta kodu artık zorunlu değil.
>
> Kod derleniyor. Her ekibin kendi testleri geçiyor. Görünürde sorun yok.

### 4. Denetim

*Ekranda:* Bir terminal. `archguard scan --base main` yazılıyor ve gerçek çıktısı beliriyor: yayıncı satırı, kırmızı üç bulgu, her serviste alanı okuyan satır, sonra takımlara göre inceleme önceliği. Kırmızı bir etiket: çıkış kodu 1, PR engellendi.

> ArchGuard işlem hattında tek komutla çalışıyor: main dalına karşı archguard scan.
>
> Sözleşmeyi ve dört servisin kaynak kodunu okuyor. Denetim başarısız oluyor.

### 5. Bulgular

*Ekranda:* Her bulgu için bir kart: kural, değişiklik, kırılan taraf ve okuma satırları (dosya ve satır). Sonunda her kartta yeşil bir "Ne yapılmalı" satırı beliriyor.

> Birincisi: totalAmount sayıdan metne dönüştü. Billing onu Python fatura işleyicisinde, loyalty Kotlin dinleyicisinde okuyor. İki satır da gösteriliyor.
>
> İkincisi: bir para birimini kaldırmak, saklanmış olayların artık okunamayacağı anlamına geliyor.
>
> Üçüncüsü: shipping, artık eksik olabilecek posta kodunu hâlâ okuyor.
>
> Her bulgu hangi tarafın kırıldığını ve bunun yerine ne yapılacağını söylüyor; örneğin olayın yeni bir sürümünü yayımlamak.

### 6. Panel

*Ekranda:* Aynı çalıştırmanın HTML paneli: servis haritası, bulgular, takım etkisi. Görüntü Takım etkisi'ne yaklaşıyor ve Finance, P1, 100 satırını çerçeveliyor.

> Panel servis haritasını, bulguları ve önce hangi ekiplere haber verileceğini gösteriyor.
>
> Finance ilk sırada, çünkü billing kritik ve alanı doğrudan okuyor.

### 7. Etki haritası

*Ekranda:* totalAmount bulgusu için etki haritası: checkout altında billing ve loyalty, sonra Kaynak kod kanıtı'na yakınlaşma: okuma satırı, yayın ve abonelik.

> Etki haritası her bulguyu kodun tam satırlarına bağlıyor: kim yayımlıyor, kim abone, kim alanı okuyor.

### 8. Android görüntüleyici

*Ekranda:* Bir telefonda uygulama kullanılıyor; sarı bir daire dokunulan yeri gösteriyor. Örnek raporlar açılıyor, Sözleşme bulguları'na geçiliyor, totalAmount bulgusuna kaydırılıyor ve Takımlar açılıyor (Finance, Fulfillment, Growth). Solda aynı üç adım yazıyor. Sonra telefon koyu tema, Türkçe ve 1,5 kat yazıyla üç telefonun yanına geçiyor. Bir not, ekranların uygulamanın kodundan yeniden kurulduğunu ve cihaz kaydı olmadığını söylüyor.

> İnceleyenler aynı raporu telefonlarında açabiliyor. Android görüntüleyici salt okunur, çevrimdışı çalışıyor ve ağ izni istemiyor.
>
> Telefonun dilini ve temasını izliyor, büyük yazıyla da ölçekleniyor.

### 9. Nerede çalışır

*Ekranda:* Altı kutu: GitHub Action, komut satırı (Windows, macOS, Linux), kapsayıcı, yedi dil, dört sözleşme biçimi, raporlar.

> ArchGuard bir GitHub Action olarak, Windows, macOS ve Linux'ta komut satırında ya da bir kapsayıcıda çalışıyor. Yedi dil ve dört sözleşme biçimi okuyor.

### 10. Sınırlar

*Ekranda:* Solda: nedeni ve satırıyla çözülemeyen dinamik bir konu. Sağda: 15 açık kaynak depoda 121 bağın 99'u bulundu (%81,8) ve "Onayınız olmadan hiçbir şey gönderilmez".

> Sınırları konusunda dürüst. Çalışma anında kurulan bir konu tahmin edilmiyor, çözülemedi olarak raporlanıyor.
>
> On beş gerçek açık kaynak depoda bilinen bağlantıların yaklaşık %82'sini buldu. Ve siz onaylamadıkça hiçbir şey hiçbir yere gönderilmiyor.

### 11. Kapanış

*Ekranda:* ArchGuard AI kalkanı, depo adresi github.com/dundaryusuf566-maker/archguard-ai, `archguard demo --storefront` komutu, Apache-2.0 ve sesin sentetik olduğu notu.

> ArchGuard AI, Apache 2.0 lisansıyla açık kaynak. Mağaza demosunu kendiniz deneyin.
