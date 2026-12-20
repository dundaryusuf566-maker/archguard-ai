# 11.2 · Kuruluş bazında yerel kasa

## Önce örnekle doğrulama

Temel proje kurulumu tamamlandıktan sonra proje kökünde çalıştırın.

```powershell
python tools/project.py security
python tools/security_demo.py
python -m unittest test_secure_store -v
```

Demo iki kuruluş için üçer geçici Git deposu oluşturur. Aynı sözleşme değişikliğini tarar. İlk taramadaki örnek bulgu beklenen sonuçtur. İkinci kuruluş ilk kuruluşun raporunu okuyamaz. Silme sonrasındaki okuma denemesi denetim kaydında `failed` görünür. Demo bittiğinde geçici kasalar ve kimlikler kaldırılır. Yalnızca sayımlar ve işlem sonuçları `lab-local/security.json` dosyasında kalır.

## Güven sınırı ve kurulum

Bu komut güvenilen tek bir işletim sistemi hesabında çalışan yerel pilot içindir. Kasa anahtarını ve erişim dosyasını sadece ana makinenin yöneticisi kontrol etmelidir. Kullanıcılara kabuk erişimi veya ana anahtar verilirse rol kontrolünü aşabilirler. Birden fazla güvenilmeyen kullanıcıya doğrudan açmayın.

1. Yönetici `lab-local/private/acme/platform/` klasörünü oluşturur. İlk ad müşteriyi, ikincisi kuruluşu belirler. Adlar küçük İngilizce harfle başlar, küçük harf, rakam ve kısa çizgi içerebilir. Üst sınır 48 karakterdir. Klasöre ve yedeklerine işletim sistemi düzeyinde erişimi sınırlandırın.
2. Bu klasöre [workspace.json](workspace.json), [architecture.json](architecture.json) ve [services.json](services.json) biçimindeki yönetici onaylı dosyaları koyun. Her depo klasörün doğrudan altında, kendi .git dizini olan bağımsız bir kopya olmalıdır. Bağlı çalışma ağaçları, ortak nesne depoları ve dış yollar desteklenmez. Depo yapılandırması ve yerel dosya sistemi güvenilir kabul edilir.
3. Güvenilen çalıştırıcıya bir gizli değer yöneticisinden iki ayrı rastgele 32 baytlık değer sağlayın. Her ikisi de 64 küçük onaltılık karakterle kodlanır. `ARCHGUARD_VAULT_KEY` kalıcı kasa anahtarıdır. Kaybı eski kayıtları erişilemez hale getirir. `ARCHGUARD_ACCESS_TOKEN` kişiye özel yerel erişim değeridir. Atlassian erişim bilgilerini kullanmayın. Değerleri komut satırına veya depoya yazmayın.
4. Her kimlik için `hashlib.sha256(bytes.fromhex(token)).hexdigest()` sonucunu aynı klasördeki `access.json` dosyasında rol ile eşleyin. Aşağıdaki gösterimde yer tutucuyu gerçek özetle değiştirin. Rolü değiştirmek veya izni kaldırmak için dosyayı güncelleyin. Değişiklik bir sonraki işlemde okunur.

```json
{"<64 karakterlik özet>": "operator"}
```

| Rol | İşlemler |
|---|---|
| reviewer | summary |
| operator | scan, summary, health, panel |
| auditor | audit, health, panel |
| admin | Tüm işlemler |

```powershell
python archguard.py secure acme platform scan
python archguard.py secure acme platform summary RAPOR_KIMLIGI
python archguard.py secure acme platform audit
```

Tarama çıktısındaki `report` değerini saklayın. Çıkış kodu 0 başarılı işlem, 1 mimari bulgu içeren tarama, 2 erişim veya işlem hatasıdır. CLI kendi işlem ortamından iki gizli değeri analiz başlamadan önce kaldırır. Üst kabuktaki değerler korunur.

<a id="sessions"></a>

## 12.1.1 · İmzalı oturumlar ve kullanıcı dizini

Yukarıdaki `access.json` yöntemi tek bir güvenilen bilgisayar içindir. Erişim değeri paylaşılan bir dosyadaki özetle eşleşir. Dosyaya yazabilen biri kendine rol verebilir ve denetim kaydı kişiyi adıyla göstermez. Bunların yerine imzalı oturumlar kullanılır:

