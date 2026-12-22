# ArchGuard AI · Veri işleme açıklaması

Sürüm `0.13.0-rc.1` sonrası · 21 Aralık 2026 · English: [docs/en/Data-Processing.md](en/Data-Processing.md)

Bu belge ArchGuard'ın hangi veriyi okuduğunu, neyi ürettiğini, verinin nerede durduğunu, ne zaman ve nereye ağ bağlantısı kurduğunu ve verinin nasıl silindiğini anlatır. Bir şirketin güvenlik, uyum veya veri koruma ekibinin aracı değerlendirmesi için yazıldı. GDPR Madde 30 kayıtlarını ve KVKK veri envanterini doldururken kullanılabilir. **Hukuki görüş değildir.** Kesin değerlendirme kurumunuzun veri koruma sorumlusuna aittir.

## Özet

- **ArchGuard kendi bilgisayarlarınızda ve CI hattınızda çalışan bir yazılımdır.** Proje sahibine veya başka bir üçüncü tarafa hiçbir veri gitmez. Kullanım istatistiği, telemetri, lisans sunucusu veya "eve haber verme" yoktur.
- **Analiz ağsız çalışır.** Kaynak kodu okuyan ve rapor üreten adımlar ağa bağlanmaz. Bu, devir provasında ağ engeliyle sınandı (`python tools/release.py handover`; bilinen sınır O7: engel Python ve Node süreçlerini kapsar, Go analiz aracı yalnızca yerel dosya okur).
- **Dışarıya yazma varsayılan olarak kapalıdır.** PR yorumu, kod tarama yüklemesi, Code Insights raporu ve Jira kartı ancak siz açıkça açtığınızda ve yalnızca kendi kullandığınız platforma gider.
- **Veri sorumlusu sizsiniz.** ArchGuard kendi altyapınızda çalıştığı için proje sahibi veri işleyen konumunda değildir. Entegrasyonları açtığınızda veri, zaten sözleşmeniz olan platforma (GitHub, GitLab, Atlassian) gider ve onların koşullarıyla işlenir.

## 1. Okunan veriler

| Veri | Nereden | Ne için | Kişisel veri içerebilir mi |
|---|---|---|---|
| Kaynak kod | Verdiğiniz kaynak kökleri ya da Git'teki iki sabit commit | Servis bağlantılarını ve alan okumalarını bulmak | Evet: kod içindeki yorumlar, sabitler veya örnek veriler kişisel veri taşıyabilir. ArchGuard bunu ayırt etmez. |
| Git meta verisi | Yerel Git deposu | Commit kimlikleri, değişen dosyalar, PR'ın hedef ve kaynak sürümü | Analiz commit yazarını okumaz. Yazar kimliklerini yalnızca `release.py history-check` okur; o da ArchGuard'ın kendi deposu içindir. |
| Dağıtım yapılandırması | `--config-root` (Kubernetes, Compose, `.env`, Spring, Aspire) | Ortam değişkeni ve servis adıyla kurulan bağlantıları çözmek | `.env` dosyaları parola gibi gizli değerler taşıyabilir. ArchGuard yalnızca adres olarak adlandırılmış değişkenleri (`*_ADDR`, `*_URL`, `*_HOST`…) kullanır. Bağlantı için rapora çözülen servis adını yazar. Dış adreste ya da okunamayan değerde değişken adını, adresi ve dosya konumunu yazar. Adreslerden kullanıcı adı, parola ve sorgu her zaman önce çıkarılır (`amqp://guest:guest@rabbitmq/x?heartbeat=…` → `amqp://rabbitmq/x`). Diğer değişkenler rapora hiç kopyalanmaz. |
| Sözleşmeler, politika, servis kataloğu | Sizin JSON dosyalarınız | Kural denetimi, sahiplik ve öncelik | Katalogda ekip adları bulunur. Gerçek ekip kimlikleri (Atlassian takım ARI) paylaşılan katalogda değil, yerel bir dosyada tutulur. |
| Kullanıcı dizini ve oturumlar | `lab-local/private/<müşteri>/<kuruluş>/` | Kim hangi işi yapabilir | Evet: kullanıcı kimliği, görünen ad, rol. |
| Confluence karar sayfası | Yalnızca istendiğinde, salt okunur (`adr.py`, `sync_adr.py`) | Mimari karar kuralını okumak | Sayfada yazar adı olabilir; ArchGuard yalnızca numaralı bölüm metnini ve kural satırını saklar. |

