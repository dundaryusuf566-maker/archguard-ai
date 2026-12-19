# Yerel üretim hazırlığı

## Kurulum

Temel geliştirme araçlarına ek olarak JDK 17+, Rust 2021 destekleyen rustc, C# için .NET 8 SDK veya Windows'ta Roslyn ve Chrome gerekir. Python 3.12 ve Windows x64 üzerinde doğrulandı. Kurulum paketleri indirir. `setup --apps` ilgili npm bağımlılıklarını kilit dosyalarından yeniden kurar ve Jira arayüzünü derler.

```powershell
python tools/project.py setup --apps
python tools/project.py csharp
python tools/project.py rust
python tools/project.py api
python tools/project.py migrate
python tools/project.py security
```

Windows x64 üzerinde uygun Rust ve C# derleyicileri yoksa `python tools/project.py windows-compilers` ile sabit sürümlü araçları `.ci-bin` dizinine kurun. İndirilen dört arşivin SHA-256 değeri doğrulanır. Komut sistem PATH ayarını değiştirmez. `tools/project.py rust` yalnızca ayrıştırıcıyı kurar.

## Çalıştırma

```powershell
# Chrome, Chromium veya Edge standart klasörlerde kendiliğinden bulunur; başka bir yol için:
# $env:ARCHGUARD_BROWSER = 'D:\Araclar\chrome.exe'
python tools/project.py readiness --workers 2 --services 1000
```

Windows'ta Chrome varsayılan konumunda kuruluysa tarayıcı yolu otomatik bulunur. Diğer ortamlarda çalıştırılabilir dosyanın yolunu belirtin. Hazırlık çalışması örnek kodları ve bu projenin testlerini çalıştırır. Yalnızca güvendiğiniz proje kopyasında çalıştırın. Müşteri deposu parametresi almaz.

Çıkış kodu 0 ise yerel kontroller geçmiştir. Araç eksikliği, derleme hatası, zaman aşımı, atlanan test veya başarısız denetim sonucu 1 olur. Yanlış komut seçenekleri 2 döndürür. Sonuçları `lab-local/readiness.html` veya `lab-local/readiness.json` içinde inceleyin. Komut tamamlanmadan önceki rapor daha eski bir çalışmaya ait olabilir. Ayrıntılı test hatalarını görmek için `python tools/project.py check` çalıştırın.

## Kapsam

| Kontrol | Değerlendirme |
|---|---|
| Ürün derlemesi | Go analiz aracının yeni derlemesi iki örnekte kurulu araçla karşılaştırılır. JDK tarayıcısı ve Jira arayüzü geçici dizinde derlenir. |
| Altı dil | Geçiş yaması geçici kaynak kopyasında uygulanır. Her dildeki örnek yerel test bağımlılıklarıyla önce ve sonra çalıştırılır. Beklenen değer her iki çalışmada da 25'tir. |
| Yük | 2–5.000 servis arasında bir Git ağacı oluşturulur. Servis başına üç Python dosyası ve tek bir bağımlılık zinciri vardır. Dosya taraması, bağlantı çözümü ve erişilebilirlik ölçülür. |
| Kurtarma | Bozuk önbellek yeniden hesaplanır. Deneme alt süreci zaman aşımında durur. Özel bir deneme değişkeninin derleme alt sürecine aktarılmadığı kontrol edilir. |
| Kaynak taraması | Git'teki dosyalarda ve yok sayılmayan yeni dosyalarda bilinen hassas içerik kalıpları aranır. |
| Regresyon | Python, Chrome ve Node.js testleri ile grafik ölçümleri çalışır. Atlanan testler varsa sonuç engellenir. |

`scanMs` çalışma dizinindeki Python dosyalarının tarama süresidir. `graphMs` mimari kontrol ve etki sıralaması süresidir. Git ağacının oluşturulması ve temizlenmesi yalnızca toplam yük testi süresine dahildir. Ölçümler tek makinedeki bir çalışmayı temsil eder. Bağlantı sayısı ve beklenen erişim doğrulanır. Süre için kurumsal bir hizmet hedefi tanımlanmamıştır.

Hazırlık komutunda `--workers` eşzamanlı derleme görevlerini sınırlar. Çoklu depo analizinde aynı seçenek bağımsız dil dizinlerinin eşzamanlı taranmasını sağlar. Örneğin `python archguard.py workspace ../workspace.json --architecture examples/architecture.json --catalog examples/services.json --workers 3 --json-out workspace-report.json` komutunda sonuçlar manifest sırasıyla birleştirilir. Her iki komutta üst sınır 4'tür. Bu değer işletim sisteminin CPU veya bellek kotası değildir.

Bu rapor canlı servis trafiğini, kurumsal kimlik ve yetki yapılandırmalarını, müşteri bağımlılıklarının uyumluluğunu veya bulut dağıtımını doğrulamaz. Canlı kullanıma karar vermeden önce bu konuları gerçek pilot ortamında ayrıca değerlendirin.
