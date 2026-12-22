# ArchGuard AI yerel paneli

English: [docs/en/Dashboard-Guide.md](../docs/en/Dashboard-Guide.md)

Proje kökünden çalıştırın. Bağımlılık ve takım görünümleri için analiz sırasında hem `--architecture` hem `--catalog` kullanın.

```powershell
python archguard.py examples/published.json examples/proposed.json --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/payment.json
python archguard.py examples/published.json examples/published.json --producers examples/multilang/go --consumers examples/multilang/ts --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/mixed.json
python dashboard.py lab-local/payment.json lab-local/mixed.json --architecture examples/architecture.json --catalog examples/services.json --demo
```

İki örnekte de analiz bulgu nedeniyle 1 ile sonlanır. JSON dosyası üretildikten sonra sıradaki komuta geçin. `lab-local/Dashboard.html` dosyasını tarayıcıyla açın. Sunucu gerekmez. Kaynak şablon olan kökteki `dashboard.html` tek başına çalışmaz.

Gerçek raporlarda `--demo` seçeneğini kaldırın. Birden fazla v1 raporunu birlikte verebilir veya **JSON içe aktar** ile oturuma ekleyebilirsiniz. Farklı bir çıktı için `--out lab-local/Review.html` kullanın. HTML, raporları dosya yolları ve takım bilgileriyle birlikte içerir. Kaynak raporlarla aynı gizlilik düzeyinde saklayın.

- **Genel bakış** bağımlılık kurallarına uyum puanını ve analiz sonucunu ayrı gösterir. Ödeme örneğinde puan 100 olsa da zorunlu alan kaldırıldığı için kontrol başarısızdır. Çözümlenemeyen konular puana dahil edilmez.
- **Bağımlılıklar** görünümünde ok tüketiciden sağlayıcıya gider. Servise tıklayarak kanıtlara ulaşın. Büyük grafiklerde ve üst üste gelen oklarda alttaki bağlantı listesini kullanın. Ortak veritabanları da listede yer alır.
- **Takım etkisi** analiz motorunun öncelik puanlarını gösterir. Takıma tıklayıp servis bazında gerekçeleri inceleyin.
- **Erozyon** için `archguard.py pr` ile `--architecture` ve `--json-out` kullanılarak üretilmiş bir PR raporu gerekir. Tekil analizler birbirine bağlanmaz.
- **Risk ve ihlaller** bölümünde filtreleme yapın. Bir bulguya tıklayıp öneriyi inceleyin. **Düzeltmeler** bölümünde kararları JSON olarak indirin. Yenileme kararları ve geçmişe kaydedilmemiş içe aktarımları temizler. İndirilen dosya bir inceleme kaydıdır. `repair.py` için uygulama izni vermez. Panel kaynak kodu değiştirmez veya Jira bildirimi göndermez.

## Servis arama ve etki yolları

**Bağımlılıklar** bölümünde servis adına göre arayın. Takım ve servis adı aynı uçta eşleşmelidir. Eşleşen servisler mor çerçeveyle, komşuları bağlam için yanlarında gösterilir. Tür ve ihlal filtreleri hem haritayı hem kanıt listesini daraltır. Servise tıkladığınızda o servisin rapordaki tüm bağlantıları açılır. Takım filtresi yalnızca raporda sahipliği bildirilen servisleri kapsar.

Ödeme örneğinde **Etki yolları** bölümünü açın. Doğrudan abone `billing` üzerinden `invoice → ledger → notifications` yolunu izleyin. Bu görünüm olayın yayılma yönünü gösterir. Potansiyel etkiler çalışma zamanında doğrulanmış hatalar değildir. Haritada bulunan adımlara tıklayarak servis kanıtlarına ulaşın.

## Etkileşimli harita

**Bağımlılıklar** sekmesinde haritayı boş bir alandan sürükleyin. Tekerlek imlecin bulunduğu noktaya, artı ve eksi düğmeleri merkeze göre ölçekler. Harita odaktayken yön tuşlarıyla kaydırın. **Sığdır** veya Home başlangıç görünümünü geri getirir. Tam ekran izni yoksa harita tarayıcı penceresini kaplar.

Bir servisi seçtiğinizde düz yeşil çerçeve doğrudan, kesikli mor çerçeve dolaylı bağımlıları gösterir. Ödeme örneğinde billing için invoice ve reporting birer adım, ledger iki, notifications üç adım uzaklıktadır. Kenarlar tüketiciden sağlayıcıya yönelir. Olası etkiyi hesaplamak için bu yönün tersine ilerlenir. Her servis en kısa mesafesiyle bir kez sayılır. Ortak veritabanları bu hesaba katılmaz. Filtreler görüntüyü sınırlar. Yan panel tüm grafiği esas alır ve gizli kalan servislerin sayısını belirtir. Bu hesap sözleşmeye özgü olay kanıtlarından daha geniş olabilir.