## 2. Üretilen veriler ve nerede durdukları

| Çıktı | Yer | İçerik | Kişisel veri |
|---|---|---|---|
| JSON ve HTML raporlar | Sizin belirttiğiniz dosya, genelde `lab-local/` | Servis adları, dosya yolu ve satır numaraları, sözleşme alanları, ekip adları, commit kimlikleri | Dosya yolları ve ekip adları. Kod alıntısı yalnızca inceleme paketinde vardır (aşağıda). |
| İnceleme paketi (`review.py`) | Yerel dosya | Bulgular ve kanıt satırları; varsayılan olarak her kanıtın kod satırı (en fazla 160 karakter) | Kod satırı kişisel veri içerebilir. Paylaşılacak paketlerde `--no-excerpts` kod satırlarını çıkarır. |
| Şifreli kasa | `lab-local/private/<müşteri>/<kuruluş>/vault.sqlite` | Raporlar, önbellek, denetim kaydı (AES-256-GCM) | Denetim kaydında kullanıcı kimliği, işlem ve zaman. Oturum değeri yazılmaz. |
| Politika deposu, geri bildirim kaydı | `lab-local/` altında sizin seçtiğiniz klasör | Politika sürümleri, onaylar, istisnalar; bulgulara verilen kararlar | Yazar, onaylayan ve inceleyen adları ya da kullanıcı kimlikleri. |
| Pilot ve sürüm kayıtları | `lab-local/pilot/`, `lab-local/release/` | Pilot ölçümleri, sürüm kararı | Pilot üyesi ve kararı imzalayan kişinin adı. |
| SBOM | `lab-local/sbom/` | Bağımlılık listesi ve lisansları | Yok. |
| PR yorumu (açıksa) | GitHub, GitLab veya Bitbucket | Özet satırları: servis, dosya:satır, sözleşme alanı, politika kimliği | Kod alıntısı yok. Dosya yolları ve servis adları. |
| SARIF / Code Quality (açıksa) | GitHub kod tarama veya GitLab | Kural, ileti, dosya ve satır | Kod alıntısı yok. |
| Jira kartı (açıksa, önizleme ve onaydan sonra) | Sizin Jira projeniz | Etkilenen servisler, neden, sonraki adım | Ekip adı; bildirimler Jira proje ayarına göre gider. |
| Android görüntüleyici | Telefondaki uygulamanın özel alanı | Açtığınız JSON raporların kopyası | Rapordaki servis, takım ve dosya adları. Yedeğe ve cihaz aktarımına alınmaz; uygulamadan kaldırılabilir. Ayrıntı: [Android](Android.md). |

## 3. Ağ bağlantıları (eksiksiz liste)

Analiz ağa bağlanmaz. Aşağıdakiler kurulum, isteğe bağlı entegrasyonlar ve geliştirme araçlarıdır.