- **Kimlik oturumdan gelir.** Oturumu, yayıncı anahtarını tutan yönetici (ileride sunucu) imzalar. Oturum müşteriyi, kuruluşu, kullanıcıyı ve en fazla 12 saatlik geçerlilik süresini içerir. Komut satırına yazılan müşteri ve kuruluş adları yetki kanıtı sayılmaz. Bu adlar oturumdakilerle aynı değilse işlem reddedilir; aynı kullanıcı öbür kuruluşta da kayıtlı olsa bile.
- **Rol dizinden gelir.** Kuruluş klasöründeki `directory.json` kullanıcıları, rolleri ve iptalleri içerir. Dosya yayıncı tarafından imzalanır; elle yapılan değişiklik imzayı bozar ve reddedilir. Kasa gördüğü en yeni dizin sürümünü saklar, eski bir kopyanın geri konması da reddedilir. Rol her istekte dizinden okunduğu için rol değişikliği ve erişim kaldırma bir sonraki istekte geçerli olur.
- **Kasa yayıncıya bağlanır.** `enroll` adımı yayıncının açık anahtarını şifreli kasaya kaydeder. Bundan sonra kasa yalnızca bu yayıncının oturumlarını kabul eder ve `access.json` erişim değerlerine geri dönmez.
- **Denetim kaydı kişiyi gösterir.** Her işlemde `actor` kullanıcı kimliğidir (`ayse`), `auth` alanı `session` olur. Reddedilen işlemlerde nedeni `reason` alanında durur (`wrong-organization`, `revoked-user`, `directory-rollback` gibi). Oturum değeri kayda yazılmaz.

Kurulum (yönetici). `ARCHGUARD_ISSUER_KEY`, kasa anahtarı gibi 64 karakterlik rastgele bir değerdir. Yalnızca yöneticide veya oturum veren sunucuda durur; kullanıcılara verilmez.

```powershell
python identity.py init acme platform
python identity.py user add acme platform ayse --role operator --name "Ayşe Yılmaz"
python archguard.py secure acme platform enroll
python identity.py session issue acme platform ayse --hours 8
```

Son komut oturum değerini yazdırır. Değeri kullanıcıya gizli değer yöneticisiyle iletin. Kullanıcı bu değeri `ARCHGUARD_SESSION` ortam değişkeninde tutar ve `ARCHGUARD_ACCESS_TOKEN` kullanmaz.

```powershell
python identity.py user role acme platform ayse --role reviewer   # bir sonraki istekte geçerli
python identity.py user revoke acme platform ayse                  # açık oturumları da kapanır
python identity.py session revoke acme platform OTURUM_KIMLIGI     # tek oturumu kapatır
python identity.py show acme platform
```

Erişimi geri verilen kullanıcı yeni oturum almalıdır; iptalden önce açılmış oturumlar açılmaz. `python tools/security_demo.py` bu akışı iki kuruluşta çalıştırır ve sonucu `lab-local/security.json` içindeki `sessions` alanına yazar.

**Bu pilotta neyin korunmadığı:** Yayıncı anahtarı ve kasa anahtarı aynı bilgisayardaysa, ikisine de erişen biri kendine oturum verebilir. Gerçek ayrım için oturumu veren tarafın, kullanıcıların erişemediği bir sunucuda çalışması gerekir. Doğrulama yalnızca açık anahtarı gerektirdiği için tasarım buna hazırdır. Ayrıntı için [Bilinen sınırlar](../docs/Bilinen-Sinirlar.md) I1 maddesine bakın.

<a id="roles"></a>

## 12.1.2 · Roller ve görevler

Kim neyi yapabilir sorusunun tek cevabı `identity.py` içindeki `TASKS` tablosudur. Kasa, politika deposu ve inceleme geri bildirimi aynı tabloyu kullanır. Aşağıdaki tablo bir testle koddan karşılaştırılır; ikisi ayrışırsa test başarısız olur. `python identity.py roles` aynı tabloyu konsolda gösterir.

