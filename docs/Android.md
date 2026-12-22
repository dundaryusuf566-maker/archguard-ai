# Android görüntüleyici

ArchGuard Görüntüleyici, ArchGuard JSON raporlarını yalnızca okuyan bir Android uygulamasıdır. İnceleyen kişi bir PR denetiminin sonucunu telefonda açabilir: sonuç, etki yoluyla sözleşme bulguları, mimari ihlaller ve takım öncelikleri. Uygulama hiçbir şeyi değiştirmez ve internet izni yoktur.

## Gösterdikleri

| Ekran | İçerik |
|---|---|
| Bu telefondaki raporlar | Açılan her rapor: sonucu, bulgu ve ihlal sayısı, açıldığı zaman. Çöp kutusu düğmesi raporu uygulamadan kaldırır; özgün dosyaya dokunmaz. |
| Genel bakış | Sonuç, sözleşme bulguları, bağımlılık uyumu puanı, etkilenen servisler, mimari ihlaller, çözümlenemeyen bağlantı varsa kapsam uyarısı, ADR ve politika. |
| Sözleşme bulguları | Alan ve değişiklik türü (Tur 6d: tür, izin verilen değer, kısıt, yeni zorunlu alan, kapalı şema, Protobuf alan numarası…), ayrıntı (`string → integer`), kırılan taraf (mevcut tüketiciler, eski olaylar), uyumluluk kipi ve engellemeyen bulgu notu, ne yapılacağı, sözleşme, kural, alanı doğrudan okuyan servisler, dereceye göre etki yolu, yayımcı ve tüketicilerin kaynak satırları (dosya:satır). SQS, SNS, Kinesis, Pub/Sub, NATS, Event Hubs ve Service Bus adları okunur biçimde. |
| Mimari | Puan çubuğu, bağlantı ve uyumsuz bağlantı sayısı, kapsam, her ihlal (katman, döngü, yasak bağlantı, katmanı olmayan servis) yolu ve kanıtıyla, ardından bütün bağlantılar. Kanıt iki taraflıdır: kod satırı ve bağı kuran yapılandırma satırı (ör. `compose.yaml:6`); olay bağında yayımlayan ve abone, konu adının nasıl çözüldüğüyle (kodda yazılı, servisteki sabit, dağıtım yapılandırması, koddaki varsayılan, Spring ayarı). RabbitMQ konuları "RabbitMQ exchange → anahtar" ya da "RabbitMQ kuyruğu" olarak okunur. |
| Kapsam | Çözülemeyen başvurular ve konular nedenleriyle (çalışma anında oluşan konu, yapılandırmada değeri olmayan değişken, okunamayan değer, birden çok değerli sabit) ve çözülemeyen ifade; yayımcısı olmayan konular; servisler dışındaki hedefler (veritabanı, önbellek, üçüncü taraf servis) kod ve yapılandırma satırıyla. |
| Takımlar | İnceleme önceliğine göre takımlar (önce P1), servislerin puanı ve kritikliği. |

Uygulama telefonun dilini (Türkçe veya İngilizce; Android 13 ve sonrasında uygulamaya özel dil ayarı da var) ve açık/koyu temasını izler. Yazılar sistem yazı boyutuyla büyür, her düğmenin TalkBack etiketi var, yatay ve dikey kullanılabilir.

## Rapor edinme

```
python archguard.py examples/published.json examples/proposed.json --consumers examples/consumers --producers examples/producers --json-out report.json
```

`report.json` dosyasını telefona gönderin (e-posta, sohbet, dosya yöneticisi, indirilen CI yapıtı). Sonra **Rapor aç** ile dosyayı seçin ya da Android paylaşım menüsünde veya "Birlikte aç" listesinde ArchGuard Görüntüleyici'yi seçin. **Örnek raporlar** dört rapor ekler: Tur 6d'nin sözleşme değişiklikleri raporu (daraltılan izin verilen değer, tür değişikliği, yeni zorunlu alan; FULL kip), `python tools/project.py demo` ile üretilmiş iki rapor (kaldırılan bir sözleşme alanı; katman ihlali ve bağımlılık döngüsü) ve `--config-root` ile üretilmiş bir dinamik konu raporu (yapılandırmanın açtığı katman ihlali, sabit ve ortam değişkeniyle çözülen Kafka konusu, RabbitMQ exchange ve kuyruğu, çözülemeyen iki konu, bir önbellek).

## Kurulum

- **Android Studio:** `android/` klasörünü açın ve Run'a basın. İlk eşitlemede Gradle 9.7.1 ve Android kütüphaneleri indirilir.
- **Komut satırı:** `android/` içinde `./gradlew assembleDebug` (Windows: `gradlew.bat assembleDebug`); Android SDK yolu `ANDROID_HOME` ya da `local.properties` ile verilmeli. APK `app/build/outputs/apk/debug/` altına yazılır.
- **CI:** her CI çalıştırması hata ayıklama APK'sını derler, birim testlerini ve Android lint'i çalıştırır, APK'yı `android-viewer` yapıtı olarak saklar.

Gereksinim: telefonda Android 8.0 (API 26) veya sonrası; derlemek için JDK 17 veya sonrası (Android Studio kendi JDK'sını getirir).

## Veri koruma

- Açılan raporlar uygulamanın özel alanına kopyalanır; başka uygulamalar okuyamaz. Manifest bu alanı bulut yedeğinin ve cihazdan cihaza aktarımın dışında tutar.
- Uygulama hiçbir izin istemez. Yalnızca seçtiğiniz ya da paylaştığınız dosyayı okur, ağı hiç kullanmaz.
- 20 MB'tan büyük ya da ArchGuard raporu olmayan bir dosya reddedilir.
- Rapor kodunuzdaki servis, takım ve dosya adlarını içerebilir ([Veri işleme](Veri-Isleme.md)). Gerekmediğinde raporu uygulamadan kaldırın; uygulamayı silmek hepsini kaldırır.

## Sınırlar

- Bilerek salt okunur: telefondan PR onaylama, yorum yazma ya da değiştirme yok.
- `archguard.py` JSON raporunu (biçim sürümü 1, çoklu depo raporları dahil) okur. SARIF, Markdown PR yorumu ve HTML sayfaları okumaz.
- Rapordaki bulgu metinleri raporu üreten çalıştırmanın dilinde kalır; örnek raporlarda örnek verinin Türkçe takım adları var.
- Sürüm derlemesi imzalı değil ve uygulama Google Play'de yok. Dağıtmadan önce kendi anahtarınızla imzalayın.
- Gradle bağımlılıkları sürümle sabit ama kilitli değil (henüz Gradle kilit dosyası ya da bağımlılık doğrulaması yok); sarmalayıcı Gradle dağıtımının özetini sabitlemiyor. SBOM doğrudan Android bağımlılıklarını listeler.
- Kotlin model ve depolama kodu yerelde derlenip birim testinden geçti; Compose ekranlarını CI derler, lint'ten geçirir ve paketler. Bakımcı yayından önce gerçek bir telefonda denemedi.