| Ne zaman | Nereye | Ne gider | Varsayılan |
|---|---|---|---|
| Kurulum (`tools/project.py setup` ve ayrıştırıcı komutları) | PyPI, npm kayıt deposu | Paket indirme istekleri | Kurulumu siz başlatırsınız. `--offline` yalnızca npm önbelleğini kullanır. |
| Windows derleyicileri (`windows-compilers`) | static.rust-lang.org, api.nuget.org | İndirme istekleri; dosyalar SHA-256 ile doğrulanır | Yalnızca komutu çalıştırırsanız. |
| Docker imajı derleme | Docker Hub, Debian arşivi | İndirme istekleri | Yalnızca imajı derlerseniz. |
| GitHub PR yorumu (`pr_review.py github`) | GitHub API (`GITHUB_API_URL`) | Yorum metni (özet satırları) | Kapalı; depo değişkeni `ARCHGUARD_COMMENT=1` ile açılır. |
| GitHub kod tarama | GitHub (resmî `upload-sarif` eylemi) | SARIF dosyası | Kapalı; `ARCHGUARD_SARIF=1` ile açılır. |
| GitLab MR notu (`pr_review.py gitlab`) | GitLab API | Not metni | Proje belirteci verirseniz. |
| Bitbucket Code Insights (`publish_report.py`) | Bitbucket Pipelines'ın yerel vekili (`localhost:29418`) | Rapor özeti ve satırları | Kapalı; `ARCHGUARD_PUBLISH_REPORT=1` ile açılır. |
| Forge uygulaması | Bitbucket API (Atlassian altyapısı içinde) | PR'ı ve raporu okur, tek yorum yazar | Uygulamayı kurarsanız; canlıda bu sürümle denenmedi. |
| Jira uygulaması | Jira ve Teamwork Graph (Atlassian altyapısı içinde) | Kart taslağı, onaydan sonra tek kart | Uygulamayı kurarsanız; yazma onay ister. |
| Confluence karar okuma (`adr.py --live`, `sync_adr.py`) | api.atlassian.com | Salt okunur GET; e-posta ve API belirteci yalnızca o istekte kullanılır, kaydedilmez | Yalnızca komutu çalıştırırsanız. |
| Rovo taslağı | Rovo (Atlassian) | Yalnızca karar sayfasının numaralı bölüm metni; kod ve hazır kural satırı gitmez | Canlı aşama kapalı; hazırlık denetimi ister. |
| Gerçek depo ölçümü (`tools/real_repo_eval.py`) | github.com | Açık kaynak depoların klonlanması | Yalnızca komutu çalıştırırsanız; kendi kodunuz gitmez. |
| Android görüntüleyiciyi derleme (`android/`) | services.gradle.org, Google Maven, Maven Central, Gradle eklenti portalı | İndirme istekleri | Yalnızca uygulamayı derlerseniz. Uygulamanın kendisi ağa hiç bağlanmaz (internet izni yok). |

## 4. Saklama ve silme

- **Kasa içi süreler:** önbellek 1 gün, raporlar 30 gün, denetim kaydı 90 gün. Dolanları `python archguard.py secure <müşteri> <kuruluş> purge` siler.
- **Kasa dışındaki dosyalar:** her dosya türünün sahibi ve süresi `examples/retention.json` içindedir. `python retention.py plan` silinecekleri listeler ama hiçbir şey silmez. `python retention.py apply --plan …` yalnızca listedeki ve değişmemiş dosyaları siler.
- **Bir kişinin verisi:** kullanıcının erişimini kaldırın (`identity.py user revoke`). Ardından denetim kaydı, geri bildirim ve politika geçmişinde adı geçen kayıtları kurumunuzun saklama kuralına göre değerlendirin. Bu kayıtlar denetim kanıtı olduğu için araç onları kendiliğinden silmez.
- **Bir müşterinin bütün verisi:** erişimleri kaldırın, sonra `lab-local/private/<müşteri>/` klasörünü silin.
- **Bilinen sınır (I3):** SSD'lerde ve yedeklerde silinen içerik bir süre kalabilir. Yedekleri anahtar sürümüyle etiketleyin, eski sürümün yedeklerini anahtarla birlikte imha edin.
- **CI çıktıları** (`archguard.json`, SARIF) CI hizmetinizin kendi saklama süresine tabidir.

