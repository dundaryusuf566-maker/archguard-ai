# Gerçek depo ölçümü · Tur 1, Tur 6b, Tur 6d ve Tur 6e

## Tur 6e · Bulut kuyrukları, NATS ve Kotlin için ayrılmış ölçüm (22 Aralık 2026)

Altı yeni depo seçildi; doğru bağlar README'lerden yazıldı ve ArchGuard bu depolarda hiç çalışmadan ayrı bir commit'le donduruldu (`examples/real-repos.json`, rol "ayrılmış (Tur 6e …)"). İlk çalıştırma, araç bu depolara göre hiç ayarlanmadan:

| Depo | Teknoloji | Doğru bağ | İlk çalıştırma | Düzeltmeden sonra |
|---|---|---|---|---|
| spring-cloud-java-event-driven | Java, Spring Cloud AWS, SNS → SQS | 2 | 0 | 2 |
| springboot-aws-localstack-dynamodb-lambda-sns-sqs | Java, Lambda, SNS → SQS, DynamoDB Streams | 2 | 0 | 1 |
| gomicro | Go, NATS, Kong | 3 | 2 | 2 |
| kafka-microservices (3 alt proje) | Kotlin, Spring Kafka | 3 | 3 | 3 |
| **Toplam** | | **10** | **5 (%50, isabet %100)** | **8** |

İlk çalıştırmada kaçanlar ve nedenleri: iki depoda SNS → SQS aboneliği LocalStack kabuk betiklerinde (`awslocal sns subscribe`) kuruluyordu ve kabuk betikleri okunmuyordu; SNS yayını `@Value` ile verilen ARN'yle ortak bir kütüphanede ya da `@ConfigurationProperties` alıcı zinciriyle yapılıyordu; NATS isteği bir şirket sarmalayıcısıyla (goserve `micro.RequestNats`) ve sunucu tarafında göreli adla kaydediliyordu. Düzeltmeler genel kurallar olarak eklendi (kabuk komutları, CloudFormation/SAM/Serverless, CDK, Pulumi, Spring Cloud AWS kalıpları); sonraki sayılar artık ayrılmış değil. Hâlâ kaçan: DynamoDB Streams ile Lambda bağı ve sarmalayıcılı NATS isteği.

`archguard init` bu depolarda da ölçüldü: ilk denemede spring-cloud-java-event-driven için ortak kütüphane klasörünü (`modules`) de servis kökü seçti; JVM giriş noktası kuralıyla düzeldi. 15 deponun hepsinde `init` kökleri elle yazılanlarla aynı sonucu veriyor: 121 bağın 99'u (%81,8).


## Tur 6d · Kökleri `archguard init` buldu (22 Aralık 2026)

Soru: bir kullanıcı kök klasörleri elle yazmasa, ArchGuard aynı sonucu bulur mu? `python tools/real_repo_eval.py --discover` her depoda `archguard init` ile kökleri ve yapılandırma klasörünü bulup aynı ölçümü yapar; sonuç `lab-local/real-repos-discover.json`.

| | Elle yazılan kökler | `archguard init` kökleri |
|---|---|---|
| Doğru bağ (9 depo) | 111 | 111 |
| Bulunan | 91 (%82,0) | 91 (%82,0) |

