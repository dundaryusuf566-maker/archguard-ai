# ArchGuard AI · Uygulama ve teslim planı

17 Aralık 2026 · 11.7 sonrası yerel pilot · [PDF sürümü](../output/pdf/ArchGuard-AI-Yol-Haritasi.pdf)

11.5, 11.6 ve 11.7 (ikinci kişi testi hariç) ile 12.0 tamamlandı (push ve etiket kararı bekliyor); sıradaki adım 12.1. Bilinen sınırlar: [Bilinen-Sinirlar.md](Bilinen-Sinirlar.md). Daha sonraki numaralar önerilen sırayı gösterir. 12 ana aşama ve 60 alt görev tanımlanmıştır. Hesaplar için canlı kontrol yapılmadı. Ödeme yöntemi eklenmeyecek, yeni site açılmayacak ve dış gönderim kapalı kalacak.

11.4 referansında 134 Python ve 22 Node.js testi geçti. Yerel otomasyon sayacı ile Forge rezervasyon sınırı gerçek Atlassian faturasını, Rovo kredisini veya Pipeline dakikalarını ölçmez. Sonraki işlem %75 sınırına ulaşacaksa veya bütçe doğrulanamıyorsa canlı işe başlanmamalı.

## Dosyalar nerede?

Klasör, yerel pilotun çalışma kopyasını içeriyor. Başka bir bilgisayarda aynı sonucu almak için kaynaklar, yeniden kurulabilen araçlar ve erişimler ayrı yönetilmeli.

- [ ] **01 · Projenin kalıcı kaynakları**  
  archguard.py, workspace_analysis.py ve dil analizörleri kodu tarar. erosion.py kuralları, blast_radius.py etkiyi, ownership.py sahipliği işler. forge/ ve jira-graph/ iki ayrı Forge uygulamasıdır. examples/, tools/, testler, manifestler ve kilit dosyalarını birlikte taşı.
- [ ] **02 · Git dışında kalan araçlar**  
  .ci-bin/ içinde Go aracı, derleyiciler, ayrıştırıcılar, yerel Forge CLI ve önbellekler bulundu. node_modules/ ile jira-graph/static/app.js yeniden üretilir. Bunlar normal bir Git kopyasına gelmez. Python, Git, Node.js, JDK ve tarayıcı ayrıca kurulur.
- [ ] **03 · Raporlar ve çalışma verisi**  
  lab-local/ içinde Pilot.html, ADR-017.json, readiness.html, scale.html, health.html ve recovery.html bulundu. Bu dizin Git dışında. HTML, yama, tarayıcı profili ve müşteri verilerini topluca paylaşma. Gereken kayıtları ayrı ve erişimi sınırlı bir alanda sakla.
- [ ] **04 · Eksik olanlar ve eski arşiv**  
  İncelemede lab-local/private/ ile lab-local/automation.json bulunmadı. Sıfırdan yerel demo bunları gerektirmez. Eski 0.10.0-rc.1 ZIP içinde workspace_analysis.py, secure_store.py, observability.py ve reliability.py yok. Bu arşiv 11.4 yedeği olamaz.
- [ ] **05 · Git ve bulut durumu**  
  17 Aralık’ta izlenmeyen 166 dosya yerel `release/11.4-sources` dalına commit edildi. Push yapılmadı. Uzak dalın güncelliği kontrol edilmedi. Yetkiler, site verisi, uygulama kurulumları ve gerçek kota kayıtları kaynak dosyalarından geri yüklenemez.

**Not** · Devir öncesinde git status --short ve git diff --cached --stat çıktılarını incele. İzlenmeyen gerekli dosyaları tek tek seç. Sırları ve yerel çıktıları ekleme. Bu çalışma commit veya push yapmadı.

## Hesaplar ve siteler

Bağlantılar yerel proje kayıtlarından alındı. Bağlantıya tıklamak ilgili siteyi açar. Bu liste oturum, güncel izin, kurulum veya kredi doğrulaması değildir.

