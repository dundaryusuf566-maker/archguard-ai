# ArchGuard AI

**Go, TypeScript/JavaScript, Python, Java/Kotlin, C# ve Rust servislerinde mimari değişiklikleri ve sözleşme risklerini PR öncesinde inceleyin.**

ArchGuard AI, altı dilin kaynaklarını AST üzerinden tarar. Olay, HTTP ve modül bağımlılıklarını servis kataloğuyla eşleştirir. Katman ihlallerini, yasak bağlantıları ve döngüleri raporlar. Olay sözleşmelerindeki (JSON Schema, Avro, AsyncAPI, Protobuf) her değişikliği bir şema kaydının (schema registry) yaptığı gibi iki yönde değerlendirir: çalışan tüketicileri kırıyor mu, eski olaylar yeni sürümle okunabiliyor mu. Yerel pilot için Atlassian hesabı, Forge CLI veya ödeme bilgisi gerekmez.

**Sürüm** · `0.13.0-rc.1` · Yerel sürüm adayı · [Değişiklikler](CHANGELOG.md) · [English](README.md) · Lisans: [Apache-2.0](LICENSE)

## Projenin durumu ve yol haritası

**20 Aralık 2026 · Sürüm adayı 0.13.0-rc.1** — 11.5'ten 13.1'in ilk turuna kadar aşamalar yerelde tamamlandı ve Windows'ta doğrulandı (son katı test: 316 Python testi, atlanan yok; 32 Node testi). Pilotun ilk turunda yerel kabul verildi. İkinci üyenin bağımsız incelemesi ve canlı Atlassian denemeleri bekliyor. Bunlar yapılmadan salt okunur deneme ve yazma yetkisi açılmaz. ArchGuard'ın bugün yapamadıkları [bilinen sınırlar listesinde](docs/Bilinen-Sinirlar.md).

**[Uygulama ve teslim planı (PDF)](output/pdf/ArchGuard-AI-Yol-Haritasi.pdf)** · [Düzenlenebilir görev listesi](docs/Yol-Haritasi.md) · [Destek kılavuzu](docs/Destek.md) · [Olay kılavuzu](docs/Olay-Kilavuzu.md) · [Demo PR hikâyesi](docs/Demo-PR.md) · [Tanıtım videosu](docs/Demo-Video.md)

| Aşama | Durum |
| --- | --- |
| 11.5–11.7 | Sürümlü politika, altı dilde doğruluk ölçümü, inceleme paketi ve düzeltme |
| 12.0–12.1 | Sürüm paketi, kimlik, anahtar yönetimi, saklama ve kuruluş yalıtımı |
| 12.2–12.4 | Bitbucket PR doğrulaması, Graph ve Jira kayıtları, Confluence ve Rovo kararları (yalnızca yerel) |
| 13.0–13.1 | Kuyruk, kota, yedek ve olay provası; pilotun ilk turu (yerel kabul) |
| **14.0** | Sürüm adayı, yayın öncesi doğrulama, sürüm kaydı ve karar (sıradaki adımlar sende) |
| 15.0 | GitHub/GitLab, Linux paketi ve Docker, SARIF, İngilizce, lisans ve dış doğrulama |

Görev listesindeki aşamalar yayın veya dış sistemlerde işlem onayı vermez. Etiket, push, Forge dağıtımı ve duyuru ayrı onay ister ([kademeli dağıtım planı](docs/Kademeli-Dagitim.md)).

## Hesaplar ve bağlantılar

Yerel örnekleri çalıştırmak için bulut hesabı gerekmez. Aşağıdaki adresler proje kayıtlarından alınmıştır. Güncel oturum, erişim ve kullanım durumu canlı olarak sorgulanmadı.

