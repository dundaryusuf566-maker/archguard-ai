# ArchGuard AI · Bilinen sınırlar

Son güncelleme: 21 Aralık 2026 · Tur 2 sonrası · English: [docs/en/Known-Limitations.md](en/Known-Limitations.md)

Bu liste, ArchGuard'ın bugün yapamadığı veya yalnızca kısmen yaptığı işleri toplar. Her satırda etki, şimdilik uygulanan güvenli davranış ve sınırın ele alınacağı aşama yazılıdır. Bir sınır kapandığında satırı silmeyin. Satırı "Kapandı" bölümüne taşıyıp commit'i ekleyin.

## Analiz kapsamı

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| K1a | Olay SDK yapılandırması fonksiyon çağrılarını ve içe aktarılan nesnelerin metotlarını tanır. Python'da yapılandırılmış sınıfın yerel veya modül değişkenine atanan örneği de tanınır. Şu kalıplar tanınmaz: `self.producer = Producer()` gibi nesne özniteliğinde tutulan istemci, TypeScript'te `new Kafka().producer()` gibi zincirle oluşturulan istemci, Go'da `kafka.Writer{Topic: ...}` gibi yapı alanındaki konu, başka dosyada oluşturulup içe aktarılan istemci. | Bu kalıplarla yazılmış olay çağrıları görünmez. | SDK'yı sarmalayan tek bir fonksiyon (ör. `publish_event(topic, payload)`) yapılandırmaya eklenebilir. | Pilotta karşılaşılan kalıba göre öncelik verilir. 13.1 öncesi. |
| K2 | Başka modülden içe aktarılan sabitler, yeniden atanan değişkenler, yapılandırmadan okunan konular ve sarmalayıcı fonksiyonlar çözülmüyor. | Bağlantı kesin olarak eşleşmez. | Sessiz geçmez. Çözülemedi olarak bildirilir, kapsam oranını düşürür, tam uyum iddia edilmez. | Dosyalar arası sabit çözümleme. 12.0 sonrası ayrı iş. |
| K4 | Doğruluk veri kümesi küçük ve ekip içinde yazıldı. Ölçülen %100 kesinlik ve duyarlılık yalnızca bu kümeye aittir. | Gerçek şirket kodunda oran farklı olacaktır. | Kılavuzda ve raporda açıkça yazılı. | 13.1.2 pilot ölçümü ve 15.0.5 dış doğrulama. Yeni kaçırmalar önce veri kümesine eklenmeli. |
| K5 | Politika önizlemesi (`policy.py preview`) API kökünü (`--api-root`) kapsamıyor. | API çağrılarından gelen bağlantılar önizlemede görünmez. | Kılavuzda yazılı. | 12.2.3 sırasında eklenmeli. |

