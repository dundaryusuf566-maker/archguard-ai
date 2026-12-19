# ArchGuard AI · Aşama 9.6 kalite raporu

**Karar** — Yerel pilot sürdürülebilir. Kurumsal üretim dağıtımı için kanıt eksik. Bir tamamlanma yüzdesi hesaplamak için kapsamı sabitlenmiş bir ürün gereksinimleri listesi yok. Aşağıdaki sonuçlar doğrulanmış işlevler ve açık kabul ölçütleri üzerinden değerlendirilmiştir.

## Doğrulanan kapsam

| Alan | Sonuç | Sınır |
| --- | --- | --- |
| Python ve tarayıcı | 54 farklı test başarılı. Genel çalışmada 53 test geçti. Chrome gerektiren bir test ayrıca çalıştırıldı. | Altı panel testi toplamın içinde. |
| Node.js | 22 test başarılı | Bitbucket, Forge ve Jira işlemlerinde yerel test yanıtları kullanıldı. |
| Mimari hesap | 64 yönlü grafikte Python ile JavaScript puan, ihlal ve döngü yolunda eşleşti. | Üç servisli grafiklerin tüm bağlantı kombinasyonları. |
| Büyük grafik | Chrome'da 1.000 servis açıldı. Uç servis araması iki düğüme indi. Yönetici tablosu 1.000 satır içerdi. | Render süresi ve bellek kullanımı için kabul eşiği ölçülmedi. |
| Dar ekran | 390 × 844 içerik alanında 11 sekme açıldı. Sayfa genişliği taşmadı, etkin sekme klavye odağını korudu. | Masaüstü Chrome içindeki dar görünüm. Gerçek dokunmatik cihaz ve ekran okuyucu testi bekliyor. |
| Rapor bütünlüğü | Tutarsız puanlar, hatalı uçlar ve eksik bağlantı listeleri için kontroller eklendi. Python üreticisi yinelenen anahtarları reddediyor. Hatalı üretim önceki dosyayı koruyor. | Tarayıcı içe aktarımı JSON.parse kullanır. Yinelenen anahtar denetimi üreticide yapılır. |

## Performans

Windows üzerinde Node.js 26.13.0 ile bir ısınma ve üç ölçümün ortancası. Değerler milisaniye cinsinden. Dosya yükleme, DOM çizimi, Go ve TypeScript taraması dışarıda bırakıldı. Sonuçlar bu makineye ve veri şekline özgüdür.

| Yerel hesap | Önce | Sonra |
| --- | ---: | ---: |
| 250 servisli zincir, simülasyon | 9,96 | 0,31 |
| 250 servisli zincir, yönetici özeti | 6,01 | 0,88 |
| 1.000 servisli zincir, simülasyon | 91,89 | 0,62 |
| 1.000 servisli zincir, yönetici özeti | 84,12 | 4,63 |
| 120 servis ve 12 yasaklı bağlantı, öneriler | 16,09 | 1,84 |
| 1.000 servis, 1.099 bağlantı, 100 döngü, simülasyon | Ölçülmedi | 8,58 |

Simülatör önce döngüye giremeyecek kaynakları ayırıyor. Yönetici sıralaması servis dizinini ve dolaşım belleğini tekrar kullanıyor. Grafik oluşturma, servis konumlarını dizide tekrar tekrar aramıyor. Çok yoğun ve iç içe döngü içeren grafiklerde yol arama ve öneri sayısı hâlâ maliyetli olabilir. İki ayrı motorun sonuç eşitliği her kural değişikliğinde yeniden sınanmalı.

## Üretim öncesi açık işler

| Öncelik | Bulgu | Kabul ölçütü |
| --- | --- | --- |
| 1 | Panel, analiz ve test dosyalarından bazıları Git takibinde değil. Yerel makinedeki başarı temiz kurulum için yeterli kanıt sağlamıyor. | Kaynaklar gözden geçirilip sürüm kontrolüne alındıktan sonra temiz bir kopyada kurulumu ve testleri tekrarla. Yerel raporlar, tarayıcı profilleri ve erişim bilgileri paket dışında kalsın. |
| 1 | bitbucket-pipelines.yml örnek servis ve politika yollarını kullanıyor. İş akışında rapor yayımlama adımı bulunuyor. | Hedef projenin yollarını yapılandır. Yayımlama kapalıyken bağımsız bir test işinde doğrula. Canlı iş akışı bu denetimde çalıştırılmadı. |
| 1 | Canlı Jira yazma, Rovo erişimi, kota ve hata kurtarma bu aşamada doğrulanmadı. | Mevcut site ve kullanıcı onayı kapsamında izinleri, %75 durdurma sınırını ve tekrarlı olay davranışını doğrula. Yetki gelene kadar yerel testlerle sınırlı kal. |
| 2 | Tam rapor ve geçmiş hassas proje bilgileri içerebilir. Kayıtlar tarayıcı profiline bağlı. | Erişim, saklama ve silme kurallarını belirle. Ayrı kullanıcılarla erişim ve veri ayrımını test et. |
| 2 | Ölçek ve cihaz kapsamı sınırlı. | Gerçekçi yoğun grafiklerde bellek ve gecikme hedeflerini belirle. Gerçek mobil cihaz, klavye ve ekran okuyucuyla kullanıcı akışlarını doğrula. |
| 2 | Mevcut kanıt Go ve TypeScript örnekleri ile sınırlı. | Yeni diller için ayrıştırıcı ve sözleşme örnekleriyle doğruluk testlerini tamamla. |

## Yerel tekrar

Proje kökünde TypeScript bağımlılıkları, Go analiz aracı ve Chrome hazırken PowerShell komutlarını çalıştırın. Chrome yolu kurulumunuza göre değişebilir. Tarayıcı testi geçici profil kullanır.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
# Chrome, Chromium veya Edge standart klasörlerde kendiliğinden bulunur; başka bir yol için:
# $env:ARCHGUARD_BROWSER = 'D:\Araclar\chrome.exe'
python -m unittest discover -q
node --test test_automation.cjs jira-graph/test/adr.test.cjs jira-graph/test/alerts.test.cjs jira-graph/test/graph.test.cjs forge/test/review.test.cjs
node benchmark_dashboard.cjs
```

Panelin yeniden oluşturulması için [kullanım kılavuzuna](dashboard-guide.md) bakın.
