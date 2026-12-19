# Go, TypeScript, Python, Java ve C# bağımlılıklarında mimari uyum

Bu pilot Go, TypeScript, Python, Java ve C# servislerinde desteklenen olay SDK'sına yapılan
sabit konu adlı çağrıları eşleştirir. Servis adı, ilgili kaynak kökünün
altındaki ilk dizindir. Bağımlılık oku **abone → yayıncı** yönündedir.
Etki haritasındaki olay akışı ters yönde ilerler. Bir bağlantı, belirli bir
çalıştırmada mesajın mutlaka gönderileceğini kanıtlamaz.

## Birleşik grafik

Import ve HTTP okları çağıran veya içe aktaran servisten sağlayıcıya gider.
`architecture.after.edges` tüm yönlü ilişkileri dosya ve satırlarıyla içerir.
HTML raporunda servis seçerek iki yöndeki komşularını inceleyebilirsiniz.
Bu grafik ayrı bir mimari denetimdir. Sözleşme alanı için gösterilen etki
yolları yalnızca olay kanıtlarını izlemeye devam eder.

- Go import yolları ve TypeScript paket adları `modules` içinde tam adla
  veya en uzun dizin ön ekiyle eşleşir. Harici paketler varsayılan olarak
  hariç tutulur. TypeScript göreli import ve yeniden dışa aktarımları için
  derleyicinin taranan dosyalarda çözdüğü hedef kullanılır. Tür importları
  da kaynak bağımlılığı sayılır. Dinamik importlar kapsam dışıdır.
- Go `net/http` paketinin Get, Head, Post ve PostForm çağrıları ile
  TypeScript global `fetch` çağrıları desteklenir. Sabit URL'nin sunucusu
  ve standart dışı portu `hosts` anahtarlarıyla karşılaştırılır. URL yolu,
  kullanıcı bilgisi ve sorgu saklanmaz. Eşleşmeyen veya dinamik adreslerin
  kaynak konumları `unresolvedReferences` içinde görünür.
- Go `database/sql.Open` için postgres ve pgx sürücüleri, TypeScript `pg`
  için adlandırılmış Pool ve Client importları desteklenir. Sabit PostgreSQL
  URL'si sunucu, port (varsayılan 5432) ve veritabanı adıyla eşleştirilir.
  Kullanıcı adı, parola ve sorgu parametreleri kaydedilmez. Aynı kaynağa
  başvuran servisler `databases` altında gruplanır. PR raporundaki
  `addedSharing` ve `removedSharing` ortak kaynak üyeliği değişiklikleridir.
  Bu eşleşme aynı tablolara erişildiğini kanıtlamaz. Ortam değişkenleri,
  DNS takma adları, bağlantı havuzu yönlendirmeleri ve parametrelerle
  geçersiz kılınan adresler çalışma zamanından doğrulanmaz.

## Çalıştırma

Proje kökünde Node, TypeScript ve Go analiz aracı hazırken örnekler için
aşağıdaki komutları kullanın. İkinci komutta PR hedef dalını belirtin.

```powershell
python archguard.py examples/published.json examples/published.json --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --html-out ArchGuard.html --json-out archguard.json
python archguard.py pr --base main --head HEAD --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --json-out archguard.json
```

Çok dilli örnek yalnızca statik analiz içindir. Servisleri çalıştırmaz.
Aşağıdaki komut bilerek eklenmiş bir HTTP döngüsü ve katman ihlalleri
nedeniyle 1 döndürür. İki uyumlu bağlantı ve toplam beş bağlantı vardır.

```powershell
python archguard.py examples/published.json examples/published.json --consumers examples/multilang/ts --producers examples/multilang/go --architecture examples/architecture.json --catalog examples/services.json --html-out Dependencies.html --json-out dependencies.json
```

Dosya modunda servisler çalışma dizininden okunur. PR modunda mimari denetim
iki Git sürümündeki kaynak dosyalarını geçici dizinlere alır. Karşılaştırma
ortak ata ve PR kaynak commit'i arasındadır. Kaydedilmemiş düzenlemeler mimari
karşılaştırmaya girmez. Her iki tarama aynı yerel politika dosyasını kullanır.
Üretimde referans politikayı korunan hedef daldan sağlayın. Pilot pipeline
çalışma dizinindeki örnek politikayı kullanır.

## Kural ve puan

[Örnek politika](architecture.json) bu pilot için seçilmiş katmanları içerir.
Kurumsal bir ADR onayı anlamına gelmez. `layers` servisleri katmanlara bağlar.
`allows` her katmanın bağımlı olabileceği katmanları listeler. Aynı katman
için de açık izin gerekir. `forbidden` izinlerden bağımsız olarak belirli
abone ve yayıncı çiftlerini yasaklar. Eşleşen bir bağlantının ucu tanımsızsa
`unmapped` ihlali oluşur. Döngüye giren her bağlantı için bir dönüş yolu verilir.

Puan, uyumlu bağlantı sayısının tüm eşleşen bağlantılara oranının 100 ile
çarpılmasıdır. Her tüketici, sağlayıcı, ilişki türü ve hedef birleşimi bir kez sayılır.
Aynı bağlantı birden fazla kuralı ihlal edebilir. Hiç eşleşme yoksa puan
hesaplanmaz. Yayıncısı bulunamayan konular `unresolvedTopics` içinde ayrıca
listelenir. Dinamik konular, servis içi çağrılar, çözümlenemeyen başvurular
ve ortak veritabanları puana girmez.

PR modunda ihlal kimliği kural ve yönlü bağlantının birleşimidir.
Satır değişikliği tek başına yeni ihlal oluşturmaz. Yalnızca yeni mimari
ihlaller PR sonucunu başarısız yapar. Mevcut ve giderilenler ayrıca sayılır.
Dosya modunda tüm mimari ihlaller değerlendirilir. Sözleşme ihlali her iki
modda da bağımsız olarak başarısızlığa yol açar. Çıkış kodları başarılı
denetim için 0, ihlal için 1, girdi veya analiz hatası için 2'dir.

Kataloglu raporu Jira'daki ArchGuard sayfasında açabilirsiniz. Ayrıntılı
kanıtlar JSON içindeki `architecture` bölümünde ve HTML raporunda bulunur.

## Sürümlü politikalar

`--architecture` eski biçimi ve `archguard.policy/v1` şemasını birlikte kabul eder.
Eski dosya değiştirilmeden çalışmaya devam eder. v1 dosyasında `forbidden` listesi
yerine kimlikli `rules` kullanılır. Her kuralın `severity` (info, warning, error,
critical), `enforcement` (mandatory, advisory), `rationale`, `owner` ve `adr` alanları
vardır. Katman, döngü ve tanımsız servis denetimleri `checks` altında aynı alanlarla
açıklanır. Raporda her ihlal kural kimliğini, `architecture.after.policy` ise
politikanın kimliğini, sürümünü ve içerik özetini taşır.

```powershell
python policy.py upgrade examples/architecture.json --id acme-architecture --name Acme --out org.json
python policy.py validate org.json
```

### Kapsamlar

[Örnek kuruluş](policies/organization.json), [takım](policies/team-iletisim.json) ve
[depo](policies/repository-notifications.json) dosyaları birlikte kullanılabilir.
Birleştirme sırası kuruluş, takım ve depodur. Dosyaların komuttaki sırası sonucu
değiştirmez.