## Politika ve kimlik

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| P2 | Politika deposunda yarım kalan bir işlemden sonra `.lock` dosyası kalabilir. | Sonraki işlem "kullanılıyor" hatası verir. | Kılavuzda elle silme adımı var. | 13.0.2: süresi dolan kilit ve kurtarma. |
| P3 | Denetim kaydı `HEAD.json` yazımından sonra eklenir. Arada kesinti olursa yayın gerçekleşir ama kayıt eksik kalabilir. | Denetim izinde boşluk olabilir. | `HEAD.json` içindeki etkinleştirme geçmişi ikinci kaynak. | 13.0.4 yedek ve geri yükleme provası. |
| I1 | Yerel pilotta oturum veren yayıncı anahtarı (`ARCHGUARD_ISSUER_KEY`) ve kasa anahtarı aynı bilgisayarda durabilir. İkisine de erişen biri kendine oturum açabilir. | Kişiler arası ayrım, anahtarları kimin tuttuğuna bağlı. | Kullanıcılara yalnızca oturum değeri verilir; yayıncı anahtarı yöneticide kalır. Doğrulama yalnızca açık anahtarı gerektirir, tasarım sunucuya taşınmaya hazır. | 12.2 / 15.0: oturumu kullanıcıların erişemediği bir sunucu verir. |
| I2 | Oturum süresi yerel saate göre denetlenir. Kasa en yeni dizin sürümünü saklar; ancak hiç dizin görmemiş yeni bir kasa ilk gördüğü geçerli dizini kabul eder. | Saati geri alınmış bir bilgisayarda süresi dolmuş oturum açılabilir. | Saat, işletim sistemi tarafından eşitlenmeli. | 13.0 işletim provası: saat sapması denetimi. |
| I3 | `retire-key` eski kopyayı dosya olarak siler. SSD'lerde ve yedeklerde silinen dosyanın içeriği bir süre kalabilir. Yedekler eski anahtarla şifreli kopyalar taşır. | Eski anahtar sızmışsa, eski bir yedek o anahtarla açılabilir. | Yedekleri anahtar sürümüyle etiketleyin; eski sürümün yedeklerini anahtarla birlikte imha edin. | 12.1.4 saklama kapsamı; 13.0.4 yedek provası. |
| I4 | Anahtar değişimi sırasında kasayı kullanan başka bir işlem olmamalı. Windows'ta açık bir dosyanın adı değiştirilemez; değişim hata verip eski anahtarla kalır. 12.1.3 öncesi biçimdeki rapor ve önbellek kayıtları en fazla 30 gün boyunca değişimi engeller (`--drop-legacy` ile bırakılabilir). | Bakım penceresi gerekir. | Kılavuzda adım olarak yazılı. | 13.0 işletim provası: bakım modu. |
| I5 | Saklama temizliği yalnızca proje klasöründeki `lab-local` ile sistemin geçici klasöründeki `archguard-*` klasörlerine bakar. Taranan depolarda düzeltme sırasında bırakılan `*.archguard-backup.json` dosyaları ve CI sunucusundaki çıktılar bu aracın dışındadır. Silme, dosyayı diskten geri alınamaz biçimde yok etmez (I3). | Depolardaki yedekler elle temizlenmeli. | Düzeltme yedekleri `git status` içinde görünür; CI saklama süresi Bitbucket ayarındadır. | 13.0 işletim provası. |
| B1 | `bitbucket-pipelines.yml` dosyası PR'ın kendi dalından okunur. Dosyayı değiştiren bir PR, pipeline'da istediği betiği çalıştırabilir ve kendi commit'ine Code Insights raporu yazabilir. | Bitbucket ekranında sahte bir rapor görünebilir. | Forge yorumu, denetim hattı dosyası hedef daldakinden farklıysa sonucu kabul etmiyor ve "Denetim hattı değişti" yazıyor. Analiz, politika ve katalog hedef daldan alınıyor. | Depo ayarı: `bitbucket-pipelines.yml` değişikliklerine zorunlu yönetici onayı (branch restriction / merge check); 15.0.1 GitHub uyarlamasında `pull_request_target` deseni. |
| B2 | PR doğrulaması yalnızca yerelde sınandı. Sitedeki Forge uygulaması 12.2 öncesi kodu çalıştırıyor. | Canlı davranış kanıtlanmadı. | Durum "yalnızca yerel doğrulama" olarak işaretli. | 12.2.5 planı: açık onayla tek test PR'ı. |
| J1 | Ortak kayıt defteri tek süreç içindedir. Otomasyon tek kilit dosyasıyla çalıştığı için iki otomasyon süreci aynı anda çalışamaz. Ancak Jira sayfasındaki iki ayrı sekme ya da otomasyon ile sayfanın aynı anda gönderimi, dizin gecikirse aynı ekip için ikinci kayıt açabilir. | Nadir yinelenen kart. | Kararlı `ag-rec-…` etiketi ikinci kaydın elle bulunmasını kolaylaştırır; belgede "aynı PR'ı birden çok yerden göndermeyin" uyarısı var. | 13.0: Forge depolamasında paylaşılan kilit. |
| J2 | Yeni kart, KAN projesinin bildirim şemasına göre bildirim gönderir; araç bunu kapatamaz. Graph ve Jira akışları 12.3'te yalnızca yerelde sınandı; canlı sitede 15 Aralık'taki 3.0.0 denemesinden sonra yeniden çalıştırılmadı. | Bildirim alıcıları proje ayarına bağlı; canlı davranış yeniden kanıtlanmadı. | Kart oluşturma için ayrı "bildirim" onayı; durum "yalnızca yerel doğrulama". | Canlı deneme 12.2.5 planıyla birlikte, açık onayla. |