Dokuz deponun dokuzunda `init` her dil için elle yazılan kökün aynısını seçti (bank-of-anthos'ta Java için ilk denemede `src/ledger` seçiyordu; servis adlarının ölçüm kuralıyla çakışmasıyla görüldü, puanlama "anlamlı ad sayısı + adlandırılan servis − genel adlar" ve dillerin ortak kökü yeğlenecek şekilde düzeltildi, sonra yeniden ölçüldü). Bu ölçümde ayrılmış depo yok: dokuz depo `init` geliştirilirken görüldü. Yeni mesaj sistemleri (SQS, Pub/Sub, NATS, Event Hubs, Service Bus) ve Kotlin için gerçek depoda ölçüm henüz yapılmadı (bilinen sınır K9, K10).


## Tur 6b · Konu adları, PR kipi ve yeni ayrılmış ölçüm (22 Aralık 2026)

### Ayrılmış ölçüm (ilk ve ayarsız çalıştırma)

İki yeni depo seçildi. Doğru bağ listeleri belgelerinden yazıldı ve araç bu depolarda hiç çalıştırılmadan, ayrı bir commit ile donduruldu (`5863d3b`). Sonra tek çalıştırma yapıldı:

| Depo | Doğru bağ | Bulunan | Oran | İsabet |
|---|---:|---:|---:|---:|
| open-telemetry/opentelemetry-demo | 31 | 17 | %54,8 | %81,0 |
| aws-containers/retail-store-sample-app | 5 | 3 | %60,0 | %100 |
| **Toplam** | **36** | **20** | **%55,6** | **%83,3** |

İlk çalıştırmanın ham sonucu 19/36 idi. Açıkça yapılan iki düzeltme:
- opentelemetry-demo'da checkout → accounting bağı, ölçüm kuralının tersi yönde yazılmıştı. Olay bağında tüketici aboneyi, sağlayıcı yayımcıyı gösterir; geliştirme depolarında da böyle. Doğru listede accounting → checkout olarak düzeltildi.
- Dondururken metne yazılan dışlama kuralı (ör. Kotlin ve Ruby servislerinin, load-generator'ın bağları sayılmaz) ölçüme uygulanmıyordu; `ignore` alanıyla uygulandı.

Ayrıntı ve gerekçeler `examples/real-repos.json` dosyasında (`firstRun`, `corrections`).

**Kaçanlar:**
- flagd'ye 9 bağ: depoda kodu olmayan üçüncü taraf bir servis, dış bağımlılık sayılıyor. Politikada adıyla tanımlanırsa bağ sayılır.
- currency'ye 2 bağ: C++ kodu servis sayılmıyordu; ilk çalıştırmadan sonra düzeltildi.
- agent → frontend, load-generator → frontend-proxy, react-native-app → frontend-proxy: değişken genişletmeli `.env` değerleri ve mobil uygulamanın derleme anı yapılandırması.
- retail-store'da ui → cart ve checkout → orders: adresler Helm şablonunda, Spring'in ortam değişkeni adı dönüşümüyle okunuyor; ayrıca ana makine adı çoğul (`carts`).

**Beklenmeyen 4 bağ:**
- 3'ü Compose `depends_on`; bu çoğu zaman yalnızca başlatma sırasıdır.
- Biri (load-generator → agent) kodda ve `.env`'de gerçek, ama çizimde yok.

İlk çalıştırmadan sonraki düzeltmelerle (C++ ve diğer dillerdeki klasörler servis sayılıyor) ayrılmış depolarda 22/36 (%61,1) bulunuyor. Bu sayı artık ayrılmış değil.

### Geliştirme depoları

İki yeni geliştirme deposu eklendi: ewolff/microservice-kafka (Spring Kafka) ve thangchung/go-coffeeshop (Go, RabbitMQ). Yedi geliştirme deposunda 75 bağın 69'u bulunuyor (%92,0), beklenmeyen bağ yok.
- robot-shop'taki RabbitMQ kaçağı (dispatch → payment) kapandı.
- microservice-kafka'da test kodundaki yayımlar 4 sahte bağ üretiyordu; test kodu artık bağ sayılmıyor.
- go-coffeeshop'un 4 olay bağı hâlâ kaçıyor: konu, şirket içi bir sarmalayıcıya işlevsel seçeneklerle (`ExchangeName("...")`) veriliyor (bilinen sınır K1a).

### Ne eklendi

- **Kafka ve RabbitMQ istemcileri** (`broker_links.py`, `--config-root` ile):
  - Kafka: confluent-kafka (Python, Go, .NET), kafka-python, aiokafka, kafkajs, sarama, kafka-go, Java istemcisi, Spring Kafka.
  - RabbitMQ: pika, aio-pika, amqplib, amqp091-go, RabbitMQ.Client, Spring AMQP.
  - İstemci nesnesinin nerede tutulduğuna bakılmaz.
  - RabbitMQ'da exchange ve yönlendirme anahtarı, kuyruk ve bağlama (bind) C# tarayıcısıyla aynı kimlikle eşleşir; değişkene bildirilen kuyruk adı (`q.Name`) da izlenir.
- **Konu adı çözümleme:** sırasıyla
  - dize;
  - aynı servisin herhangi bir dosyasındaki tek değerli sabit (Python, Go, TypeScript/JavaScript, Java, C#, Rust);
  - ortam değişkeni: önce dağıtım yapılandırması, sonra koddaki varsayılan; değişkene atanmış okumalar dahil;
  - Spring yer tutucusu (`application*.yml` / `.properties`).

  Çözülemeyen ad `dynamic-topic`, `config-value-missing` ya da `ambiguous-constant` nedeniyle raporlanır.
- **PR kipi:** `--config-root` artık `archguard.py pr` ile de çalışıyor. İki sürümün kaynak ve yapılandırma dosyaları Git nesnelerinden kopyalanır; hiçbir şey checkout edilmez ya da çalıştırılmaz. Yalnızca dağıtım yapılandırmasını değiştiren bir PR'ın açtığı yasak bağ yakalanır.
- **Çalışma alanı kipi:** her depoya `"config"` kökü verilebilir (`"."` bütün depo). Bir deponun yapılandırması başka depodaki servise bağ kurabilir.
- **İki taraflı kanıt:** yapılandırmadan gelen bağın ihlal kanıtı artık kod satırının yanında yapılandırma satırını da taşıyor (`evidence[].config`).
- **Test kodu bağ sayılmıyor:** `src/test`, `tests/`, `*_test.go`, `*.spec.ts`, `test_*.py`, `*Tests.cs` vb.
- **Diller ve servisler:** C++, Elixir, Scala gibi dillerdeki kod da klasörü servis yapar. Gizli klasörler (`.yarn`, `.github`) taranmaz. Politikada adı geçen, ama depoda kodu olmayan servis tam adıyla bağ hedefi olur.

## Tur 1 (21 Aralık 2026)

ArchGuard'ın yazılmadığı beş açık kaynak mikroservis deposunda, belgelenmiş servis bağlarının ne kadarını bulduğu ölçüldü. Depolar yalnızca okundu; hiçbirine yazılmadı. Ölçüm `python tools/real_repo_eval.py` ile tekrarlanır. Depolar, sabit commit'leri, lisansları ve doğru bağ listeleri `examples/real-repos.json` dosyasında; her listenin kaynağı da orada yazılı.

## Sonuç

| Depo | Diller | Doğru bağ | Yalnız sözdizimi | Yapılandırmayla | İsabet | Kaçan |
|---|---|---:|---:|---:|---:|---|
| GoogleCloudPlatform/microservices-demo | Go, C#, Java, Python, Node | 16 | 0 | 15 | %100 | loadgenerator → frontend |
| dotnet/eShop | C# (.NET Aspire, RabbitMQ) | 12 | 0 | 12 | %100 | — |
| spring-petclinic-microservices | Java (Spring Cloud) | 19 | 0 | 19 | %100 | — |
| instana/robot-shop | Node, Java, Python, Go, PHP | 15 | 0 | 14 | %100 | dispatch → payment (RabbitMQ kuyruğu) |
| GoogleCloudPlatform/bank-of-anthos | Python, Java | 3 | 0 | 2 | %100 | loadgenerator → frontend |
| **Toplam** | | **65** | **%0** | **%95,4** | **%100** | 3 |

"Yalnız sözdizimi" ArchGuard'ın bu turdan önceki hâlidir. Sonuç açık: gerçek mikroservisler birbirinin adresini koda yazmıyor. Adres bir ortam değişkeninden, bir Kubernetes ConfigMap'ten ya da bir servis keşif adından geliyor. Bu bağlar eskiden hiç görülmüyordu; şimdi kod satırı ve yapılandırma satırı olmak üzere iki taraflı kanıtla raporlanıyor.

## Ne eklendi

`--config-root KLASÖR` (birden çok verilebilir) dağıtım yapılandırmasını okur. Kaynak: `config_links.py`.

- **Adres değişkenleri:** Kodda okunan `*_ADDR`, `*_URL`, `*_URI`, `*_HOST`, `*_ENDPOINT` değişkenleri şu kaynaklarla çözülür, öncelik sırasıyla:
  - Kubernetes `env`, `configMapKeyRef` ve `envFrom`;
  - Docker Compose `environment`;
  - Dockerfile `ENV`;
  - `.env` dosyaları;
  - kodun yanına yazılmış varsayılan değer (`getenv("X", "cart")`, `process.env.X || 'cart'`, `${X:-cart}`).
- **Servis keşif adları:** Bir adın hangi servise ait olduğu şuralardan bulunur:
  - kod klasörleri ve içlerindeki dağıtılabilir parçalar (`src/ledger/balancereader`);
  - Kubernetes Service adları;
  - Compose servis adları ve derleme bağlamları;
  - Spring `spring.application.name`;
  - .NET Aspire `AddProject<Projects.X>("ad")`.

  `http://customers-service`, `lb://vets-service`, `https+http://catalog-api` gibi adresler bu adlarla çözülür.
- **Compose `depends_on`** bildirimleri.
- **C# entegrasyon olayları:** `new XIntegrationEvent(...)` olayı yayımlar, `AddSubscription<XIntegrationEvent, …>` olaya abone olur.

Bulunamayan hiçbir şey tahmin edilmez:
- Değeri olmayan değişken "config-value-missing" diye raporlanır.
- Okunamayan değer (ör. `ledgermonolith-service.c.[PROJECT_ID].internal`) "config-value-unreadable" diye raporlanır.
- Servis olmayan bir ad (Redis, RabbitMQ, OpenTelemetry toplayıcısı) dış bağımlılık olarak listelenir, servis bağı sayılmaz.

## Dürüstlük notları

- **Ölçüm büyük ölçüde geliştirme verisi üzerinde.** Çözümleyici microservices-demo, eShop, petclinic ve robot-shop'a bakılarak geliştirildi. Bu dört depodaki oranlar bu yüzden iyimser.
- **Ayrılmış ölçüm başarısız oldu.** bank-of-anthos, araç ona göre ayarlanmadan ilk kez çalıştırıldı ve 3 bağın hiçbirini bulamadı (%0). Üç neden bulundu ve düzeltildi:
  - ConfigMap okunmuyordu;
  - iç içe servis klasörleri tanınmıyordu;
  - okunamayan bir yapılandırma değeri sessizce atlanıyordu.

  Bu depo artık ayrılmış sayılmaz. Bir sonraki ölçüm için araç ayarlanmadan çalıştırılacak yeni bir ayrılmış depo gerekiyor.
- **Doğru listeler kısmen bağımsız değil.**
  - microservices-demo, petclinic ve bank-of-anthos listeleri README'deki mimari anlatımdan alındı.
  - eShop'un HTTP bağları AppHost bildirimlerinden, olay bağları ise kod elle okunarak çıkarıldı.
  - robot-shop listesi Compose dosyası ve kod okunarak çıkarıldı.
  - petclinic listesine ilk ölçümden sonra 6 discovery-server bağı eklendi. Gerekçe: Compose ve README Eureka kaydını gösteriyor; düzeltme `examples/real-repos.json` dosyasında yazılı.
- **Kaçanlar gerçek boşluklar.**
  - Yük üreticilerinin hedefi komut satırından ya da kabuk betiğinden geliyor.
  - robot-shop'ta payment ile dispatch arasındaki bağ bir RabbitMQ kuyruğu adı üzerinden kuruluyor. C# entegrasyon olayları dışındaki kuyruk ve konu adları henüz yapılandırmadan çözülmüyor.
- **Çözülemeyen başvurular azalmadı.** Göreli yollarla yapılan HTTP çağrıları hâlâ "çözülemeyen başvuru" olarak raporlanıyor. Örnek: `GetAsync("api/catalog/items")`; temel adres başka bir projede kaydediliyor. Bunlar artık bağın kendisini gizlemiyor, çünkü bağ kayıt satırından bulunuyor.
- **PR ve çalışma alanı kipi bu yeteneği henüz kullanmıyordu.** `--config-root` yalnızca dosya kipinde çalışıyordu. Tur 6b'de kapandı (yukarıda).
