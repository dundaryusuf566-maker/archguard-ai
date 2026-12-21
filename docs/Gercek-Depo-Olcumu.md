# Gerçek depo ölçümü · Tur 1 (21 Aralık 2026)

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
- **PR ve çalışma alanı kipi bu yeteneği henüz kullanmıyor.** `--config-root` şimdilik dosya kipinde çalışıyor (bilinen sınır Y2).