| İş | İnceleyici (`reviewer`) | Operatör (`operator`) | Denetçi (`auditor`) | Yönetici (`admin`) |
|---|---|---|---|---|
| Rapor özetini oku | ✓ | ✓ | · | ✓ |
| Depoları tara | · | ✓ | · | ✓ |
| Sağlık durumunu gör | · | ✓ | ✓ | ✓ |
| İzleme panelini üret | · | ✓ | ✓ | ✓ |
| Denetim kaydını oku | · | · | ✓ | ✓ |
| Raporu sil | · | · | · | ✓ |
| Süresi dolan kayıtları temizle | · | · | · | ✓ |
| Önbelleği temizle | · | · | · | ✓ |
| Politika taslağı hazırla | · | ✓ | · | ✓ |
| Politika taslağını onayla | · | · | · | ✓ |
| Politikayı yürürlüğe al | · | · | · | ✓ |
| Önceki politikaya dön | · | · | · | ✓ |
| Bulguya geri bildirim ver | ✓ | ✓ | · | ✓ |

Tablonun gerekçesi:

- **Denetçi yalnızca okur.** Kaydı denetleyen kişi kaydı değiştiremez; tarama, silme, politika ve geri bildirim yetkisi yoktur.
- **İnceleyici rapor özetini görür ve geri bildirim verir**, ama tarama başlatamaz ve yönetim işlemi yapamaz.
- **Politika değişikliğinde dört göz kuralı geçerlidir.** Taslağı operatör veya yönetici hazırlar, onayı ve yayını yönetici yapar. Taslağı hazırlayan kişi, rolü yönetici olsa bile kendi taslağını onaylayamaz. Kural artık yazılan adlara değil, imzalı oturumdaki kişiye uygulanır.

### Politika deposunu ve geri bildirim kaydını kuruluşa bağlama

```powershell
python policy.py store lab-local/policy-store bind acme platform
python review.py feedback bind --store lab-local/feedback.jsonl acme platform
```

Bu iki komut, 12.1.1'deki yayıncı anahtarını (`ARCHGUARD_ISSUER_KEY`) ister ve yönetici tarafından bir kez çalıştırılır. Bağlanmış depoda:

- Kişi ve rol `ARCHGUARD_SESSION` oturumundan alınır. `--author`, `--actor`, `--approvers` ve `--reviewer` seçenekleri kabul edilmez. Adla yetki verilemez.
- Her kayıt, işlemi yapan kullanıcının kimliğini, rolünü ve oturum kimliğini taşır (`auth: session`). Bu bilgiler denetim satırlarında ve sürüm kaydındaki `authorAuth` / `approverAuth` alanlarında yer alır.
- Rol değişikliği ve erişim kaldırma bir sonraki komutta geçerli olur. Başka bir kuruluşun oturumu reddedilir. Dizinin eski bir kopyası geri konursa o da reddedilir.
- Bağlama değiştirilemez. Başka bir kuruluşa veya yayıncıya yeniden bağlama girişimi reddedilir.

Bağlanmamış depolar eskisi gibi adla çalışır, ancak her komutta adın doğrulanmadığına dair bir uyarı yazılır.

### İkinci kişi ve erişim kaldırma senaryosu

Bu senaryo henüz gerçek bir ikinci kişiyle yapılmadı (bilinen sınır R4). Testler aynı adımları iki ayrı oturumla sınıyor. Gerçek denemede:

1. Yönetici, ikinci kişiyi kendi kimliğiyle ekler: `python identity.py user add acme platform ikinci --role operator --name "..."`. Ortak bir hesap veya paylaşılan oturum kullanılmaz.
2. Yönetici oturumu açar (`session issue`) ve değeri gizli değer yöneticisiyle iletir. Değer sohbete veya e-postaya yazılmaz.
3. İkinci kişi kendi bilgisayarında bir politika taslağı hazırlar. Yönetici taslağı inceler ve onaylar. Denetçi, `audit.jsonl` dosyasında iki farklı kimliği ve oturumu görür.
4. İkinci kişi kendi taslağını onaylamayı dener. Reddedilmelidir: hem rolü (`operator`) hem dört göz kuralı engeller.
5. Yönetici erişimi kaldırır (`user revoke`). İkinci kişinin bir sonraki komutu reddedilmelidir (`revoked-user`). Daha önce açılmış oturumu da çalışmamalıdır.
6. Sonuçlar ve süreler yol haritasındaki R4 maddesine yazılır. İkinci kişinin kılavuzda takıldığı yerler ayrı not edilir.

<a id="keys"></a>

## 12.1.3 · Anahtar değişimi ve kurtarma

İki tür anahtar vardır ve ikisi de değiştirilebilir:

- **Kasa anahtarı** (`ARCHGUARD_VAULT_KEY`): kasadaki raporları, önbelleği ve denetim kaydını şifreler. Kasa her anahtar sürümünü ve anahtarın parmak izini saklar. Yanlış anahtarla açılmaz ve hangi sürümü beklediğini söyler.
- **Yayıncı anahtarı** (`ARCHGUARD_ISSUER_KEY`): oturumları ve kullanıcı dizinini imzalar.

**Gizli değerler dosyada durmaz.** Anahtarlar, erişim değerleri ve oturumlar yalnızca gizli değer yöneticisinde veya ortam değişkeninde tutulur. `python tools/project.py doctor` çalışma klasöründeki her dosyayı bu değerlerin biçimine göre tarar. Bulduğu dosyanın adını yazar, değerin kendisini yazmaz, ve sonucu başarısız sayar. Dosyaya yazılmış bir değer sızmış kabul edilir ve değiştirilmelidir.

### Kasa anahtarını değiştirme

1. Yeni anahtarı üretin ve **önce** gizli değer yöneticisine kaydedin. Anahtar değişimi bittikten sonra eski anahtar kasayı açmaz.
2. Kasayı kullanan başka işlem olmadığından emin olun. Değişim kasayı kısa süre kilitler.
3. Değişimi çalıştırın:

```powershell
$env:ARCHGUARD_VAULT_KEY = "<eski anahtar>"; $env:ARCHGUARD_NEW_VAULT_KEY = "<yeni anahtar>"
python archguard.py secure acme platform rekey
```

4. Yeni anahtarla bir okuma yapın (örneğin `health`). Ardından eski kopyayı silin:

```powershell
$env:ARCHGUARD_VAULT_KEY = "<yeni anahtar>"
python archguard.py secure acme platform retire-key
```

Değişim şu sırayla ilerler. Süresi dolmamış her kayıt eski anahtarla çözülür ve `vault.rotating.sqlite` adlı ayrı bir dosyaya yeni anahtarla yazılır. Bu kopyadaki her kayıt yeni anahtarla tek tek okunup asıllarıyla karşılaştırılır. Doğrulama geçerse eski dosya `vault-key1.retired.sqlite` adıyla kenara alınır ve kopya yerine konur. Süresi dolmuş kayıtlar yeni kasaya taşınmaz. Değişim denetim kaydına `rekey` olarak yazılır.

`retire-key` çalışana kadar eski anahtar yalnızca kenara alınan kopyayı açar, kasayı açmaz. `retire-key` bu kopyayı siler. Bundan sonra eski anahtar bu klasörde hiçbir şeyi açmaz. Eski anahtarla açma denemesi "Bu anahtar iptal edildi" ya da "kasa anahtar sürümü N bekliyor" mesajıyla reddedilir.

12.1.3'ten önce yazılmış rapor ve önbellek kayıtları, kayıt adı bilinmeden yeniden şifrelenemez. Bu kayıtlar okunmaya devam eder. Böyle kayıt varsa değişim, en geç ne zaman süresinin dolacağını yazarak durur. Ya o tarihi beklersiniz ya da `--drop-legacy` ile bu kayıtları bırakarak değişimi yaparsınız. Önbellek kayıtları 1 gün, raporlar 30 gün yaşar; raporlar yeni bir taramayla yeniden üretilir.

### Yarım kalan değişim

Kasa her açılışta, anahtar gerektirmeden yarım kalmış bir değişim olup olmadığına bakar ve sonucu `Not:` satırıyla bildirir:

| Kesildiği yer | Kasa ne yapar | Geçerli anahtar |
|---|---|---|
| Kopya yazılırken veya doğrulanırken | Kopyayı siler | Eski |
| Doğrulamadan sonra, eski dosya kenara alınmadan | Kopyayı siler | Eski |
| İki ad değişikliği arasında | Doğrulanmış kopyayı yerine koyar | Yeni |
| Bittikten sonra | İşaret dosyasını temizler | Yeni |

Kopya ancak tamamen yazılıp doğrulandıktan sonra devreye alınır. Bu yüzden her kesinti tam açılabilen tek bir kasa bırakır. Bu dört durum testlerde bilerek yaratılan kesintilerle sınanır.

**Yeni anahtar kaybolduysa** (değişimden sonra, `retire-key` çalışmadan önce):

1. `vault.sqlite` dosyasının adını `vault-key2.abandoned.sqlite` yapın.
2. `vault-key1.retired.sqlite` dosyasının adını `vault.sqlite` yapın.