## Kararlar ve Rovo

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| C1 | Taslak değerlendirmesi kelime kalıplarına dayanır ("önerilir", "kaldırılabilir", "yok say" gibi). Türkçe ve tek karar (ADR-017 §3) için yazıldı; başka biçimde yazılmış bir çekince ya da talimat kaçabilir. | "Önerilebilir" sonucu metnin doğru yorumlandığının kanıtı değildir. | Onay her zaman bir kişi ister; açık kuraldan farklı taslakta karar sahibinin adı zorunlu. 10 durumluk değerlendirme kümesi. | Yeni karar ve dil eklendikçe değerlendirme kümesi büyütülecek. |
| C2 | Rovo ile canlı deneme yapılmadı. Rovo erişimi, kredi durumu ve kapsam doğrulanmadı; hazırlık dosyası boş. Değerlendirme yerel taslaklarla yapıldı. | Gerçek ajan yanıtlarının bu kontrollerden nasıl geçtiği bilinmiyor. | `rovo_adr.py readiness` canlı aşamayı bekletiyor. Durum "yalnızca yerel doğrulama". | Bilgiler doğrulanıp açık onay verilirse tek örnek deneme. |
| C3 | İnceleme kaydı (`rovo-log.jsonl`) yerel ve imzasız bir dosyadır. Dosyaya yazabilen biri onay için gereken kaydı elle ekleyebilir. | Kayıt hile karşısında kanıt sayılmaz; yalnızca yanlışlıkla atlanan incelemeyi önler. | Pilot dosyası taslak özetini taşıdığı için onaydan sonra taslak değiştirilemez. | 13.0 denetim izi işiyle (imzalı kayıt). |

## Operasyon ve dayanıklılık

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| D1 | Tarama kuyruğu (`ops_queue.py`) tek bilgisayardaki bir SQLite dosyasıdır ve henüz Bitbucket hattına, Forge uygulamasına ve Jira otomasyonuna bağlanmadı. Bu akışlar 12.2–12.3'teki kendi korumalarıyla çalışıyor. | Kuruluş başına sıralama ve dış yazma kontrolü yalnızca yerel operasyonda geçerli. | Kuyruğun davranışı testle ve olay provasıyla gösterildi. | 13.1 pilotunda yerel otomasyonun kuyruğu kullanması. |
| D2 | Yük ölçümü yalnızca Python servislerinden oluşan üretilmiş çalışma alanlarında yapılır. Bellek, psutil kurulu değilse yalnızca Python ayırmasıdır (yorumlayıcı dahil değil). Hedefler bulut ortamındaki ilk ölçüme 10 kat pay bırakılarak kondu. | Gerçek, çok dilli bir depodaki süre farklı olabilir. | Çok dilli ölçüm `tools/scale.py` ile ayrıca yapılabilir. Rapor bellek yöntemini yazar. | Windows ölçümü (20 Aralık) hedeflerin içinde kaldı; hedefler değiştirilmedi. Gerçek depo ölçümü 13.1 pilot deposunda. |
| D3 | Forge, derleme dakikası ve Rovo kotaları otomatik okunmaz; kişi sağlayıcı sayfasından `lab-local/quota.json` dosyasına yazar. | Değer yanlış girilirse araç yanlış karar verir. | Okuma zamanı zorunlu; eski ya da eksik değer "bilinmiyor" sayılır ve canlı işi durdurur. | 14.0 sonrası, sağlayıcıların okuma arayüzleri değerlendirilince. |
| D4 | Yedek ve geri yükleme yalnızca örnek kuruluşla provada yapıldı. Gerçek kasa için ayrı bir yedek komutu yok; prova betiğindeki adımlar elle izlenir. | Gerçek bir geri yükleme denenmedi. | Prova her adımı (ayrı klasör, bağımsız doğrulama, yanlış anahtar, değiştirilmiş dosya, kuyruk) testle gösteriyor. | 13.1 pilotunda gerçek pilot kasasıyla bir kez. |