Ayrıntı: [Güvenlik kılavuzu](../examples/security.md#retention).

## 5. Güvenlik önlemleri

- Kuruluş başına ayrı şifreli kasa: ana anahtardan HMAC-SHA256 ile türetilen anahtar, AES-256-GCM. Anahtar değişimi ve yarım kalan değişimden kurtarma vardır.
- İmzalı oturumlar, imzalı kullanıcı dizini, rol tablosu ve dört göz kuralı. Erişim kaldırma bir sonraki istekte geçerli olur.
- Gizli değerler (anahtar, erişim değeri, oturum) dosyada durmaz; `python tools/project.py doctor` çalışma klasörünü bu değerlere karşı tarar.
- Kuruluşlar arası yalıtım `python tools/isolation_check.py` ile sınanır. Bu denetim, kaynak koddan bir işaretin ve bütün anahtarların hiçbir çıktıya ve kayda sızmadığını da arar.
- PR kararı hedef daldaki güvenilen kodla verilir; incelenen PR analiz aracını, politikayı veya kataloğu değiştiremez.
- Bağımlılıklar tam sürüme sabitlenir ve lisansları denetlenir: [SBOM](#6-yazılım-malzeme-listesi-sbom).

## 6. Yazılım malzeme listesi (SBOM)

`python tools/project.py sbom` komutu `lab-local/sbom/` altına CycloneDX 1.6 biçiminde bir SBOM yazar ve şunları yapar:
- Dosyayı resmî şemayla doğrular.
- Her bağımlılığın lisansını `tools/license-policy.json` ile denetler.

SBOM şunları listeler:
- `requirements-*.txt` dosyalarındaki bütün Python paketlerini;
- üç `package-lock.json` dosyasındaki npm paketlerini, SHA-512 özetleriyle;
- Go ve Java analiz araçlarının bağımlılıklarını (yalnızca standart kütüphane ve JDK);
- Docker temel imajlarını ve Debian paketlerini;
- isteğe bağlı Windows derleyicilerini;
- depoya kopyalanmış şema dosyalarını.

Aynı commit her makinede aynı SBOM'u verir. CI her çalıştırmada SBOM'u yapıt olarak saklar.

İzin listesi dışında kalan lisanslar `reviewed` bölümünde gerekçesiyle kayıtlıdır:
- Atlassian Forge SDK: yalnızca Atlassian'da çalışan uygulamalarda kullanılır, pakete girmez.
- Docker imajındaki git ve OpenJDK.
- OASIS SARIF şeması.

**Sınır:** SBOM, Docker temel imajlarının içindeki işletim sistemi paketlerini listelemez. İmajı dağıtmadan önce bir imaj tarayıcısıyla (ör. `docker sbom`, syft) ayrıca listeleyin. Güvenlik açığı taraması bu sürümde yoktur. SBOM'u OSV-Scanner veya Dependency-Track gibi bir araca verebilirsiniz.

## 7. Alt işleyenler ve yurt dışı aktarım

ArchGuard'ın kendisinin bir alt işleyeni yoktur ve yurt dışına aktarım yapmaz. Entegrasyonları açarsanız veri, kendi seçtiğiniz platformun (GitHub, GitLab, Atlassian) bölgesinde ve onunla yaptığınız sözleşmeye göre işlenir.

## 8. Kendiniz nasıl doğrularsınız

```powershell
python tools/release.py handover          # analiz ağ engeli altında: ağ girişimi sayısı raporda
python tools/isolation_check.py           # kuruluşlar arası sızıntı ve gizli değer araması
python tools/project.py doctor            # çalışma klasöründe gizli değer var mı
python tools/project.py sbom              # bağımlılıklar ve lisanslar
```

## 9. Sınırlar (dürüstçe)

- **Kod içindeki kişisel veriler ayırt edilmez.** Kaynakta kişisel veri varsa, inceleme paketinin kod satırlarında da görünebilir. Paylaşırken `--no-excerpts` kullanın.
- **Bağlanmamış kayıtlarda adlar doğrulanmaz.** Kuruluşa bağlanmamış politika deposu ve geri bildirim kaydında adlar komut satırından gelir.
- **Bazı kayıtlar imzasız yerel dosyalardır** (sürüm kararı, Rovo inceleme kaydı; bilinen sınır O8 ve C3).
- **Analiz ağsızlığı kod incelemesiyle korunur.** Go analiz aracı ağ engeline sarılmaz; standart kütüphane dışında paket içe aktarmadığı SBOM testinde denetlenir (bilinen sınır O7).
- **Hazır bir DPIA veya veri işleme sözleşmesi şablonu yoktur.** Bu belge onların girdisidir.
