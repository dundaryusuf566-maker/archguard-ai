# Değişiklik günlüğü

## Yayımlanmamış · 0.13.0-rc.1 sonrası

### Tur 8 · Canlı denemeler

- **GitHub (22 Aralık 2026):** [PR #1](https://github.com/dundaryusuf566-maker/archguard-ai/pull/1) mağaza demosunu canlı denedi. Bozucu commit'te denetim durdurdu, tek yorum üç bulguyu yazdı, kod taramasında üç uyarı açıldı; çalıştırmanın tekrarı ikinci yorum yazmadı. Düzeltme commit'inde denetim geçti, aynı yorum "Resolved" oldu, uyarılar kapandı.
- **PR yorumu yeniden yazıldı:** canlı denemenin provasında iki hata çıktı; GitHub/GitLab yorumu metni harf harf alt alta yazıyordu ve 1.800 karakterde kesildiği için ana bulgunun okuyan satırları kayboluyordu. Yorum artık bulguları öneme göre sıralıyor, okuyan satırlara denetlenen commit'te bağlantı veriyor, ne yapılacağını ve önce haber verilecek ekipleri yazıyor. PR'dan gelen metin kaçışlanıyor (bağlantı, HTML ve @bahsetme çalışmaz).
- **PR denetimi iş akışı:** yalnızca `examples/storefront` altını değiştiren PR'da mağaza demosunu İngilizce denetliyor; AsyncAPI ve Protobuf okuyucuları kuruluyor (önceden AsyncAPI sözleşmesi olan bir PR çıkış kodu 2 ile düşerdi).
- **Varsayılan dil İngilizce:** bütün komutlar, raporlar ve sayfalar artık İngilizce açılıyor; Türkçe için `ARCHGUARD_LANG=tr`. Ana sayfa `README.md` İngilizce oldu, Türkçesi `README.tr.md` (`README.en.md` yalnızca ana sayfaya yönlendiriyor). Forge yorumu, Jira sayfası, Rovo ajanı, otomasyon iletileri, iş akışı dosyaları, Docker ve GitLab örneği de İngilizce; bunların Türkçesi yok. Jira sayfası, ADR, Rovo, otomasyon ve panel kılavuzlarının İngilizcesi yazıldı; örnek takım adları, saklama kategorileri ve doğruluk notları İngilizceye çevrildi. Atlassian'da kurulu olan eski sürümler yeniden dağıtılana kadar Türkçe kalır.
- **İngilizcede yanlış çalışan pilot denetimi düzeltildi:** `pilot.py scope check`, kapsam dosyasındaki işlem adlarını çevrilmiş metinle karşılaştırdığı için İngilizcede geçerli dosyayı reddediyordu. Dosyada artık sabit İngilizce adlar var; eski Türkçe adlar da geçerli. `release_candidate.py decide` seçenekleri `release`, `wait` ve `out-of-scope` oldu. Yalnızca İngilizce harflerle yazılmış yaklaşık 80 Türkçe metin ("SORUN", "zincirleme" gibi) çevrildi.
- Canlı denenmeyenler: çatal (fork) PR'ı, GitLab, Bitbucket, Jira, Confluence ve Rovo.

### Tur 7 · İngilizce demo, Android ekran testleri, kilitli bağımlılıklar ve imzalı sürüm

- **Mağaza demosu (İngilizce):** `archguard demo --storefront` (`examples/storefront`, `examples/storefront-pr`) gerçek bir Git deposu kurup `archguard scan --base main` çalıştırıyor. Go, Python, TypeScript ve Kotlin'deki dört servis, AsyncAPI 3 ile tanımlanan tek bir Kafka konusunu paylaşıyor; PR üç bulguyla başarısız oluyor ve her bulgu alanı okuyan satırı ve haber verilecek takımı gösteriyor. Strict test paketinde doğrulanıyor.
- **`archguard.json`:** `catalog` (sahiplik kataloğu) ve `events` (şirketin olay SDK'ları) anahtarları; `scan` bunları `--catalog` ve `--events-config` olarak geçiriyor.
- **Daha az gürültü:** bir alanın türü değişince eski ve yeni türe ait kısıtlar (`minimum`, `pattern` vb.) ayrı bulgu olarak yazılmıyor; aynı tür ailesinde (number → integer) kısıt değişiklikleri gösterilmeye devam ediyor.
- **Panel düzeltmeleri:** servis haritasında bir bağlantı başka bir servisin kutusunun içinden geçiyordu (yanlış bağlantı gibi görünüyordu); artık sütun ve satır aralarından geçiyor. Kotlin ve JavaScript servislerinin dili haritada yazılıyor. İngilizce arayüz ve çıktılarda yüzde `%100` yerine `100%`.
- **Android:** İngilizce mağaza raporu ilk örnek; "Örnek raporlar" raporları sırayla ekleyip ilkini açıyor. Robolectric ekran testleri uygulamayı dört biçimde dolaşıp (İngilizce açık/koyu, Türkçe, 1,5 kat yazı) her ekranı doğruluyor ve PNG olarak `android-screenshots` yapıtına koyuyor.
- **Kilitli Gradle bağımlılıkları:** `gradle.lockfile` ve `buildscript-gradle.lockfile`; test, lint, hata ayıklama ve sürüm derlemeleri kilitli. CI artık imzasız sürüm derlemesini de (R8) çalıştırıyor.
- **Tanıtım videosu:** `tools/demo_video` mağaza demosunun gerçek çıktılarından (fark, konsol, rapor, panel, etki haritası) İngilizce sentetik sesli (Kokoro TTS), İngilizce ve Türkçe altyazılı, yaklaşık 2,5 dakikalık bir video üretiyor. Metin ve sahne betimlemeleri `docs/Demo-Video.md`; video depoda tutulmuyor. Telefon sahnesi cihaz kaydı değil; ekranlar uygulamanın kendi metin, renk ve ölçülerinden yeniden kuruluyor (`viewer.js`). `tools/demo_video/rehearse.py` aynı düzende ekran testinin adımlarını push'tan önce prova ediyor.
- **Android görünümü:** büyük yazıda "Derece 1" etiketi servis adına yapışmıyor; boş liste metni örnek rapor sayısını (yanlış olarak "iki") yazmıyor.
- **`archguard init` / `scan` özeti:** Java ve Kotlin ortak kökü `jvm` olarak gösteriliyor.
- **İmzalı Android sürümü:** `Android release` iş akışı (elle ve `v*` etiketinde) dört depo gizli değeriyle imzalı APK derliyor, `apksigner` ile doğruluyor, SHA-256 ve sertifika parmak iziyle saklıyor. Anahtar depoya girmiyor; gizli değerler yoksa iş akışı derlemeden duruyor.

### Tur 6e · Kalan eksikler: ayrılmış ölçüm, altyapı dosyaları, oneOf, çoklu kök, Kotlin ayrıştırıcısı, iç içe kanıt

- **Yeni ayrılmış ölçüm:** altı depo (AWS SNS/SQS ile iki Spring projesi, NATS ile Go, Spring Kafka ile üç Kotlin projesi) doğru bağ listeleri README'lerden yazılıp araç çalışmadan ayrı commit'le donduruldu. İlk çalıştırma 10 bağın 5'i (isabet %100); kaçanlar kayıtlı. Düzeltmelerden sonra 8/10. 15 depoda toplam 121 bağın %81,8'i.
- **Altyapı dosyaları:** SNS → SQS ve Pub/Sub abonelikleri artık CloudFormation, SAM ve Serverless şablonlarından (`!Ref`/`!GetAtt` dahil), kabuk betiklerindeki `aws`/`awslocal sns subscribe` ve `gcloud pubsub subscriptions create` komutlarından, CDK ve Pulumi programlarından da okunuyor (Terraform önceden vardı).
- **Spring Cloud AWS:** `SnsTemplate` (`convertAndSend`, `sendNotification`), `@Value("${...}")` ile verilen konu ARN'si, `@ConfigurationProperties` alıcı zinciri (`props.getSns().getDestination()`).
- **`oneOf`/`anyOf`/`allOf`:** dallar ayırt edici sabit alan, `$ref` adı, başlık veya türle eşleşiyor; kaldırılan dal eski olayları okuyamaz, yeni dal tüketicileri kırar, eşleşen dallar alan alan karşılaştırılıyor; `allOf` birleştiriliyor. Ayırt edilemeyen dallar yine "doğrulanamadı".
- **İç içe alan kanıtı (yedi dil):** `address.city` değişince yalnızca o yolu (veya nesnenin tamamını) okuyan tüketici satırları gösteriliyor: TypeScript/JavaScript, Python, Go (`map` okumaları), Java (alıcı zincirleri), C#, Rust, Kotlin.
- **Çoklu kök:** her dil kökü birden çok verilebilir (`--java-root a --java-root b`, PR kipi dahil); `archguard init` farklı üst klasörlerdeki servisler için ek kök seçiyor; JVM'de giriş noktası olmayan modüller kütüphane sayılıyor.
- **Kotlin ayrıştırıcısı:** `python tools/project.py kotlin` (tam kurulum profilinde) tree-sitter-kotlin kuruyor; sözdizimi hatası satırıyla raporlanıyor. Türle bildirilen `KafkaTemplate`/`RestTemplate` alıcıları ve aynı adlı yerel değişken ayrımı. Doğruluk veri kümesine 15 Kotlin vakası; ölçüm 67 doğru pozitif, 0 yanlış, 0 kaçırma.
- **Android:** yeni değişiklik türleri (yeni/kaldırılan seçenek) iki dilde.
- Bilinen sınırlar K8–K11 güncellendi.
- **CI:** GitHub macOS makinelerini üst üste ayıramadığı için macOS testi ve Action sınaması her gece (04:17) ve elle tetiklemede çalışıyor; push ve PR'da Linux ve Windows. Gece çalışması push'la birbirini iptal etmiyor.

### Tur 6d · Derinlik: tam sözleşme uyumluluğu, tek komutla kurulum, yeni biçimler, mesaj sistemleri ve Kotlin

- **Tam olay sözleşmesi uyumluluğu** (`schema_compat.py`): önceki denetim yalnızca zorunlu alan kaybını yakalıyordu (listede yazılı değildi, değerlendirmede fark edildi). Şimdi tür, iç içe nesne, dizi, izin verilen değer, sayı/uzunluk/desen kısıtları, yeni zorunlu alan, kapalı şema (`additionalProperties`) ve yerel `$ref` değişiklikleri iki yönde değerlendiriliyor: mevcut tüketicileri kırar (FORWARD) ve eski olayları okuyamaz (BACKWARD). Kip FULL (varsayılan), FORWARD, BACKWARD veya NONE; sözleşmede `x-archguard-compatibility`, komutta `--compatibility`. Her bulgu ayrıntı (`string → integer`), kırılan taraf, kip, engelleyip engellemediği ve ne yapılacağı ile yazılıyor; olası yeniden adlandırma gösteriliyor. Desteklenmeyen yapıdaki (`oneOf` vb.) değişiklik "doğrulanamadı" olarak engelliyor, sessizce geçmiyor.
- **Yeni sözleşme biçimleri** (`schema_formats.py`): Avro (`.avsc`; takma ad yeniden adlandırma, enum varsayılanı, int→long gibi yükseltmeler), AsyncAPI 2.x ve 3.x (kanal başına ileti, JSON Schema veya Avro yük), Protobuf (alan numarası değişimi, numaranın başka alana verilmesi, `reserved`, kablo türleri). PR kipi bu dosyaları da okuyor; `--contracts` birden çok kez verilebiliyor; `--topics` Avro/Protobuf tür adını koddaki konuya eşliyor.
- **`archguard init` ve `archguard scan`** (`discover.py`): depoyu okuyup dil köklerini, servisleri, yapılandırma ve sözleşme klasörlerini buluyor; `archguard.json` ve taslak politika yazıyor (yapılandırmanın tanımladığı kodsuz servisler dahil). `scan` tek komutla JSON, SARIF, etki haritası ve panel üretiyor; `--base` ile PR kipi. Dokuz gerçek depoda `init` kökleri elle yazılanlarla aynı (bulunan bağ %82,0, iki yolda eşit; `real_repo_eval.py --discover`).
- **Yeni mesaj sistemleri** (`broker_links.py`): AWS SQS, SNS, Kinesis, Google Pub/Sub, NATS (joker abonelikler), Azure Event Hubs ve Service Bus; boto3, AWS SDK (JS v2/v3, Go v1/v2, Java v1/v2, .NET, Rust), Spring Cloud AWS. SNS → SQS ve Pub/Sub aboneliği → konu bağları koddan ve Terraform'dan.
- **Kotlin**: JVM kökündeki Kotlin servisleri (içe aktarma, RestTemplate/WebClient/Ktor, `@FeignClient`, Spring ve Ktor yolları, `@KafkaListener`, `kafkaTemplate.send`, dinleyicinin alan okumaları).
- **JavaScript**: Node.js analizi `.js`, `.mjs`, `.cjs`, `.jsx`, `.tsx` ve CommonJS `require` okuyor (önceden yalnızca `.ts`).
- **Android görüntüleyici**: sözleşme bulgularında ayrıntı, kırılan taraf, kip, engellemeyen bulgu notu ve öneri; yeni değişiklik türleri ve mesaj sistemi adları iki dilde; yeni örnek rapor "contract-changes".
- **Komut yardımı**: `archguard` her komutu açıklamasıyla listeliyor.
- **Düzeltmeler**: SARIF dönüştürücüsü katmanı olmayan serviste çöküyordu; `--architecture` tek başına (sözleşme çifti olmadan) kabul ediliyor.
- Bilinen sınırlar K8–K11 eklendi; iki kapanan sınır "Kapandı" bölümünde.

### Tur 6c · Android görüntüleyicide dinamik bağlantı ayrıntıları

- **Kanıt:** ihlal ve bağlantı kartlarında kod satırının yanında bağı kuran yapılandırma satırı; olay bağlarında yayımlayan ve abone, konu adının nasıl çözüldüğüyle. Mimari bölümü artık bütün bağlantıları da listeliyor.
- **Kapsam bölümü (yeni):** çözülemeyen başvuru ve konular nedenleri ve ifadeleriyle, yayımcısı olmayan konular, servisler dışındaki hedefler. RabbitMQ konuları okunur biçimde.
- **Yeni örnek rapor:** dinamik konular (`--config-root` ile üretildi). Birim testi bu raporu ayrıştırıyor.
- **Tarayıcı testleri:** başsız Chrome üç testte ortak bir yardımcıyla (`local_browser.dump_dom`) çalışıyor; yoğun bir CI makinesinde (macOS ilk açılış) 40 saniyeyi aşan ilk açılış bir kez, temiz profille yeniden deneniyor, süre sınırı 90 saniye.
- **Analiz motoru:** çözülemeyen başvurular rapora ifadeleriyle yazılıyor (`unresolvedReferences[].target`); `redis://`, `amqp://`, `postgres://` gibi her şemalı adres ana makine adıyla okunuyor (önceden "okunamadı" sayılıyordu).

### Tur 6b · Dinamik konular, PR kipinde yapılandırma ve yeni ayrılmış ölçüm

- **Kafka ve RabbitMQ istemcileri** (`broker_links.py`): `--config-root` ile yaygın istemci kütüphanelerinin yayımla/abone ol çağrıları her dilde tanınıyor. Konu adı dizeden, aynı servisin herhangi bir dosyasındaki sabitten, ortam değişkeninden (önce dağıtım yapılandırması, sonra koddaki varsayılan) ya da Spring yer tutucusundan çözülüyor. Çözülemeyen ad tahmin edilmiyor, nedeniyle raporlanıyor.
- **PR ve çalışma alanı kipi:** `archguard.py pr --config-root` iki sürümün yapılandırmasını Git nesnelerinden okuyor (checkout yok); çalışma alanı bildiriminde depo başına `"config"` kökü. Yalnızca yapılandırmayı değiştiren bir PR'ın açtığı yasak bağ artık yakalanıyor.
- **İki taraflı kanıt:** yapılandırmadan gelen bağın ihlal kanıtında yapılandırma satırı da var (`evidence[].config`).
- **Test kodu bağ sayılmıyor** (`src/test`, `tests/`, `*_test.go`, `*.spec.ts`, `test_*.py`, `*Tests.cs`); microservice-kafka'daki 4 sahte bağ kapandı.
- **Servis tanıma:** C++, Elixir, Scala vb. kod da klasörü servis yapar; gizli klasörler taranmaz; politikada adı geçen ama kodu olmayan servis tam adıyla bağ hedefi olur.
- **Ölçüm:** iki yeni ayrılmış depo (opentelemetry-demo, retail-store-sample-app), doğru listeler araç çalışmadan önce ayrı commit'le donduruldu. İlk çalıştırma: 36 bağın 20'si (%55,6), isabet %83,3 (ham 19/36; iki düzeltme `examples/real-repos.json` içinde gerekçeli). Düzeltmelerden sonra 22/36. Yedi geliştirme deposunda 75 bağın 69'u (%92,0). `real_repo_eval.py --role` eklendi. Ayrıntı: `docs/Gercek-Depo-Olcumu.md`; sınırlar K1a, K2, Y1, Y2 güncellendi.

### Tur 6 · Android görüntüleyici

- **ArchGuard Görüntüleyici** (`android/`, Kotlin ve Jetpack Compose, Android 8.0+): ArchGuard JSON raporlarını salt okunur gösterir. Dosya seçiciden, paylaşım menüsünden veya "Birlikte aç" ile rapor açılır; iki örnek rapor gömülüdür. Ekranlar: telefondaki raporlar, genel bakış, sözleşme bulguları (etki yolu ve kaynak satırlarıyla), mimari ihlaller, takım öncelikleri. Türkçe ve İngilizce, açık ve koyu tema, TalkBack etiketleri, sistem yazı boyutu.
- **Veri koruma:** uygulama hiçbir izin istemez (internet izni yok); raporlar uygulamanın özel alanına kopyalanır, bulut yedeğine ve cihaz aktarımına alınmaz; 20 MB'tan büyük ya da rapor olmayan dosya reddedilir.
- **CI:** yeni `android` işi birim testlerini, Android lint'i ve hata ayıklama APK'sını çalıştırır, APK'yı yapıt olarak saklar. SBOM doğrudan Android bağımlılıklarını ve Gradle sarmalayıcısını listeler; JUnit ve JSON-java (yalnızca testler) lisans politikasında gerekçeli.
- **Belgeler:** `docs/Android.md`, `docs/en/Android-Viewer.md`; veri işleme açıklamasına uygulamanın deposu ve derleme bağlantıları eklendi. Bilinen sınır K7.

### Tur 5 · İki dilli ve temalı arayüz

- **Panel (`lab-local/Pilot.html`):** üst çubukta dil listesi (TR/EN) ve tema düğmesi (otomatik, açık, koyu). Seçim tarayıcıda saklanır, sayfa yeni dilde yeniden açılır; sunucu ya da ağ gerekmez. Yeni görünüm katmanı: açık ve koyu renk belirteçleri, sabit üst çubuk, kart gölgeleri, görünür odak, "içeriğe geç" bağlantısı, azaltılmış hareket, yüksek karşıtlık (forced-colors) ve yazdırma desteği. Tarih ve sayılar seçilen dilin biçimiyle yazılır.
- **Etki haritası (`--html-out`):** betik `impact_map.js` dosyasına taşındı; panel ile aynı dil ve tema denetimleri, koyu tema, yazdırma ve azaltılmış hareket desteği.
- **İnceleme, doğruluk, sağlık, ölçek ve hazırlık sayfaları:** `ARCHGUARD_LANG=en` ile İngilizce; inceleme sayfası işletim sisteminin koyu temasını izler.
- **Çeviri altyapısı:** `ui_i18n.js` (tarayıcıda `T()`), `tools/i18n_js.py` (JavaScript metinlerini sarar), `tools/i18n_html.py` (Python'un yazdığı HTML metinlerini sarar), `tools/i18n_catalog.py --prune` (kullanılmayan iletileri siler). İngilizce iletilerde tekil/çoğul biçim (`"{0} file||{0} files"`). Katalog 1.859 ileti.
- **Testler:** panelin her sayfası ve etki haritası İngilizce açılıp Türkçe metin aranır; JavaScript ve Python HTML'inde sarılmamış Türkçe metin testi başarısız eder.
- **Sınır:** rapora yazılmış bulgu metinleri raporu üreten çalıştırmanın dilinde kalır; örnek verideki takım adları Türkçedir (İngilizce örnek veri Tur 7'de).
- **Düzeltme (Windows kod sayfası):** `python tools/strict_tests.py` UTF-8 kipi olmayan bir Windows'ta (ör. cp1254) doğrudan çalıştırılınca dört test, alt süreç çıktısını yanlış kodlamayla okuduğu için başarısız oluyordu; `project.py check` UTF-8 kipini açtığı için bu görünmüyordu. ArchGuard'ın her komutu artık boruya ve dosyaya UTF-8 yazar (`i18n` içe aktarılınca), testler alt süreç çıktısını ve dosyaları UTF-8 okur/yazar. CI Linux işi testleri bir de ISO-8859-9 yerel ayarıyla çalıştırır; bu çalıştırma, Türkçe git iletilerini (ISO-8859-9) UTF-8 okuyan iki test yardımcısını da yakaladı, düzeltildi.

### Tur 4 · Her platformda kolay kurulum

- **Tek adımlı kurulum:** `./install.sh` (macOS, Linux, WSL) ve `.\install.ps1` (Windows), ikisi de `tools/install.py` çalıştırır. Araç önce gereksinimleri denetler; eksik ya da eski olan her araç için platforma göre kurulum komutunu yazar (winget, Homebrew, apt, dnf; dağıtım paketi eskiyse indirme sayfası). Sistem yazılımı kurmaz, yönetici yetkisi istemez. Ardından Go aracını derler, npm paketlerini kurar, profilin ayrıştırıcılarını (`core` / `full`) kurar, `archguard` komutunu `.ci-bin/bin` altına yazar ve kurulumu sürüm, araç denetimi ve örnek analizle kanıtlar. Her adım `lab-local/install.json` dosyasına yazılır.
- **GitHub Action:** depo kökündeki `action.yml` (bileşik eylem; Linux, macOS, Windows). CI her çalıştırmada eylemi `uses: ./` ile üç işletim sisteminde sınar.
- **CI:** test matrisine macOS (macos-15) eklendi; kurulum adımı artık tek adımlı kurulum aracının kendisi. İmaj işi amd64 ve arm64 (ubuntu-24.04-arm) için derliyor.
- **Yayın iş akışı** (`release.yml`): yalnızca `v*` etiketi gönderilince çalışır. GHCR'ye linux/amd64 + linux/arm64 imajı (`:sürüm`, ön sürüm değilse `:latest`) ve doğrulanmış ZIP, SHA-256 ve SBOM ile GitHub Release yayımlar. İlk etikete kadar çalışmadı.
- **Belgeler:** `docs/Kurulum.md` ve `docs/en/Installation.md`: dört kurulum yolu, desteklenen platformlar, sorun giderme. `.gitattributes` betiklerin satır sonlarını sabitler (`*.sh` LF, `*.ps1` CRLF).

### Tur 3 · SBOM ve veri işleme açıklaması

- **SBOM:** `python tools/project.py sbom` (`tools/sbom.py`) CycloneDX 1.6 JSON yazar: `requirements-*.txt` içindeki 26 Python paketi, üç kilit dosyasındaki 165 npm paketi (SHA-512 özetleri ve bağımlılık grafiğiyle), Go ve Java analiz araçları (yalnızca standart kütüphane ve JDK; test bunu denetler), Docker temel imajları ve Debian paketleri, isteğe bağlı Windows derleyicileri (SHA-256), depoya kopyalanmış şemalar. Resmî CycloneDX 1.6.1 şemasıyla doğrulanır (`tools/schemas/cyclonedx/`). Aynı commit her makinede aynı dosyayı verir. CI her Linux çalıştırmasında SBOM'u yapıt olarak saklar.
- **Lisans politikası:** `tools/license-policy.json` izinli lisansları, her Python sabitlemesinin lisansını ve kaynağını, izin dışı lisansların gerekçeli incelemesini tutar (Atlassian Forge SDK, imajdaki git ve OpenJDK, OASIS SARIF şeması, Docker temel imajları). Sabitleme değişip liste güncellenmezse test başarısız olur.
- **Veri işleme açıklaması:** `docs/Veri-Isleme.md` ve `docs/en/Data-Processing.md`: okunan ve üretilen veriler, kişisel veri içerebilecek her çıktı, eksiksiz ağ bağlantısı listesi (analiz ağsız), saklama ve silme, güvenlik önlemleri, alt işleyen ve aktarım durumu, doğrulama komutları ve sınırlar.
- **Düzeltme:** `--config-root` ile çözülen adres değerleri artık rapora kullanıcı adı, parola ve sorgu çıkarılarak yazılıyor (`amqp://guest:guest@rabbitmq/x` → `amqp://rabbitmq/x`). Öncesinde `DATABASE_URL` gibi bir değişkenin parolası rapora geçebiliyordu.
- **Düzeltme:** sürüm paketi izin listesi 15.0'da eklenen dosyaları (`README.en.md`, `docs/en/`, `locales/`, `pyproject.toml`, `Dockerfile`, iş akışları, şemalar) kapsamıyordu; paket üretimi bu yüzden duracaktı. Kurallar eklendi ve her izlenen dosyanın bir kurala uyduğunu denetleyen test yazıldı.
- `psutil` sabitlemesi `requirements-perf.txt` dosyasına taşındı. `NOTICE` kopyalanan şemaları ve SBOM'u anıyor.

### Tur 2 · Tam İngilizce

- **Bütün kullanıcı iletileri İngilizce.** Komut çıktıları, hata iletileri, `--help` metinleri, PR/MR yorumu, SARIF ve JSON rapordaki açıklama alanları `ARCHGUARD_LANG=en` ile İngilizce. Türkçe varsayılan kalır ve çıktısı bayt bayt aynıdır.
- **İleti kataloğu:** `locales/en.messages.json` (1.287 ileti; ilk geçişte 700'dü, geniş tarama Markdown raporları, doğrulama hatalarını, prova ve tatbikat çıktılarını da kapsayınca arttı). Kodda Türkçe ileti anahtardır: `tr("...")`, tablolarda `N_("...")`. `tools/i18n_wrap.py` iletileri sarmalar (`--check --broad` katalog dışında kalan Türkçe dizeleri listeler; saklanan ve karşılaştırılan değerler `# i18n: data` ile işaretlenir), `tools/i18n_catalog.py --missing` çevirisi olmayanları gösterir.
- **İngilizce kipte mantık:** saklanıp karşılaştırılan değerler (durumlar, kapı adları, rol anahtarları, Türkçe ADR metnini okuyan kalıplar) çevrilmez; tatbikatlar (`incident_drill`, `restore_drill`, `isolation_check`, `security_demo`, `pr_rehearsal`) İngilizce kipte de geçiyor.
- **Test:** `test_i18n_messages.py` her iletinin İngilizcesini, yer tutucuların eşitliğini, sarmalanmamış ileti kalmadığını ve örnek analizin İngilizce çıktısında (kullanıcı verisi dışında) Türkçe kalmadığını denetler. `tools/strict_tests.py` testleri her zaman Türkçe çalıştırır, özeti kullanıcının dilinde yazar.
- **İngilizce kılavuzlar** (`docs/en/`): mimari kılavuz, güvenlik, bilinen sınırlar, gerçek depo ölçümü, PR doğrulaması, olay kılavuzu, destek, sahiplik, sözleşme onarımı, üretim hazırlığı, ölçek testi, pilot, yayın kararı, kademeli dağıtım, demo. `README.en.md` güncellendi.
- **Türkçe kalanlar** (dürüstçe listelendi, `docs/en/README.md`): HTML sayfalar — panel, etki haritası, inceleme/doğruluk/sağlık/ölçek/hazırlık sayfaları (Tur 5'te iki dilli yeniden tasarım), `examples/retention.json` kategori adları, Forge ve Jira ekranları ile Atlassian kılavuzları (Tur 8 canlı denemeyle), CHANGELOG ve yol haritası geçmişi.

### Tur 1 · Dinamik bağlantılar ve gerçek depolar

- **Ölçüm:** Beş açık kaynak mikroservis deposunda (microservices-demo, eShop, spring-petclinic-microservices, robot-shop, bank-of-anthos) belgelenmiş 65 servis bağı ölçüldü. Önceki hâliyle ArchGuard hiçbirini bulamıyordu (%0). Bu turdan sonra 62'sini buluyor (%95,4) ve yanlış bağ üretmiyor (isabet %100). Ayrıntılar ve dürüstlük notları: [docs/Gercek-Depo-Olcumu.md](docs/Gercek-Depo-Olcumu.md). Tekrar etmek için: `python tools/real_repo_eval.py`.
- **`--config-root`:** Yeni `config_links.py` dağıtım yapılandırmasını okuyor:
  - Kubernetes `env`, ConfigMap ve `envFrom`; Docker Compose `environment` ve `depends_on`; Dockerfile `ENV`; `.env`; Spring `spring.application.name`; .NET Aspire `AddProject`.
  - Koddaki adres değişkenleri, kodun yanına yazılmış varsayılanlar, servis keşif adlı adresler (`http://customers-service`, `lb://…`, `https+http://…`) ve C# entegrasyon olayları servis bağına çevriliyor.
  - Bulunan her bağ kod satırı ve yapılandırma satırıyla birlikte raporlanıyor.
  - Değeri olmayan ya da okunamayan değişken "çözülemeyen başvuru" olarak raporlanıyor. Servis olmayan bir ada (Redis, RabbitMQ) giden bağ dış bağımlılık olarak listeleniyor; bağ sayılmıyor.
- **Ayrılmış ölçüm:** Ayarlanmadan çalıştırılan ilk depo (bank-of-anthos) 3 bağın hiçbirini bulamadı. Nedenler düzeltildi: ConfigMap okunmuyordu, iç içe servis klasörleri tanınmıyordu, okunamayan değer sessizce atlanıyordu. Sonuç ve düzeltme ayrı ayrı kayıtlı.
- 5 yeni test eklendi (`test_config_links.py`).

### Aşama 15.0 · Pazara açılım (15.0.1–15.0.4 ve lisans)

- **Lisans:** Apache-2.0 seçildi; `LICENSE`, `NOTICE`, `package.json` ve `pyproject.toml` lisans alanı eklendi.
- **15.0.1 GitHub ve GitLab:**
  - `.github/workflows/archguard.yml` PR'ları denetliyor. Analiz aracı, politika ve katalog hedef commit'ten alınıyor; aksiyonlar tam commit kimliğiyle sabitlendi. PR yorumu (`ARCHGUARD_COMMENT=1`) ve kod tarama yüklemesi (`ARCHGUARD_SARIF=1`) varsayılan olarak kapalı ve çatal PR'larda çalışmıyor.
  - Yeni `pr_review.py` GitHub ve GitLab için ortak akış: depo kimliği ve adı birlikte allowlist'te olmalı (`examples/review-targets.json`), commit kimlikleri tam olmalı, webhook imzası (GitHub HMAC, GitLab belirteci) doğrulanıyor. PR başına tek yorum; yinelenen, sırası karışmış, eski head/base, kapalı ve çatal PR olayları hiçbir şey değiştirmiyor; bozuk rapor geçti sayılmıyor. Başkasının yazdığı işaretli yorum dikkate alınmıyor.
  - `examples/gitlab-ci.yml` aynı akışı GitLab MR'ları için kuruyor (Code Quality raporu ve tek MR notu).
  - `python tools/pr_rehearsal.py` 18 olayı sahte sağlayıcıyla tekrarlıyor; gönderilen 0.
- **15.0.2 Paket ve konteyner:** `pyproject.toml` ve tek `archguard` komutu (`pip install -e .`). Komut mevcut betikleri aynı argümanlarla çalıştırıyor. `Dockerfile` altı dilin ayrıştırıcılarını içeren Linux imajını tanımlıyor. `.github/workflows/ci.yml` Windows ve Linux'ta tam kurulum ve katı test, ayrıca imaj derlemesi ve duman testi yapıyor. Sürüm denetimi `pyproject.toml` dosyasını da kapsıyor (`0.13.0rc1`).
- **15.0.3 SARIF:** `--sarif-out` ve `python sarif.py` bulguları SARIF 2.1.0 olarak yazıyor: kural kimliği, önem ve gerekçe v1 politikadan; konum, alanı okuyan ya da bağlantıyı kuran satır. Kararlı parmak izleri var. Çıktı resmi SARIF 2.1.0 şemasıyla (`tools/schemas/`) doğrulanıyor (`python tools/project.py sarif`). `--gitlab` aynı sonuçları GitLab Code Quality biçiminde yazıyor.
- **15.0.4 İngilizce:** `i18n.py` ve `locales/tr.json`, `locales/en.json`. SARIF iletileri, PR/MR yorumu çerçevesi ve `archguard` yardımı iki dilde (`ARCHGUARD_LANG=en`). Eksik anahtar ya da yer tutucu farkı test hatası. İngilizce README (`README.en.md`), kurulum ve politika kılavuzu (`docs/en/`). Diğer komut çıktıları, HTML raporlar, panel ve Atlassian uygulamaları henüz yalnızca Türkçe (L1).
- 26 yeni test (`test_sarif.py`, `test_pr_review.py`, `test_packaging.py`, `test_i18n.py`).
- **İlk GitHub CI çalıştırması (20 Aralık, `57f38e5`):** Ubuntu'da kurulum ve katı test 343/343 geçti. Docker imajı GitHub'da derlendi, analiz konteynerde doğru sonucu verdi. İki hata bulundu ve düzeltildi:
  - Windows'ta 3 test kaldı. Neden: çalıştırıcının geçici klasörü kısa adla (`RUNNER~1`) geliyor. Yolun "gerçek" biçimiyle karşılaştıran iki yer bunu bağlantı ya da depo dışı sandı: toplu düzeltmede "kaynak değişti" hatası verildi, sürüm envanterinde yerel dosyaya başvuru gözden kaçtı. Artık iki taraf da çözümlenmiş yolla karşılaştırılıyor; çalışma alanı denetimi de aynı biçimde. Aynı klasöre başka adla (Windows'ta junction, Linux'ta sembolik bağ) ulaşan yeni regresyon testi düzeltme olmadan kalıyor (`test_path_alias.py`). Sürüm envanteri aynı başvuruyu artık bir kez sayıyor.
  - İkinci çalıştırmada Ubuntu, Windows testleri ve imaj geçti; Windows'taki "Tek komut" adımı kaldı: Türkçe çıktı, `ı` harfini gösteremeyen bir kanala (cp1252) yazılırken program çöktü. `archguard` komutu ve `archguard.py` artık böyle bir kanalda UTF-8'e geçiyor, etkileşimli konsolda gösterilemeyen harfi değiştiriyor; çökmüyor (`i18n.safe_console`, testli).
  - İmaj duman testinde konteyner, ayrıcalıksız kullanıcı olarak bağlanan klasöre yazamadı (`Permission denied: archguard.sarif`). Test ve belgelerdeki `docker run` örnekleri artık çalıştıranın kullanıcı kimliğini veriyor (`--user "$(id -u):$(id -g)"`).

## 0.13.0-rc.1 · Yerel sürüm adayı · 20 Aralık 2026

0.12.0-rc.1'den bu yana yapılan aşamalar (12.1–14.0) bu sürüm adayında toplandı. Kimlik ve anahtar yönetimi, saklama, PR doğrulaması, Jira kayıtları, Confluence kararları, operasyon ve pilot araçları yerelde doğrulandı; canlı Atlassian akışları bu sürümde yeniden denenmedi. Aday dağıtılmadı, etiketlenmedi ve uzak depoya gönderilmedi. Yayın öncesi doğrulama, sürüm kaydı ve karar `tools/release_candidate.py` ile yapılır. Bilinen sınırlar [docs/Bilinen-Sinirlar.md](docs/Bilinen-Sinirlar.md) dosyasında listeleniyor.

### Aşama 14.0 · Sürüm kararı ve kontrollü yayın (hazırlık)

- **14.0.1 Sürüm adayı:** Sürüm `0.13.0-rc.1` olarak yazıldı (package.json, package-lock.json, README, bu başlık). `python tools/release_candidate.py record`, adayı `lab-local/release/0.13.0-rc.1/record.json` ve `record.md` dosyalarında dondurur. Kayıtta şunlar var: commit, bağımlılık kilitlerinin özetleri, temiz kurulum ve katı test özeti, ZIP SHA-256 ve içerik özeti, yayın öncesi sonuçları, provalar, pilot kapıları, özellik başına yerel ve canlı durum ve açık bilinen sınırlar. Manifesti başka bir sürüm ya da commit gösteren paket reddedilir. Klasördeki diğer ZIP'ler "bu adaya ait değil" diye listelenir.
- **14.0.2 Yayın öncesi:** `python tools/release_candidate.py preflight` temiz çalışma kopyasında sırayla şunları yapar:
  - paketi üretir ve doğrular;
  - paketten temiz kurulum yapar ve katı testleri çalıştırır;
  - hazırlık, ölçek ve süre, yetki iptali, kesinti senaryoları ile yedek ve geri yükleme adımlarını çalıştırır;
  - önceki paketle (`0.12.0-rc.1`, `8a28aec`) sürüm geri alma provası yapar.
  Bir adım başarısızsa sonuç "yalnızca doğrulanmış yerel kapsam" olur ve yerel araç için "yayınla" kararı verilemez.
- **14.0.3 Destek:** [docs/Destek.md](docs/Destek.md) iletişim sorumlusunu, kurulumu, veri akışını, erişim iptalini, kayıt silmeyi ve hata gidermeyi tek yerde topluyor. [docs/Demo-PR.md](docs/Demo-PR.md) beş dakikalık gösterim içindir. README'deki durum bölümü güncellendi.
- **14.0.4 Kademeli dağıtım:** [docs/Kademeli-Dagitim.md](docs/Kademeli-Dagitim.md) her basamak için hedef, izin, maliyet, başarı ölçütü, geri dönüş ve onay durumunu yazıyor: yerel → depo → salt okunur → tek hedefli yazma → Rovo → ikinci ekip. Hiçbir basamak çalıştırılmadı.
- **14.0.5 Karar:** `python tools/release_candidate.py decide` yerel araç, bulut entegrasyonları ve GitHub desteği için ayrı kararları kayıt özetine bağlayıp imzalar. Bu karar etiket, push, dağıtım veya duyuru yapmaz. [docs/Yayin-Karari.md](docs/Yayin-Karari.md) 0.13.0-rc.1 için güncellendi.
- 6 yeni test eklendi (`test_release_candidate.py`).
- Windows'ta (20 Aralık): katı test 323/323, yayın öncesi doğrulama 9/9 (`cf900a7`). Karar: yerel araç yayınla, bulut entegrasyonları ve GitHub desteği bekle. Geçmiş yeniden yazılmadı; yer tutucu kimlikler `.mailmap` ile eşlendi. `v0.13.0-rc.1` etiketi paketlenen commit'e kondu.

### Aşama 13.1 · Sınırlı ekip pilotu (araçlar; insan adımları bekliyor)

- **13.1.1 Kapsam:** `examples/pilot-scope.json` pilotun kapsamını tanımlıyor: depo, karar (ADR-017 §3), ekip (Faturalama), izin verilen ve yasak işlemler ve bitiş koşulu. `python pilot.py scope init` şablonu `lab-local/pilot/` klasörüne kopyalıyor; `scope check` boş alanları ve yerel aşamada izin verilmiş canlı işlemleri reddediyor.
- **13.1.2 Başlangıç ölçümü:** `pilot.py baseline start` yalnızca değişikliği gösterip süreyi başlatıyor; araç çıktısını göstermiyor. `baseline answer` elle bulunan servisleri, ekibi ve süreyi kaydediyor. `compare`, elle bulunanı araçla karşılaştırıyor: elle kaçırılan servisler, araçta olmayanlar, ekip eşleşmesi ve süre farkı. Araç çıktısı ölçümden önce görüldüyse ölçüm "önceden görülmüş" diye işaretleniyor.
- **13.1.3 Senaryolar:** `pilot.py run` beş senaryoyu çalıştırıyor: currency kaybı, temiz PR, katman ihlali, eksik ekip ve hizmet kesintisi. Analiz ayrı süreçte ve ağ erişimi kapalıyken çalışıyor. Her bağlantı girişimi beklenmeyen dış yazma sayılıyor ve pilotu durdurma nedeni oluyor. Her senaryo için beklenen çıktı, gerçek çıktı, süre ve gözlem (neden ve etki) kaydediliyor.
- **13.1.4 İkinci üye:** `pilot.py member add` ikinci üyeyi inceleme yetkisiyle kaydediyor. `member done` iki şeyi istiyor: kurulumun sonucu ve üyenin bir uyarıyı kendi sözleriyle açıklaması. Bunlar olmadan raporda "beklemede" görünüyor.
- **13.1.5 Karar:** `pilot.py issue`, `decide` ve `report` adımları `lab-local/pilot/report.md` raporunu üretiyor. Rapor yanlış alarm oranını, elle ve araçla bulunanların karşılaştırmasını ve sorumlusuyla açık sorunları içeriyor. Üç kapı ayrı değerlendiriliyor:
  - Yerel kabul: kapsam tamam, beş senaryo geçti, ağ girişimi yok, başlangıç ölçümü var, açık kritik sorun yok ve karar yazıldıysa "kabul".
  - Salt okunur deneme: ikinci üye ve canlı onay olmadan "beklemede".
  - Yazma yetkisi: "verilmedi".
- Saklama planı: `lab-local/pilot/` denetim kanıtı sayılıyor ve silinmiyor.
- Windows denemesinden sonra: Sorumlu adı artık `pilot.py scope owner "Ad Soyad"` ile yazılıyor. Ölçüm başladıktan sonra senaryolar çalıştırılırsa, yanıt da "önceden görülmüş" diye işaretleniyor (önceden yalnızca başlangıçta kontrol ediliyordu).
- 7 yeni test eklendi (`test_pilot.py`).

### Aşama 13.0 · Operasyon ve dayanıklılık (yalnızca yerel)

- **13.0.1 Ölçüm hedefleri:** `python tools/load_profile.py` küçük (20), orta (100) ve büyük (400 servis) çalışma alanlarında soğuk ve sıcak taramayı ayrı ölçüyor. Her boyut için ortanca, P95, en yavaş süre, tepe bellek, taranamayan dosya ve hatalı çalıştırma sayısı raporlanıyor. Her 50 serviste bir bozuk dosya bilerek ekleniyor; böylece "taranamayan dosya" sayısı doğrulanabiliyor. Hedefler `examples/ops-targets.json` dosyasında; gerekçeleri ve ilk ölçüm de orada. Rapor `lab-local/load-report.json` dosyasına yazılıyor.
- **13.0.2 Kuyruk ve kurtarma:**
  - Yeni `ops_queue.py` dosyası aynı kuruluşun taramalarını sırayla, tek tek çalıştırıyor. Farklı kuruluşlar birbirini beklemiyor.
  - Her iş, kuyruğa eklendiği commit ve politika sürümüne sabit. Süresi dolan iş aynı değerlerle yeniden başlıyor (en çok 3 deneme).
  - Dış yazma başlamış ve sonucu bilinmiyorsa iş kendiliğinden tekrarlanmıyor; `needs-reconcile` durumunda kontrol bekliyor. Bu sırada aynı kuruluşun sıradaki işleri de bekliyor. Kontrol `python ops_queue.py reconcile` ile kaydediliyor.
- **13.0.3 Kota kaynakları:** Yeni `quota.py` dört kaynağı ayrı tutuyor: yerel istek bütçesi, Forge, derleme dakikaları ve Rovo. Her kaynağın ölçüm zamanı var. Okunmamış kaynak sıfır değil "bilinmiyor" sayılıyor; eski ölçüm "eski ölçüm" sayılıyor. Canlı iş, kullandığı kaynakların hepsi bilinmiyor, güncel değil ya da %75'in altında değilse başlamıyor (`quota.allow`, kuyruğun dış yazma kapısı). Şablon: `examples/quota.example.json`.
- **13.0.4 Yedek ve geri yükleme:** `python tools/restore_drill.py` örnek kuruluşla provayı yapıyor; 9 kontrolden oluşuyor:
  - Yedek ayrı klasöre alınıyor. SQLite dosyaları SQLite'ın kendi yedekleme yoluyla kopyalanıyor.
  - Yedek tek başına doğrulanıyor: dosya özetleri, anahtar sürümü, denetim kaydı sayısı ve yürürlükteki politika sürümü eşleşmeli.
  - Yanlış anahtar ve değiştirilmiş dosya reddediliyor.
  - Geri yüklemede yarım kalan PR yorumu kendiliğinden tekrar yazılmıyor; kontrolden sonra sıradaki iş bir kez çalışıyor.
  - Sonuç `lab-local/restore-drill.json` dosyasına yazılıyor.
- **13.0.5 Olay kılavuzu:** Yeni `docs/Olay-Kilavuzu.md` zaman aşımı, bozuk önbellek, kota belirsizliği ve yanlış ekip bildirimi için şunları yazıyor: ilk müdahale, sorumlu, geri dönüş ve kapanış kanıtı. `python tools/incident_drill.py` dört senaryoyu geçici klasörde tekrarlıyor; 19 kontrolden oluşuyor. Paneldeki her alarmın yazılı bir sonraki adımı var (`observability.ALERT_ACTIONS`). Eylemi yazılmamış bir alarm testte hata veriyor.
- Saklama planı: elle girilen ayar dosyaları (`quota.json`, `team-ids.json`, `rovo-readiness.json`, karar kopyası ve eşitleme hatası işareti) ve kuyruk artık yaşına bakılarak silinmiyor.
- 14 yeni test eklendi (`test_operations.py`).

### Aşama 12.4 · Confluence kararları ve Rovo (yalnızca yerel)

- **12.4.1 Kaynak sınırı:** Okunan sayfa tek siteye, `AA` alanına, 65676 numaralı sayfaya ve `ADR-017` başlığına bağlı. Kimliği tutsa bile başka alandan ya da başka başlıkla gelen sayfa reddediliyor. Kural şeması sürümü sabit (`RULE_SCHEMA = 1`). Analiz raporu kararın hangi kaynaktan geldiğini yazıyor: yerel Markdown kopyası, eşitlenmiş Confluence kopyası ya da canlı sayfa (`sourceLabel`). `python adr.py sources [--live]` kaynakları ve kural özetlerini yan yana gösteriyor.
- **12.4.2 Sürüm:** Eşitlenmiş kopya ne zaman eşitlendiğini (`syncedAt`) taşıyor. Eşitleme başarısız olursa `ADR-017.sync-failed.json` işareti yazılıyor. Bu işaret varken kopya kullanılmaya devam ediyor ama rapor, analiz çıktısı ve PR yorumu onu "son eşitleme başarısız; güncel olmayabilir" diye gösteriyor. Sonraki başarılı eşitleme işareti kaldırıyor. Eski sürüm ve aynı sürümde değişen kural daha önce olduğu gibi reddediliyor.
- **12.4.3 Taslak değerlendirmesi:** `review` artık bir karar veriyor: önerilebilir, insan incelemesi ya da reddedildi. Yanıtla birlikte kanıt paragrafı, önerilen etki ve belirsizlik listesi gösteriliyor. Belirsizlik, bölümdeki çekinceli zorunluluk ("önerilir", "gerekirse"), çelişki ya da istisna ("kaldırılabilir") ve ilgisiz talimat ("yok say", bağlantı) cümleleri için aranıyor. `examples/adr-eval.json` 10 durumluk çevrimdışı değerlendirme kümesi; `python rovo_adr.py evaluate` sonucu `lab-local/rovo-eval.json` dosyasına yazıyor. Rovo'ya giden paketin kod ve hazır kural satırı içermediği testle denetleniyor.
- **12.4.4 İnsan onayı:**
  - Her inceleme taslağın SHA-256 özetiyle `lab-local/rovo-log.jsonl` dosyasına kaydediliyor. Yalnızca kaydı "önerilebilir" olan taslak onaylanabiliyor.
  - Taslak, açık `ARCHGUARD_RULE` satırıyla karşılaştırılıyor (varsayılan: eşitlenmiş kopya, yoksa yerel Markdown; `--explicit` ile başka dosya). Fark varsa onay için karar sahibinin adı gerekiyor (`--owner-approved-by`).
  - İki kural da `examples/published.json → proposed.json` örneğinde çalıştırılıp bulgular yan yana gösteriliyor.
  - Onaylanan pilot dosyası kaynak sayfayı, sürümü, taslak özetini ve karşılaştırma sonucunu başlığında taşıyor. Dosya yürürlüğe girmiyor; yalnızca `--adr` ile kullanılıyor.
  - Rovo kayıt dosyası saklama planında denetim kaydı sayılıyor ve silinmiyor.
- **12.4.5 Erişim:** `python rovo_adr.py readiness` canlı deneme için gereken bilgileri denetliyor: mevcut site, Rovo erişimi, kredi durumu, okuma kapsamı, ücretli deneme açılmayacağı, tek deneme sınırı ve proje sahibinin onayı. Bilgi `lab-local/rovo-readiness.json` dosyasında tutuluyor (şablon: `examples/rovo-readiness.example.json`). Eksik bilgi varsa canlı aşama bekletiliyor (çıkış 1). Şu an bekletiliyor.
- 13 yeni test eklendi (`test_adr_governance.py`).

### Aşama 12.3 · Teamwork Graph ve Jira etkisi (yalnızca yerel)

- **12.3.1 Katalog:** Servis kataloğunda benzersiz `id` ve `repository` alanları var; örnek katalog güncellendi. Sahibi olmayan servis `"team": null` ile yazılıyor, incelenecekler listesine giriyor ve hiçbir uyarı almıyor. Gerçek ekip kimlikleri paylaşılan kataloktan ayrıldı: yerel `lab-local/team-ids.json` dosyasında tutuluyor (`load_catalog(..., team_ids)`, `prepare_alerts.py --team-ids`). `python catalog.py check` paylaşılan katalogda ekip kimliği, yinelenen kimlik ya da eksik alan bulursa bunları bildiriyor.
- **12.3.2 Graph:** Proje ve takım sorgularında sayfalama, tekrar eden imleç, izin hatası ve eksik yanıt testle sınanıyor. Aynı adlı iki ekip, kimlikleriyle ayrı tutuluyor. Graph'a yazma (`mutation`) yapılmadığı testle denetleniyor.
- **12.3.3 Etki taslağı:** Yeni `impact_draft.py` her ekip için tek bir taslak üretiyor. Taslaktaki her etki kanıtına göre sınıflanıyor: doğrudan, zincirleme (her halkası kodda kanıtlı) ya da varsayımsal (bir halkasının kanıtı yok; yalnızca listeleniyor, gönderilmiyor). Aynı döngü bir kez sayılıyor. Her kalemde kural, neden, yol, kanıt ve sonraki adım var. Gönderilebilirlik ekip kimliğine ve kanıta bağlı.
- **12.3.4 Tekrarlanan kayıt:**
  - Jira kaydı depo, PR ve ekipten türetilen kararlı bir etiket taşıyor: `ag-rec-<PR>-<ekip>`.
  - Ortak kayıt defteri aynı anda tek yazıcıya izin veriyor ve oluşturulan kimlikleri saklıyor; böylece gecikmiş dizin kaydı gizleyemiyor.
  - Yanıtı kaybolan bir oluşturma isteği, kayıt kararlı etiketiyle bulunana kadar yeniden denenmiyor.
  - Otomasyon yarım kalan oluşturmayı aynı PR için uzlaştırıyor.
  - Testlerle sınananlar: iki eşzamanlı çalışan, gecikmiş dizin, kaybolan yanıt.
- **12.3.5 KAN:**
  - Kart oluşturma (bildirimiyle birlikte) ve kart güncelleme ayrı onaylara bağlandı. İstemcide iş akışı geçişi yok.
  - `node jira-graph/test/kan-rehearsal.cjs` 15 Aralık Billing denemesini yerelde tekrarlıyor. Prova şu adımlardan geçiyor: onaysız gönderim reddediliyor, kart oluşturuluyor, aynı rapor işlem üretmiyor, düzeltme kartı "Çözüldü" yapıyor.
  - Bu süreçte iş akışı durumu değişmiyor ve hiçbir şey gönderilmiyor.
- 11 yeni test eklendi (5 Python, 6 Node).

### Aşama 12.2 · Bitbucket ve Forge PR doğrulaması (yalnızca yerel)

- **12.2.1 Tetikleyiciler:** Pilot değerleri (depo adı ve kimliği, pilot dalı, 5–9 derleme aralığı) işleyicilerin içinden `forge/src/allowlist.js` dosyasına taşındı. Manifest filtresi bu değerleri tekrarlıyor; bir test ikisinin ayrışmadığını ve işleyicide pilot değeri kalmadığını denetliyor. Aralık yeni PR'lar için kendiliğinden genişlemiyor. Tetikleyici, kuyruk ve Code Insights envanteri [docs/PR-Dogrulama.md](docs/PR-Dogrulama.md) belgesinde.
- **12.2.2 Olay doğrulama:** Kabul edilen olayda depo kimliği, derleme numarası, PR numarası, kaynak ve hedef commit birbirini tutmalı. Tutmayan olay nedeniyle atlanıyor: başka depo, izin listesi dışı, kapalı PR, çatal, eski kaynak commit, eski hedef commit, yinelenen ya da sırası değişmiş derleme. Atlanan olay yazma isteği üretmiyor.
- **12.2.3 Raporun bağlanması:**
  - Her PR sonucu artık kararı veren mimari politikanın kimliğini taşıyor (`policy`).
  - `publish_report.py` politikası olmayan, sonucu belirsiz olan, commit kimliği bozuk olan ya da bulgusu olduğu hâlde "geçti" diyen raporu yayımlamıyor (çıkış 2).
  - PR pipeline'ında analiz aracı, Go motoru, bağımlılıklar, politika ve katalog artık hedef dalın commit'inden alınıyor; PR'ın kendi kopyaları karar vermiyor. `tools/pipeline_sim.py` bunu kötü niyetli bir PR'la sınıyor: zorunlu alanı kaldıran, `archguard.py`'yi her zaman geçecek biçimde değiştiren ve politikayı boşaltan PR yine `FAILED` alıyor. Bulut ortamında 5/5 geçti.
  - PR denetim hattı dosyasını değiştiriyorsa Forge sonucu otomatik kabul etmiyor.
- **12.2.4 Yorum provası:** `node forge/test/rehearsal.cjs` 13 olayı sahte bir istemciyle oynatıyor ve hiçbir şey göndermiyor.
  - İlk olayda tek yorum oluşuyor; yeni commit aynı yorumu güncelliyor; düzeltmede yorum "Çözüldü" olarak kapanıyor.
  - Yinelenen ve eski olaylar hiçbir şey yazmıyor.
  - Eksik rapor önceki sonucu "Sonuç doğrulanamadı" yapıyor; asla "geçti" saymıyor.
  - 39 istek hedefleriyle kaydediliyor (`lab-local/pr-rehearsal.json`), gönderilen istek 0.
- **12.2.5 Canlı sınama planı:** Ön koşullar (mevcut site, belirlenmiş tek test PR'ı, açık onay), denemeden önce toplanacak kanıt, durdurma sorumlusu ve yolu, başarı ölçütü belgede. Canlı deneme yapılmadı. Forge'daki kurulu uygulama hâlâ önceki kodu çalıştırıyor; yeniden yükleme de aynı onaya bağlı.
- 9 yeni test eklendi (5 Python, 4 Node).

### Aşama 12.1.4 · Saklama ve silme

- Yeni `retention.py` ve [examples/retention.json](examples/retention.json). ArchGuard'ın bıraktığı her dosya türünün bir sorumlu rolü ve bir saklama süresi var. Şifreli kasa, eski kasa kopyaları, düz HTML ve JSON raporlar, yama önizlemeleri (kaynak kod içerir), test tarayıcısı profilleri (çerez içerebilir), aktarım kopyaları, sistemin geçici klasöründeki `archguard-*` kopyaları, sürüm paketleri ve günlükler ayrı kurallara bağlı. Politika geçmişi, geri bildirim, silme kaydı, yedekler ve kimlik dosyaları süresiz tutuluyor. CI çıktıları harici olarak işaretli; Bitbucket kendi süresiyle siliyor.
- Temizlik önce listeliyor: `retention.py plan` silinecek her dosyayı türü, sorumlusu, yaşı ve boyutuyla yazıyor ve hiçbir şey silmiyor. Kuralı olmayan dosyalar ayrıca listeleniyor ve silinmiyor. `retention.py apply --plan …` yalnızca son 24 saatte çıkarılmış bir planı kabul ediyor. Yalnızca plandaki ve plandan sonra değişmemiş dosyaları siliyor; `lab-local` ve geçici `archguard-*` klasörleri dışındaki yolları reddediyor. Her çalıştırma `lab-local/retention-log.jsonl` dosyasına yazılıyor.

### Aşama 12.1.5 · Yalıtım denetimi

- Yeni `tools/isolation_check.py`. Aynı üç depoyu taşıyan üç kasa kuruluyor: `acme/alpha`, `acme/beta` ve aynı kuruluş adına sahip `globex/alpha`. İmzalı oturumlarla şunlar sınanıyor: yanlış kuruluş, aynı kimlikli rapor, erişimi kaldırılan kullanıcı, tek kasada anahtar değişimi, silinen rapor, yedekten geri yükleme ve anahtar değişiminden önce alınmış yedek. 22 denetimin hepsi geçti. Sonuç `lab-local/isolation.json` dosyasına yazılıyor.
- Kaynak koda yerleştirilen rastgele bir işaret ile bütün anahtarlar ve oturumlar şu yerlerde aranıyor: çalışmanın ürettiği her dosya (veritabanının ham baytları dahil), her komut çıktısı ve çözülmüş denetim kayıtları. Hiçbiri bulunmadı. Bilerek eklenen bir sızıntının yakalandığı da testle doğrulanıyor.
- Kılavuz: [examples/security.md](examples/security.md#retention). 6 yeni test eklendi.

### Aşama 12.1.3 · Anahtar değişimi

- **Kasa anahtarı değiştirilebiliyor.** `archguard.py secure … rekey` komutu, `ARCHGUARD_VAULT_KEY` (eski) ve `ARCHGUARD_NEW_VAULT_KEY` (yeni) anahtarlarını kullanır. Süresi dolmamış her kaydı ayrı bir dosyaya yeni anahtarla yazar. Kopyadaki her kaydı yeni anahtarla okuyup asıllarıyla karşılaştırır. Doğrulama geçerse kopyayı devreye alır. Eski dosya `vault-keyN.retired.sqlite` adıyla kenara alınır. `retire-key` bu kopyayı siler; bundan sonra eski anahtar hiçbir şeyi açmaz.
- **Anahtar sürümleri:** Kasa anahtar sürümünü ve anahtarın parmak izini saklar. Yanlış anahtar, şifre çözme hatası yerine açık bir mesajla reddedilir: hangi sürümün beklendiği ya da kullanılan anahtarın iptal edildiği söylenir.
- **Kayıt biçimi:** Yeni kayıtlar, çözülmek için kayıt adının bilinmesine gerek olmayan bir biçimle yazılıyor (`fmt 2`). Anahtar sürümü ve kayıt dizini, doğrulanan ek veriye dahil. Eski biçimdeki kayıtlar okunmaya devam ediyor. Eski biçimde süresi dolmamış rapor ya da önbellek kaydı varsa değişim, en geç ne zaman süresinin dolacağını yazarak duruyor; `--drop-legacy` bu kayıtları bırakarak değiştiriyor.
- **Yarım kalan değişim:** Kasa her açılışta, anahtar gerektirmeden, yarım kalmış bir değişimi tamamlıyor ya da geri alıyor ve sonucu `Not:` satırıyla bildiriyor. Kopya ancak tamamen yazılıp doğrulandıktan sonra devreye girdiği için her kesinti tam açılabilen tek bir kasa bırakıyor. Dört kesinti noktası testlerde bilerek yaratılıyor. Yeni anahtar kaybolursa uygulanacak elle geri dönüş adımı kılavuzda yazılı ve test ediliyor.
- **Yayıncı anahtarı değiştirilebiliyor:**
  - `identity.py rotate-issuer` dizini yeni anahtarla yeniden imzalıyor.
  - `secure … enroll --replace` kasayı yeni anahtara geçiriyor, ancak dizin o anahtarla imzalanmışsa; böylece kimse dışarıda kalmıyor. Geçişle birlikte eski anahtarın bütün oturumları reddediliyor.
  - `policy.py store … bind --replace` ve `review.py feedback bind --replace` yalnızca eski anahtarın sahibi tarafından çalıştırılabiliyor.
- **Gizli değerler çalışma klasöründe durmuyor:** `doctor` çalışma klasöründeki dosyalarda kasa anahtarı, yayıncı anahtarı, erişim değeri ve oturum değeri biçimlerini arıyor. Bulursa yalnızca dosya adını yazıyor ve sonucu başarısız sayıyor. Bu bilgisayardaki proje klasöründe hiçbiri bulunmadı.
- `tools/security_demo.py` kasa anahtarını değiştiriyor, eski anahtarın reddedildiğini, raporun yeni anahtarla okunduğunu ve eski kopyanın silindiğini gösteriyor (`keyRotation`).
- Kılavuz: [examples/security.md](examples/security.md#keys). 10 yeni test eklendi.

### Aşama 12.1.2 · Roller ve görevler

- **Bilinen sınır P1 kapandı.** Politika taslağı, onayı, yayını ve geri alması ile inceleme geri bildirimi artık imzalı oturuma bağlanabiliyor. `policy.py store ROOT bind MÜŞTERİ KURULUŞ` ve `review.py feedback bind --store ...` depoyu bir kez bir kuruluşa ve yayıncıya bağlar. Bağlanmış depoda kişi ve rol `ARCHGUARD_SESSION` oturumundan alınır. `--author`, `--actor`, `--approvers` ve `--reviewer` reddedilir; komut satırındaki `--approvers` listesiyle kendine onay yetkisi vermek artık mümkün değil.
- Dört göz kuralı doğrulanmış kişilere uygulanır. Taslağı operatör veya yönetici hazırlar, yönetici onaylar ve yayınlar. Taslağı hazırlayan kişi, yönetici olsa bile kendi taslağını onaylayamaz.
- Her kayıt kullanıcı kimliğini, rolünü ve oturum kimliğini taşır: denetim satırlarında `auth`, `session`, `role` alanları; sürüm kaydında `authorAuth` ve `approverAuth`; geri bildirimde `auth`. Bağlanmış depo, gördüğü en yeni kullanıcı dizini sürümünü saklar.
- Rol–görev eşlemesi tek yerde tanımlı: `identity.TASKS`. Kasanın rol kümeleri artık bu tablodan türetiliyor (eski kümelerle birebir aynı olduğu testle doğrulandı). Denetçi yalnızca okur; inceleyici yalnızca rapor özetini görür ve geri bildirim verir. `python identity.py roles` tabloyu gösterir. Kılavuzdaki tablo bir testle koddan karşılaştırılır.
- Bağlanmamış depolar eskisi gibi adla çalışır, ama her değişiklikte adın doğrulanmadığını belirten bir uyarı yazar.
- İkinci kişinin ayrı hesabı ve erişim kaldırma senaryosu adım adım planlandı ([examples/security.md](examples/security.md#roles)). Gerçek bir ikinci kişiyle yapılacak deneme R4 olarak açık.
- 6 yeni test eklendi.

### Aşama 12.1.1 · Kimlik sınırı

- Yeni `identity.py`. Kimlik, yayıncının imzaladığı oturumdan alınır (Ed25519). Oturum müşteriyi, kuruluşu, kullanıcıyı, rastgele bir oturum kimliğini ve en fazla 12 saatlik geçerlilik süresini taşır. Rol oturumda değildir; kuruluşun imzalı kullanıcı dizininden (`directory.json`) her istekte okunur.
- Komut satırına yazılan müşteri ve kuruluş adı artık yetki kanıtı değildir. Bir kuruluşun geçerli oturumu başka bir kuruluşu açmaz; aynı kullanıcı adı orada da kayıtlı olsa bile (`wrong-organization`).
- Kullanıcı dizini elle değiştirilirse imza bozulur ve reddedilir. Daha eski bir imzalı kopyanın geri konması reddedilir; kasa gördüğü en yeni sürümü saklar. Başka bir anahtarla imzalanmış dizin ve oturum da reddedilir.
- Rol değişikliği bir sonraki istekte geçerli olur. Erişimi kaldırılan kullanıcının açık oturumları sonraki istekte kapanır; erişimi geri verilse bile eski oturumlar açılmaz. Tek bir oturum da iptal edilebilir.
- `archguard.py secure ... enroll` kasayı yayıncının açık anahtarına bağlar. Bağlanmış kasa, `access.json` dosyasındaki ortak erişim değerlerini artık kabul etmez; eski yönteme geri dönülmez. Bağlanmamış kasalar eskisi gibi çalışır.
- Denetim kaydında işlemi yapan kişi kullanıcı kimliğiyle görünür (`actor`, `auth: session`). Reddedilen işlemlerin nedeni `reason` alanına yazılır. Oturum değerleri hiçbir dosyaya yazılmaz; yayıncı anahtarı ve oturum ortam değişkenleri süreç başlarken okunup kaldırılır.
- `tools/security_demo.py` aynı akışı iki kuruluşta çalıştırır. Sonuçlar `lab-local/security.json` dosyasındaki `sessions` alanına yazılır: yanlış kuruluş reddedildi, kasa bağlandıktan sonra ortak erişim değeri reddedildi, erişimi kaldırılan kullanıcı bir sonraki istekte reddedildi.
- Kılavuz: [examples/security.md](examples/security.md#sessions). 11 yeni test eklendi.
- **Windows doğrulaması (19 Aralık).** `security_demo.py` oturumlu akışı geçti: yanlış kuruluş, bağlı kasada ortak erişim değeri ve erişimi kaldırılan kullanıcı reddedildi. Katı test bir hata buldu: yeni bir testte dosya metin kipinde yazıldığı için Windows satır sonu ekledi ve beklenen özet tutmadı. Hata testteydi; asıl kod dosyaları bayt olarak yazıp okuyor. Test bayt yazacak şekilde düzeltildi. Düzeltmeden sonra Windows 11'de (Python 3.13.14) katı test 252 testin hepsini atlamadan geçti; Node testleri ve ölçümler de geçti (`lab-local/check.json`).
- `python tools/project.py check` sonucunu artık `lab-local/check.json` dosyasına da yazar: Python, Node ve ölçüm adımlarının durumu. Katı testin ayrıntıları `lab-local/strict-tests.json` dosyasına yazılır: başarısız testler, atlamalar ve nedenleri. Konsol kaydı kaybolsa da sonuç okunabilir.

## 0.12.0-rc.1 · Yerel sürüm adayı · 19 Aralık 2026

0.10.0-rc.1'den bu yana yapılan aşamalar (10.1–12.0.4) bu sürüm adayında toplandı. Aday Linux ve Windows'ta temiz kurulumdan geçti. Dağıtılmadı, etiketlenmedi ve uzak depoya gönderilmedi. Bilinen sınırlar [docs/Bilinen-Sinirlar.md](docs/Bilinen-Sinirlar.md) dosyasında listeleniyor.

### Aşama 12.0.5 · Devir provası ve yayın kararı

- `python tools/release.py handover` yeni bir ekip üyesinin elindeki iki doğrulanmış paketle (önceki ve yeni) devri prova eder. Paketler ayrı bir klasörde `releases/<sürüm>-<commit>/` altına yan yana kurulur; etkin sürümü `current.json` gösterir. Bitbucket pipeline'ındaki PR adımı, ayrı bir örnek müşteri deposunda aynı varsayılan yollarla çalıştırılır. Örnek PR, ödeme sözleşmesinden zorunlu `currency` alanını kaldırır; billing etkisinin bulunması beklenir.
- Analiz ve geri dönüş bulut erişimi olmadan çalışır. Belirteç, parola, Atlassian, Bitbucket ve GitHub adlı ortam değişkenleri çıkarılır; yalnızca adları rapora yazılır. Code Insights gönderimi kapatılır, vekil sunucu ayarları kaldırılır. Python ve Node süreçleri, yerel olmayan her bağlantıyı ve DNS sorgusunu reddedip kaydeden bir engelle başlar. Engel önce kendisi sınanır: Atlassian ve Bitbucket'a bilerek yapılan istekler engellenip kaydedilmezse prova durur.
- Sıra: önceki sürümü kur ve analiz et → yeni sürüme geç ve analiz et → önceki sürüme geri dön (yeniden kurulum yok) → eski kurulumun dosyalarını manifestle karşılaştır → yeniden analiz et. Geri dönüşteki rapor ilk raporla aynı olmalı ve analiz sırasında hiç ağ girişimi olmamalı.
- `python tools/release.py history-check` gönderilecek bütün Git geçmişini (her daldaki her dosya sürümünü) sır biçimli içerik için tarar ve commit yazarlarını listeler. Kontrol, tek bir yanlış alarm buldu: 12.0.1 testindeki sahte değer. Bu değer incelendi ve gerekçesiyle `tools/history-exemptions.txt` dosyasına yazıldı. Muafiyet içeriğe bağlıdır; dosya değişirse yeniden denetlenir.
- [docs/Yayin-Karari.md](docs/Yayin-Karari.md): push ve etiket için seçenekler, öneriler, ön kontrol listesi ve geri dönüş yolu. Karar proje sahibinde; hiçbir şey gönderilmedi, etiket oluşturulmadı.
- **Windows'ta prova geçti (19 Aralık, 24,8 sn).** Önceki paket `de33328`, yeni paket `8a28aec` (içerik özeti `bf01dd4fea1e2edede53c261efe64c716272ed36e3fccb6527376a6850e718c5`, ZIP SHA-256 `d50bbe0334ba691a60e3151dbe6b2370ac1470a3eb7f1d1aa90e236430732fee`; ikisi de Linux'takiyle aynı). 17 adımın hepsi geçti: ağ engeli Atlassian ve Bitbucket isteklerini engelledi, üç analiz de billing etkisini buldu, geri dönüşte eski kurulumun 272 dosyası manifestle aynıydı ve rapor ilk çalıştırmayla birebir aynıydı, analiz sırasında 0 ağ girişimi oldu. Ortamdan yalnızca `SESSIONNAME` değişkeni çıkarıldı. Bu Windows oturum adıdır, sır değildir; ad eşleşmesi temkinli tutulduğu için çıkarıldı. İki paket arasındaki fark yalnızca sürüm araçlarındaydı, analiz kodu aynıydı. Bu yüzden prova geri dönüş mekanizmasını kanıtlar; davranışı değişen bir sürümden dönmeyi kanıtlamaz.
- 6 yeni test eklendi.

### Aşama 12.0.4 · Sürüm paketi

- Sürüm numarası tek yerde tanımlanıyor: `package.json`. `python tools/release.py version` bu numaranın `package-lock.json` içindeki iki alanda, README'deki sürüm satırında ve CHANGELOG'un en üst başlığında aynı olduğunu denetler. `--set` ilk üç yeri birlikte günceller; CHANGELOG girdisi elle yazılır. Önceki "Yayımlanmamış" başlıkları bu sürümün altına alındı.
- `python tools/release.py package` paketi yalnızca commit'li kaynaktan üretir. Commit'lenmemiş değişiklik, envanter sorunu veya sürüm tutarsızlığı varsa durur.
- Pakete girecek dosyaları `tools/release-allowlist.txt` belirler. İzlenen her dosya bir "al" veya gerekçeli "dışarıda bırak" kuralına uymalı. Hiçbir kurala uymayan yeni dosya ve hiçbir dosyaya uymayan kural paketi durdurur. `lab-local/`, `.ci-bin/`, `node_modules/` ve `__pycache__` kuraldan bağımsız olarak hiçbir pakete girmez. Kritik modüllerden biri dışarıda kalırsa paket üretilmez.
- Çıktılar `lab-local/release/` altına yazılır: `ArchGuard-AI-<sürüm>.zip` ve `sha256sum -c` ile denetlenebilen `.zip.sha256`. Arşivin içindeki `RELEASE-MANIFEST.json` her dosyanın SHA-256 özetini, boyutunu, commit'i ve dışarıda bırakılan dosyaları gerekçeleriyle listeler. İçerik özeti yalnızca commit'e ve izin listesine bağlıdır, bu yüzden her makinede aynı çıkar. ZIP dosyasının kendi özeti aynı makinede tekrar üretildiğinde aynıdır, ancak farklı zlib sürümleri arasında farklı olabilir.
- `python tools/release.py verify-package <zip>` paketi yeni bir klasöre açar ve şunları yeniden denetler: SHA-256 özeti, güvenli arşiv yolları (mutlak yol, `..`, bağlantı, yinelenen ad yok), her dosyanın manifestle birebir uyuşması, sürüm tutarlılığı, yerel veri ve sır biçimli içerik olmaması, makineye özgü yol olmaması, kritik modüllerin varlığı, bütün Python dosyalarının derlenmesi ve yerel içe aktarmaların paket içinde çözülmesi, JavaScript `require`/`import` hedeflerinin bulunması ve paketlerin `package.json` içinde tanımlı olması, belge bağlantılarının paket içinde çözülmesi. Eski 0.10.0-rc.1 arşivindeki gibi eksik bir modül bu adımda yakalanır.
- `python tools/release.py clean-check --package <zip>` temiz kurulumu commit yerine doğrulanmış paketle yapar.
- Yol haritası PDF'i pakete girer, çünkü README ona bağlantı veriyor. PDF'i yeniden üretmek için gereken `reportlab` artık `requirements-docs.txt` ile sabitlendi (`python tools/project.py docs`); daha önce sabitlenmemişti ve bunu paket doğrulaması yakaladı.
- **Doğrulandı (19 Aralık).** Commit `de33328` için Linux'ta ve Windows'ta aynı paket üretildi: içerik özeti `f784d8091a0ccc829609ddba5fb39c0238144537511ae8232c57a67d258f3eee`, ZIP SHA-256 `383a22f6f663dffc5221a47416b08ad617dbb5d2060d6d6c514e76b7474d14bb`, 272 dosya. Windows'ta `clean-check --package` paketi doğrulayıp ondan kurulum yaptı; 235 Python testi atlanmadan geçti, Node testleri, demolar ve doğruluk ölçümü de geçti. Bu özetler bilinen sınır O5 için ikinci kayıttır.
- 7 yeni test eklendi.

### Aşama 12.0.3

- **Bilinen sınır K3 kapandı.** Altı tarayıcı da ayrıştırılamayan bir kaynak dosyasını artık analizi durdurmadan atlar ve dosya, satır ve neden bilgisiyle `unparsed` olarak raporlar. Java'da hatalı derleme birimi kurtarılmış ağaçtan taranmaz, böylece sahte bağlantı oluşmaz. Mimari sonuçta `coverage.unparsedFiles` görünür ve uyum "tam" değil "kısmi" sayılır. Varsayılan çıkış kodu yine başarısızdır, ancak artık eksiksiz bir raporla birlikte. `--allow-unparsed` bu durumu uyarıya indirir.
- **Hata düzeltmesi.** PR modunda "çözülemedi" kayıtları depoya göreli yola çevrilmiyordu; raporda geçici klasör yolu kalıyordu (11.6'dan beri). Düzeltildi. Çoklu depo taramasında ayrıştırılamayan dosyalar da depo bilgisini taşır.
- `python tools/project.py check --strict` atlanan her Python testini başarısız sayar. `--allow-skip METİN` belirli bir atlama nedenini bilinçli olarak kabul eder.
- `python tools/release.py clean-check` yalnızca commit'li kaynakları yeni bir klasöre açar. Orada kurulumu, altı ayrıştırıcının kurulumunu, `doctor --strict`'i, katı testi, Node testlerini, tüm demoları ve doğruluk ölçümünü çalıştırır. Üretilen raporlarda klasörün mutlak yolu geçiyorsa başarısız olur. Sonuç `lab-local/clean-check.json` dosyasına yazılır. `--reuse-parsers` ayrıştırıcıları indirmek yerine kopyalar; bu durumda indirme adımı sınanmamış sayılır ve raporda belirtilir.
- Araç zinciri kaydına Windows'ta ölçülen sürümler işlendi: Python 3.13.14, Git 2.56.1, Node 24.20.0, npm 11.19.0, Go 1.27.5, JDK 21.0.13. README'deki eski "Node 26" kaydı düzeltildi.
- **Hata düzeltmesi (Windows, CRLF).** Windows'ta Git varsayılan olarak `core.autocrlf=true` ile çalışır; kaynaklar CRLF satır sonlarıyla açılır. Bu durumda iyileştirme yamaları da CRLF taşır ve panodaki yama önizlemesi her satırın ardından boş bir satır gösteriyordu. Önizleme artık satırları `\r?\n` ile böler. İndirilen yama dosyası kaynakla aynı satır sonlarını korur ve CRLF kaynakta da onaylanıp uygulanabilir (yeni test). `clean-check` bu ayarı raporda not olarak gösterir. Hata ilk kez Windows'taki temiz kurulum denetiminde yakalandı; çalışma kopyasında görünmüyordu çünkü oradaki dosyalar LF idi.
- **Chrome testi tarayıcıyı kendisi bulur.** Önceden test yalnızca `ARCHGUARD_BROWSER` değişkeni ayarlıysa çalışıyordu; yeni açılan bir konsolda atlanıyor ve `clean-check` katı testte başarısız oluyordu. Artık Chrome, Chromium veya Edge önce PATH'te, sonra standart kurulum klasörlerinde aranır (Windows: Program Files, Program Files (x86), LocalAppData; macOS: /Applications). `ARCHGUARD_BROWSER` hâlâ önceliklidir; yanlış bir yol gösteriyorsa test sessizce başka tarayıcıya geçmez, nedeni raporlanır. `ARCHGUARD_BROWSER=off` testi kapatır. `doctor` bulunan tarayıcıyı ve nasıl bulunduğunu gösterir.
- **Hata düzeltmesi.** `clean-check`, Türkçe Windows konsolunda `doctor` çıktısındaki Türkçe harfleri bozuk gösteriyordu. Alt süreçler artık UTF-8 ile çalıştırılıyor.
- **Windows'ta temiz kurulum geçti** (19 Aralık, commit `dfe0115`, 242 sn). Ortam: Windows 10.0.26300, Python 3.13.14, Go 1.27.5 (`.ci-bin/go`), Node 24.20.0, JDK 21.0.13, Chrome standart klasörden bulundu, Git `core.autocrlf=true`. Altı ayrıştırıcı indirilerek kuruldu. Katı testte 228 Python testi geçti, atlanan yok. Ardından Node testleri, tüm demolar, doğruluk ölçümü ve yol sızıntısı denetimi de geçti. Bu denetim iki gerçek sorunu yakaladı (CRLF yama önizlemesi ve tarayıcı bulma); ikisi de yukarıda düzeltildi.
- 16 yeni test eklendi; 4 eski test yeni davranışa göre güncellendi.

### Aşama 12.0.2 · Araç zinciri ve Windows doğrulaması

- `python tools/project.py doctor` gerekli araçların (Python ≥3.10, Git ≥2.30, Node ≥20, npm ≥10, Go ≥1.22) ve isteğe bağlı JDK ≥17'nin sürümünü, yolunu ve doğrulanmış sürümleri gösterir. Ayrıca altı ayrıştırıcı paketini ve Chrome testinin durumunu listeler. Eksik veya eski araç için kurulum komutu önerir. Gerekli araç eksikse başarısız olur. `--strict` isteğe bağlı eksikleri de başarısız sayar; `--json-out` sonucu kaydeder.
- Aynı komut sürüm sabitlemeyi de denetler. `requirements*.txt` satırları tam sürüme sabit olmalı (`==`). Üç npm kilidi `lockfileVersion 3` olmalı ve `package.json` ile birebir tutarlı olmalı; aralıklı sürüm (`^`, `~`) kabul edilmez. İki Forge manifesti `nodejs22.x` kullanmalı. Bugünkü durum: hepsi tutarlı.
- Windows'ta tam kontrol (Windows 10.0.26300, Python 3.13 Microsoft Store, JDK 21.0.13, Chrome): 207 Python ve 22 Node testi geçti, atlanan test yok. JDK kurulmadan önceki ilk çalıştırmada 9 JDK testi atlanmıştı.
- JDK artık PATH ve `JAVA_HOME` dışında standart kurulum klasörlerinde de aranır: Windows'ta Eclipse Adoptium, Microsoft, Oracle, Zulu, Amazon Corretto ve BellSoft; macOS'ta JavaVirtualMachines; Linux'ta `/usr/lib/jvm`. 17'den eski sürümler atlanır, en yeni sürüm seçilir. Böylece JDK'yı kurduktan sonra yeni konsol açmadan da Java analizi çalışır. Bulunamazsa hata mesajı yeni konsol açmayı veya `winget install EclipseAdoptium.Temurin.21.JDK` komutunu önerir.
- `python tools/project.py` komut verilmeden çalıştırıldığında sık kullanılan komutları Türkçe listeler.
- 8 yeni test eklendi.

### Aşama 12.0.1

- `python tools/release.py inventory` çalışma kopyasındaki her dosyayı dört gruba ayırır: sürüme girecek kaynak, yeniden üretilebilir (`.ci-bin`, `node_modules`, `jira-graph/static/app.js`, önbellekler), yerel veri (`lab-local`) ve incelenecek. İncelenecek dosya kaldıkça sürüm hazır sayılmaz.
- Envanter ayrıca şunları sürüm engeli sayar: sır biçimli içerik (değer yazılmaz), kodun yalnızca yerelde bulunan bir dosyaya başvurması, belgelerde eksik veya Git dışı dosyaya bağlantı, makineye özgü mutlak yol ve 5 MB üzeri izlenen dosya. Sonuç isteğe bağlı olarak JSON'a yazılır.
- Proje klasöründe ilk envanter: 259 kaynak, 7 yeniden üretilebilir kalem, 1 yerel veri dizini. Sorun yok. Windows'ta büyük/küçük harf ayrımı olmadığı için ortaya çıkan yanlış eşleşme giderildi.
- `.git` içinde birikmiş 12 artık kilit dosyası temizlendi.
- 3 yeni test eklendi.

### Bilinen sınır K1 kapandı: yapılandırılabilir olay SDK'ları

- Go, Python ve TypeScript tarayıcıları artık olay yayımlayan ve dinleyen fonksiyonları sabit bir pilot kütüphanesinden değil, `events_config.py` yapılandırmasından alır. Yapılandırma `--events-config` (archguard, `pr`, `workspace`, `policy.py preview`, `accuracy.py`) veya `ARCHGUARD_EVENTS_CONFIG` ortam değişkeniyle verilir. Pilot SDK'ları `"includeDefaults": false` denmedikçe tanınmaya devam eder; yapılandırma verilmediğinde davranış değişmez.
- Desteklenen kalıplar: adla içe aktarılan fonksiyon (`emit("t", p)`), içe aktarılan modül, ad alanı veya varsayılan nesnenin metodu (`bus.emit(...)`) ve Python'da yapılandırılmış istemci sınıfının yerel veya modül değişkenindeki örneği (`producer = Producer(...)`, `producer.produce("t", ...)`). Konu konuma, Python anahtar sözcüğüne (`topic=`) veya TypeScript nesne özelliğine (`send({topic: "t"})`) göre okunur. Konu listeleri her konu için ayrı bağlantı üretir. Çözülemeyen konu, mevcut kurala göre "çözülemedi" olarak bildirilir.
- Yapılandırma sıkı doğrulanır: bilinmeyen alan, yinelenen kimlik, dile uymayan seçenek veya geçersiz ad açık bir hatayla reddedilir. Raporlar kullanılan SDK'ları ve yapılandırma özetini `eventSdks` altında kaydeder. Çoklu depo önbelleği yapılandırma değişince eski taramaları kullanmaz.
- Doğruluk veri kümesine şirket kütüphanesi ve Confluent Kafka benzeri istemci kullanan 17 vaka eklendi (`examples/accuracy/events.json`). Yapılandırma olmadan 12 bağlantı kaçırılıyor ve 3 dinamik çağrı sessiz geçiyor. Yapılandırmayla 59 doğru bulgu, 0 yanlış alarm, 0 kaçırma ve 19/19 bildirilen belirsiz vaka var.
- Go analiz aracı değişti. `python tools/project.py setup` ile yeniden derleyin.
- 7 yeni test eklendi. Temiz Linux kurulumunda 201 Python ve 22 Node testinin hepsi geçti.
- Geride kalan daha dar sınırlar `docs/Bilinen-Sinirlar.md` içinde K1a olarak listelendi.

### Aşama 11.7

- `review.py` bir ArchGuard raporundan geliştirici inceleme paketi üretir. Özet, yeni ihlalleri mevcut borçtan ayırır ve sözleşme bulgularını, kapanan ihlalleri, etkilenen servisleri, en yüksek riski ve önerilen inceleme sırasını gösterir. Eksik veri uyarıları filtrelerden bağımsız olarak hep görünür: kapsam eksikliği, temel karşılaştırmanın olmaması, katalog dışı servis, eski sürüme ait kanıt.
- Her bulgunun kararlı bir kimliği var (`A-…`, `C-…`). Kanıtta depo, sabit commit, depo köküne göre yol, satır ve kural sürümü yer alır. Kaynak satırı yalnızca depo içindeyse ve o commit'te okunabiliyorsa gösterilir. Depo dışındaki dosyanın yalnızca adı görünür. Satır o sürümde yoksa "eski sürüme ait" olarak işaretlenir. `--no-excerpts` kaynak satırlarını tamamen çıkarır.
- Sözleşme bulgularında etki zinciri yayıncıdan başlayıp her serviste ekip ve kanıt satırıyla görünür. Para birimi örneğinde zincir `payments → billing → invoice → ledger → notifications` şeklindedir.
- `review.py feedback add` yanlış alarm, beklenen istisna veya gerçek hata kararını gerekçe, inceleyen ve en fazla 180 gün sonraki gözden geçirme tarihiyle kaydeder. Geri bildirim kuralı, önemi veya durumu değiştirmez. Kural sahibine sayısal bir özet olarak gider. Tarihi gelen geri bildirim uyarı olur.
- İnceleme sayfası (`--html-out`) internet bağlantısı gerektirmez. Klavyeyle kullanılabilir ("Bulgulara geç" bağlantısı, görünür odak), dar ekrana uyar, durumları renkten bağımsız işaret ve metinle gösterir (▲ YENİ, ● MEVCUT BORÇ). Uzun servis adları satırı taşırmaz. `--markdown-out` PR yorumu için kısa özet yazar. Demo `lab-local/Review.html` dosyasını da üretir.
- `archguard.py remediate --test-command` projenin testlerini kaynak kökünün geçici kopyasında, yamadan önce ve sonra çalıştırır. Geçen testleri bozan yama aday listesinden çıkarılır, elle yapılacak adım olarak listelenir ve onaylanamaz. Testler yamadan önce de başarısızsa sonuç güvenilmez olarak işaretlenir. Çalışma ağacı hiç değişmez.
- `docs/Bilinen-Sinirlar.md` bugüne kadar bilinen tüm sınırları, şimdilik uygulanan güvenli davranışı ve ele alınacakları aşamayı tek listede toplar.
- 9 yeni test eklendi. Temiz Linux kurulumunda 194 Python ve 22 Node testinin hepsi geçti; yalnızca isteğe bağlı Chromium testi atlandı.

### Aşama 11.6

- `examples/accuracy/` altı dilde etiketli referans veri kümesidir: Go, TypeScript, Python, Java, C# ve Rust. Her dilde doğru bağlantılar, sahte eşleşmeler (metin içi, yorum, gölgelenmiş fonksiyon) ve çalışma anında belirlenen konu ve URL'ler vardır. Ek olarak Protobuf, OpenAPI ve GraphQL için 11 sözleşme değişikliği bulunur. Beklenen satırlar kaynaktaki `ACC[kimlik]` işaretlerinden okunur. Toplam 72 bağlantı ve 11 sözleşme vakası.
- `python accuracy.py` (veya `python tools/project.py accuracy`) dil ve bağlantı türü bazında doğru bulgu, yanlış alarm, kaçırılan ilişki ile bildirilen ve sessiz kalan belirsiz vakaları ölçer. Kritik vaka sessiz geçerse, referansa göre gerileme olursa veya bir dil araç eksikliğinden ölçülemezse başarısız olur. HTML ve JSON rapor üretir.
- İlk ölçüm `examples/accuracy/baseline-initial.json` dosyasında: 35 doğru, 0 yanlış alarm, 3 kaçırılan bağlantı. Kaçırılanlar Python, TypeScript ve Go'daki sabit konulardı. Ayrıca altı dilin hepsinde dinamik konular sessiz geçiyordu. Bu açıklar kapatıldı. Güncel referans `baseline.json`: 47 doğru, 0 yanlış alarm, 0 kaçırılan. 16 belirsiz vakanın hepsi bildirildi, sessiz geçen yok.
- Altı tarayıcı, konusu çalışma anında belirlenen olay çağrılarını artık `unresolved` olarak bildirir. Python, TypeScript ve Go aynı dosyadaki değişmez metin sabitlerini çözer. Yeniden atanan değişkenler ve başka modülden gelen sabitler bilerek çözülmez; bunlar çözülemedi olarak bildirilir.
- Mimari sonuç `coverage` bölümünü içerir: çözümlenen ve çözümlenemeyen bağlantı adayı sayısı, açıkça yazılmış payda ve eksik servisler. `compliance` alanı tam uyum, kısmi kapsam, ihlal veya ölçülemedi durumunu gösterir. Çözümlenemeyen bağlantı ya da yayıncısı bulunamayan konu varsa 100 puan "tam uyum" olarak sunulmaz. Katalogla birlikte kritik servislerdeki boşluklar ayrıca listelenir. `--require-coverage` bu durumda sonucu başarısız yapar.
- Çoklu depo taramasında çözümlenemeyen bağlantılar da depo bilgisini taşır.
- Bilinen sınır: ayrıştırılamayan kaynak dosyası analizi hatayla durdurur. Bulgu sessizce kaybolmaz, ama bu durum henüz ayrı bir kapsam durumu olarak sayılmıyor. 12.0.3'te ele alınacak.
- Etki zinciri testleri eklendi: birden fazla doğrudan tüketici, alanı okumayan abone, döngüler, farklı depolarda aynı olay adı, katalog dışı servis. Bir öneri servisin katalogdaki ekibi dışında bir ekibe giderse hata sayılır.
- Go analiz aracı güncellendi. Eski derlenmiş araç anlaşılır bir hatayla reddedilir. `python tools/project.py setup` ile yeniden derleyin.
- 15 yeni test eklendi. Temiz bir Linux kurulumunda (Go 1.24, JDK, Node 22, tüm ayrıştırıcılar) 185 Python ve 22 Node testinin hepsi geçti; yalnızca isteğe bağlı Chromium testi atlandı.

### Aşama 11.5.4–11.5.5

- `python policy.py preview` kaynakları bir kez tarar. Ardından yürürlükteki ve aday politikayı aynı sonuç üzerinde karşılaştırır. `--revision` ile kaynaklar çalışma ağacına dokunmadan belirli bir Git commit'inden okunur. Yeni, kapanan, istisnaya alınan ve değişmeyen ihlaller ile önemi değişen bulgular servis ve takım bazında listelenir. Önizleme politika deposuna ve dış sistemlere yazmaz.
- Politikaya süreli `exceptions` eklendi. Her istisna kural kimliği, tüketici, sağlayıcı, sahip, gerekçe ve bitiş tarihi ister. Bitiş günü dahil geçerlidir. Süresi dolan istisna kendiliğinden uygulanmaz ve ihlal yeniden başarısız sayılır. Kullanılmayan istisnalar raporlanır. Alt kapsam, üst kapsamdaki zorunlu kurala istisna tanımlayamaz.
- Süresi dolmuş istisna içeren taslak oluşturulamaz.
- `policy.py store rollback --actor --reason` önceki yürürlükteki sürüme tek atomik işlemle döner. İşlem için yayın yetkisi ve gerekçe gerekir. Hem yayın hem geri alma denetim kaydına yazılır. Geri alınan sürümü temel alan taslaklar eski sayılır.
- İstisna kapsamındaki ihlaller puandan düşülmez, yalnızca başarısızlık sonucundan çıkarılır. Rapor satırlarında sahip ve bitiş tarihiyle gösterilir.
- 14 yeni test eklendi. Toplam 36 politika testi geçiyor.

### Aşama 11.5.1–11.5.3

- `policy.py` ile sürümlü `archguard.policy/v1` şeması eklendi. Her kuralın sabit kimliği, gerekçesi, önem derecesi, zorunluluk düzeyi, sorumlu ekibi ve varsa ADR bağlantısı vardır. Katman, döngü ve tanımsız servis denetimleri de kendi kimlikleriyle (`AG-LAYER`, `AG-CYCLE`, `AG-UNMAPPED`) raporlanır.
- `python policy.py upgrade` eski `layers/allows/forbidden` dosyasını kayıpsız dönüştürür. Eski ve yeni biçim aynı bağımlılıkları, puanı ve çıkış kodunu üretir. Analiz, panel ve PR akışı iki biçimi de kabul eder.
- `python policy.py merge` kuruluş, takım ve depo politikalarını birleştirir. Aynı öncelikteki çelişkiler reddedilir. Alt kapsam zorunlu bir kuralı kapatamaz, tavsiyeye indiremez ve önemini düşüremez. Ayrıca üst kapsamın katman modelini genişletemez. Her kararın hangi dosyadan geldiği `origin.sources` içinde, `--explain` ile de komut satırında görünür.
- `python policy.py store` taslak, onaylı, yürürlükte ve geçmiş sürümleri içerik özetiyle tutar. Taslağı hazırlayan kişi onu onaylayamaz. Yürürlükteki sürüm değiştikten sonra eski temele dayanan taslak yayınlanamaz. Sonradan değiştirilen sürüm dosyası reddedilir ve her işlem `audit.jsonl` dosyasına yazılır.
- v1 politikayla üretilen raporlar `architecture.after.policy` altında politika kimliğini, sürümünü ve özetini taşır. İhlal satırları kural kimliğini ve önem derecesini gösterir.
- Örnek kapsam dosyaları `examples/policies/` altında. 22 yeni test eklendi.

### Aşama 11.1

- Döngü araması güçlü bağlı bileşenlerle sınırlandı. Etki sıralaması ortak alt yolları tekrar hesaplamadan servis ve takım kümelerini birleştirir.
- PR ve çoklu depo analizlerinde kaynak nesneleri artık Git'ten en fazla 64'lü gruplarla okunur.
- `python tools/project.py scale` ile gerçek Git dizinlerinde sentetik yük ölçümü, seri ve paralel sonuç eşitliği, CPU ve bellek örneklemesi, yapılandırılabilir performans eşikleri ve çevrimdışı raporlar eklendi.

### Aşama 11.0

- `python tools/project.py readiness` ile çevrimdışı derleme, altı dilde yama regresyonu, sentetik yük deneyi, ortam izolasyonu ve hata kurtarma kontrolleri eklendi.
- Çoklu depo taramasında `--workers` artık 1 ile 4 arasında ayarlanabilir. Varsayılan değer 1'dir.
- Windows x64 için proje dizinine kurulan Rust ve C# derleyicileri ile HTML ve JSON hazırlık raporları eklendi.

### Aşama 10.9

- `archguard.py migrate` açık bir modül eşlemesini TypeScript, Go, Python, Java, C# ve Rust dosyalarında AST ile doğrular.
- Çok dosyalı Git yaması geçici kopyada topluca sınanır. Panel etkilenen satırları, puan farkını ve risk gerekçelerini gösterir.
- Onaylı uygulama için yerel yedek, başarısız dosya yazımında geri yükleme ve `--rollback` eklendi.

### Aşama 10.8

- `archguard.py remediate` Python servisleri arasındaki dolaylı içe aktarmalar için tek dosyalık Git yamaları üretir.
- Git uygulama kontrolü, AST karşılaştırması ve önceki grafiğe göre mimari regresyon denetimi eklendi.
- Düzeltmeler sayfasında kod farkı incelenebilir ve yama indirilebilir. Kaynağı değiştirmek için ayrıca yerel `--approve` komutu gerekir.

### Aşama 10.7

- Çoklu depo raporlarına başlangıç ve hedef mimarisini içeren dijital ikiz eklendi. `--timeline` ile ara sürümler tanımlanabilir.
- Panelde sürüm karşılaştırması, uyum eğilimi, döngüler, sahiplik ve etki alanına göre servis sıralaması gösterilir.
- Her sürümde servis ya da seçili bağlantı kaldırma senaryosu yerel olarak hesaplanır. `python tools/project.py demo --twin` dört sürümlük örneği üretir.

### Aşama 10.6

- `archguard.py workspace` komutu birden fazla yerel Git deposundaki kaynakları, olay sözleşmelerini ve API tanımlarını karşılaştırır.
- Kaynak taramaları Git dizin kimliğine göre yeniden kullanılır. Güncel sahiplik ve mimari kurallar her çalışmada uygulanır.
- Panele depo özeti ve depo filtresi, yerel demoya üç depolu `--workspace` senaryosu eklendi.

### Aşama 10.5

- `--api-root` ile Protobuf, GraphQL ve OpenAPI işlemleri ve istemci çağrıları mimari grafiğe eklendi.
- Yerel `--api-base` karşılaştırması ve PR denetimi, yeni katman ihlali olmasa da uyumsuz API değişikliklerini raporlar.
- `python tools/project.py demo --api` ile üç protokolü kapsayan örnek ve çevrimdışı panel eklenir.

### Aşama 10.4

- Rust için yerel ve PR taramalarına `--rust-root` eklendi. Tree-sitter kaynak kodunu, TOML ayrıştırıcısı yerel Cargo bağımlılıklarını okur.
- Axum ve Actix Web rotaları, reqwest çağrıları ve rdkafka olayları kaynak satırlarıyla izlenebilir.
- Altı dilli örnek, Rust dil etiketi ve `cargo` filtresi eklendi.

### Aşama 10.3

- C# Tree-sitter taraması, ASP.NET Core rotaları, HttpClient, MassTransit ve RabbitMQ bağlantıları eklendi.
- `--csharp-root` yerel ve PR modlarında kullanılabilir. Ad alanları ve proje referansları ayrı izlenir.
- `python tools/project.py demo --java --csharp` ile beş dilli örnek üretilir.

### Aşama 10.2

- JDK AST ile Java servisleri, Spring HTTP çağrıları, REST rotaları ve Kafka bağlantıları analiz edilir.
- Yerel ve PR analizinde `--java-root`, örnek üretiminde `demo --java` kullanılabilir.
- Panelde Java etiketi ve REST rota filtresi yer alır.

### Aşama 10.1

- Python AST taraması `--python-root` ile yerel ve PR analizine eklendi.
- Go, Python ve TypeScript arasında çalışan örnek olay zinciri, HTTP döngüsü ve modül eşlemeleri eklendi.
- Panel, analiz kanıtlarındaki dosya uzantılarından belirlenen dilleri servis kartlarında gösterir.

## 0.10.0-rc.1 · Yerel sürüm adayı

- Go ve TypeScript analizleri, mimari erozyon denetimi, sözleşme bulguları ve takım etkisi yerel pakette toplanır.
- Çevrimdışı panel bağımlılık haritası, geçmiş, simülasyon, düzeltme önerileri ve yönetici özeti içerir.
- Kurulum, örnek üretimi ve testler için `tools/project.py` eklendi. Kök sürüm bilgisi `package.json` ve `package-lock.json` içinde eşleşmelidir.
- PR yapılandırmasında kaynak yolları değişkenlerle belirlenebilir. Code Insights gönderimi varsayılan olarak kapalıdır. Bu sürüm adayı dağıtılmadı ve etiketlenmedi.

### Açık konular

- npm iki uygulamada dolaylı `glob@13.0.7` ve `whatwg-encoding@3.1.1` paketleri için kullanımdan kaldırma uyarısı verdi. Mevcut Forge bağımlılık aralığında `glob` güncellemesi kilidi değiştirmedi. Üretim öncesinde üst paketlerle birlikte yeniden değerlendirin.
- Yerel testlerde dış servisler simüle edilir. Bitbucket üzerinde pipeline yürütmesi, canlı Jira, Rovo ve kuruluş kotası doğrulanmadı.
- CI varsayılanları örnek servislere aittir. Bitbucket pilot kimlikleri ve gerçek proje yolları kuruluşa göre gözden geçirilmelidir.