**Risk yoğunluğu** her servise bağlanan farklı bulguları sayar. Mimari ihlal tüketiciye, sözleşme bulgusu rapordaki üreticilere ve doğrudan tüketicilere yazılır. Aynı bulgu birkaç serviste görülebilir. Renkler 0, 1, 2 ve 3 veya daha fazla bulguyu gösterir. Rozet kesin sayıdır. Sıfır, raporda o servisle ilişkilendirilmiş bulgu bulunmadığı anlamına gelir. Bu sayı önem derecesini ölçmez.

## Simülasyon

**Simülasyon** sekmesi, seçili raporun son durumundan her seferinde tek bir değişiklik hesaplar. Seçimler kaynak koduna, geçmişe veya harici sistemlere yazılmaz. **Sıfırla** başlangıç senaryosuna döner.

Ödeme örneğinde şu iki seçimi deneyin.

| İşlem | Beklenen sonuç |
| --- | --- |
| `billing` servisini kaldır | Kalan 2 bağlantı uyumlu ve puan 100. `invoice` ile `reporting` sağlayıcısını kaybeder. `ledger` ve `notifications` dolaylı etkilenebilir. |
| `notifications → billing` yönünde HTTP bağlantısı ekle | Politikadaki açık yasak nedeniyle bir ihlal eklenir. Altı bağlantıdan beşi uyumludur. Puan 83,33 olur. |

Ok tüketiciden sağlayıcıya gider. Aynı servis çiftine aynı türden ikinci bir bağlantı veya servisin kendisine bağlantı eklenemez. Ekleme işleminde değişen tüketici ve ona bağımlı servisler etki hesabına girer. Sağlayıcı takım ayrıca gösterilir. Kaldırmada servis ve tüm bağlantıları grafikten çıkarılır. Kırılabilecek bağımlılıklar eski grafikten hesaplanır. Bu sonuçlar çalışma zamanı testi veya ADR doğrulaması değildir.

Puan, uyumlu bağlantıların tüm çözümlenmiş bağlantılara oranıdır. Bir bağlantıda birkaç ihlal bulunsa da puanda bir kez sayılır. Döngüye katılan her bağlantı ayrı değerlendirilir. Boş grafikte puan ölçülemez. Bir servisin kaldırılmasıyla grafikten çıkan ihlaller, kodun düzeltildiğini kanıtlamaz.

Paneli üretirken raporlarla aynı mimari politika ve servis kataloğunu kullanın. Farklı politikaları olan projeler için ayrı HTML dosyaları üretin. HTML, katmanları, izinleri, yasaklı çiftleri ve takım adlarını içerir. Sonradan içe aktarılan JSON dosyaları örnek politikayı devralmaz. Politika yoksa veya mevcut bağlantılardaki kurallarla çelişiyorsa yeni bağlantılarda yalnızca döngüler denetlenir. Tam puan için `python dashboard.py rapor.json --architecture mimari.json --catalog servisler.json` ile paneli üretin. Kaldırma işleminde mevcut bağlantıların sabit kuralları korunup döngüler yeniden hesaplanır.

## Öneriler

**Öneriler** bölümünde sözleşme bulguları kendi düzeltme ve kanıtlarıyla gösterilir. Mimari öneriler için analizle aynı politikayı kullanın. Rapor ve politika farklı ihlaller verirse puan tahmini durur. Motor yerel kurallar ve grafik simülasyonu kullanır.

1. `mixed.json` raporunda **Öneriler** sekmesine geçin. İlk kartta `billing → ledger` için katman uyuşmazlığını ve geri dönüş yolunu inceleyin.
2. Bağımsız bileşen veya istek olayı seçeneğini inceleyin. İkisinde de tahmini uyum 40'tan 80'e çıkar. Bileşenin yeni ve bağımsız olması gerekir. Olay modelinde mevcut tüketici isteği yayımlar ve sağlayıcı bu olaya abone olur. Eşzamanlı yanıt zorunluysa bu tasarım uygun değildir.
3. **Birlikte değerlendir** ile ilk ve ikinci karttaki bağımsız bileşen seçeneklerini seçin. İkisi de aynı döngüyü kırdığı için birleşik tahmin 80'de kalır. `ledger → payments` seçeneğini de işaretlediğinizde örnek grafikte uyum 100 olur.

