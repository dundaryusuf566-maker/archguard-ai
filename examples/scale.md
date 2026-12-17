# Ölçek testi ve performans gerilemesi

## Çalıştırma

Temel kurulum, JDK 17+, Go analiz aracı ile TypeScript, Rust ve C# ayrıştırıcıları gerekir. Komutları proje kökünden çalıştırın. Kurulum adımları paket indirir. Ölçümde uzak depo, Forge veya Jira gerekmez.

```powershell
python tools/project.py setup
python tools/project.py csharp
python tools/project.py rust
python tools/project.py perf
python tools/project.py scale
```

Varsayılan çalışmada iki farklı sentetik veri seti kullanılır. `lab-local/scale.html` ölçümleri gösterir. `lab-local/scale.json` ham turları, kaynak tüketimini ve kontrol sonuçlarını içerir.

| Profil | İş yükü | Ölçülen bölüm |
|---|---|---|
| Python | 5.000 servis, 15.000 dosya, 4.999 HTTP bağlantısı | Git dizinindeki dosyaların AST taraması, mimari kontrol ve etki sıralaması |
| Karma | 600 servis, altı dil, 599 diller arası modül bağlantısı | Aynı commit üzerinde çoklu depo motorunun Git okuması, dil taraması, grafik, dijital ikiz ve rapor özeti |

Karma depoda Python, Go, TypeScript, Rust, Java ve C# servisleri sırayla dizilir. Tek işçili ve üç işçili analizler üçer kez çalışır. Her turda çalışma sırası ters çevrilir. Her ölçüm yeni bir Python sürecinde yapılır. Kalıcı analiz önbelleği kullanılmaz. Aynı çalışma içinde değişmemiş dizinler tekrar kullanılır. İşletim sisteminin dosya önbelleği temizlenmez.

Bağımlılık zincirinin ilk servisinden diğer tüm servislere erişilebilmelidir. Seri ve paralel analizlerin tam raporları anahtarları sıralanmış JSON üzerinden SHA-256 ile karşılaştırılır. Farklı ölçüm oturumları arasında Git kimlikleri değişebileceği için rapor özeti eşitliği aynı oturum içinde aranır.

## Eşikler

İlk başarılı raporu ayrı bir adla saklayın. Aynı makinede, benzer yükte ve aynı seçeneklerle tekrar çalıştırın.

```powershell
Copy-Item -LiteralPath lab-local/scale.json -Destination lab-local/reference.json
python tools/project.py scale --baseline lab-local/reference.json
```

[Yerel başlangıç eşikleri](performance-limits.json) süreyi, CPU süresini ve gözlenen tepe belleği ayrı denetler. Daha katı hedefler için bu dosyanın kopyasını düzenleyip `--limits` ile seçin. Referans verilirse her metriğin %25'ten fazla artışı ayrıca çalışmayı engeller. Eşiğe eşit değer geçer. Varsayılanlar sözleşmesel hizmet hedefleri değildir.

- `--services` Python iş yükünü 2 ile 5.000 servis arasında ayarlar.
- `--mixed` karma iş yükünü 6 ile 5.000 servis arasında ayarlar.
- `--workers` paralel işçi sayısını 2–4 arasında seçer. Seri karşılaştırma her zaman bir işçi kullanır.
- `--repeats` her karma çalışma düzeni için 1–10 ölçüm alır. Python profili tek ölçümdür.

Çıkış kodu 0 bütün kontrollerin geçtiğini belirtir. Eşik aşımı veya eşleşmeyen raporlar `BLOCKED` sonucunu ve 1 kodunu üretir. Araç veya girdi hatasında da komut başarısız olur. Tamamlanamayan ölçüm daha önce oluşturulmuş raporu güncellemez.

## Ölçümlerin sınırları

Git ağacının oluşturulması, geçici dosyaların temizlenmesi ve ölçüm sürecinin açılışı hariç tutulur. Karma testte dil araçlarının başlatılması ve kaynakların commit'ten çıkarılması süreye dahildir. Duvar süresi ve CPU için medyan, RSS için görülen en yüksek değer alınır. Ana sürecin CPU zamanı doğrudan, alt süreçler yaklaşık 50 ms aralıklarla ölçülür. Kısa ömürlü alt süreçler kaçabilir ve paylaşılan belleğin bir kısmı birden çok kez sayılabilir. `cpuCores` CPU süresinin duvar süresine oranıdır.

Bu profiller bir zincir üzerindeki tarama maliyetini ölçer. Yoğun döngülü gerçek sistemlerde her ihlal için dönüş yolunun üretilmesi ve büyük kaynak dosyaları farklı maliyetler doğurabilir. Profil sonuçları gerçek müşteri trafiği veya bulut kapasitesi tahmini değildir.