Kasa eski anahtarla açılır. Değişimden sonra yazılan kayıtlar kaybolur. Eski anahtar sızdığı için değiştirildiyse, yeni bir anahtarla değişimi hemen tekrarlayın. `retire-key` çalıştıktan sonra bu geri dönüş yolu yoktur; bu nedenle yeni anahtar o adımdan önce kaydedilmelidir.

### Yayıncı anahtarını değiştirme

```powershell
$env:ARCHGUARD_ISSUER_KEY = "<eski>"; $env:ARCHGUARD_NEW_ISSUER_KEY = "<yeni>"
python identity.py rotate-issuer acme platform              # dizin yeni anahtarla imzalanır
$env:ARCHGUARD_ISSUER_KEY = "<yeni>"
python archguard.py secure acme platform enroll --replace   # kasa yeni anahtara geçer
$env:ARCHGUARD_PREVIOUS_ISSUER_KEY = "<eski>"
python policy.py store lab-local/policy-store bind acme platform --replace
python review.py feedback bind --store lab-local/feedback.jsonl acme platform --replace
```

Kasa yeni anahtara ancak dizin o anahtarla imzalanmışsa geçer; böylece kimse dışarıda kalmaz. Geçtiği anda eski anahtarla imzalanmış bütün oturumlar reddedilir, bu yüzden kullanıcılara yeni oturum verilmelidir. Bağlanmış politika deposu ve geri bildirim kaydı yalnızca eski anahtarın sahibi tarafından taşınabilir.

<a id="retention"></a>

## 12.1.4 · Saklama ve silme

ArchGuard'ın bıraktığı her dosya türünün bir sorumlusu ve bir saklama süresi vardır. Kurallar [retention.json](retention.json) dosyasındadır. Kurallar yukarıdan aşağıya denenir; bir dosyaya ilk uyan kural uygulanır.

| Tür | Sorumlu | Süre |
|---|---|---|
| Şifreli kasa | admin | Kasa içi süreler: önbellek 1, rapor 30, denetim 90 gün (`purge`) |
| Kenara alınan eski kasa kopyaları | admin | 7 gün (tercihen `retire-key`) |
| Kullanıcı dizinleri, politika geçmişi, geri bildirim, silme kaydı, yedekler | admin / auditor | Süresiz; denetim kanıtıdır |
| Test tarayıcısı profilleri (çerez içerebilir) ve aktarım kopyaları | operator | 1 gün |
| Temiz kurulum, devir ve paket doğrulama klasörleri (sistemin geçici klasörü) | operator | 2 gün |
| Yama ve geçiş önizlemeleri (kaynak kod içerir), günlükler, önizleme görüntüleri | operator | 14 gün |
| Düz HTML ve JSON raporlar | operator | 30 gün |
| Sürüm paketleri | admin | 90 gün |
| CI çıktıları (Bitbucket artifact) | operator | Harici: Bitbucket kendi süresiyle siler |

Temizlik iki adımlıdır:

```powershell
python retention.py plan                                   # listeyi çıkarır, hiçbir şey silmez
python retention.py apply --plan lab-local/retention-plan.json
```

- **`plan`:** Silinecek her dosyayı türü, sorumlusu, yaşı ve boyutuyla `lab-local/retention-plan.json` dosyasına yazar. Hiçbir kurala uymayan dosyaları ayrıca listeler. Bu dosyalar silinmez; önce onlar için bir kural eklenmelidir.
- **`apply`:** Yalnızca son 24 saatte çıkarılmış bir planı kabul eder. Yalnızca plandaki dosyaları siler, ve yalnızca plandan sonra boyutu ya da değiştirilme zamanı değişmemişse. Değişmiş, kilitli ya da `lab-local` ve geçici `archguard-*` klasörleri dışında kalan her şey atlanır ve nedeniyle raporlanır. Boşalan klasörler kaldırılır. Her çalıştırma `lab-local/retention-log.jsonl` dosyasına bir satır ekler.

<a id="isolation"></a>

## 12.1.5 · Yalıtım denetimi

```powershell
python tools/isolation_check.py        # sonuç: lab-local/isolation.json
```

Denetim üç kasa kurar: `acme/alpha`, `acme/beta` ve `globex/alpha`. Sonuncusunun kuruluş adı aynıdır, ama müşterisi farklıdır. Üç kasada da aynı üç depo vardır. Denetim, imzalı oturumlarla şunları sınar:

- **Yanlış kuruluş:** Bir kuruluşun oturumu ne kardeş kuruluşu ne de aynı adlı kuruluşu açar.
- **Aynı rapor kimliği:** İki kasada aynı kimlikli rapor varsa her kasa kendi raporunu döndürür.
- **Erişimi kaldırılan kullanıcı:** Sonraki isteği reddedilir; öbür kuruluşlar etkilenmez.
- **Anahtar değişimi:** Bir kasanın anahtarı değiştirildiğinde eski anahtar o kasada reddedilir; diğer kasalar etkilenmez.
- **Silinen rapor:** Aynı adlı rapor diğer kasada durur. Yedekten geri yüklenen rapor tekrar okunur.
- **Eski yedek:** Anahtar değişiminden önce alınmış bir yedek yalnızca eski anahtarla açılır (bilinen sınır I3).

Son olarak, depoların kaynak koduna yerleştirilen rastgele bir işaret aranır. Bütün kasa anahtarları, yayıncı anahtarı ve oturum değerleri de aranır. Arama, çalışmanın ürettiği her dosyada (veritabanının ham baytları dahil), her komut çıktısında ve çözülmüş denetim kayıtlarında yapılır. Hiçbiri bulunmamalıdır. Bir testte bu aramaya bilerek bir sızıntı eklenir ve aramanın onu yakaladığı doğrulanır.

<a id="health"></a>

## 11.3 · Sistem sağlığı

Bellek örneklemesi için `python tools/project.py perf` çalıştırın. Kasa kurulumundan sonra aşağıdaki komutlar yetkili kuruluşun son 24 saatteki en yeni 100 ölçümlü taramasını özetler. Çıktı anlıktır. Yenilemek için komutu tekrar çalıştırın.

```powershell
python archguard.py secure acme platform health
cmd /c "python archguard.py secure acme platform panel > lab-local/acme-platform.html"
```

Tarama ölçümleri şifreli denetim olayında 90 gün tutulur. Dışarı aktarılan HTML ve JSON düz metindir. Erişimini işletim sistemi izinleriyle sınırlayın. Raporda kaynak, kullanıcı, rapor kimliği ve hata metni yoktur. Yetkisiz denemeler tarama sayısına eklenmez. Kasa açılmadan veya işlem kaydedilmeden sonlanan işler görünmez.

P95 tamamlanan sürelerin küçükten büyüğe sıralanıp yüzde 95 konumunun yukarı yuvarlanmasıyla seçilir. Süre ve ana süreç CPU zamanı tarama işlemini kapsar. RSS yaklaşık 100 ms arayla ana süreç ve alt süreçlerden örneklenir. Kısa zirveler atlanabilir. Önbellek oranı kalıcı isabetlerin isabet ve kaçırma toplamına bölümüdür.

Panel oluşturulurken son işlem hatası, en az üç tarama varsa son beş içinde iki hata, son taramada en az 1 GiB RSS ve yavaşlama denetlenir. Yavaşlama için son tamamlanmış taramanın en az bir saniye sürmesi ve önceki 3–10 tamamlanmış taramanın ortancasının en az iki katına ulaşması gerekir. Arka plan görevi veya dış bildirim yoktur.

Kota görünümü yalnızca kuruluş klasöründeki isteğe bağlı `automation.json` dosyasının `requestLimit` alanı ve `automation-state.json` dosyasının `requests` alanını kullanır. Bu dosyalar otomatik eşitlenmez. Sayaç dosyasının değişiklik zamanı esas alınır. Eksik, geçersiz, ileri tarihli veya 24 saatten eski sayaç bilinmiyor görünür. %70 uyarıdır. Sonraki istek %75’e ulaşacaksa yerel koruma durumu kapalı gösterilir. Panel istek ayırmaz, gerçek Atlassian kullanımını sorgulamaz ve otomasyon ayarlarını değiştirmez.

<a id="recovery"></a>

## 11.4 · Yerel tarama kurtarma

`secure scan` tarama yetkisini kontrol eder ve başlangıç bilgisini ilgili kuruluşun kasasına şifreli yazar. Tarama, rapor ve önbellek aynı SQLite işlemi içinde tamamlanır. Süreç aniden sonlanırsa kısmi yazılar geri alınır. Başlangıç kaydı 24 saat geçerlidir. Sonraki yetkili `scan` çağrısı güncel Git referanslarını, kataloğu ve politikayı yeniden okur. Önceki sürümün aynısını taramak için manifestte sabit commit kimlikleri kullanın. Arka planda iş başlatılmaz. Aynı kuruluşta bir seferde tek tarama çalıştırın.