Her aday bir bağlantının yerini alır. Değerlendirme tüm grafikte yeniden yapılır. Tek başına yeni ihlal oluşturan veya uyumsuz bağlantı sayısını azaltmayan aday elenir. Birlikte seçilen değişikliklerde yeni ihlal çıkarsa ayrıca gösterilir. Katman eşlemesi eksik servisler elle incelemeye bırakılır.

Önce tahmini puan kazanımı sıralanır. Eşitlik durumunda tüketici servisinin rapordaki önceliği, giderilen ihlal sayısı ve daha dar etki alanı tercih edilir. Öncelik bilgisi bulunmayan servisler eşit kazanımda puanı bilinenlerin ardından gelir. Etki alanı mevcut tüketici ve ona bağımlı servislerden hesaplanır. Olay seçeneğinde sağlayıcı da hesaba katılır.

Bunlar tasarım varsayımlarıdır. Puana yeni bileşenin ek bağımlılıkları, veri taşıma giderleri ve teslim garantileri dahil değildir. İş kuralları, olay şeması ve çalışma zamanı davranışı için ayrıca inceleme gerekir. Panel değişiklik uygulamaz.

## Yönetici özeti

Genel bakıştan **Yönetici özeti** düğmesini veya aynı adlı sekmeyi açın. Örnek `drift.json` raporunda bağımlılık uyumu 100'den 28,57'ye düşer. Beş uyumsuz bağlantı yedi mimari ihlal üretir. Billing ve Accounting P1 önceliğindedir.

- **Mimari sağlık eğilimi** aynı PR'ın önceki ve sonraki durumunu gösterir. Açık ve yerel geçmişte saklanan raporlarda önceki sürümün tam commit kimliği ve mimari anlık görüntüsü eşleşirse zincir geriye doğru uzatılır. Belirsiz eşleşmede, döngüde veya eksik veride durur. Örnek raporlarla gerçek raporlar birbirine bağlanmaz. Kayıt tarihi analiz tarihi olarak kullanılmaz.
- **Teknik borç göstergeleri** bulguları, uyumsuz bağlantıları ve inceleme gerektiren alanları ayrı sayar. Aynı bağlantı birden fazla bulgu üretebilir. Ortak veritabanı kullanımı tek başına ihlal sayılmaz.
- **Kritik servis sıralaması** katalog kritikliğini, doğrudan ve dolaylı bağımlı servis sayısını ve bulguları sırasıyla kullanır. Döngüdeki bir servis kendisinin bağımlısı sayılmaz. Bilinmeyen kritiklik en sonda gösterilir. Katalog yalnızca panel üretilirken verilen raporlara uygulanır.
- **Takım risk dağılımı** rapordaki öncelik sınıflarını ve puanlarını kullanır. Bu puanlar arıza olasılığı değildir.

**Yönetici raporunu indir** betiksiz ve çevrimdışı açılabilen bir HTML dosyası üretir. Tarayıcının yazdırma özelliğiyle PDF kopyası alınabilir. **JSON indir** aynı göstergeleri yapılandırılmış biçimde kaydeder. İki çıktı da rapor, servis, takım adları ve varsa kısa commit kimlikleri içerir. Ham kod kanıtları, dosya yolları ve tüm analiz verisi özete aktarılmaz.

## Geçmiş ve gizlilik

**Geçmiş → Geçerli raporu kaydet** tam analiz raporunu bu tarayıcı profilinin yerel deposuna yazar. Kayıtlar bu panelin dosya yoluna bağlıdır. Aynı adlı ve içerikli rapor ikinci kez eklenmez. Kayıt zamanı analizin çalıştırıldığı zamanı göstermez. **Aç** ile raporu geri çağırın. **Kaldır** yalnızca geçmişteki kopyayı siler. Oturumdaki rapor ve kaynak dosya korunur.

Yerel depolama tarayıcı ayarlarıyla engellenebilir, gizli oturum bitince veya tarayıcı verileri temizlenince kaybolabilir. Dosyayı başka bir konuma taşıyacaksanız önce **Raporu indir** ile JSON kopyasını alın. Bu kopyayı **JSON içe aktar** ile açabilirsiniz. Paylaşılan cihazlarda hassas raporları kaydetmeyin.

## Doğrulama

```powershell
# Chrome, Chromium veya Edge standart klasörlerde kendiliğinden bulunur; başka bir yol için:
# $env:ARCHGUARD_BROWSER = 'D:\Araclar\chrome.exe'
python -m unittest test_dashboard -v
```

Tarayıcı yolu verilmezse Chrome testi atlanır. Motor karşılaştırması için Node.js gerekir. Tarayıcı testi geçici bir profilde örnek raporlar kullanır.