## Pilot

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| E1 | Elle başlangıç ölçümü yerel örneklerle yapılıyor ve bu örnekler proje boyunca birçok kez görüldü. Araç yalnızca pilot içinde önceden çalıştırılan senaryoyu "önceden görülmüş" diye işaretleyebilir. | Elle inceleme süresi ve kaçırılan servis sayısı gerçek bir ekibin ilk karşılaşmasını temsil etmez. | Raporda işaretleniyor; ölçüm önce elle, sonra araçla alınmalı. 20 Aralık ölçümü önceden görülmüştü ve yanıt kılavuzdaki örnekle aynıydı; elle inceleme süresi (233 sn) ve kaçırılan servis sayısı kanıt olarak kullanılmamalı. | İkinci turda, inceleyenin görmediği gerçek bir değişiklikle. |
| E2 | Senaryolardaki beklenen çıktılar örneklerin nasıl kurulduğundan gelir. Yanlış alarm oranı bu beklentilere göre hesaplanır. | %0 yanlış alarm, gerçek bir depoda da %0 olacağı anlamına gelmez. | Raporda hesaplama dayanağı yazılı. | Salt okunur denemede gerçek PR'larla. |
| E3 | İkinci üye ve canlı test yok. | Bağımsız inceleme ve canlı davranış kanıtlanmadı. | Raporda ikisi de "beklemede"; salt okunur deneme ve yazma yetkisi kapıları açılmaz. | İkinci üye hazır olduğunda ve canlı deneme açıkça onaylandığında. |