| Olay | Davranış |
|---|---|
| Geçici bağlantı, kesilme, kaynak bekleme veya zaman aşımı hatası | Denemenin yazıları geri alınır. 150 ve 450 ms beklemeyle toplam en fazla üç deneme yapılır. |
| Üst üste üç taramada geçici hatalar tüm denemeleri tüketir | Kuruluşun taramaları 60 saniye durur. CLI 3 kodunu döndürür. Sağlık ve geçmiş okumaları açık kalır. |
| Bekleme süresi doldu | Sonraki yetkili tarama tek deneme yapar. Tekrar geçici hata alırsa bekleme yenilenir. |
| Hatalı yapılandırma, yetki sorunu, geçersiz kaynak | Otomatik tekrar yapılmaz. Erişimi veya girdiyi kontrol edin. |
| Şifreli önbellek kaydı doğrulanamadı | Yalnızca ilgili sonuç kaynaklardan yeniden üretilir. Rapor, denetim ve anahtar doğrulama hataları atlanmaz. |

Git, Go ve Node alt süreçlerinde güvenli tarama başına her komutun süresi 120 saniyeyle sınırlıdır. Java analiz aracının mevcut zaman aşımı korunur. Toplam tarama süresi ayrıca sınırlanmaz. Yeniden denemeler dış API çağrıları, Jira yazıları, kasa açılışı ve SQLite kilit hatalarını kapsamaz.

`health` çıktısında `recovery.circuit` alanı normal durumda `closed`, beklerken `open`, tek deneme aşamasında `half-open` değerini alır. `rows` dizisinde her taramanın yeniden deneme sayısı, yenilenen kayıt sayısı, kesinti sonrası başlatılma ve tek deneme bilgisi bulunur. Bekletilen çağrılar denetim günlüğünde `paused` olarak kaydedilir. Geçmişteki hata uyarıları devre normale döndükten sonra da son beş taramaya göre görünebilir.

`python tools/recovery_demo.py` ayrı bir geçici alt süreci yarıda sonlandırır. Bir örnek önbellek kaydını bozar ve kontrollü zaman aşımları oluşturur. 60 saniyelik beklemeyi sanal saatle sınar. Demo kuruluşunda kota sayacı bulunmadığından kullanım bilinmiyor görünür.

## Saklama ve silme

| Veri | Okuma süresi | Yönetici işlemi |
|---|---|---|
| Tarama önbelleği | 24 saat | `clear-cache` tüm önbelleği temizler |
| Kurtarma durumu | 24 saat | Başarıda kaldırılır. Süresi dolan satırı `purge` temizler. |
| Rapor | 30 gün | `delete RAPOR_KIMLIGI` tek raporu siler |
| Denetim olayları | 90 gün | `purge` süresi geçen tüm türleri temizler |

Örneğin `python archguard.py secure acme platform purge` yalnızca bu kuruluştaki süresi geçmiş satırları kaldırır. Süre dolduğunda okuma durur. Fiziksel temizleme için yönetici komutu ayrıca çalıştırır. Otomatik zamanlayıcı yoktur. Bir rapor silindiğinde önbellek ve denetim kaydı kendi sürelerini izler. Silme, kaynak depolarını veya yedekleri kapsamaz.

Her kuruluşun ayrı SQLite dosyası ve ana anahtardan HMAC-SHA256 ile türetilen anahtarı vardır. Rapor, önbellek ve denetim içerikleri AES-256-GCM ile şifrelenir. Tür, kimlik ve son kullanım zamanı doğrulamaya dahildir. Satır türü, boyutu ve son kullanım zamanı görünür. Denetim olayları takma kimlik, Unix zamanı, eylem, rapor kimliği ve sonuç içerir. Kasa açılmadan önceki hatalar kayda girmez. Dosyayı silebilen veya eski bir yedeğe dönebilen yöneticiye karşı değiştirilemez kayıt garantisi yoktur.

Koruma yalnızca `secure` akışına aittir. Git kopyaları, yapılandırma dosyaları, analiz sırasında kullanılan geçici dosyalar, önceki HTML/JSON çıktıları ve diğer komutların önbellekleri bu kasaya taşınmaz. Canlı kimlik sağlayıcısı, anahtar rotasyonu ve bağımsız denetim arşivi henüz bağlı değildir.