```powershell
python policy.py merge examples/policies/organization.json examples/policies/team-iletisim.json examples/policies/repository-notifications.json --out effective.json --explain rules.IL-NOTIFY-LEDGER
python archguard.py ... --architecture effective.json
```

- Aynı öncelikteki iki dosya aynı anahtara farklı değer verirse birleştirme durur.
- Zorunlu bir kural alt kapsamda kapatılamaz, tavsiyeye indirilemez, önemi
  düşürülemez ve kapsadığı bağlantı değiştirilemez. Önemi yükseltilebilir.
- Katman denetimi zorunluysa alt kapsam üst kapsamın atadığı servis katmanını
  değiştiremez ve `allows` iznini genişletemez. Yeni servis eklemek ve izni
  daraltmak serbesttir.
- `locked` listesindeki bölümlerde alt kapsam yalnızca yeni anahtar ekleyebilir.
- Alt kapsamın `defaults.severity` değeri üst kapsamdan gelen kuralları etkilemez.
- Birleşik dosyadaki `origin.sources`, her kararı veren dosyaları sırayla listeler.

### Onay ve sürüm geçmişi

```powershell
python policy.py store lab-local/policy-store --approvers mimar,cto draft org.json --author gelistirici
python policy.py store lab-local/policy-store --approvers mimar,cto approve 1 --actor mimar
python policy.py store lab-local/policy-store --approvers mimar,cto activate 1 --actor mimar
python policy.py store lab-local/policy-store history
python policy.py store lab-local/policy-store export --out active.json
```

Yukarıdaki adlı kullanım, kuruluşa bağlanmamış depo içindir; adlar doğrulanmaz. Şirket kullanımında depo bir kez kuruluşa bağlanır. Sonra taslak, onay, yayın ve geri alma imzalı oturumla yapılır; `--author`, `--actor` ve `--approvers` kullanılmaz:

```powershell
python policy.py store lab-local/policy-store bind acme platform          # yönetici, ARCHGUARD_ISSUER_KEY ile
$env:ARCHGUARD_SESSION = "<geliştiricinin oturumu>"; python policy.py store lab-local/policy-store draft org.json
$env:ARCHGUARD_SESSION = "<mimarın oturumu>";       python policy.py store lab-local/policy-store approve 1
```