## Pazara açılım

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| G1 | PR iş akışı (`archguard.yml`) GitHub'da henüz çalışmadı (PR açılmadı). `ci.yml` 21 Aralık'ta (36e48f6) Ubuntu, Windows ve imaj işlerinde geçti. GitLab akışı yalnızca sahte sağlayıcıyla denendi; GitLab projesi yok. | PR yorumu ve kod tarama yüklemesi gerçek bir PR'da kanıtlanmadı. | Yorum ve kod tarama yazması varsayılan kapalı; yanlış depo kimliği yalnızca yorumun atlanmasına yol açar. 18 olaylı prova. | Tur 8: ayrı onayla tek test PR'ı. |
| D5 | Python modülleri bir paket klasörüne taşınmadı; `pyproject.toml` kökteki 44 modülü tek tek listeler. Yalnızca kaynak klasöründen düzenlenebilir kurulum (`pip install -e .`) ve Docker desteklenir. | Ortak bir Python ortamına kurulursa `policy`, `review` gibi adlar başka paketlerle çakışabilir; tekerlek (wheel) örnekleri, Go aracını ve Node paketlerini içermez. | `pipx install --editable .` veya Docker önerilir; listeyi kökteki modüllerle karşılaştıran test var. | Modüllerin `archguard` paketine taşınması (ayrı, büyük değişiklik). |
| D6 | Docker temel imajları sürüm etiketiyle sabitlendi, özetle (digest) değil. | Aynı etiket zamanla farklı içerik verebilir. | 20 Aralık: imaj GitHub CI'da derlendi ve analiz konteynerde doğru sonucu verdi. | İlk başarılı derlemeden sonra özet sabitlemesi. |
| K6 | Kurulum (Tur 4): macOS yalnızca GitHub CI'da (macos-15, Apple silicon) doğrulanıyor, gerçek bir Mac'te bir kişi denemedi. arm64 imajı CI'da derlenip duman testinden geçiyor, Apple donanımında çalıştırılmadı. Yayın iş akışı (`release.yml`: GHCR imajı, GitHub Release) ilk etiket gönderilene kadar hiç çalışmadı. Kurulum aracı Python, Git, Node.js ve Go'yu kendisi kurmaz, yalnızca komutu yazar. | İlk gerçek macOS kullanıcısı veya ilk etiket, CI'da görülmeyen bir sorunu ortaya çıkarabilir. | CI üç işletim sisteminde tek adımlı kurulumla tam testi ve GitHub Action'ı her çalıştırmada sınıyor. Sistem yazılımı kurmamak bilinçli bir güvenlik seçimi. | İlk etiket (v0.14.0) ve bir macOS kullanıcısı. |
| S1 | SBOM (`tools/sbom.py`) ArchGuard'ın sabitlediği ve gönderdiği her şeyi listeler, ama Docker temel imajlarının içindeki işletim sistemi paketlerini listelemez. Güvenlik açığı taraması yok. Python lisansları paket meta verisinden bir kez okunup `tools/license-policy.json` dosyasına yazıldı; bazıları (cryptography, pycparser, psutil, setuptools, tomli) proje lisans dosyasından elle girildi. | İmajı dağıtan biri imaj içeriğini ayrıca listelemeli; bilinen açıklar SBOM'dan kendiliğinden görünmez. | Her lisansın kaynağı SBOM'da `licenseBasis` alanında; sürüm değişince test lisans incelemesini zorlar. SBOM OSV-Scanner veya Dependency-Track'e verilebilir. | İmaj taraması ve açık taraması CI'a eklendiğinde. |
| L1 | Tur 2 ile bütün Python komut çıktıları, hata iletileri, `--help` metinleri, Markdown raporlar, PR/MR yorumu, SARIF ve JSON rapordaki açıklama alanları `ARCHGUARD_LANG=en` ile İngilizce; `docs/en/` altındaki kılavuzlar da. Türkçe kalanlar: HTML sayfalar (panel, etki haritası, inceleme, doğruluk, sağlık, ölçek ve hazırlık sayfaları; Tur 5'te iki dilli yeniden tasarım), Forge ve Jira ekranları ile Atlassian kılavuzları, `examples/retention.json` içindeki kategori adları (düzenlenebilir yapılandırma), yol haritası ve CHANGELOG geçmişi, kullanıcının kendi verisi. Kapsam denetimi Türkçe dizeleri harflerinden tanır; yalnızca İngilizce harflerle yazılmış bir Türkçe sözcük ("durum", "karar") gözden kaçabilir, bulunanlar elle düzeltildi. Liste: [docs/en/README.md](en/README.md). | Türkçe bilmeyen bir ekip HTML sayfaları henüz okuyamaz. | 1.287 iletilik katalog testte: her iletinin İngilizcesi var, yer tutucular eşit, bilerek atlananlar dışında katalog dışında Türkçe dize kalmadı. | Tur 5: iki dilli HTML sayfalar; Forge ve Jira ekranları canlı denemeyle birlikte. |

## Yapılandırmadan çözülen bağlar (Tur 1)

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| Y1 | Çözümleyici beş depodan dördüne bakılarak geliştirildi. Ayarlanmadan çalıştırılan tek depo (bank-of-anthos) ilk çalıştırmada %0 verdi, düzeltildi. Yeni bir ayrılmış ölçüm yok. Doğru listelerin bir kısmı kod okunarak çıkarıldı. | %95,4 oranı iyimser; görülmemiş bir depoda daha düşük olabilir. | Ölçüm, ilk çalıştırma sonucu ve liste kaynakları `examples/real-repos.json` dosyasında. | Araç ayarlanmadan çalıştırılacak yeni depolar. |
| Y2 | Kod akışı izlenmiyor; kalıplara dayanıyor. Çalışma anında birleştirilen adresler, C# entegrasyon olayları dışındaki kuyruk ve konu adları (RabbitMQ kuyruğu, Kafka konusu) ve Helm şablonları çözülmüyor. Aynı adlı ConfigMap'lerde ilk verilen yapılandırma klasörü geçerli. `--config-root` PR ve çalışma alanı kiplerinde henüz yok. | Bu türden bağlar kaçabilir. | Çözülemeyen değişken ve değer raporda görünüyor; sessizce atlanmıyor. | Sonraki geliştirme turu. |

## İnceleme ve düzeltme

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| R1 | Otomatik düzeltme yalnızca Python içe aktarmaları için yama üretir. Diğer diller ve bağlantı türleri elle yapılacak adım olarak listelenir. Altı dilde toplu geçiş ayrı ve plan dosyası ister. | Çoğu ihlal elle düzeltilir. | Desteklenmeyen işlemde elle yapılacak adım gösterilir. | 12.0 sonrası değerlendirme. |
| R2 | `--test-command` yalnızca `--python-root` dizininin kopyasında çalışır. Testler bu dizinin dışındaysa yamayı sınayamaz. | Test karşılaştırması eksik kalabilir. | Testler yamadan önce de başarısızsa sonuç "güvenilir değil" diye işaretlenir. | Depo kökünü kopyalayan seçenek. 12.0 ile birlikte. |
| R3 | Kod incelemesi özeti (Code Insights) 7 satırla sınırlı. | Uzun raporlarda bazı ihlaller yalnızca JSON ve HTML'de görünür. | Özet "Diğer mimari bulgular JSON raporunda" diye belirtir. `review.py --markdown-out` daha ayrıntılı. | 12.2.4 PR yorumu provası. |
| R4 | 11.7.5'in ikinci kişiyle kullanılabilirlik testi yapılmadı. Klavye, dar ekran ve renkten bağımsız durum işaretleri otomatik testle ve ekran görüntüsüyle doğrulandı. | Gerçek kullanıcı geri bildirimi yok. | Madde açık bırakıldı. | 13.1.4 ikinci üye. |

## Ortam ve doğrulama

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| O2 | Go analiz aracı kaynak değiştikçe yeniden derlenmeli. | Eski araç yeni alanları üretmez. | Eski araç anlaşılır hatayla reddedilir. | 15.0.2 sürümü sabit paket ve Docker imajı. |
| O5 | Sürüm paketi imzalı değil. `.zip.sha256` dosyası paketin yanında durduğu için kopyalama sırasındaki bozulmayı yakalar, ama paketi ve özetini birlikte değiştiren birini yakalamaz. | Kasıtlı değişikliğe karşı koruma yok. | İçerik özeti CHANGELOG'a ve yol haritasına da yazılır; paketi alan kişi `verify-package` sonucundaki içerik özetini bu kayıtla karşılaştırabilir. | 14.0 yayın kararı: imzalı Git etiketi veya paket imzası (GPG ya da Sigstore). |
| O6 | Paket devir paketidir: yol haritası (`docs/Yol-Haritasi.md`, PDF) laboratuvar site adlarını, Bitbucket deposunu ve GitHub hesap adını içerir. Parola, belirteç veya e-posta içermez. | Bu paket müşteriye olduğu gibi verilmemeli. | `tools/release-allowlist.txt` ekip içi devir için hazırlandı. | 15.0 ürün paketi için ayrı izin listesi. |
| O7 | Devir provasındaki ağ engeli Python ve Node süreçlerini kapsar. Go analiz aracı sarılmaz; yalnızca yerel dosya okuduğu için ağa ihtiyacı yoktur. Kurulum adımı (Go derlemesi, `npm ci`) paket kayıtlarına erişebilir; analiz ve geri dönüş erişemez. | Go aracına sonradan eklenecek bir ağ çağrısı provada yakalanmaz. | Go aracı ağ bağlantısı kuran bir paket içe aktarmıyor; yalnızca `net/url` ile adres ayrıştırıyor (`net/http` adı yalnızca taranan koddaki içe aktarmaları tanımak için metin olarak geçiyor). Kod incelemesiyle korunuyor. | 13.0 işletim provası: süreç düzeyinde ağ yalıtımı (ör. ağsız kapsayıcı). |
| O4 | Bu oturumdaki commit'ler `ArchGuard <archguard@localhost>` adıyla yapıldı. Bilgisayarda Git kullanıcı adı tanımlı değildi. | Geçmişte yazar bilgisi gerçek kişiyi göstermez. | 20 Aralık: geçmiş yeniden yazılmadı (commit kimlikleri ve sürüm kaydı geçerli kalsın diye). `.mailmap` eski kimlikleri Yusuf Dündar'a eşler; `git log` gösterir, GitHub göstermez. Sonraki commit'ler gerçek kimlikle. | Kalıcı; eski commit'ler GitHub'da yer tutucu adla görünür. |
| O8 | Sürüm kararındaki imza, kayıt özetine bağlı bir ad ve zamandır; kriptografik imza değildir. Kayıt `lab-local/` içinde yerel bir dosyadır. | Kayda yazabilen biri kararı değiştirebilir; özet değişikliği ancak kayıt yeniden okunduğunda fark edilir. | Karar kayıt özetine bağlı; değiştirilmiş kayıtta yeni karar reddedilir. Etiket mesajı özetleri ikinci kez saklar. | İmzalı etiket ve paket (O5) ile birlikte. |

## Kapandı

| # | Sınır | Kapanış |
|---|---|---|
| P1 | Politika onaylayıcıları ve geri bildirimi verenler komut satırından adla belirtiliyordu; kimlik doğrulanmıyordu. | 19 Aralık (12.1.1–12.1.2): kuruluşa bağlanmış politika deposu ve geri bildirim kaydında kişi ve rol imzalı oturumdan alınır; adla yetki seçenekleri reddedilir; dört göz kuralı doğrulanmış kişilere uygulanır. Bağlanmamış depolar uyarıyla adla çalışmaya devam eder; yerel pilottaki anahtar ayrımı için I1. |
| K3 | Ayrıştırılamayan kaynak dosyası analizi hatayla durduruyordu. | 18 Aralık: altı dilde dosya atlanır ve `unparsed` olarak raporlanır; kapsam kısmi sayılır; varsayılan çıkış başarısız, `--allow-unparsed` ile uyarı. |
| — | PR modunda "çözülemedi" kayıtlarında geçici klasör yolu kalıyordu (11.6'da fark edilmeden eklenmişti). | 18 Aralık, K3 ile birlikte düzeltildi; testle sınanıyor. |
| O3 | Tarayıcı (Chromium) testi hiç çalıştırılmamıştı. | 17–18 Aralık: Windows'ta Chrome ve Linux'ta google-chrome ile geçti. |
| O1 | Tam test paketi yalnızca Linux'ta doğrulanmıştı. | 17 Aralık, Windows 10.0.26300, Python 3.13, JDK 21, Chrome: 207 Python + 22 Node testi geçti, atlanan yok. |
| K1 | Go, Python ve TypeScript'te olay SDK'sı pilot kütüphanesine sabitlenmişti. Şirket kütüphanesi kullanan kodda olay bağlantıları görünmüyordu. | `events_config.py`, `--events-config`. Doğruluk ölçümünde yapılandırma olmadan 12 kaçırma ve 3 sessiz vaka; yapılandırmayla 0 ve 0. |
| — | Python, TypeScript ve Go sabit konuları kaçırıyordu. Altı dilde dinamik konular sessiz geçiyordu. | 11.6 · `14716de` |
| — | Kaynakların büyük kısmı Git dışındaydı. | 11.4 sonrası · `4f47867` |