| Hizmet | Kayıt ve kapsam |
| --- | --- |
| [Bitbucket pilot deposu](https://bitbucket.org/archguard-ai-pilot/archguard-ai) | Bu çalışma kopyasının `origin` hedefi. PR okuma, yorum yazma ve Pipeline çalıştırma ayrı işlemlerdir. |
| [Jira KAN projesi · KAN-1](https://archguard-ai-lab.atlassian.net/browse/KAN-1) | Mevcut laboratuvar. Önceki tek Billing denemesi [Jira uygulama kaydında](jira-graph/README.md) belgeli. Sürekli yazma kapalı tutulur. |
| [Confluence AA · ADR-017](https://archguard-ai-lab.atlassian.net/wiki/spaces/AA/pages/65676) | [Yerel karar](examples/ADR-017.md) çevrimdışı kullanılabilir. [Eşitleme](examples/adr-guide.md) ayrıca canlı okuma yapar. |
| [Forge geliştirici konsolu](https://developer.atlassian.com/console/myapps/) | [Bitbucket](forge/manifest.yml) ve [Jira Graph](jira-graph/manifest.yml) iki ayrı uygulama. Manifest, etkin kurulum ve izinlerin kanıtı değildir. |
| Teamwork Graph ve Rovo | Jira uygulamasında proje ve takım okuması ile ADR ajanı tanımlı. [Rovo erişimi ve kredisi](examples/rovo-guide.md) doğrulanana kadar çevrimdışı örnek kullanılır. |
| GitHub · `dundaryusuf566-maker` | Hesap belirlendi; bu kopyada uzak depo olarak bağlı değil, push ayrı onay ister. İkinci üye geldiğinde kendi hesabıyla, görevine uygun izinle katılmalı. |

**Pilot sınırları** — Mevcut laboratuvarla sınırlı kalınır. Yeni site, ödeme yöntemi, canlı gönderim ve sürekli otomasyon yok. [Yerel istek sayacı](examples/automation-guide.md) ve [Forge rezervasyonu](forge/src/budget.js) kendi kapsamlarında %75’e ulaşacak işlemi durdurur. Bu sayaçlar gerçek fatura, Rovo kredisi veya Pipeline dakikalarını topluca ölçmez. Güncel bütçe bilinmiyorsa canlı işlemi başlatmayın.

## Klasör ve yedekleme

| Konum | Yeni bilgisayara geçerken |
| --- | --- |
| Proje kökü, `contracts/`, `examples/`, `tools/`, `go-producer/`, `java-analyzer/`, `forge/`, `jira-graph/`, `docs/`, `output/pdf/` | Kaynakları, testleri, kilit dosyalarını, manifestleri ve güncel belgeleri birlikte koruyun. Git’e henüz eklenmeyen dosyaları ayrıca kontrol edin. |
| `.ci-bin/`, `node_modules/`, `jira-graph/static/app.js` | Git dışında tutulan yerel araçlar ve derleme çıktıları. [Tam kurulum](examples/readiness.md) ile yeniden üretin. Bellek ve ölçek ölçümü için ayrıca `python tools/project.py perf` çalıştırın. |
| `lab-local/` | Çalışma raporları, önbellekler ve varsa kasa veya müşteri verileri. Gerekenleri seçerek ayrı koruyun. Bu klasörü topluca Git’e eklemeyin. |
| Bilgisayar ve dış hizmetler | Git, Python, Node.js, derleyiciler ve tarayıcı ayrıca kontrol edilir. Hesaplar, erişim izinleri, anahtarlar ve bulut verileri Git kopyasıyla taşınmaz. |

**Devir kontrolü** — `python tools/release.py inventory` her dosyayı kaynak, yeniden üretilebilir, yerel veri veya incelenecek olarak sınıflandırır. Sır biçimli içerik, yerelde kalan bağımlılık, kırık belge bağlantısı ve makineye özgü yol bulursa durur. İlk 11.4 envanterinde 61 izlenmeyen dosya vardı; 17 Aralık envanterinde sorun yok. Eski `lab-local/ArchGuard-AI-0.10.0-rc.1.zip` çoklu depo, kasa, izleme ve kurtarma modüllerini içermiyor; yedek olarak kullanmayın. Parola, API belirteci ve kasa anahtarlarını belgelerde veya depoda saklamayın.

**Sürüm paketi** — `python tools/release.py version` sürüm numarasının `package.json`, kilit dosyası, bu README ve CHANGELOG'da aynı olduğunu denetler. `python tools/release.py package` commit'li kaynaktan, `tools/release-allowlist.txt` izin listesine göre `lab-local/release/ArchGuard-AI-<sürüm>.zip` ve `.zip.sha256` üretir. İzin listesindeki hiçbir kurala uymayan yeni dosya paketi durdurur. `python tools/release.py verify-package lab-local/release/ArchGuard-AI-<sürüm>.zip` paketi yeni klasöre açar; özeti, her dosyayı, sürümü, sır ve yerel veri yokluğunu, kritik modülleri, içe aktarmaları ve belge bağlantılarını yeniden denetler. `python tools/release.py clean-check --package <zip>` aynı paketle tam temiz kurulum yapar. `python tools/release.py handover` önceki ve yeni paketle devir provası yapar: ağ ve bulut erişimi kapalıyken örnek PR analizi, yükseltme ve geri dönüş. Push ve etiket kararı için [Yayın kararı](docs/Yayin-Karari.md). Paket imzalı değildir; ayrıntı [Bilinen sınırlar](docs/Bilinen-Sinirlar.md) O5 ve O6.

**PR denetimi** — Bitbucket tetikleyicileri, olay doğrulama kuralları, PR kararının hedef daldaki güvenilen kodla verilmesi, yorum provası (`node forge/test/rehearsal.cjs`) ve canlı deneme planı: [PR doğrulaması](docs/PR-Dogrulama.md). Durum: yalnızca yerel doğrulama.

## Kendi deponuzda iki komut

```bash
archguard init              # servisleri, dağıtım yapılandırmasını ve sözleşmeleri bulur; archguard.json yazar
archguard scan              # bütün denetimler; raporlar archguard-report/ altında (JSON, SARIF, etki haritası, panel)
archguard scan --base main  # yalnızca bu dalın değiştirdikleri, PR'daki gibi
```

`init` depoyu yalnızca okur (hiçbir şey çalıştırmaz, kurmaz) ve bulduğunu yazar: her dilin kök klasörü ve servisleri, adlandıramadığı klasörler, yapılandırma ve sözleşme klasörleri. Her servisi tek katmana koyan taslak bir mimari politikası da yazar; böylece ilk rapor uydurma ihlal olmadan bağlantıları, döngüleri ve kapsamı gösterir. Katmanlarınızı bu dosyaya ekibinizle yazın. Dokuz açık kaynak depoda `init`, ölçüm için elle yazılan köklerin aynısını seçti.

**Olay sözleşmeleri:** tür, iç içe nesne, dizi, izin verilen değer, kısıt, yeni zorunlu alan, kapalı şema, Avro takma adları ve varsayılanları, Protobuf alan numaraları. Kip varsayılan olarak FULL'dur; sözleşme başına `x-archguard-compatibility` ya da `--compatibility` ile FORWARD, BACKWARD veya NONE seçilir. ArchGuard'ın doğrulayamadığı bir yapıdaki (`oneOf` vb.) değişiklik asla sessizce geçmez.

**Mesaj sistemleri:** Kafka, RabbitMQ, AWS SQS, SNS ve Kinesis, Google Pub/Sub, NATS, Azure Event Hubs ve Service Bus çağrıları her dilde; konu adları sabitlerden, ortam değişkenlerinden, dağıtım yapılandırmasından ve Spring özelliklerinden; abonelikler Terraform, CloudFormation/SAM/Serverless, CDK, Pulumi ve kabuk betiklerindeki `aws`/`gcloud` komutlarından çözülür. Bir sözleşme değişikliğinde iç içe alanı (`address.city`) okuyan satır yedi dilde gösterilir.

## İlk çalıştırma

**En kısa yol:** `./install.sh` (macOS, Linux, WSL) veya `.\install.ps1` (Windows). Kurulum aracı gerekli araçları denetler, eksik olan için platformunuza uygun kurulum komutunu yazar, yalnızca bu klasöre kurar ve örnek analizle sonucu kanıtlar. GitHub Action, Docker, sürüm paketi ve desteklenen platformlar: [Kurulum](docs/Kurulum.md). Aşağıdaki adımlar elle kurulum içindir.

Git, Python 3.10+, Node.js 20+ ile npm ve Go 1.22+ kurulu olmalı. Java örnekleri için JDK 17+ gerekir. `python tools/project.py doctor` makinedeki sürümleri, eksik ayrıştırıcıları ve sürüm sabitlemeyi denetler, eksik olan için kurulum komutu önerir. Tam doğrulama 17–18 Aralık 2026'da Windows'ta (Python 3.13.14, Node 24.20, Go 1.27.5, JDK 21.0.13) ve Linux'ta (Python 3.13.18, Node 22.23, Go 1.24.7, JDK 21.0.13) yapıldı. Forge manifestlerinin çalışma ortamı Node.js 22'dir. Pilot betiği Go'yu önce `.ci-bin/go/bin` altında, sonra sistem yolunda arar. Temel demo Python standart kütüphanesiyle çalışır. Ek dil analizleri, kasa ve kaynak ölçümü ayrı kurulum ister.

```powershell
python tools/project.py setup
python tools/project.py demo
python tools/project.py check
```

Linux ve macOS üzerinde gerekirse `python` yerine `python3` kullanın. Komutları depo kökünde çalıştırın.

1. **setup** Go analiz aracını derler. `npm ci` kök bağımlılıklarını kilit dosyasından yeniden kurar. Bu işlem ilgili `node_modules` dizinini yeniler. Önbellek hazırsa `--offline` eklenebilir. İki Forge uygulamasının bağımlılıkları ve Jira arayüzünün derlenmesi için `--apps` ekleyin. Bu seçenek dağıtım yapmaz.
2. **demo** üç örneği analiz eder ve `lab-local/Pilot.html` üretir. Dosyayı tarayıcıda açın. Ödeme örneğinde bağımlılık uyumu 100 olsa da zorunlu para birimi alanı eksiktir. Karma dil örneğinde uyum 40'tır. Üç dilli örnekte Go → Python → Go → TypeScript olay zinciri ve bir HTTP döngüsü görünür. Üç örnekte de analiz çıkış kodu 1 beklenir.

   Panelin ve etki haritasının üst çubuğunda dil listesi (TR/EN) ve tema düğmesi (otomatik, açık, koyu) var; seçim bu tarayıcıda saklanır. Çıktı varsayılan olarak İngilizcedir. Komut çıktıları ve sayfalar Türkçe olsun diye `ARCHGUARD_LANG=tr` (PowerShell: `$env:ARCHGUARD_LANG="tr"`) ayarlayın; inceleme, doğruluk, sağlık, ölçek ve hazırlık sayfaları da bu değeri izler.
3. **check** sürüm tutarlılığını, Python ve Node testlerini, grafik hesaplarını denetler. Go kaynağı veya kilitler değiştiğinde önce kurulumu yenileyin. Chrome testi Chrome, Chromium veya Edge'i PATH'te ve standart kurulum klasörlerinde kendisi bulur. Başka bir tarayıcı için `ARCHGUARD_BROWSER` ile yol verin; `ARCHGUARD_BROWSER=off` testi kapatır. Tarayıcı bulunamazsa test atlanır, `check --strict` bunu başarısız sayar.

## Geliştirici incelemesi

```powershell
python review.py lab-local/payment.json --repo . --catalog examples/services.json --html-out lab-local/Review.html --markdown-out lab-local/review.md
python review.py feedback add --store lab-local/feedback.jsonl --finding C-fe955679b5 --verdict true-issue --reason "Faturalama currency alanını okuyor" --reviewer ayse --review-by 2027-01-31
```

İnceleme paketi yeni ihlalleri mevcut borçtan ayırır ve önerilen inceleme sırasını gösterir. Her bulgudan sabit commit'teki kanıt satırına, karar belgesine, etkilenen ekiplere ve düzeltme önerisine ulaşılır. [Ayrıntılar](examples/architecture-guide.md#geliştirici-incelemesi)

## Kendi olay kütüphaneniz

Go, Python ve TypeScript servisleriniz olayları şirket içi bir kütüphaneyle yayımlıyorsa bu fonksiyonları bir JSON dosyasında tanımlayın ve `--events-config` ile verin. CI'da `ARCHGUARD_EVENTS_CONFIG` ortam değişkenini de kullanabilirsiniz. [Örnek yapılandırma](examples/accuracy/events.json) · [Alanlar ve sınırlar](examples/architecture-guide.md#olay-sdk-yapılandırması)

```powershell
python archguard.py pr --base main --python-root services --events-config archguard-events.json --architecture policy.json
```

## Doğruluk ölçümü

`python tools/project.py accuracy` altı dilde etiketli 72 bağlantı vakasını ve 11 API sözleşmesi vakasını ölçer. Sonucu `examples/accuracy/baseline.json` ile karşılaştırır ve `lab-local/accuracy.html` raporunu yazar. Bir dilin aracı eksikse komut başarısız olur. Tam doğrulama için Go, JDK, C#, Rust ve API ayrıştırıcıları kurulu olmalıdır. [Yöntem ve sınırlar](examples/architecture-guide.md#doğruluk-ölçümü-ve-kapsam)

## Ölçek ve performans denetimi

Altı dilin ayrıştırıcılarını ve JDK'yı kurduktan sonra `python tools/project.py perf` ile ölçüm aracını proje içine yükleyin. `python tools/project.py scale` komutu 5.000 servislik Python ağacını ve 600 servislik altı dilli Git deposunu ayrı ölçer. Raporlar `lab-local/scale.html` ve `lab-local/scale.json` dosyalarına yazılır.

[Seri ve paralel ölçüm, eşikler ve referans raporu](examples/scale.md)

## Yerel üretim hazırlığı

Tam kurulumdan sonra `python tools/project.py readiness --workers 2 --services 1000` komutu Go ve Java analiz araçlarını ve Jira arayüzünü derler. Altı dilde örnek kodun yama öncesi ve sonrası çıktısını karşılaştırır. Sentetik Git deposu, hata kurtarma ve regresyon kontrollerini çalıştırır.

Sonuçlar `lab-local/readiness.html` ve `lab-local/readiness.json` dosyalarına yazılır. [Ön koşullar ve ölçüm kapsamı](examples/readiness.md)

## Kesinti sonrası kurtarma

`python tools/recovery_demo.py` komutu geçici örnek depolarla kesinti, önbellek bozulması ve zaman aşımı senaryolarını çalıştırır. Temel kurulum ve `python tools/project.py security` gereklidir. Sonuçları `lab-local/recovery.html` ve `lab-local/recovery.json` içinde inceleyin. [Kurtarma kuralları ve sınırlar](examples/security.md#recovery)

## Sistem sağlığı

Temel kurulumdan sonra `python tools/project.py security`, `python tools/project.py perf` ve `python tools/health_demo.py` çalıştırın. `lab-local/health.html` içinde altı yerel taramanın sürelerini, işlem hatasını ve örnek bütçeyi inceleyin. [Kuruluş paneli ve uyarı kuralları](examples/security.md#health)

## Kuruluş bazında korumalı tarama

`python tools/project.py security` ile kasa bağımlılıklarını kurun. `python -m unittest test_secure_store -v` geçici Git depolarında yetki, izolasyon ve saklama kontrollerini çalıştırır. [Yerel kasanın kullanım kılavuzu](examples/security.md) erişim rollerini, tarama komutlarını ve sınırları açıklar. Bu özellik yalnızca `secure` komutunda etkindir.

## Altı dilde toplu düzeltme

Temel kurulum ve JDK 17+ ile aşağıdaki komutları çalıştırın.

```powershell
python tools/project.py migrate
python tools/project.py demo --migrate
```

`lab-local/Pilot.html` içinde `migration.json` raporundan **Geçiş paketini incele** düğmesini seçin. Örnek, altı dildeki içe aktarma yollarını [geçiş planına](examples/migration/plan.json) göre tek Git yamasında toplar. Panelin gösterdiği puan, yama geçici bir kopyaya uygulandıktan sonra yeniden yapılan mimari analizden gelir. Özgün dosyalar korunur.

[Desteklenen kalıplar, risk, uygulama ve geri alma](examples/architecture-guide.md#batch-migration)

## Mimari düzeltme önizlemesi

`python tools/project.py demo --remediate` komutuyla örnek Python servisleri için bir Git yaması üretin. `lab-local/Pilot.html` içinde `remediation.json` raporunu açıp **Yamaları incele** düğmesini seçin. Örnekte faturalama ve raporlama arasındaki döngü, ortak para türünü tanımlandığı modülden alarak çözülür.

Önizleme kaynak dosyalarını değiştirmez. [Yama üretimi, sınırlamalar ve geliştirici onayı](examples/architecture-guide.md#remediation)

## Mimari dijital ikiz

Temel kurulumun ardından `python tools/project.py demo --twin` komutunu çalıştırın. `lab-local/Pilot.html` içinde `twin.json` raporunu açıp **Dijital ikiz** düğmesini seçin. Dört sürüm arasında geçiş yapabilir, iki sürümün bağlantılarını karşılaştırabilir ve bir servis ya da bağlantı kaldırıldığında hangi takımların etkilenebileceğini görebilirsiniz.

Örnekte raporlama çağrısı üç servisli bir döngü oluşturur. Hedef sürümde döngü çözülür ancak faturalamadan muhasebeye giden katman ihlali devam eder. [Kendi Git sürümlerinizi karşılaştırma](examples/architecture-guide.md#digital-twin)

## Birden fazla Git deposunda etki analizi

Temel kurulumun ardından `python tools/project.py demo --workspace` komutu üç geçici Git deposu oluşturur. `lab-local/Pilot.html` içinde `workspace.json` raporunu seçin. Ödeme sözleşmesinden kaldırılan `currency` alanının faturalama, muhasebe ve raporlama servislerine etkisini **Etki yolları** sayfasında inceleyin. **Bağımlılıklar** sayfasında depo ve takım filtrelerini birlikte kullanabilirsiniz.

Kendi yerel depolarınız için [örnek yapılandırmayı](examples/workspace.json) uyarlayın. [Git sürümleri, servis adları ve önbellek](examples/architecture-guide.md#workspace) bölümünde kurulum ayrıntıları bulunur.

## API uyumluluğu ve servisler arası etki

Temel kurulumdan sonra aşağıdaki komutlarla gRPC, GraphQL ve OpenAPI örneğini çalıştırın.

```powershell
python tools/project.py api
python tools/project.py demo --api
```

`lab-local/Pilot.html` içinde `api.json` raporunu açın. **Bağımlılıklar** sayfasında `grpc`, `graphql` ve `rest` çağrıları ile REST rota tanımlarını ayrı inceleyebilirsiniz. **Etki yolları** sayfasında üç uyumsuz değişikliğin hangi servislere ulaştığını görebilirsiniz. Mimari uyum puanı 100 olsa da sözleşme denetimi başarısız olur.

[API dosya düzeni, PR ayarları ve kapsam](examples/architecture-guide.md#api)

## Rust ve Kafka ile altı dilli örnek

Temel kurulum ve JDK 17+ ile aşağıdaki komutları çalıştırın. İki ayrıştırıcı da proje içindeki `.ci-bin` dizinine kurulur. Tek başına Rust taraması için JDK veya Rust derleyicisi gerekmez.

```powershell
python tools/project.py csharp
python tools/project.py rust
python tools/project.py demo --java --csharp --rust
```

`lab-local/Pilot.html` içinde `six-language.json` raporunu seçin. **Etki yolları** bölümünde ödeme değişikliğinin Rust üzerinden raporlamaya nasıl ulaşabileceğini izleyin. **Bağımlılıklar** bölümünde `cargo` filtresi yerel paketleri, `REST` filtresi HTTP uçlarını gösterir. [Rust tarama kapsamı](examples/architecture-guide.md#rust)

## C# ve ASP.NET Core ile beş dilli örnek

Temel kurulumdan sonra C# ayrıştırıcısını proje içine yükleyin. Beş dilli örnek Java içerdiği için JDK 17+ gerektirir. Yalnızca C# taraması için JDK veya .NET SDK gerekmez.

```powershell
python tools/project.py csharp
python tools/project.py demo --java --csharp
```

`lab-local/Pilot.html` dosyasında `five-language.json` raporunu açın. **Bağımlılıklar** bölümünde `project` proje referanslarını, `import` ad alanlarını, `REST` uçları gösterir. **Etki yolları** bölümünde olayların MassTransit ve RabbitMQ üzerinden hangi servislere ulaşabileceğini inceleyin. [C# tarama kapsamı](examples/architecture-guide.md#c-sharp)

## Java ve Spring ile dört dilli örnek

Java desteği JDK 17 veya üstünü gerektirir. Yerel doğrulama JDK 21 ile yapıldı. Tarayıcı yalnızca kendi Java yardımcısını derler. Spring, Kafka sunucusu, Maven veya Gradle gerekmez.

```powershell
python tools/project.py demo --java
```

`lab-local/Pilot.html` dosyasındaki `four-language.json` örneğini açın. **Etki yolları** olay zincirini, **Bağımlılıklar → REST** Spring rotalarını gösterir. [Java desteğinin kapsamı](examples/architecture-guide.md#java-ve-spring)

## Python AST ve üç dilli örnek

```powershell
python archguard.py examples/published.json examples/proposed.json --go-root examples/producers --python-root examples/trilingual/python --consumers examples/trilingual/ts --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/trilingual.json
```

`--python-root` tek başına veya diğer dil kökleriyle birlikte kullanılabilir. Python projelerini içe aktarmak ya da bağımlılıklarını kurmak gerekmez. [Desteklenen çağrılar ve sınırlar](examples/architecture-guide.md#python-ast)

## Kendi analiziniz

Aşağıdaki yolları proje yapınıza göre değiştirin. `--architecture` ile verilen dosya servis katmanlarını, izinleri, yasakları ve alan adı eşlemelerini içerir. `--catalog` servislerin takımlarını ve kritiklik düzeylerini belirler.

```powershell
python archguard.py examples/published.json examples/proposed.json --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/review.json
python dashboard.py lab-local/review.json --architecture examples/architecture.json --catalog examples/services.json --out lab-local/Review.html
```

Analiz çıkış kodu 0 başarılı kontrolü, 1 bulgu saptandığını gösterir. İşlem hatasında rapor kullanmadan önce nedeni giderin. PR karşılaştırması için `python archguard.py pr --help` komutunu kullanın. Grafikte ok tüketiciden sağlayıcıya gider. Etki hesabı ters yönde ilerler. Dinamik hedefler ve çalışma zamanı davranışı statik analizle tam olarak belirlenemez.

## Depo düzeni

| Bileşen | Görev |
| --- | --- |
| `archguard.py`, `go-producer/`, `consumer-analysis.cjs`, `python_analysis.py`, `java_analysis.py`, `java-analyzer/`, `csharp_analysis.py` | Analiz girişi ve AST tarayıcıları |
| `policy.py`, `erosion.py`, `blast_radius.py`, `ownership.py` | Sürümlü politika, mimari denetim, yayılım ve takım önceliği |
| `dashboard.py`, `dashboard.html`, kökteki JS modülleri | Çevrimdışı panel, simülasyon ve yönetici raporu |
| `forge/`, `jira-graph/` | Ayrı Bitbucket ve Jira Forge uygulamaları |
| `tools/` | Yerel kurulum, doğrulama ve kaynak denetimi |

## CI ve veri sınırları

Bitbucket tanımında `local-quality` analiz aracını derler ve kalite kontrollerini çalıştırır. Bitbucket üzerinde tetiklenmesi bulut kaynağı kullanır. PR akışı ayrıca mimari analiz yapar ve JSON çıktısını pipeline artefaktı olarak saklar. Code Insights gönderimi varsayılan olarak kapalıdır. Açılması ayrı bir operasyon kararıdır. Bu ayar kurulu Forge uygulamalarının mevcut izinlerini veya tetikleyicilerini değiştirmez.

| Değişken | Varsayılan |
| --- | --- |
| `ARCHGUARD_CONTRACTS` | `contracts` |
| `ARCHGUARD_CONSUMERS` | `examples/consumers` |
| `ARCHGUARD_PRODUCERS` | `examples/producers` |
| `ARCHGUARD_PYTHON_ROOT` | Boş, Python taraması isteğe bağlı |
| `ARCHGUARD_JAVA_ROOT` | Boş, Java taraması için CI ortamında JDK gerekir |
| `ARCHGUARD_CSHARP_ROOT` | Boş, C# etkinleştirildiğinde CI ayrıştırıcıyı pip ile kurar |
| `ARCHGUARD_POLICY` | `examples/architecture.json` |
| `ARCHGUARD_CATALOG` | `examples/services.json` |
| `ARCHGUARD_PUBLISH_REPORT` | `0` |

`python tools/hygiene.py` Git'in izlediği yolların çalışma kopyasındaki içeriklerini tarar. Yerel dosyalar ve yaygın anahtar biçimleri için dosya adını ve bulgu türünü yazar. Geçmişi veya tüm olası sır biçimlerini denetlemez. Yerel raporlar, tarayıcı profilleri ve gerçek servis katalogları için `lab-local/` kullanın. HTML tam raporu içerir. Kaynak depoyla aynı erişim sınırlarında saklayın.

## Kılavuzlar

[Panel](examples/dashboard-guide.md) · [Mimari politika](examples/architecture-guide.md) · [Takım sahipliği](examples/ownership.md) · [Yerel otomasyon](examples/automation-guide.md) · [ADR](examples/adr-guide.md) · [Rovo](examples/rovo-guide.md) · [Kalite denetimi](examples/quality-audit.md) · [Veri işleme](docs/Veri-Isleme.md) · [Android görüntüleyici](docs/Android.md) · [Bilinen sınırlar](docs/Bilinen-Sinirlar.md) · [Destek](docs/Destek.md)

**Yazılım malzeme listesi (SBOM):** `python tools/project.py sbom` CycloneDX 1.6 biçiminde bütün bağımlılıkları, lisanslarını ve özetlerini `lab-local/sbom/` altına yazar, şemayla doğrular ve lisansları `tools/license-policy.json` ile denetler.