Kimin neyi yapabileceği ve oturum kurulumu: [Roller ve görevler](security.md#roles).

Taslağı hazırlayan kişi kendi taslağını onaylayamaz. Yürürlüğe yalnızca onaylı
sürüm alınabilir. Taslak, hazırlandığı andaki yürürlükteki sürümü temel olarak
kaydeder. Bu temel artık güncel değilse yayın reddedilir ve taslağın güncel
sürümden yeniden hazırlanması gerekir. Sürüm dosyaları içerik özetiyle korunur.
Onaydan sonra yapılan değişiklik reddedilir. `HEAD.json` tek atomik yazımla
güncellenir. Tüm işlemler `audit.jsonl` dosyasına eklenir. Depo bir kilit dosyasıyla
eşzamanlı yazmayı engeller. Yarım kalmış bir işlemden sonra `.lock` dosyası kalırsa
başka işlem çalışmadığını doğruladıktan sonra silin.

### Etki önizlemesi

Bir politikayı yürürlüğe almadan önce aynı kaynakları iki politikayla karşılaştırın.
Kaynaklar bir kez taranır, böylece fark yalnızca politikadan gelir. `--revision` verilirse
dosyalar Git nesnelerinden okunur; çalışma ağacı ve politika deposu değişmez.

```powershell
python policy.py preview --current examples/policies/organization.json --candidate aday.json --revision HEAD --python-root examples/trilingual/python --consumers examples/trilingual/ts --catalog examples/services.json --json-out lab-local/policy-preview.json
python policy.py preview --store lab-local/policy-store --version 3 --revision HEAD --python-root src
```

Sonuç yeni, kapanan, istisnaya alınan ve değişmeyen ihlalleri, önemi değişen
bulguları ve her takımın etkisini gösterir. Takımlar tüketici servisin katalog
kaydından gelir. Katalogda olmayan servis `Sahipsiz` olarak sayılır. API kökü
(`--api-root`) bu sürümde önizlemeye dahil değildir.

### Süreli istisnalar

```json
"exceptions": [{"id": "EX-1", "rule": "AG-LAYER", "consumer": "payments", "provider": "invoice",
                "owner": "Ödemeler", "expires": "2027-03-31", "reason": "Fatura API geçişi sürüyor",
                "ticket": "KAN-42"}]
```

`id`, `rule`, `consumer`, `provider`, `owner`, `expires` ve `reason` zorunludur. `kind`
ve `topic` istisnayı tek bir bağlantıya daraltır. Bitiş günü dahil istisna uygulanır.
Ertesi gün ihlal yeniden başarısız sayılır ve raporda `expiredException` olarak işaretlenir.
İstisna kapsamındaki ihlal `waived` listesine taşınır ve puan değişmez. Hiçbir bulguyla
eşleşmeyen istisna `unusedExceptions` içinde görünür. Alt kapsam üst kapsamın zorunlu
kuralına istisna tanımlayamaz; böyle bir istisna kuralın tanımlandığı kapsamda onaylanmalıdır.
Süresi dolmuş istisna içeren taslak depoya alınmaz.

### Geri alma

```powershell
python policy.py store lab-local/policy-store --approvers mimar,cto rollback --actor cto --reason "Yanlış alarm artışı"
```

Geri alma, yürürlükteki sürümden önce yürürlükte olan sürüme döner. `HEAD.json` tek
atomik yazımla güncellenir. Yayın ve geri alma, gerekçeleriyle birlikte `audit.jsonl`
dosyasına eklenir. Geri dönülen sürüm, önceki raporun bulgu kümesini aynen üretir.
Geri alınan sürüm temel alınarak hazırlanan taslaklar artık yayınlanamaz.

Bu sürümde onaylayıcı adları komut satırından verilir ve kimlik doğrulanmaz. Kimliğin
güvenilen oturumdan alınması 12.1 aşamasının konusudur.


## Olay SDK yapılandırması

Java, C# ve Rust tarayıcıları Spring Kafka, MassTransit, RabbitMQ ve rdkafka gibi bilinen
çerçeveleri tanır. Go, Python ve TypeScript tarafında olaylar çoğunlukla şirket içi bir
kütüphaneyle yayımlanır. Bu kütüphaneyi bir kez tanımlayın:

```json
{
  "version": 1,
  "sdks": [
    {"id": "acme-python", "language": "python", "module": "acme.bus", "publish": ["emit"], "subscribe": ["on"], "topicKeyword": "topic"},
    {"id": "confluent", "language": "python", "client": "confluent_kafka.Producer", "publish": ["produce"], "topicKeyword": "topic"},
    {"id": "acme-kafka", "language": "typescript", "module": "@acme/kafka", "publish": ["send"], "topicProperty": "topic"},
    {"id": "acme-go", "language": "go", "module": "example.com/acme/bus", "publish": ["Emit"], "subscribe": ["On"]}
  ]
}
```

| Alan | Anlamı |
| --- | --- |
| `module` | Fonksiyonların veya metotları çağrılan nesnenin içe aktarıldığı yol. Python modülü, npm paketi veya Go paket yolu. |
| `client` | Yalnız Python. Örneği bir değişkene atanan sınıf veya fabrika (`modül.Sınıf`). |
| `publish`, `subscribe` | Yayımlayan ve dinleyen fonksiyon veya metot adları. Python'da dinleyici dekoratör olarak da kullanılabilir. |
| `topicArg` | Konunun bulunduğu argüman sırası. Varsayılan 0. |
| `topicKeyword` | Python'da konunun anahtar sözcüğü (`topic=`, `topics=`). |
| `topicProperty` | TypeScript'te konunun nesne argümanındaki özelliği (`send({topic: ...})`). |
| `payloadArg`, `handlerArg` (+ `...Keyword`) | Verildiğinde çağrı yalnızca bu argüman varsa sayılır. Python ve TypeScript'te `handlerArg` alan okuma kanıtı için de kullanılır. |
| `includeDefaults` | `false` ise pilot SDK'ları (`archguard.events`, `@archguard/events`, `example.com/archguard/pilot/events`) tanınmaz. |

Konu metin, aynı dosyadaki sabit veya bunların listesi olabilir. Başka her durumda çağrı
"çözülemedi" olarak bildirilir ve kapsam oranına girer. Raporun `eventSdks` alanı hangi
yapılandırmayla tarandığını gösterir. Tanınmayan kalıplar (nesne özniteliğinde tutulan
istemci, zincirle oluşturulan TypeScript istemcisi, Go yapı alanındaki konu) bilinen
sınır K1a'dadır. Bu durumlarda SDK'yı saran tek bir fonksiyonu yapılandırmaya eklemek
çoğu zaman yeterlidir.

## Doğruluk ölçümü ve kapsam

`examples/accuracy/` içindeki her dilde `orders` ve `shipping` servisleri vardır. Vakalar
`expected.json` dosyasında üç etiketle tanımlanır. `positive` bulunması gereken bağlantıdır.
`negative` bağlantı üretmemesi gereken benzer koddur: metin içi çağrı görünümü, yorum,
aynı adlı yerel fonksiyon. `ambiguous` hedefi yalnızca çalışma anında bilinen çağrıdır ve
çözülemedi olarak bildirilmelidir. Beklenen satır, kaynaktaki `ACC[kimlik]` işaretinden
okunur. İşaretsiz vaka ve vakasız işaret hata verir. Etiketlenmemiş her bulgu yanlış alarm sayılır.

```powershell
python tools/project.py accuracy
python accuracy.py --language python --language go --html-out lab-local/accuracy.html
python accuracy.py --update-baseline examples/accuracy/baseline.json
```

Rapor dil ve bağlantı türü (olay, HTTP, modül, sözleşme) başına doğru bulgu, yanlış alarm
ve kaçırılan ilişki sayısını; kesinlik ve duyarlılığı; bildirilen ve sessiz kalan belirsiz
vakaları gösterir. `critical` işaretli bir vaka kaçırılırsa ya da sessiz kalırsa komut 1 döner.
Referansa göre kötüleşen her vaka gerileme sayılır. Referansı yalnızca bilinçli bir
iyileştirmeden sonra güncelleyin ve değişikliği inceleme notuna ekleyin. Yeni bir kaçırma
bulunduğunda önce ilgili dilin klasörüne en küçük örneği ve işaretini ekleyin.

API vakaları aynı servisin yayımlanmış ve önerilen sözleşmesini karşılaştırır. Alan silme,
ad değişikliği, tür değişikliği ve zorunlu hale gelen girdi uyumsuz olarak bildirilmelidir.
İsteğe bağlı alan eklemek bildirilmemelidir.

Sınırlar: Veri kümesi küçüktür ve analizörlerin desteklediği kalıpları sınar. %100 sonuç,
gerçek şirket kodunda aynı oranın elde edileceğini göstermez. Başka modülden gelen sabitler,
yeniden atanan değişkenler, yapılandırmadan okunan konular ve sarmalayıcı fonksiyonlar
çözülmez. Bu çağrılar sessizce geçmez, çözülemedi olarak bildirilir.

### Kapsam durumu

Her mimari sonuç `coverage` ve `compliance` alanlarını içerir. Kapsam oranının paydası
kanıtı bulunan bağlantı adaylarıdır: çözümlenen çağrılar ve çözümlenemeyen çağrılar.
Çözümlenemeyen olay, HTTP veya modül çağrısı ya da yayıncısı bulunamayan konu varsa
100 puan bile `partial` olarak raporlanır ve "tam uyum doğrulanamadı" yazılır. `--catalog`
verildiğinde kritik servislerdeki boşluklar ayrıca listelenir. `--require-coverage` ile bu
boşluklar PR sonucunu başarısız yapar.

## Geliştirici incelemesi

`review.py`, `--json-out` ile yazılmış bir rapordan inceleme paketi üretir. PR modunda
(`archguard.py pr`) ihlaller yeni ve mevcut borç olarak ayrılır. Dosya modunda temel
karşılaştırma yoktur; bu durumda bulgular "temel yok" olarak işaretlenir ve bir uyarı
gösterilir.

- **Özet:** Yeni ihlal, sözleşme bulgusu, mevcut borç, kapanan ihlal, etkilenen servisler,
  en yüksek risk (katalog verilmişse P1–P3) ve önerilen inceleme sırası. Önce yeni bulgular,
  sonra sözleşme bulguları, sonra önem ve servis kritikliği gelir.
- **Uyarılar:** Kapsam eksikliği, kritik servisteki çözümlenemeyen bağlantılar, temel
  karşılaştırmanın olmaması, katalog dışı servisler, eski sürüme ait kanıt ve tarihi gelen
  geri bildirimler. Uyarılar filtrelerden bağımsız olarak hep görünür.
- **Kanıt:** `--repo` verildiğinde satırlar raporun `head` commit'inden (yoksa `--commit` ya da
  HEAD'den) okunur, çalışma ağacından değil. Durumlar: doğrulandı, eski sürüm (satır yok),
  dosya yok, gizli (depo dışı). `--no-excerpts` paylaşılacak paketlerde kaynak satırlarını çıkarır.
- **Kimlik:** Bulgu kimliği kural, tüketici, sağlayıcı, tür ve hedeften türetilir. Satır
  kayması kimliği değiştirmez.

### Geri bildirim

```powershell
python review.py feedback add --store lab-local/feedback.jsonl --finding A-1234567890 --verdict false-alarm --reason "Yalnız test ortamında çağrılıyor" --reviewer ayse --review-by 2027-01-31
python review.py rapor.json --repo . --feedback lab-local/feedback.jsonl --html-out lab-local/Review.html
```

Kayıt `python review.py feedback bind --store lab-local/feedback.jsonl acme platform` ile bir kuruluşa bağlandıysa inceleyen oturumdan alınır; `--reviewer` kullanılmaz ([Roller ve görevler](security.md#roles)).

Kararlar `false-alarm`, `expected-exception` ve `true-issue`'dur. Gerekçe, inceleyen ve
gözden geçirme tarihi zorunludur. Tarih en fazla 180 gün sonrası olabilir. Geri bildirim
bulgunun kuralını, önemini veya durumunu değiştirmez. Kural sahibine kural başına sayı
olarak özetlenir. Kuralı değiştirmek için politika taslağı hazırlanıp onaya sunulmalıdır.
Beklenen istisnalar için `exceptions` (süreli istisna) kullanılır.

### Testli düzeltme önizlemesi

```powershell
python archguard.py remediate --python-root examples/remediation --architecture examples/architecture.json --out lab-local/remediation --test-command "python -m unittest"
```

Test komutu kaynak kökünün geçici bir kopyasında, yamadan önce ve sonra çalışır. Geçen
testleri bozan yama aday listesinden çıkar ve onaylanamaz. Testler yamadan önce de
başarısızsa sonuç güvenilmez olarak işaretlenir. Komut 600 saniyede biter. Testler
kaynak kökünün dışındaysa bu karşılaştırma yapılamaz (bkz. bilinen sınır R2).

## Python AST

`--python-root` altındaki ilk klasör servis adıdır. Örneğin `examples/trilingual/python/invoice/consumer.py` dosyası `invoice` servisine aittir. UTF-8 kodlu Python kaynakları standart kütüphanedeki `ast` ile okunur. Tarama proje kodunu çalıştırmaz. Kullanılan Python yorumlayıcısı kaynak dilinin sözdizimini desteklemelidir. Hatalı sözdizimi analiz hatası üretir. Sanal ortamlar, önbellekler ve yerel sembolik bağlantılar taranmaz.

- **Olaylar** · Pilot SDK adı `archguard.events` olarak kabul edilir. `publish(topic, payload)`, `subscribe(topic, handler)` ve `@subscribe(topic)` biçimleri sabit konu adlarıyla eşleştirilir. SDK için ayrı kurulum gerekmez. Aynı dosyada daha önce tanımlı fonksiyon, asenkron fonksiyon ve lambda geri çağrıları desteklenir.
- **Alan kanıtı** · Geri çağrının ilk parametresinde `event.currency`, `event["currency"]` ve `event.get("currency")` okumaları izlenir. Basit yerel ad aktarımları desteklenir. Doğrudan yazma ve silme işlemleri okuma sayılmaz. Başka dosyadaki geri çağrılar, dinamik alan adları, iç içe fonksiyonlar ve tüm olası kontrol akışları çözümlenmez.
- **HTTP** · `requests` ve `httpx` modül çağrıları ile `urllib.request.urlopen` tanınır. URL'nin yalnızca ana makine ve standart dışı port bilgisi raporlanır. Dinamik veya eşleşmeyen hedefler çözümlenemeyen referanslarda görünür. Oturum nesneleri ve özel istemci sarmalayıcıları kapsam dışıdır.
- **Modüller** · Mutlak Python importları `modules` eşlemesindeki en uzun nokta sınırlı öneke göre değerlendirilir. `from pilot import payments` için açıkça eşlenmiş `pilot.payments` önceliklidir. Göreli, dinamik ve katalogda bulunmayan modüller servis bağlantısı sayılmaz.

### Üç dilli doğrulama

`python tools/project.py demo` sonrasında `lab-local/Pilot.html` dosyasındaki `trilingual.json` örneğini seçin. Go `payments` olayını Python `invoice` okur. Python'ın ürettiği olay Go `ledger` servisine, oradan TypeScript `reporting` servisine ulaşır. Kaldırılan `currency` alanının kullanımı Python kaynağında 9. satırdadır. Sonraki iki etki potansiyeldir.

Grafikteki bağımlılık okları olay akışının tersidir. Python'ın `reporting.test` isteği ile `invoice → reporting → ledger → invoice` döngüsü oluşur. Beş bağlantının üçü uyumsuzdur. Aynı HTTP bağlantısı katman kuralını da ihlal eder. Sonuç dört mimari ihlal ve 40/100 uyumdur.

PR modunda kaynak köklerini depo köküne göre belirtin. Örneğin `python archguard.py pr --base main --go-root examples/producers --python-root examples/trilingual/python --consumers examples/trilingual/ts --architecture examples/architecture.json`. PR analizi commit edilmiş dosyaları okur. Bitbucket değişkeni `ARCHGUARD_PYTHON_ROOT` ve otomasyon yapılandırmasındaki `pythonRoot` isteğe bağlıdır.


## Java ve Spring

`--java-root` altındaki ilk klasör servis adıdır. JDK 17+ gereklidir. Araç önce PATH üzerindeki javac dosyasını, ardından JAVA_HOME altındaki derleyiciyi arar. Yardımcıyı geçici bir klasörde derler ve aynı JDK'nın java aracını kullanır. Proje kaynakları UTF-8 olarak JDK ağaç API'si ile ayrıştırılır. Derleme, anotasyon işleme ve proje başlatma adımları çalıştırılmaz. JDK yoksa Java testleri atlanır. Java kaynaklarıyla analiz istendiğinde eksik JDK bir hata üretir.

```powershell
python archguard.py examples/published.json examples/proposed.json --go-root examples/producers --python-root examples/trilingual/python --java-root examples/four-language/java --consumers examples/four-language/ts --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/four-language.json
```

Örnek sözleşme değişikliği ve mimari ihlal içerir. Çıkış kodu 1 beklenir. PR modunda dizinler depo köküne göredir. Bitbucket için `ARCHGUARD_JAVA_ROOT`, otomasyon için `javaRoot` kullanılır. İki ayar da isteğe bağlıdır.

### Tanınan yapılar

- **Paketler** · Normal, statik ve yıldızlı import hedefleri `modules` tablosunda en uzun nokta sınırlı paket adıyla eşleşir. Eşlenmeyen harici paketler atlanır.
- **Spring HTTP** · Açık türü belirtilmiş RestTemplate, RestClient ve WebClient istemcileri ile FeignClient bildirimleri incelenir. Sabit mutlak URL için yalnızca ana makine ve standart dışı port saklanır. Feign servis adı önce `hosts` tablosunda, ardından `layers` içindeki servis adlarında aranır. Dinamik veya bağıl URL'ler çözümlenemeyen referans olabilir.
- **REST** · Controller ve RestController sınıflarında RequestMapping ön eki ve metot yolları birleştirilir. GetMapping, PostMapping, PutMapping, PatchMapping, DeleteMapping ve RequestMapping yöntemleri tanınır. Yöntem belirtilmeyen RequestMapping için ANY yazılır. Rotalar `architecture.after.endpoints` listesine eklenir. Tek başına bir rotanın varlığı çağıran servis kanıtı sayılmaz.
- **Kafka** · KafkaTemplate.send çağrıları ve KafkaListener konuları doğrudan metin veya aynı sınıftaki sabit metin üzerinden eşleştirilir. Dinleyicinin ilk Header olmayan parametresinde alan, JavaBean getter, record erişimi ve sabit anahtarlı get okumaları aranır. Alanın kaldırılması durumunda dinleyicinin konumu ve okuma satırı ayrı tutulur.

Sınırlar arasında özellik dosyasından yüklenen konular, SpEL, dinamik hedefler, özel sarmalayıcılar, kalıtım ve tam tür çözümlemesi bulunur. Konu eşleştirmesi, aynı olay adının aynı ortamda aynı mesajı temsil ettiği varsayımına dayanır. Gerçek mesaj teslimi ve servislerin çalışabilirliği doğrulanmaz.

### Dört dilli doğrulama

Go payments → Python invoice → Go ledger → Java notifications → TypeScript reporting. İlk tüketici currency alanını okur. Sonraki üç servis potansiyel etki kapsamındadır. Java tarafındaki GET /notifications/status bildirimi `NotificationController.java` dosyasındadır. Örnek grafikte 8 bağlantı, 6 uyumsuz bağlantı ve 25/100 uyum beklenir.


<a id="c-sharp"></a>
## C# ve ASP.NET Core

`python tools/project.py csharp` komutu `requirements-csharp.txt` dosyasında sürümleri sabitlenmiş Tree-sitter paketlerini `.ci-bin/csharp` dizinine yükler. Python 3.10+ ve uyumlu hazır pip paketleri gerekir. C# taraması kaynakları derlemez, MSBuild çalıştırmaz ve proje paketlerini yüklemez. Ayrıştırıcı yoksa C# testleri atlanır. C# kaynaklarıyla analiz istendiğinde eksik ayrıştırıcı hata üretir.

```powershell
python archguard.py examples/published.json examples/proposed.json --go-root examples/producers --python-root examples/trilingual/python --java-root examples/four-language/java --csharp-root examples/five-language/csharp --consumers examples/five-language/ts --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/five-language.json
```

Örnekte bilerek ihlaller oluşturulduğu için 1 çıkış kodu beklenir. `--csharp-root` tek başına da kullanılabilir. Kökün ilk alt dizini servis adıdır. PR modunda depo köküne göre yol verin. Yalnızca ilgili commit'teki `.cs`, `.csproj` ve kökteki `archguard-topics.json` okunur. Bitbucket değişkeni `ARCHGUARD_CSHARP_ROOT`, otomasyon ayarı `csharpRoot` olarak adlandırılır.

### Çözümleme kuralları

- **ASP.NET Core** · MVC Route, HttpGet, HttpPost, HttpPut, HttpDelete, HttpPatch, HttpHead ve HttpOptions öznitelikleri ile Minimal API MapGroup ve sabit MapGet, MapPost gibi yollar tanınır. Rotalar tek başına servis bağımlılığı sayılmaz.
- **HttpClient** · Sabit mutlak URI kullanan yaygın asenkron çağrılar ve HttpRequestMessage ile SendAsync desteklenir. Yalnızca ana makine ve standart dışı port saklanır. Dinamik adresler ve BaseAddress üzerinden çözümlenmesi gereken göreli yollar, çözümlenemeyen referans olarak kalır.
- **MassTransit** · IConsumer ve ConsumeContext türleri ile Publish çağrıları izlenir. Doğrudan Message alan okumaları ve basit yerel ad aktarımları için kaynak satırı kaydedilir. Farklı dillerle eşleştirme için [örnek konu dosyasındaki](five-language/csharp/archguard-topics.json) gibi tam tür adını olay kimliğine bağlayın. Örtüşen adaylarda eşleştirme yapılmaz. Açık eşleme yoksa `masstransit:` önekli yerel tür kimliği kullanılır. Bu kimlik broker üzerindeki gerçek adresi kanıtlamaz.
- **RabbitMQ** · IModel ve IChannel üzerinde BasicPublish, BasicConsume ve QueueBind çağrılarının senkron ve asenkron biçimleri desteklenir. Varsayılan exchange kuyruk adına göre eşleşir. Diğerleri için exchange ve tam yönlendirme anahtarı birlikte değerlendirilir. Jokerli bağlar, sanal sunucu ayrımı, dinamik broker ayarları ve ham ileti gövdesi çözümleme kapsam dışındadır.
- **Ad alanı ve proje** · Önce politika modülleri, ardından tek serviste tanımlanmış tam namespace adı kullanılır. Aynı ad alanı birden çok servise aitse katalog eşlemesi gerekir. ProjectReference yolları taranan kök içinde çözümlenir. MSBuild koşulları ve değişkenleri değerlendirilmez. Ad alanı ve proje işaretleri ayrı kanıtlar olarak sayılır.

Bu bir sözdizimi analizi olduğu için özel sarmalayıcılar, tüm tür çıkarımları ve çalışma zamanı yönlendirmeleri garanti edilmez. Örnek dosyalar ayrıştırma testi içindir. Çalışan bir .NET servisi veya canlı mesaj altyapısı gerektirmez.

### Beklenen örnek sonucu

Go payments → Python invoice → Go ledger → Java notifications → C# billing. Billing'den sonra olay iki kola ayrılır. TypeScript reporting servisi ReportReady olayını, C# refunds servisi ise refunds.check kuyruğunu dinler. İlk alan okumasından sonraki etkiler potansiyeldir. Yedi serviste 13 bağlantı, 10 uyumsuz bağlantı ve 23,08/100 uyum beklenir.

<a id="rust"></a>
## Rust, Cargo ve Kafka

`python tools/project.py rust` komutu isteğe bağlı ayrıştırıcıları kurar. Her servis için kökün altında bir dizin kullanın. Örneğin `rust/audit/src/lib.rs` için servis adı `audit` olur.

```powershell
python archguard.py examples/published.json examples/proposed.json --producers examples/producers --python-root examples/trilingual/python --java-root examples/four-language/java --csharp-root examples/five-language/csharp --rust-root examples/six-language/rust --consumers examples/six-language/ts --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/six-language.json
```

Örnek, zorunlu para birimi alanını kaldırır. Çıkış kodu 1 beklenir. Ödemeden raporlamaya uzanan olası yol `payments → invoice → ledger → notifications → billing → audit → reporting` şeklindedir. Bu yol çalışma anında her mesajın iletildiğini kanıtlamaz. Grafikte 16 bağımlılığın 12'si en az bir kuralı ihlal eder.

PR modunda `--rust-root` için depo köküne göre yol verin. İki Git sürümündeki `.rs` ve `Cargo.toml` dosyaları analiz edilir. Bitbucket değişkeni `ARCHGUARD_RUST_ROOT`, otomasyon ayarı `rustRoot` olarak adlandırılır.

- **Cargo** · `[dependencies]` altındaki yerel `path` ve üst çalışma alanından devralınan `workspace = true` bağımlılıkları izlenir. Yalnızca tarama kökünde görülen manifestlere bağlanır. Harici paketler, koşullu hedefler, derleme ve test bağımlılıkları kapsam dışıdır. `use` yolları ayrıca katalogdaki `modules` kurallarıyla eşleşir.
- **HTTP** · Axum Router rotaları, Actix Web yöntem öznitelikleri ve App rotaları okunur. reqwest çağrılarında sabit URL'den sunucu adı ve gerekirse port saklanır. Dinamik adresler çözümlenmemiş olarak işaretlenir.
- **Kafka** · rdkafka tüketicisinde `subscribe` ile verilen sabit konu dizileri ve üreticide doğrudan `send` veya `send_result` içine yazılan FutureRecord ve BaseRecord çağrıları izlenir. Tek konuya abonelikten sonra aynı kapsamda `recv`, `payload`, `serde_json::from_slice` ve doğrudan alan okuması için satır kanıtı üretilir. Birden çok konunun alanları otomatik olarak bir konuya atanmaz.
- **Sınırlar** · Bu analiz Cargo çalıştırmaz, makro açmaz ve koşullu derleme seçeneklerini değerlendirmez. Dinamik konu adları, özel sarmalayıcılar ve fonksiyonlar arası veri akışı eksik kalabilir. Yerel taramada gizli dizinler, sembolik bağlantılar ve `target` atlanır.

<a id="api"></a>
## API sözleşmeleri ve tüketici etkisi

Ayrıştırıcıları bir kez `python tools/project.py api` ile kurun. Yerel karşılaştırma için aşağıdaki komutu depo kökünde çalıştırın.

```powershell
python archguard.py --api-base examples/api/published --api-root examples/api/proposed --architecture examples/architecture.json --catalog examples/services.json --json-out api-report.json
```

Örnekte üç uyumsuzluk bulunduğu için çıkış kodu 1 olur. Yalnızca envanter ve mimari kontrol için `--api-base` seçeneğini kaldırın. Denetim başarılıysa çıkış kodu 0, girdi veya analiz hatasında 2 olur.

| Değişiklik | Sağlayıcı | Etkilenen istemci |
|---|---|---|
| Protobuf Payment.currency alanı kaldırıldı | payments | invoice |
| GraphQL Invoice.total alanı kaldırıldı | billing | reporting |
| GET /entries/{id} için region sorgu parametresi zorunlu oldu | ledger | notifications |

**PR analizi** için `python archguard.py pr --base main --head HEAD --api-root api --architecture examples/architecture.json` kullanın. PR modu ortak ata ile kaynak commit'ini karşılaştırır. Çalışma dizinindeki kaydedilmemiş değişiklikleri okumaz. Bitbucket değişkeni `ARCHGUARD_API_ROOT`, yerel otomasyon ayarı `apiRoot` olur. API kökünü olay şemalarının bulunduğu `--contracts` dizininden ayrı tutun.

### Dosya düzeni

API kökünün her doğrudan alt dizini bir servistir. Sağlayıcı tanımlarını ve istemci dosyalarını ilgili servis dizinlerine yerleştirin. [Yayımlanmış örnek](api/published/) ve [değişiklik önerisi](api/proposed/) aynı düzeni kullanır.

- **Protobuf ve gRPC** · `.proto` dosyalarının import yolları API köküne göredir. Protoc geçici dizinde yalnızca tanımlayıcı üretir. RPC imzası, akış türü, kullanılan mesajların alan adları, numaraları, türleri ve enum değerleri karşılaştırılır. Python istemcilerinde `*_pb2_grpc` modülünden gelen, yerel değişkene atanmış Stub nesnelerindeki doğrudan yöntem çağrıları eşleştirilir. Alan değişikliği ilgili RPC'yi kullanan istemcileri inceleme adayı yapar. Her istemcinin o alanı okuduğu kanıtlanmaz.
- **GraphQL** · Servis içindeki `.graphql`, `.gql` ve `.graphqls` tanımlarından şema kurulur. Sorgudaki alan adları, takma adlar ve iç içe seçimler şemaya bağlanır. Aynı sorgunun birden çok olası sahibi varsa bağlantı kurulmaz. Şema karşılaştırması graphql-core kurallarını kullanır. Tür düzeyindeki değişiklikler için tüketici her zaman belirlenemeyebilir.
- **OpenAPI** · `openapi.yaml`, `openapi.yml`, `openapi.json` ve `*.openapi.yaml` gibi dosyalarda 3.x yolları okunur. Yöntem kaldırma, yeni zorunlu istek girdileri, alan türleri ve başarılı yanıt tanımlarındaki değişiklikler incelenir. Yerel JSON Pointer başvuruları desteklenir. Harici belgeler indirilmez.
- **REST eşleştirmesi** · API kökündeki Python dosyalarında requests ve httpx çağrıları için sabit URL, mimari politikanın `hosts` eşlemesi, HTTP yöntemi ve yol şablonu kullanılır. Tam yol eşleşmesi parametreli rotaya tercih edilir. Ek dil köklerinde keşfedilen Java, C# ve Rust rotaları da eşleştirmeye katılır. İstek adresindeki gerçek parametre değerleri rapora yazılmaz.

### Sonuçları yorumlama

Panel güncel bağımlılıkları gösterir. Kaldırılan bir işleme gelen çağrı güncel grafikte çözümlenmemiş görünebilir. Etki analizi, önerilen sürümde hâlâ bulunan çağrıyı önceki tanımla eşleştirdiği için aynı çağrıyı bulguda gösterebilir. İstemci çağrısı da kaldırılmışsa o istemci doğrudan etkilenmiş sayılmaz.

Bu denetim statiktir. Çalışma anında üretilen adresler, özel SDK'lar, tüm GraphQL fragment ve federasyon senaryoları, OpenAPI şema bileşimleri ve bütün Protobuf tel biçimi uyumluluk kuralları kapsam dışındadır. Kod üretilmez ve çalışan bir servise sorgu gönderilmez.

<a id="workspace"></a>
## Birden fazla yerel Git deposu

`python tools/project.py demo --workspace` ile başlayın. Örnek üç bağımsız, geçici Git geçmişi oluşturur. `checkout` deposundaki ödeme sözleşmesi değişir. `accounting` deposunda invoice doğrudan, ledger ikinci adımda etkilenir. `analytics` deposundaki reporting üçüncü adımdadır. Bu örnekte dört bağlantı depo sınırını geçer. Bağlantı sayısı, benzersiz servis çifti sayısından farklı olabilir.

### Yerel yapılandırma

[Örnek manifesti](workspace.json) depolarınızın üst dizinine kopyalayın. Her deponun `path` değeri manifestin konumuna göre çözülür. Örnek rapor dosyasıyla yapılandırma dosyasına farklı adlar verin. Proje kökünden kendi dosyalarınıza göre aşağıdaki komutu uyarlayın.

```powershell
python archguard.py workspace ../workspace.json --architecture examples/architecture.json --catalog examples/services.json --json-out workspace-report.json
python dashboard.py workspace-report.json --architecture examples/architecture.json --catalog examples/services.json --out workspace.html
```

- **Sürümler** · Her kayıtta benzersiz bir `id`, yerel Git kökü `path` ve `roots` bulunur. `head` verilmezse HEAD kullanılır. `base` verilmezse o depo iki tarafta da aynı sürümde tutulur. Değişen depoda `base` için hedef dal veya commit belirtin. Karşılaştırma her depo için ortak atadan başlar. Tekrarlanabilir sonuç için tam commit kimliklerini kullanın. Git çalışma dizinindeki kaydedilmemiş değişiklikler okunmaz.
- **Kökler** · `go`, `typescript`, `python`, `java`, `csharp`, `rust`, `api` ve `contracts` desteklenir. Her anahtar depo köküne göre tek dizin alır. Yolları / ile yazın. En az bir sürümde dizin bulunmalıdır. Olay şemalarını API dizininden ayrı tutun. Dil ve API ayrıştırıcılarının kurulum koşulları tek depo moduyla aynıdır.
- **Servisler** · Kaynak kökünün ilk alt dizini servis adıdır. Örnekte `"services": {"viewer": "reporting"}` yerel viewer adını katalogdaki reporting ile eşleştirir. Farklı depolarda aynı servis adı bulunduğunda benzersiz adlar verin. Çakışma otomatik birleşmez. Katmanlar, hosts, modules ve sahiplik kataloğu ortak servis adlarını kullanır. Katalogda olmayan servisler için takım tahmin edilmez.
- **Kanıt** · `workspace.repositories` çözümlenen commit kimliklerini, `workspace.services` servislerin yerel adlarını, depolarını ve takımlarını içerir. Dosya yolları depo kimliği ile başlar. Doğrudan etkiden sonraki adımlar olaylar, modül bağımlılıkları ve HTTP ya da API çağrıları üzerinden hesaplanan olası en kısa yollardır. Statik ilişki çalışma anında hata oluşacağını kanıtlamaz.
- **Önbellek** · `.ci-bin/workspace-cache` içinde dil taramaları saklanır. Anahtarda analiz kodu, Python sürümü, depo kimliği, kaynak yolu, Git dizin nesnesi, olay ve incelenen alanlar bulunur. İçerik bütünlüğü bozulduğunda tarama tekrarlanır. `--cache-dir` ile özel dizin, `--no-cache` ile yalnızca çalışma süresince bellek kullanılır. `hits` diskten okunan, `misses` yeniden taranan, `reused` aynı çalışmada kullanılan sonuçları sayar. API tanımları, sözleşmeler ve depolar arası bağlantılar her çalışmada yeniden değerlendirilir. Önbellek yerel kaynak kanıtı içerdiğinden güvenilen bir dizinde saklayın.

Çıkış kodu 0 yeni ihlal veya sözleşme kırılması bulunmadığını, 1 bulgu bulunduğunu, 2 yapılandırma veya analiz hatasını belirtir. Komut yerel depoları okur. Uzak depoları klonlamaz, güncellemez ve Jira'ya gönderim yapmaz.

<a id="digital-twin"></a>
## Mimari dijital ikiz

Çoklu depo raporunun `twin.versions` alanı başlangıç ve hedef durumlarını içerir. Her durum, depo başına sabit bir commit kimliği, servis ve sahiplik listesi, yönlü bağlantılar, sağlık göstergeleri ve etki sıralamasından oluşur. `twin.transitions` komşu sürümler arasındaki farkları, `twin.overall` başlangıç ile hedef arasındaki toplam farkı verir.

Dört sürümlük örnek için `python tools/project.py demo --twin` çalıştırın. Kendi depolarınız için önce [workspace yapılandırmasını](#workspace) hazırlayın. Ardından [ara sürüm listesini](timeline.json) kendi dallarınız, etiketleriniz veya commit kimliklerinizle güncelleyin.

```powershell
python archguard.py workspace ../workspace.json --timeline ../timeline.json --architecture examples/architecture.json --catalog examples/services.json --json-out twin-report.json
python dashboard.py twin-report.json --architecture examples/architecture.json --catalog examples/services.json --out twin.html
```

### Sürüm seçimi

`--timeline` isteğe bağlıdır. Her satırın benzersiz bir `label` değeri ve depo kimliklerini Git referanslarına bağlayan `refs` nesnesi olmalıdır. İlk nokta her depo için ortak atadır. Bir satırda adı geçmeyen depolar önceki commit'te kalır. Son nokta yapılandırmadaki hedef commit'lerden otomatik üretilir. Ara noktalarda geriye giden, hedefin geçmişinde bulunmayan veya önceki durumun ya da hedefin aynısı olan sürümler reddedilir. Karşılaştırma aralığında ilerlemesi gereken her depo için manifestte `base` belirtin.

Sıralama dosyadaki sırayı izler. Her adım bir Git sürüm grubunu temsil eder. Zaman aralıkları eşit olmak zorunda değildir. Tüm noktalar aynı politika ve servis kataloğuyla yeniden değerlendirilir. Geçmişteki sahiplik değişiklikleri ayrıca modellenmez. PR sonucu başlangıç ile hedef arasındaki ihlallere ve sözleşme kırılmalarına dayanır. Ara sürümlerde giderilmiş ihlaller eğilimde görünür.

### Sonuçları yorumlama

| Sürüm | Uyum | Uyumsuz bağlantı | Döngüdeki servis |
|---|---:|---:|---:|
| Başlangıç | 100 | 0 | 0 |
| Raporlama çağrısı | 40 | 3 | 3 |
| Faturalama entegrasyonu | 33,33 | 4 | 3 |
| Hedef | 80 | 1 | 0 |

- **Uyum** tüm çözümlenen bağlantılar içindeki kurala uygun bağlantı yüzdesidir. Bağlantı yoksa puan hesaplanmaz. Döngü sayacında her servis bir kez sayılır. Sahiplik, takımı bilinen servislerin toplam servis sayısına oranıdır.
- **Kritik servis sıralaması** sağlayıcıdan tüketicilere doğru erişilebilen benzersiz servis sayısını kullanır. Eşitlikte kritik tüketici sayısı ve doğrudan tüketici sayısı dikkate alınır. Aynı servise giden birden fazla yol, birden fazla etki sayılmaz.
- **Senaryo** seçilen sürümün grafiği üzerinde çalışır. Servis kaldırma, servise giren ve servisten çıkan bağlantıları kaldırır. Tek hedefi kaldırma, aynı sağlayıcıya aynı tür ve hedefle bağlı tüm çağrıları keser. Örneğin REST'te belirli bir yöntem ve rota, olaylarda belirli bir konu seçilebilir. Etki yolları en kısa olası bağımlılık zincirlerini gösterir. Kalan grafikte uyumun artması kesintinin güvenli olduğunu göstermez.
- **Kapsam** statik kod ve tanım analizidir. Çalışma zamanı trafiği, istek sıklığı, yedeklilik ve gerçek kesinti olasılığı ölçülmez. Simülasyon Git geçmişini, JSON raporunu ve servisleri değiştirmez.

<a id="remediation"></a>
## Onaylı Python yaması

`remediate` yerel Python servis ağacını okur. İlk alt dizin servis adıdır. Örnekte `invoice/totals.py`, `Money` sınıfını `reporting.models` üzerinden alır. Raporlama servisi de faturalamaya bağlı olduğu için bir döngü oluşur. Aracı modülün `Money` tanımını `contracts.money` modülünden aynen aktardığı doğrulanır. Öneri, faturalamadaki kaynak modülü değiştirir ve `Amount` takma adını korur.

### Önizleme

```powershell
python archguard.py remediate --python-root examples/remediation --architecture examples/architecture.json --out lab-local/remediation
```

Çıktı dizini kaynak kökünün dışında olmalıdır. Örnek kaynakta ihlal bulunduğu için beklenen çıkış kodu 1 olur. İhlal yoksa 0, giriş veya doğrulama hatasında 2 döner. Özgün rapor `remediation.json` içinde, her adayın farkı ayrı bir `.patch` dosyasındadır. Yollar Python servis köküne göredir. Rapor ve yamalar yerel kod satırları içerebilir.

1. AST taraması tek dosyadaki mutlak `from ... import ...` ifadelerini inceler. Adların tek bir sade aracı modülden aynı kaynak modüle ulaşması gerekir. Yıldız içe aktarmalar, belirsiz aktarımlar, birden fazla dosyaya yayılan değişiklikler ve diğer bağlantı türleri otomatik uygulanmaz.
2. Motor kaynakları geçici dizine kopyalar. Beklenen modül değişikliği dışındaki AST farklarını reddeder. Git ile `apply --check` çalıştırır, yamayı kopyaya uygular ve çıkan baytları beklenen dosyayla karşılaştırır.
3. Mimari motoru değişen ağacı yeniden tarar. Kaynak kanıtı hedeflenen bağlantı dışında değişmemeli, yeni hedef politikanın izin verdiği farklı bir servis olmalı, yeni ihlal oluşmamalı ve uyum puanı artmalıdır. Her aday özgün duruma göre ayrı değerlendirilir.
4. Panelde **Düzeltmeler** bölümünde farkı ve öncesi/sonrası uyumunu inceleyin. Örnek grafikte üç bağlantıdan ikisi uyumsuzdur. Öneride üçü de uyumludur. Giderilen üç kural ihlalinin ikisi aynı döngünün farklı yönlerine aittir.

### Uygulama

Kaynak değişikliğini onaylıyorsanız önizleme komutunu aynı parametrelerle çalıştırıp sonuna `--approve` ve ilgili 64 karakterlik kodu ekleyin. Kod, çözümlenmiş kaynak kökünü, taranan Python dosyalarını, politika içeriğini ve yama metnini bağlar. Motor yamayı yeniden üretir. Çıktıdaki yama eksikse veya değiştirilmişse uygulamayı reddeder. Yazma öncesinde kaynaklar ve politika tekrar kontrol edilir. Sadece onaylanan dosya atomik olarak değiştirilir. Ardından yeni önizleme üretin. Bu işlem commit veya push yapmaz.

Paneldeki inceleme kararı dosyaya yazma yetkisi vermez. Kod bir değişiklik kimliğidir ve kullanıcı kimliğini doğrulamaz. Otomatik kontroller Python kaynaklarını çalıştırmaz. Dinamik içe aktarmalar, paket başlangıç kodu ve yan etkiler için davranış eşdeğerliği garanti edilmez. Entegrasyondan önce uygulamanın kendi testlerini de çalıştırın. Örnek için `python -m unittest test_remediation` komutu geçici kopyada işlem öncesi ve sonrası fatura hesaplarını sınar.

<a id="batch-migration"></a>
## Altı dilde toplu geçiş

Bu mod, ekip tarafından tanımlanan modül değişikliklerini tek pakette dener. [Örnek plan](migration/plan.json) ve [kaynaklar](migration/src/) için temel kurulum, JDK 17+ ve `python tools/project.py migrate` gerekir. Ayrıştırıcılar `.ci-bin/migrate` altında tutulur.

```powershell
python archguard.py migrate --root examples/migration/src --plan examples/migration/plan.json --architecture examples/architecture.json --out lab-local/migration
```

Önizleme, mevcut ihlaller nedeniyle 1 döndürür. Doğrulanmış paket `migration.json` ve aynı dizindeki `.patch` dosyasında yer alır. Kaynak kökü altındaki dosyalar değişmez. Doğrulanamayan bir plan 2 ile durur. Bu durumda önceki bir raporu yeni sonuç olarak kullanmayın. Uygulama ve geri alma başarılıysa çıkış kodu 0 olur.

### Plan ve kapsam

`roots` her dil için kaynak kökü altındaki bir dizini gösterir. Sonraki dizin servis adıdır. `moves` listesindeki her satırda `language`, `consumer`, `from` ve `to` bulunur. İki modülün tam adı da mimari politikanın `modules` bölümünde ayrı sağlayıcılara bağlanmalıdır. Her satır eşleşmeli ve bildirilen ihlalli içe aktarmayı uygun bir sağlayıcıya taşımalıdır. Tek bir geçersiz eşleme tüm paketi durdurur.

| Dil | Desteklenen örnek | Sınır |
|---|---|---|
| TypeScript | `import type { Money as Amount } from "@pilot/reporting-money"` | Sabit modül adı ve içe aktarılan bağ gerekli |
| Go | `import amount "pilot.local/reporting/money"` | Son yol bileşeni korunur. Nokta ve boş adla içe aktarma atlanır |
| Python | `from reporting.models import Money as Amount` | Üst düzey mutlak içe aktarma. Yıldız ve göreli yollar atlanır |
| Java | `import pilot.reporting.Money;` | Sınıf adı korunur. Statik içe aktarma atlanır |
| C# | `using Pilot.Reporting.Money;` | Sade ad alanı. Takma adlı veya statik using atlanır |
| Rust | `use reporting::money::Money as Amount;` | Tek yol. Gruplu ve herkese açık aktarımlar atlanır |

Yama sadece ayrıştırılmış içe aktarma düğümlerindeki hedefi değiştirir. Yorumlar, metinlerde geçen benzer adlar ve yerel takma adlar korunur. Git yamayı önce geçici kopyada uygular. İkinci mimari taramada bağlantı kanıtları planla karşılaştırılır. Yeni ihlal, ilgisiz kanıt farkı veya artmayan uyum puanı uygulamayı engeller. Örnekte sekiz bağlantının yedisi uyumsuzdur. Yama sonrasında sekiz bağlantı da kurallarla uyumludur. Aynı bağlantı birden çok kuralı ihlal edebildiği için giderilen kural ihlali sayısı 13'tür.

**Risk değerlendirmesi** tek dosyalı, tek dilli ve döngüye dokunmayan bir değişiklik için orta düzeyden başlar. Birden çok dosya, birden çok dil veya döngü değişikliği riski yüksek düzeye çıkarır. Bu sınıflandırma istatistiksel bir güven yüzdesi değildir. Statik doğrulama hedef paketin kurulu olduğunu, derlendiğini ya da aynı davranışı sağladığını kanıtlamaz. Gerçek uygulamada hedef bağımlılıkların hazır olduğunu kontrol edin ve ilgili derleme ile uygulama testlerini çalıştırın.

### Onay ve geri alma

1. Raporu ve tüm yamayı inceleyin. Uygulamaya karar verirseniz aynı komuta `--approve` ve önizlemedeki 64 karakterlik kodu ekleyin. Motor planı yeniden hesaplar. Kaynak ağacı, plan, politika veya incelenen yama değiştiyse uygulama durur. Kod bir değişiklik kimliğidir.
2. Motor değişecek dosyaların özgün baytlarını çıktı dizininde `<kod>.archguard-backup.json` dosyasına kaydeder. Base64 şifreleme sağlamaz. Yedek, rapor ve yama kaynak kod içerebilir. Bunları özel bir dizinde saklayın.
3. Her dosya tek başına atomik olarak değiştirilir. Yazma hatasında motor daha önce yazdığı dosyaları ters sırayla geri yüklemeyi dener. Güç kaybı veya süreç sonlanması durumunda bütün paketin tek işlem olarak tamamlanması garanti edilmez.
4. Başarılı uygulamayı geri çevirmek için aynı komutta `--approve` yerine `--rollback` kullanın ve aynı kodu verin. Yedek, plan, politika ve taranan dosyalar beklenen durumla eşleşmelidir. Sonradan yapılan düzenlemeler varsa işlem durur. Geri alma yerel dosyalarla sınırlıdır. Git geçmişi değiştirilmez.
