# ArchGuard AI · Bilinen sınırlar

Son güncelleme: 17 Aralık 2026 · 11.7 sonrası

Bu liste, ArchGuard'ın bugün yapamadığı veya yalnızca kısmen yaptığı işleri toplar. Her satırda etki, şimdilik uygulanan güvenli davranış ve sınırın ele alınacağı aşama yazılıdır. Bir sınır kapandığında satırı silmeyin. Satırı "Kapandı" bölümüne taşıyıp commit'i ekleyin.

## Analiz kapsamı

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| K1 | Go, Python ve TypeScript'te olay SDK'sı sabit kodlu (`example.com/archguard/pilot/events`, `archguard.events`, `@archguard/events`). Java, C# ve Rust gerçek çerçeveleri (Spring Kafka, MassTransit, RabbitMQ, rdkafka) tanıyor. | Şirketin kendi olay kütüphanesini kullanan Go, Python veya TypeScript kodunda olay bağlantıları görünmez. | Pilot örnekleri bu SDK'larla yazıldı. | Pilot öncesi yapılandırılabilir SDK eşlemesi. 13.1 öncesine eklenmeli. |
| K2 | Başka modülden içe aktarılan sabitler, yeniden atanan değişkenler, yapılandırmadan okunan konular ve sarmalayıcı fonksiyonlar çözülmüyor. | Bağlantı kesin olarak eşleşmez. | Sessiz geçmez. Çözülemedi olarak bildirilir, kapsam oranını düşürür, tam uyum iddia edilmez. | Dosyalar arası sabit çözümleme. 12.0 sonrası ayrı iş. |
| K3 | Ayrıştırılamayan kaynak dosyası analizi hatayla durdurur. | Bir dosyadaki sözdizimi hatası tüm raporu engeller. | Bulgu sessizce kaybolmaz. | 12.0.3: dosyayı ayrı kapsam durumu olarak raporla, analizi sürdür. |
| K4 | Doğruluk veri kümesi küçük ve ekip içinde yazıldı. Ölçülen %100 kesinlik ve duyarlılık yalnızca bu kümeye aittir. | Gerçek şirket kodunda oran farklı olacaktır. | Kılavuzda ve raporda açıkça yazılı. | 13.1.2 pilot ölçümü ve 15.0.5 dış doğrulama. Yeni kaçırmalar önce veri kümesine eklenmeli. |
| K5 | Politika önizlemesi (`policy.py preview`) API kökünü (`--api-root`) kapsamıyor. | API çağrılarından gelen bağlantılar önizlemede görünmez. | Kılavuzda yazılı. | 12.2.3 sırasında eklenmeli. |

## Politika ve kimlik

| # | Sınır | Etkisi | Şimdilik | Ele alınacağı yer |
|---|---|---|---|---|
| P1 | Politika onaylayıcıları ve inceleme geri bildirimini verenler komut satırından adla belirtiliyor. Kimlik doğrulanmıyor. | Dört göz kuralı yalnızca dürüst kullanımda geçerli. | Tek bilgisayarlı yerel pilot. | 12.1.1 ve 12.1.2: kimlik güvenilen oturumdan, roller görevlerden. |
| P2 | Politika deposunda yarım kalan bir işlemden sonra `.lock` dosyası kalabilir. | Sonraki işlem "kullanılıyor" hatası verir. | Kılavuzda elle silme adımı var. | 13.0.2: süresi dolan kilit ve kurtarma. |
| P3 | Denetim kaydı `HEAD.json` yazımından sonra eklenir. Arada kesinti olursa yayın gerçekleşir ama kayıt eksik kalabilir. | Denetim izinde boşluk olabilir. | `HEAD.json` içindeki etkinleştirme geçmişi ikinci kaynak. | 13.0.4 yedek ve geri yükleme provası. |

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
| O1 | Tam test paketi (185+ test) bu çalışmada temiz bir Linux kurulumunda geçti. Windows'taki tam kontrol proje sahibinin makinesinde yeniden çalıştırılmalı. | Windows'a özgü bir sorun henüz görülmemiş olabilir. | `python tools/project.py setup` ve `check`. | Her aşama sonunda. |
| O2 | Go analiz aracı kaynak değiştikçe yeniden derlenmeli. | Eski araç yeni alanları üretmez. | Eski araç anlaşılır hatayla reddedilir. | 15.0.2 sürümü sabit paket ve Docker imajı. |
| O3 | Tarayıcı (Chromium) testi isteğe bağlı ve bu ortamda atlandı. | Panelin tarayıcıda açılışı otomatik sınanmadı. | `ARCHGUARD_BROWSER` ile yerelde çalıştırılabilir. | 12.0.3 temiz kurulum. |
| O4 | Bu oturumdaki commit'ler `ArchGuard <archguard@localhost>` adıyla yapıldı. Bilgisayarda Git kullanıcı adı tanımlı değildi. | Geçmişte yazar bilgisi gerçek kişiyi göstermez. | Push yapılmadı. | Push öncesi `git config user.name` ayarı ve gerekirse yazar düzeltmesi. |

## Kapandı

| # | Sınır | Kapanış |
|---|---|---|
| — | Python, TypeScript ve Go sabit konuları kaçırıyordu. Altı dilde dinamik konular sessiz geçiyordu. | 11.6 · `14716de` |
| — | Kaynakların büyük kısmı Git dışındaydı. | 11.4 sonrası · `4f47867` |