- [ ] **01 · [Bitbucket · mevcut Git hedefi](https://bitbucket.org/archguard-ai-pilot/archguard-ai)**  
  archguard-ai-pilot/archguard-ai deposu origin olarak kayıtlı. Yerel dal pilot/currency-contract. Depo okuma, PR yorumu ve Pipeline çalıştırma yetkilerini ayrı incele. Otomatik gönderim için mevcut izin yok.
- [ ] **02 · [Jira · mevcut laboratuvar](https://archguard-ai-lab.atlassian.net/browse/KAN-1)**  
  archguard-ai-lab.atlassian.net üzerinde KAN projesi ve geçmiş Billing denemesi KAN-1. 15 Aralık kaydı tek örneği belgeler. Tekrarlı yazma için izin anlamına gelmez. Yeni site açılmayacak.
- [ ] **03 · [Confluence · AA / ADR-017](https://archguard-ai-lab.atlassian.net/wiki/spaces/AA/pages/65676)**  
  Aynı laboratuvarda 65676 numaralı karar sayfası. examples/ADR-017.md yerel örnek, lab-local/ADR-017.json eşitlenmiş kopyadır. Canlı okuma ayrı kimlik bilgisi ve bütçe kontrolü gerektirir.
- [ ] **04 · [Forge ve Teamwork Graph](https://developer.atlassian.com/console/myapps/)**  
  Geliştirici hesabında Bitbucket uygulamasını ve ArchGuard AI Graph kaydını ayrı kontrol et. İki manifestte Node.js 22 tanımlı. Graph proje ve takım okuması, Jira yazma yetkisinden ayrı değerlendirilir.
- [ ] **05 · [Rovo · erişim bekliyor](https://archguard-ai-lab.atlassian.net)**  
  ArchGuard ADR ajanı Jira uygulamasında tanımlı. Önceki görüşmede erişim kapalıydı. Mevcut sitede kullanılabilirlik ve kredi doğrulanmadı. Yeni site açmadan çevrimdışı ADR ile devam et.
- [ ] **06 · [GitHub · dundaryusuf566-maker](https://github.com/dundaryusuf566-maker)**  
  Hesap adı belirlendi. Bu kopyada GitHub uzak deposu henüz yok; depo oluşturma ve push ayrı onay ister. GitHub adaptörü 15.0.1’de planlandı. İkinci üyeye ayrı hesap ve görevine uygun izin ver. Ortak parola kullanma.

**Not** · Bu belgede kişi e-postası, parola veya belirteç yok. Sohbette geçmişte paylaşılmış belirteç hâlâ etkinse hesap sahibi iptal edip yenisini güvenli bir yerde saklamalı. İptal durumu doğrulanmadı.

## Yeni bilgisayarda kurulum

Komutları güvenilen bir proje kopyasının kökünde PowerShell ile çalıştır. Kurulum paket indirebilir. Örnek analizler canlı Atlassian bağlantısı gerektirmez.

- [ ] **01 · Ön koşulları hazırla**  
  Referans ortam Windows, Python 3.12, Git, Node.js ve npm, Go SDK, JDK 17+ ve Chrome. Tam doğrulamada Rust ve C# derleyicileri de gerekli. Windows x64 alternatifi için examples/readiness.md dosyasını izle.
- [ ] **02 · Kök ve uygulama bağımlılıkları**  
  python tools/project.py setup --apps  
  Go analiz aracını derler, npm paketlerini kilitlerden yeniden kurar ve Jira arayüzünü üretir. Mevcut node_modules klasörlerini yeniler. Forge dağıtımı yapmaz.
- [ ] **03 · İsteğe bağlı modülleri tamamla**  
  Her ad için python tools/project.py komutunun sonuna sırasıyla csharp, rust, api, migrate, security ve perf ekle. Örnek komut python tools/project.py security. Windows derleyici alternatifi windows-compilers seçeneğidir.
- [ ] **04 · İlk denemeyi ve testleri çalıştır**  
  python tools/project.py demo  
  python tools/project.py check  
  Chrome testi tarayıcıyı kendisi bulur; standart dışı bir kurulum için ARCHGUARD_BROWSER değişkenine yolu ver. Demo bulgu ürettiğinde analiz kodu 1 beklenebilir. Atlanan testleri ayrıca incele.
- [ ] **05 · Ürünü ve kurtarmayı doğrula**  
  python tools/project.py readiness --workers 2 --services 1000  
  python tools/health_demo.py  
  python tools/recovery_demo.py  
  Yerel sonuçları lab-local/ altında incele. İhtiyaç varsa python tools/project.py scale ile ayrı yük ölçümü yap.

**Not** · Hedef, eski makinenin dosyalarını olduğu gibi taşımadan aynı işlevi tekrarlamak. Önceki 156 test yalnızca 11.4 referansıdır. Yeni testler eklendikçe sayıyı ve sonucu yeniden kaydet.

## 11.5 · Merkezi mimari politikalar

Bir ekip yeni bir kuralın hangi hizmetleri etkileyeceğini etkinleştirmeden önce görebilmeli. İlk örnek, notifications servisinin billing servisine doğrudan erişimi olsun.

**Ön koşul** · İlk iş  
**İlgili dosyalar** · erosion.py · examples/architecture.json · examples/services.json

- [x] **11.5.1 · Kural biçimini tanımla** · 17 Aralık · `policy.py`, `test_policy.py`  
  Mevcut layers, allows, forbidden ve modules alanlarını sürümlü bir şemaya taşı. Her kurala sabit kimlik, gerekçe, önem derecesi, sorumlu ekip ve varsa ADR bağlantısı ekle. Eski örnekler için dönüşüm testi yaz.
- [x] **11.5.2 · Kapsam ve önceliği belirle** · 17 Aralık · `policy.py merge`  
  Kuruluş, takım ve depo ayarlarını birleştir. Aynı öncelikte çelişen kararları reddet. Alt kapsamın zorunlu kuruluş kuralını sessizce gevşetmesini engelle. Etkin kararın hangi dosyadan geldiğini göster.
- [x] **11.5.3 · Değişiklik geçmişini tut** · 17 Aralık · `policy.py store`  
  Taslak, onaylı ve yürürlükteki sürümleri ayır. İçerik özeti, oluşturma zamanı ve onaylayan bilgisini sakla. Her raporu kullanılan politika sürümüne bağla. Eşzamanlı iki güncellemede eski taslağı durdur.
- [x] **11.5.4 · Etkiyi önceden hesapla** · 17 Aralık · `policy.py preview`  
  Aynı Git revizyonunu eski ve aday politikayla tara. Yeni, kapanan ve değişmeyen ihlalleri servis ve takım bazında listele. Simülasyon sırasında kalıcı etkin sürümü ve dış sistemleri değiştirme.
- [x] **11.5.5 · Yayınla ve geri al** · 17 Aralık · `exceptions`, `store rollback`  
  Yetkili onaydan sonra tek işlemle sürüm değiştir. Süreli istisnalarda sahip ve bitiş tarihi zorunlu olsun. Hatalı geçişte önceki sürüme dön ve iki işlemi de denetim kaydına ekle.

**Kabul ölçütü** · Eski dosya aynı sonucu üretir. Yasak bağlantı yalnızca aday sürümde görünür. Yetkisiz yayın engellenir. Geri alma önceki raporun bulgu kümesini geri getirir.

## 11.6 · Analiz doğruluğu ve kapsam

Bir PR sonucunu inceleyen geliştirici, hangi bağlantının kanıtlandığını ve hangi kodun incelenemediğini anlayabilmeli. Örneklerdeki başarıyı gerçek şirket koduyla karıştırma.

**Ön koşul** · 11.5  
**İlgili dosyalar** · workspace_analysis.py · api_links.py · blast_radius.py

- [x] **11.6.1 · Referans veri kümesini kur** · 17 Aralık · `examples/accuracy/`  
  Go, TypeScript, Python, Java, C# ve Rust için küçük, sürümlü depolar hazırla. Her dilde doğru bağlantı, sahte eşleşme ve çözülemeyen dinamik çağrı örneklerini beklenen dosya ve satırla etiketle.
- [x] **11.6.2 · Bağlantı türlerini ayır** · 17 Aralık · `accuracy.py`, API vakaları  
  Olay üreticisi ve tüketicisi, HTTP çağrısı ve modül bağımlılığını ayrı ölç. OpenAPI, GraphQL ve Protobuf örneklerinde alan silme, isteğe bağlı alan ekleme ve ad değişikliğini karşılaştır.
- [x] **11.6.3 · Eksik kapsamı görünür kıl** · 17 Aralık · `coverage`, `--require-coverage` · Sınır: ayrıştırılamayan dosya analizi hatayla durdurur (sessiz geçmez) ama ayrı kapsam durumu olarak sayılmaz; 12.0.3'e taşındı  
  Çözülemeyen hedefi, desteklenmeyen sözdizimini ve taranamayan dosyayı ayrı durumlar olarak raporla. Kritik bir alan taranmadığında tam uyum sonucu verme. Kapsam oranının paydasını açıkça yaz.
- [x] **11.6.4 · Etki zincirini doğrula** · 17 Aralık · `test_impact_chain.py`  
  Döngü, aynı adlı servis, birden fazla tüketici ve farklı depolarda aynı olay adı için test yaz. Doğrudan kanıtı dolaylı etkiden ayır. Yanlış takıma giden öneriyi hata olarak say.
- [x] **11.6.5 · Kalite eşiğini belirle** · 17 Aralık · `baseline-initial.json`, `baseline.json`  
  Dil ve bağlantı türü bazında doğru bulgu, yanlış alarm ve kaçırılan ilişki sayısını yayınla. İlk ölçümü referans al. Sonraki sürümde kritik kayıp varsa örneği regresyon testine ekle.

**Kabul ölçütü** · Altı dilin her birinde olumlu, olumsuz ve belirsiz örnekler çalışır. Bilinen kritik örneklerin hiçbiri sessizce geçmez. Sonuçlar temiz kurulumda tekrar üretilebilir.

## 11.7 · Geliştirici inceleme akışı

Bir geliştirici tek bir bulgudan kod kanıtına, karar belgesine, etkilenen ekibe ve güvenli düzeltme önizlemesine ulaşabilmeli.

**Ön koşul** · 11.5 ve 11.6  
**İlgili dosyalar** · dashboard.py · remediation.py · migration.py · repair.py

- [x] **11.7.1 · PR özetini sadeleştir** · 17 Aralık · `review.py` özeti  
  Yeni ihlalleri geçmiş borçtan ayır. İlk ekranda etkilenen servis sayısı, en yüksek risk ve önerilen inceleme sırasını ver. Eksik veri uyarısını filtreler açıkken de göster.
- [x] **11.7.2 · Kanıta erişim sağla** · 17 Aralık · kanıt, sabit commit, eski satır işareti  
  Her bulguya depo, sabit commit, göreli dosya yolu, satır ve kural sürümü ekle. Erişim olmayan kaynağın içeriğini gizle. Satır artık yoksa eski sürüme ait olduğunu açıkça belirt.
- [x] **11.7.3 · Düzeltmeyi sınırla** · 17 Aralık · `remediate --test-command`  
  Öneriyi geçici kopyada üret. Önce ve sonra testlerini karşılaştır. Kaynak değiştiyse onayı geçersiz kıl. Otomatik commit ve push kapalı kalsın. Desteklenmeyen işlemde elle yapılacak adımı göster.
- [x] **11.7.4 · Geri bildirim al** · 17 Aralık · `review.py feedback add`  
  Yanlış alarm, beklenen istisna ve gerçek hata seçeneklerini ayrı tut. Karar, gerekçe ve gözden geçirme tarihini kaydet. Tek geri bildirim tüm kuruluşun kuralını değiştirmesin.
- [ ] **11.7.5 · Kullanılabilirliği sına** · 17 Aralık · Klavye, dar ekran, renkten bağımsız işaret ve uzun adlar otomatik sınandı. İkinci kişi testi açık (13.1.4).  
  Klavye ile gezinme, küçük ekran, renk dışı durum işaretleri ve uzun servis adlarını kontrol et. İkinci üye katıldığında örnek bir ihlali yardımsız bulup açıklamasını iste.

**Kabul ölçütü** · currency kaldırma örneğinden etki zincirine erişilir. Eski onayla yama uygulanamaz. Önizleme ana çalışma ağacını değiştirmez. Tek bir bulgunun gerekçesi takip edilebilir.

## 12.0 · Taşınabilir kurulum ve sürüm paketi

Güncel proje ikinci bilgisayarda yeniden kurulabilmeli. Öncelik, yalnızca ilk geliştiricinin bilgisayarında bulunan dosya veya araçlara bağımlılığı kaldırmak.

**Ön koşul** · 11.7 sonrası, envanter şimdi  
**İlgili dosyalar** · tools/project.py · tools/readiness.py · package-lock.json

- [x] **12.0.1 · Kaynakları uzlaştır** · 17 Aralık · `python tools/release.py inventory`  
  Git tarafından izlenen, hazırlama alanındaki ve izlenmeyen dosyaları tek tek incele. Eksik analiz modüllerini, testleri ve belgeleri dahil et. Yerel verileri, anahtarları ve müşteri raporlarını hariç tut.
- [x] **12.0.2 · Bağımlılık listesini sabitle** · 17 Aralık · `python tools/project.py doctor`; Windows'ta 207 + 22 test, atlanan yok  
  Kök, forge ve jira-graph kilit dosyalarını doğrula. Python gereksinimlerini, JDK ve SDK sürümlerini kayıt altına al. Yerel derleyici bulunamadığında kurulumun vereceği yönlendirmeyi kontrol et.
- [x] **12.0.3 · Temiz kurulum dene** · 18–19 Aralık · `python tools/release.py clean-check`, `check --strict`, K3 kapandı · Linux ve Windows'ta tüm adımlar geçti (Windows: 228 test, atlama yok, commit dfe0115)  
  Ayrı bir klasörde yalnızca seçilmiş kaynaklarla kurulum yap. Demo, tam test ve hazırlık raporunu üret. Eksik araçtan dolayı atlanan testi başarısız kabul et. Makineye özgü sabit yolları kaldır. Ayrıştırılamayan dosyayı analizi durdurmadan ayrı kapsam durumu olarak raporla.
- [x] **12.0.4 · Sürüm paketini oluştur** · 19 Aralık · `0.12.0-rc.1`, `release.py version | package | verify-package`, `clean-check --package` · Windows'ta paketten temiz kurulum geçti (235 test, atlama yok). Commit `de33328` · içerik özeti `f784d8091a0ccc829609ddba5fb39c0238144537511ae8232c57a67d258f3eee` · ZIP SHA-256 `383a22f6f663dffc5221a47416b08ad617dbb5d2060d6d6c514e76b7474d14bb` (Linux ve Windows'ta aynı)  
  Sürüm numarasını paketler ve değişiklik kaydıyla eşleştir. İncelenen kaynakların izin listesiyle ZIP ve SHA-256 özeti üret. Arşivi açıp kritik modülleri ve kılavuz bağlantılarını tekrar doğrula.
- [x] **12.0.5 · Devri prova et** · 19 Aralık · `release.py handover`, `history-check`, [Yayın kararı](Yayin-Karari.md) · Windows'ta 17 adımın hepsi geçti: iki paket yan yana kuruldu, ağ ve bulut kapalıyken örnek PR analizi, yükseltme ve geri dönüş (rapor birebir aynı, 0 ağ girişimi). Push ve etiket kararı hazırlandı; karar proje sahibinde, bekliyor  
  Yeni çalışma alanında tüm bulut erişimleri olmadan örnek PR analizini çalıştır. Önceki sürüme dönme adımını dene. Uzak depoya gönderme ve etiketleme için ayrı yayın kararı al.

**Kabul ölçütü** · Yeni klasörde testler atlanmadan geçer. Paket güncel modülleri içerir. Gizli değer ve gerçek müşteri çıktısı bulunmaz. Eski ZIP yerine doğrulanan paket tanımlanır.

## 12.1 · Kimlik, yetki ve veri yaşam döngüsü

Güvenilen tek bilgisayardan birden fazla kullanıcının eriştiği ortama geçiş için kimliği, verinin tutulduğu yeri ve yetki iptalini tasarla.

**Ön koşul** · 12.0  
**İlgili dosyalar** · secure_store.py · examples/security.md · tools/hygiene.py

- [x] **12.1.1 · Kimlik sınırını kur** · 19 Aralık · `identity.py`, `secure ... enroll`, `ARCHGUARD_SESSION` · Windows'ta doğrulandı (katı test 252/252, atlama yok; oturumlu güvenlik demosu geçti) · Sınır: I1, I2  
  Kuruluş ve kullanıcının kimliğini güvenilen sunucu oturumundan al. Kullanıcının serbestçe gönderdiği müşteri adını yetki kanıtı sayma. Hatalı site ile doğru kullanıcı birleşimini de reddet.
- [x] **12.1.2 · Rolleri eşleştir** · 19 Aralık · `identity.TASKS`, `policy.py store bind`, `review.py feedback bind` · P1 kapandı · Windows'ta doğrulandı (katı test 258/258, atlama yok) · İkinci kişi denemesi R4'te  
  Reviewer, operator, auditor ve admin rollerini görevlerle karşılaştır. İnceleyici rapor özetini görsün, yönetim işlemi yapamasın. İkinci kişinin ayrı hesabını ve erişim kaldırma senaryosunu planla.
- [x] **12.1.3 · Anahtar değişimini dene** · 19 Aralık · `secure … rekey | retire-key | enroll --replace`, `identity.py rotate-issuer`, `doctor` gizli değer taraması · Windows'ta doğrulandı (katı test 268/268; güvenlik demosunda anahtar 1→2, eski anahtar reddedildi, kopya silindi) · Sınır: I3, I4  
  Gizli değerleri çalışma dizininden ayır. Anahtar sürümünü kaydet, geçici kasada yeniden şifrelemeyi dene. Yarım kalan değişim ve eski anahtarın iptali için kurtarma adımlarını belgeye ekle.
- [x] **12.1.4 · Saklama kapsamını genişlet** · 20 Aralık · `retention.py plan | apply`, `examples/retention.json` · Windows doğrulaması bekliyor · Sınır: I5  
  Şifreli kasa, düz HTML, JSON, yama yedekleri, CI çıktıları ve geçici kopyalar için ayrı saklama ve silme sorumlusu tanımla. Otomatik temizliği önce silinecek kayıtların listesiyle prova et.
- [x] **12.1.5 · İzolasyonu doğrula** · 20 Aralık · `tools/isolation_check.py` · 22/22 denetim · Windows doğrulaması bekliyor  
  İki kuruluşta aynı depo ve rapor adlarını kullan. Yanlış kuruluş, iptal edilmiş erişim, anahtar değişimi ve silinmiş rapor senaryolarını çalıştır. Günlüklerde kaynak içeriği veya belirteç bulunmadığını kontrol et.

**Kabul ölçütü** · Bir kullanıcı başka kuruluştaki veriyi okuyamaz. Yetki iptali sonraki istekte işler. Anahtar değişimi ve geri yükleme bağımsız bir örnek kasada kanıtlanır.

## 12.2 · Bitbucket ve Forge PR doğrulaması

PR açılışı, güncelleme ve düzeltme olaylarının doğru commit ile eşleştiğini kanıtla. Yerel olay kaydıyla başla. Bulut denemesi ayrıca izin gerektirir.

**Ön koşul** · 12.0 ve 12.1  
**İlgili dosyalar** · bitbucket-pipelines.yml · forge/manifest.yml · publish_report.py

- [x] **12.2.1 · Tetikleyicileri incele** · 20 Aralık · `forge/src/allowlist.js`, [PR-Dogrulama](PR-Dogrulama.md) §1  
  Pilot derleme filtresini, kuyruk tüketicisini ve Code Insights ayarlarını çıkar. 5–9 numaralı derlemelere ilişkin mevcut sınırlamayı yeni PR’lar için otomatik olarak kaldırma. İzin listesini test verisine taşı.
- [x] **12.2.2 · Olayı doğrula** · 20 Aralık · neden kodlarıyla atlama, `forge/test/events.test.cjs`  
  Depo kimliği, PR numarası, kaynak ve hedef commit ile derleme kimliğini eşleştir. Eski, yinelenen ve sırası değişmiş olayları oynat. Kapanan PR için işlem üretme.
- [x] **12.2.3 · Raporu bağla** · 20 Aralık · `policy` alanı, `publish_report.validate_report`, güvenilen kodla PR adımı, `tools/pipeline_sim.py` 5/5 · Sınır: B1  
  Analizi iki sabit Git sürümünde çalıştır. Mimari politika sürümünü PR sonucuna ekle. Eksik veya bozuk raporu geçer sayma. PR içinden değiştirilebilen betiklere yazma yetkisi verme.
- [x] **12.2.4 · Yorumu prova et** · 20 Aralık · `node forge/test/rehearsal.cjs` · 13 olay, 3 yorum, 0 gönderim  
  İlk olayda tek yorum taslağı üret. Yeni commit geldiğinde aynı yorumu güncelle. Düzeltme doğrulanınca metni kapat. Gerçek bildirim göndermeden istek sayısını ve hedefi kaydet.
- [x] **12.2.5 · Sınırlı canlı sınama planla** · 20 Aralık · plan [PR-Dogrulama](PR-Dogrulama.md) §5 · canlı deneme yapılmadı, onay bekliyor · Sınır: B2  
  Mevcut site, belirlenmiş test PR’ı ve açık onay olmadan ilerleme. Önce yetki, etkin kurulum ve tüketim kanıtını incele. Beklenmeyen yazmada tetikleyiciyi durduracak sorumluyu belirle.

**Kabul ölçütü** · Yerelde yinelenen olay ek yorum üretmez. Eski commit güncel raporu ezmez. Canlı teslimat kanıtlanmazsa durumu yalnızca yerel doğrulama olarak işaretle.  
**Durum (20 Aralık)** · Yerel ölçütler karşılandı (prova ve testler). Canlı teslimat kanıtlanmadı: **yalnızca yerel doğrulama**. Windows'ta doğrulandı: katı test 279/279, Node testleri, yorum provası 13 olay / 3 yorum / 0 gönderim.

## 12.3 · Teamwork Graph ve Jira etkisi

Koddan çıkarılan servis ilişkilerini, doğrulanmış takım sahipliğini ve Jira bildirimlerini ayrı veri kaynakları olarak yönet. Takım adı tek başına yeterli olmasın.

**Ön koşul** · 12.2  
**İlgili dosyalar** · jira-graph/README.md · ownership.py · automation.cjs

- [x] **12.3.1 · Kataloğu doğrula** · 20 Aralık · `catalog.py check`, `id`/`repository`, sahipsiz servis listesi, yerel `team-ids.json`  
  Her servise benzersiz kimlik, depo, ekip ve kritiklik bağla. Gerçek takım kimliklerini örnek katalogdan ayrı sakla. Sahipsiz servisleri incelenecekler listesine al.
- [x] **12.3.2 · Graph eşleşmesini sına** · 20 Aralık · `jira-graph/test/records.test.cjs` (sayfalama, döngü, 403, eksik yanıt, aynı ad, yazma yok)  
  Proje ve takım sorgularında sayfalamayı ve izin hatalarını test et. Aynı adlı iki ekibi kimlikle ayır. Eksik Graph yanıtında sahipliği doğrulanmış sayma. İlişkilerin Graph’a yazıldığı varsayımını kullanma.
- [x] **12.3.3 · Etkiyi sınıflandır** · 20 Aralık · `impact_draft.py` · doğrudan / zincirleme / varsayımsal, döngü tekilleştirme, ekip başına tek taslak  
  Doğrudan tüketici, zincirleme etki ve varsayımsal ilişkiyi ayır. Döngüleri tekilleştir. Takım bazında kural, neden, etkilenen servis ve önerilen sonraki işlemi içeren bir taslak üret.
- [x] **12.3.4 · Tekrarlanan kaydı önle** · 20 Aralık · `ag-rec-<PR>-<ekip>`, ortak kayıt defteri, kaybolan yanıtın uzlaştırılması · Sınır: J1  
  Depo, PR ve takım bileşimiyle kararlı kayıt kimliği oluştur. Gecikmiş indeks, zaman aşımı ve iki eşzamanlı çalışanı simüle et. Yazma sonucu bilinmiyorsa yeniden oluşturmadan önce mevcut kaydı uzlaştır.
- [x] **12.3.5 · KAN senaryosunu sınırla** · 20 Aralık · `node jira-graph/test/kan-rehearsal.cjs` · oluşturma+bildirim ve güncelleme ayrı onay, geçiş yok · Sınır: J2  
  Önceki Billing denemesini referans al. Örnek oluşturma, güncelleme ve çözüldü etiketini yerelde tekrarla. Gerçek kart, bildirim ve iş akışı geçişini ayrı onaylara bağla.

**Kabul ölçütü** · Aynı ekip için tek taslak vardır. Sahibi doğrulanmayan servise gönderim yapılmaz. Örnek kaydın çözülmesi Jira iş akışı durumunu kendiliğinden değiştirmez.  
**Durum (20 Aralık)** · Üç ölçüt de yerelde testle gösterildi. Canlı Graph ve Jira denemesi yapılmadı: **yalnızca yerel doğrulama**. Windows'ta doğrulandı: katı test 284/284, KAN provası (durum To Do, geçiş 0, gönderim 0).

## 12.4 · Confluence kararları ve Rovo

ADR belgesinden çıkarılan kuralı onaylanabilir bir taslak olarak hazırla. Canlı Rovo erişimi yokken aynı akışı yerel karar kopyasıyla sürdür.

**Ön koşul** · 11.5 ve 12.1  
**İlgili dosyalar** · adr.py · sync_adr.py · rovo_adr.py · examples/rovo-guide.md · examples/adr-eval.json · examples/rovo-readiness.example.json

- [x] **12.4.1 · Kaynağı sınırla** · 20 Aralık · tek site/alan/sayfa/başlık denetimi (`check_scope`), `python adr.py sources`, raporda kaynak etiketi  
  İzin verilen alanı, ADR-017 sayfasını ve beklenen şema sürümünü tanımla. Yerel Markdown kopyasını, eşitlenmiş anlık görüntüyü ve canlı okunmuş sayfayı farklı kaynaklar olarak göster.
- [x] **12.4.2 · Sürümü doğrula** · 20 Aralık · `syncedAt`, başarısız eşitleme işareti, eski kopya raporda “güncel olmayabilir”  
  Sayfa kimliğini, sürümü ve kural özetini kontrol et. Eski sürümde veya aynı sürümde değişen içerikte işlem dursun. Eşitleme hatasından sonra önceki kopyayı güncel diye sunma.
- [x] **12.4.3 · Taslağı değerlendir** · 20 Aralık · `rovo_adr.py evaluate` (10 durum), kanıt paragrafı, önerilen etki, belirsizlik · Sınır: C1  
  Açık karar metni, belirsiz zorunluluk, çelişkili cümle ve ilgisiz talimat örneklerini dene. Ajan çıktısında kanıt paragrafı, önerilen etki ve belirsizlik bilgisi ara. Kaynak kodunu göndermeden çalış.
- [x] **12.4.4 · İnsan onayını bağla** · 20 Aralık · inceleme kaydı, açık kuralla karşılaştırma, `--owner-approved-by`, iki kurallı benzetim, kaynaklı pilot dosyası  
  Taslağı 11.5 simülasyonuna aktar. Çıkarılan kural ile açık ARCHGUARD_RULE satırını karşılaştır. Fark varsa karar sahibinden onay iste. Rovo çıktısını kendiliğinden yürürlüğe alma.
- [x] **12.4.5 · Erişim engelini yönet** · 20 Aralık · `python rovo_adr.py readiness`; bilgi eksik → canlı aşama bekliyor · Sınır: C2  
  Yalnız mevcut sitede Rovo erişimi, kredi durumu ve kapsam doğrulanırsa tek örnek deneme için izin al. Bilgi eksikse canlı aşamayı beklet. İkinci site veya ücretli deneme açma.

**Kabul ölçütü** · Belirsiz belge kural etkinleştirmez. Onaylanan kararın kaynağı ve sürümü izlenebilir. Çevrimdışı yol çalışır. Canlı ajan sonucu ayrıca kaydedilmeden doğrulanmış sayılmaz.  
**Durum (20 Aralık)** · Dört ölçüt de yerelde testle gösterildi. Rovo hazırlık bilgisi doldurulmadığı için canlı deneme bekletiliyor: **yalnızca yerel doğrulama**. Windows'ta doğrulandı: katı test 296/296, değerlendirme 10/10, hazırlık denetimi canlı aşamayı bekletti.

## 13.0 · Operasyon ve dayanıklılık

Bir ekip kesinti, artan kuyruk veya kota belirsizliği yaşadığında neyi durduracağını, neleri koruyacağını ve nasıl geri döneceğini bilmeli.

**Ön koşul** · 12.0–12.4 yerel yolları  
**İlgili dosyalar** · reliability.py · observability.py · tools/scale.py · ops_queue.py · quota.py · tools/load_profile.py · tools/restore_drill.py · tools/incident_drill.py · docs/Olay-Kilavuzu.md

- [x] **13.0.1 · Ölçüm hedeflerini belirle** · 20 Aralık · `tools/load_profile.py`, `examples/ops-targets.json` (gerekçe + ilk ölçüm) · Sınır: D2  
  Küçük, orta ve büyük depo örneklerinde soğuk ve sıcak süreleri ayrı ölç. P95, bellek, taranamayan dosya ve hata sayısını raporla. Hedefleri ilk ölçüm ve pilot ihtiyacıyla gerekçelendir.
- [x] **13.0.2 · Kuyruk ve kurtarma tasarla** · 20 Aralık · `ops_queue.py`: kuruluş başına sıra, commit ve politika sürümüne sabitleme, kira süresi, `needs-reconcile` · Sınır: D1  
  Aynı kuruluşun eşzamanlı taramalarını sırala. Süresi dolan işin hangi commit ve politika sürümünde yeniden başlatılacağını belirle. Dış yazma sonucunu bilmeden tekrar deneme yapma.
- [x] **13.0.3 · Kota kaynaklarını ayır** · 20 Aralık · `quota.py status --needs`, ölçüm zamanı, bilinmeyen ≠ 0, %75 durdurma · Sınır: D3  
  Yerel istek bütçesi, Forge rezervasyonu, derleme dakikaları ve Rovo kredileri için ayrı güncellik bilgisi tut. Ölçülemeyen tüketimi sıfır gösterme. Sınıra ulaşacak canlı işi başlatma.
- [x] **13.0.4 · Yedek ve geri yükleme provası yap** · 20 Aralık · `tools/restore_drill.py` (9 kontrol) · Sınır: D4  
  Örnek kasayı bağımsız klasörde doğrula. Anahtar, denetim geçmişi ve politika sürümü eşleşsin. Geri yüklemede eski kuyruk öğelerinin tekrar dış yazma yapmadığını kontrol et.
- [x] **13.0.5 · Olay kılavuzunu hazırla** · 20 Aralık · `docs/Olay-Kilavuzu.md`, `tools/incident_drill.py` (4 senaryo), her alarm için sonraki adım  
  Zaman aşımı, bozuk önbellek, kota belirsizliği ve yanlış ekip bildirimi için ilk müdahale, sorumlu, geri dönüş ve kapanış kanıtını yaz. Her senaryoyu kontrollü testle tekrar et.

**Kabul ölçütü** · Yük raporu ve geri yükleme kaydı üretilir. Kesinti sonrası tek geçerli sonuç vardır. Bilinmeyen kotada dış işlem durur. Her alarmın uygulanabilir bir sonraki adımı bulunur.  
**Durum (20 Aralık)** · Dört ölçüt de yerelde testle ve provalarla gösterildi; kuyruk henüz canlı akışlara bağlı değil (D1). Windows'ta doğrulandı: katı test 310/310, yük ölçümü hedeflerde (büyük çalışma alanı soğuk P95 10,2 sn / hedef 30 sn, sıcak 0,6 sn, 44 MiB), yedek provası 9/9, olay provası 19/19.

## 13.1 · Sınırlı ekip pilotu

Tek kişiyle yerel kabul testi yap. İkinci üye hazır olduğunda bağımsız bir inceleme turu ekle. Canlı pilotu giriş koşulları sağlanıncaya kadar başlatma.

**Ön koşul** · 13.0 ve ayrı pilot kararı  
**İlgili dosyalar** · examples/automation-guide.md · examples/quality-audit.md · pilot.py · examples/pilot-scope.json · examples/pilot-guide.md

- [x] **13.1.1 · Pilot kapsamını yaz** · 20 Aralık · `examples/pilot-scope.json`, `pilot.py scope init|check`; yerel aşamada canlı işlem reddedilir · sorumlu adı senin girişin  
  Bir test deposu, bir karar, bir takım ve bir sorumlu seç. İzin verilen işlemleri ve bitiş koşulunu yaz. İlk turda sadece yerel örnekleri ve önizlemeleri kullan.
- [x] **13.1.2 · Başlangıç ölçümü al** · 20 Aralık · currency: 233 sn, billing + invoice, ekip doğru; ledger, reporting, notifications kaçırıldı · ölçüm önceden görülmüş ve yanıt kılavuzdaki örnekle aynı, kör ölçüm sayılmaz · Sınır: E1  
  Aynı değişikliği önce elle incele. Etkilenen servisleri, doğru ekibi bulma süresini ve kaçırılan bağlantıları kaydet. Ardından araçla aynı işi yaparak sonuçları karşılaştır.
- [x] **13.1.3 · Senaryoları çalıştır** · 20 Aralık · `pilot.py run`: 5 senaryo, ağ engeli altında; ağ girişimi = durdurma nedeni · Sınır: E2  
  currency kaybı, temiz PR, katman ihlali, eksik ekip ve hizmet kesintisini tekrarla. Her biri için beklenen çıktı, gerçek çıktı, süre ve gözlem kaydet. Beklenmeyen dış yazmayı durdurma nedeni say.
- [ ] **13.1.4 · İkinci üyeyi dahil et** · beklemede: ikinci üye yok; `pilot.py member add|done` hazır · Sınır: E3  
  Ayrı kullanıcıya ilk olarak inceleme yetkisi ver. Kurulumu kılavuzla tekrarlamasını ve bir uyarıyı açıklamasını iste. Katılmadıysa bağımsız inceleme maddesini açık bırak.
- [x] **13.1.5 · Pilot kararını kaydet** · 20 Aralık · yerel kabul: kabul (Yusuf Dundar, ilk tur, yalnızca yerel örnekler) · salt okunur deneme: beklemede · yazma yetkisi: verilmedi  
  Yanlış alarm oranını, doğrulanmış etkiyi ve zaman farkını raporla. Kalan kritik sorunları sahipleriyle listele. Yerel kabul, salt okunur deneme ve yazma yetkisini ayrı ayrı değerlendir.

**Kabul ölçütü** · Kullanıcı her örnekte neden ve etkiyi açıklayabilir. Yanlış takım veya yetkisiz işlem yoktur. İkinci göz ve canlı test yapılmadıysa raporda beklemede görünür.  
**Durum (20 Aralık)** · Araçlar hazır; beş senaryo yerelde geçiyor (yanlış takım yok, ağ girişimi yok) ve raporda ikinci göz ile canlı test "beklemede". Elle başlangıç ölçümü, sorumlu adı ve yerel kabul kararı proje sahibinin adımları. Windows'ta (20 Aralık): katı test 316/316, beş senaryo geçti, ağ girişimi 0; başlangıç ölçümü yanıtlanmadan senaryolar çalıştı, bu yüzden currency ölçümü "önceden görülmüş" sayıldı (E1). Yerel kabul verildi; ikinci göz (13.1.4) ve canlı test raporda beklemede. 13.1 ilk turu kapandı; 13.1.4 açık.

## 14.0 · Sürüm kararı ve kontrollü yayın

İlk kurumsal sürümün kapsamını kanıtlarla belirle. Yerel araç, bulut entegrasyonları ve isteğe bağlı GitHub desteği için ayrı yayın kararı ver.

**Ön koşul** · 13.1 kabulü  
**İlgili dosyalar** · CHANGELOG.md · README.md · examples/readiness.md · tools/release_candidate.py · docs/Destek.md · docs/Demo-PR.md · docs/Kademeli-Dagitim.md · docs/Yayin-Karari.md

- [x] **14.0.1 · Sürüm adayını dondur** · 20 Aralık · `0.13.0-rc.1` · `cf900a7` · ZIP SHA-256 `d5eb522b…` · kayıt özeti `ec3484ab…` · etiket `v0.13.0-rc.1`  
  İncelenmiş commit, bağımlılık kilitleri, test özeti, paket özeti ve bilinen sınırlamaları tek sürüm kaydında topla. Eski yerel ZIP ile yeni adayı karıştırma.
- [x] **14.0.2 · Yayın öncesini doğrula** · 20 Aralık · Windows'ta 9/9: paket, doğrulama, paketten temiz kurulum (284 sn), hazırlık, ölçek, yetki iptali, kesinti, yedek, 0.12.0-rc.1'e geri dönüş  
  Temiz makinede kurulum, hazırlık, ölçek, yetki iptali, kesinti ve sürüm geri alma testlerini tekrarla. Kritik hata veya eksik onay varsa yalnızca doğrulanmış yerel kapsamı değerlendir.
- [x] **14.0.3 · Destek belgelerini tamamla** · 20 Aralık · `docs/Destek.md`, `docs/Demo-PR.md`, README durumu · ekran görüntüsü eklenmedi; kural belgede  
  Kurulum, veri akışı, erişim iptali, kayıt silme, hata giderme ve iletişim sorumlusunu yaz. Ekran görüntülerinde yalnız sentetik veri kullan. Demo için kısa bir PR hikâyesi hazırla.
- [x] **14.0.4 · Kademeli dağıtımı planla** · 20 Aralık · `docs/Kademeli-Dagitim.md` (6 basamak, hiçbiri çalıştırılmadı)  
  Mevcut test ortamı dışında kurulum yapmadan önce hedef, izinler, maliyet ve geri alma adımlarını yeniden onaylat. Önce okuma, ardından tek hedefli yazma denemesi planla. Başarısızsa önceki sürüme dön.
- [x] **14.0.5 · Kapanış ve sonraki kapsam** · 20 Aralık · yerel araç: yayınla · bulut entegrasyonları: bekle · GitHub desteği: bekle (15.0) · imza Yusuf Dündar · 20 Aralık: herkese açık GitHub deposu `dundaryusuf566-maker/archguard-ai`, `main` ve `v0.13.0-rc.1` gönderildi  
  Yetkili kişi sürüm kararını imzalasın. GitHub adaptörü seçilirse ayrı olay doğrulaması, izinler, PR eşlemesi ve yinelenen olay testleri aç. Genel dağıtımı ayrıca değerlendir.

**Kabul ölçütü** · Yayın kararı hangi özelliklerin doğrulandığını tek tek gösterir. Etiket, push, Forge dağıtımı ve dış duyuru yalnızca ilgili onay sonrasında yapılır.

## 15.0 · Pazara açılım ve ürün paketi

ArchGuard’ı Atlassian kullanmayan şirketlerin de kurup değerlendirebileceği bir ürüne dönüştür. Her adım önce yerel ve sentetik veriyle doğrulanır.

**Ön koşul** · 14.0 kabulü ve ayrı kapsam kararı  
**İlgili dosyalar** · archguard.py · publish_report.py · dashboard.js · tools/project.py · README.md

- [x] **15.0.1 · GitHub ve GitLab adaptörü** · 20 Aralık · `archguard.yml`, `pr_review.py`, `examples/gitlab-ci.yml`, 18 olaylı prova · yalnızca yerel; GitHub'da çalışmadı (G1)  
  dundaryusuf566-maker hesabında özel bir test deposu planla. PR olayını imza, depo kimliği ve commit ile doğrula. Tek yorum güncelleme ve yinelenen olay testlerini Bitbucket akışından taşı. GitLab birleştirme isteklerini aynı arayüze bağla. Depo oluşturma ve push ayrı onay ister.
- [x] **15.0.2 · Standart paket ve konteyner** · 20 Aralık · `pyproject.toml`, `archguard` komutu, `Dockerfile`, `ci.yml` (Windows + Linux) · modüller kökte kaldı (D5), imaj henüz derlenmedi (D6)  
  Kök modülleri archguard paketine taşı. pyproject.toml ve tek archguard komutu ekle. Go ve diğer ayrıştırıcıları içeren, sürümü sabit bir Linux Docker imajı üret. CI’ı Windows ve Linux’ta çalıştır; atlanan testi başarısız say.
- [x] **15.0.3 · SARIF ve kod tarama** · 20 Aralık · `sarif.py`, `--sarif-out`, resmi şemayla doğrulama, GitLab Code Quality  
  Bulguları SARIF 2.1.0 biçiminde yaz. Kural kimliği, önem derecesi, dosya ve satırı v1 politikadan al. GitHub code scanning ve GitLab raporlarında örnek bir ihlalin göründüğünü yerel şema doğrulamasıyla kanıtla.
- [ ] **15.0.4 · İngilizce arayüz ve belgeler** · kısmen: katalog altyapısı, SARIF, PR yorumu çerçevesi, komut yardımı, README/kurulum/politika kılavuzu · kalanlar L1  
  Panel, komut satırı ve hata iletilerini çeviri anahtarlarına taşı. Türkçe varsayılan, İngilizce eşdeğer olsun. README, kurulum ve politika kılavuzunu çevir. Eksik çeviri anahtarını test hatası say.
- [ ] **15.0.5 · Lisans ve dış doğrulama** · lisans: Apache-2.0 eklendi (20 Aralık) · SBOM, veri işleme açıklaması ve dış değerlendirme bekliyor  
  Lisans modelini seç ve LICENSE ekle. Üçüncü parti bağımlılıklar için SBOM ve lisans listesi üret. Veri işleme açıklamasını yaz. En az bir dış şirketle izinli veya sentetik bir depoda salt okunur değerlendirme yap ve sonucu kaydet.

**Kabul ölçütü** · Temiz Linux makinesinde tek komutla kurulum ve demo çalışır. Örnek ihlal kod tarama raporunda görünür. Arayüz iki dilde eksiksizdir. Paket lisans ve SBOM içerir. Dış değerlendirme yapılmadıysa sürüm kaydında beklemede görünür.

## Karar ve teslim kontrolü

Her satır için tarih, sorumlu, ilgili commit, kanıt bağlantısı ve açık risk kaydet. Bu sayfa önerilen çalışma düzenidir. Canlı bağlantı veya dağıtım yetkisi vermez.

- [ ] **A · Şimdi · kaynakların korunması**  
  17 Aralık: tüm kaynaklar yerel `release/11.4-sources` dalında commit edildi, push yapılmadı. Açık kalan: yeni klasörde temiz kurulum ve tam test. Gizli değerlerle yerel raporları ayrı tut. Eski ZIP ve uzak dal tek başına yeterli kabul edilmez.
- [x] **B · İlk geliştirme turu · 11.5.1–11.5.3**  
  Politika şemasını ve dönüştürücüyü yaz. Mevcut üç örnek üzerinde eski ve yeni biçimin sonuçlarını karşılaştır. Kural çakışması, yetkisiz işlem ve eşzamanlı değişiklik testlerini ekle. Dış hesap gerekmez.
- [x] **C · İkinci tur · 11.5.4–11.5.5**  
  Tek commit üzerinde iki politika sürümünü karşılaştır. Önizlemeyi, kontrollü etkinleştirmeyi ve geri almayı sırayla göster. Tam test paketinde atlanan veya başarısız kontrol varsa nedeni çözmeden sonraki sürüme geçme.
- [ ] **D · Canlı bağlantı öncesi · karar bekliyor**  
  Proje sahibi mevcut siteyi, hedef depoyu, izinleri, güncel bütçeyi ve durdurma sorumlusunu kontrol eder. Ölçüm yoksa canlı denemeyi beklet. Yeni site, ödeme yöntemi ve sürekli yazma kapsam dışında kalır.
- [ ] **E · İkinci kişi ve sürüm kabulü**  
  İkinci üye hazırsa bağımsız kurulum ve inceleme yaptır. Hazır değilse tek kişiyle yapılan provayı kaydet. Onaylı özellikler, bilinen sınırlar ve geri dönüş planı sürüm kaydında açıkça yer alsın.
- [ ] **F · Pazara açılım · 15.0 kararı**  
  14.0 sonrasında GitHub adaptörü, Linux paketi, SARIF, İngilizce, lisans ve dış doğrulama için ayrı kapsam ve bütçe kararı ver. GitHub deposu ve push yalnızca açık onayla yapılır.

**Not** · Yerel kanıtlar • lab-local/check-114.log, recovery.json, examples/security.md, examples/automation-guide.md, jira-graph/README.md ve iki Forge manifesti. Kapsam 17 Aralık 2026 tarihli çalışma kopyası ve `release/11.4-sources` dalıdır. PDF `python tools/render_plan.py` ile `docs/plan-data.json` dosyasından üretilir.
