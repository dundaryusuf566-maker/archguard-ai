# ArchGuard AI · Jira proje ekipleri

English: [README.md](README.md)

Bu ayrı Forge uygulaması, Bitbucket pilotunun izinlerini değiştirmeden
Jira proje sayfasında bir ArchGuard raporunu incelemek içindir.
Uygulama `ArchGuard AI Graph` olarak kayıtlıdır. Manifestteki kimlik Jira
geliştirme uygulamasına aittir.

## Yerel kontrol

Bu dizinde `npm ci`, `npm test` ve `npm run build` çalıştırın.
Derlenen `static/app.js` dosyası Git'e dahil edilmez. Forge Bridge,
Jira içinde çalışır. Bir tarayıcıda doğrudan `static/index.html` açmak
Graph bağlantısı sağlamaz.

## Test sitesinde doğrulama

1. Kayıtlı uygulamada değişiklikleri `forge lint` ile doğrulayın.
   Bitbucket uygulamasının kimliğini kullanmayın.
2. Yalnızca onaylanmış Jira test sitesinde geliştirme ortamını kullanın.
   Kuruluş yöneticisinin `read:graph:project:jira` ve
   `read:graph:team:atlassian` kapsamlarını incelemesi gerekir.
3. Jira projesinde katkıda bulunan takımları bağlayın. Teams profilindeki
   takım kimliğini kullanın. Katalog sahibini kurum içinde ayrıca doğrulayın.
4. [Servis kataloğunda](../examples/services.json) ilgili servisin `team` ve
   `criticality` alanlarının yanına isteğe bağlı `teamAri` ekleyin.
   Değer, listedeki tam `ari:cloud:identity::team/<uuid>` kimliğidir.
   Aynı adlı ekipler isim üzerinden birleştirilmez. Örnek katalogda gerçek
   ekip kimlikleri bulunmaz.
5. [Analizi](../examples/ownership.md) yeni katalog ile yeniden çalıştırın.
   JSON raporunu Jira sayfasında seçin veya yapıştırın ve **Verify the catalog
   teams** düğmesine basın. Katalog kimliği görülebilen bir
   ekip kimliği ile eşleştiğinde **Linked to the project** görünür. Bu, servis
   sahipliğinin bağımsız teyidi değildir. Eşleşme bulunmaması da ekibin
   var olmadığı anlamına gelmez.

## Veri sınırı

Servisler, dosya yolları ve etki zincirleri rapordan gelir. Rapor tarayıcıda
kalır. Katalog kontrolünde her benzersiz takım kimliği için bir
`spacesByAtlassianTeam` sorgusu çalışır. En fazla beş takım ve takım başına
25 alan denetlenir. Açık projenin tam kimliği aranır. İsteğe bağlı
`atlassianTeamsBySpace` sorgusu proje kimliği ve sayfalama imlecini gönderir
(en fazla beş sayfa). Bu sorgu test sitesinde teamsV2 403 hatası verdi.
Katalog kontrolü ekip dizininin okunmasını gerektirmez. Yarım kalan
sonuçlar kullanılmaz. Uygulama Graph'a servis veya bağımlılık yazmaz.
Katalog kontrolü Jira kaydı oluşturmaz ve ekip verisini Bitbucket'a aktarmaz.

## Jira etki uyarıları

Yerel raporlar uyarı önizlemesi içerir. Pilot PR için yalnızca güvenilir
Bitbucket derlemesinden indirilen JSON dosyasını kullanın. Kaynak commit'i
PR ile karşılaştırın. Ekip kimliklerini herkese açık kataloğa yazmadan
eklemek için proje kökünde şu komutu çalıştırın.

```powershell
python prepare_alerts.py archguard.json lab-local/services.json lab-local/jira-report.json
```

Her takımın en yüksek servis puanı önceliği belirler. Pilot eşikleri
80 ve üzeri P1, 50–79 P2, diğerleri P3 olarak seçildi. Mimari ihlallerde
bağımlılığı kuran servis doğrudan etkilenmiş sayılır. Kimliksiz takımlar
önizlemede kalır. Puan başlık ve etikette yer alır. Jira öncelik alanını
ve iş akışı durumunu değiştirmez.

Yazma özelliği Jira okuma ve yazma kapsamları verilmiş kurulumu gerektirir.
KAN projesinde raporu açın ve Jira değişikliklerini önizleyin. Ekip kimlikleri
proje bağlantısıyla doğrulanır. Seçilen raporun takım, servis ve kanıt özeti
onayla Jira'ya gönderilir. Uyarı kullanıcı hesabının izinleriyle oluşturulur.
Tüm işlemler için ortak onay alınır. Yeni veya değiştirilmiş PR'lar rapor
yüklenmeden otomatik gönderim başlatmaz.

Eşleştirme pilot deposu, PR numarası ve takım kimliğine dayanır. Eski analiz
reddedilir, aynı analiz tekrar uygulanmaz. Tamamen geçen analiz önceki
uyarıların başlık ve etiketini günceller. Kısmi iyileşme eski uyarıları
kapatmaz. ArchGuard başlık, açıklama ve kendi etiketlerini yönetir. Ekip
notları için yorumları kullanın. Aynı PR'ı eşzamanlı birden çok sekmeden
göndermeyin. Jira arama indeksindeki gecikme ve bağımsız oturumlar arasında
atomik tekillik garantisi yoktur. Kesinti halinde kayıtları kontrol edip
önizlemeyi yenileyin.

### Geliştirme doğrulaması

15 Aralık 2026 tarihinde 3.0.0 geliştirme sürümünde KAN-1 üzerinde
Billing örneği doğrulandı. İlk örnek rapor bir kayıt oluşturdu. Aynı rapor
ikinci kez önizlendiğinde işlem önerilmedi. İkinci analiz başlığa
“Çözüldü” (yeni sürümde “Resolved”) ve etiketlere `ag-resolved` ekledi. İş akışı durumu değişmedi.
Deneme etiketi `ag-pilot-demo-86` gerçek PR etiketlerinden ayrıdır.
Bu test gerçek Bitbucket tetikleyicisini veya eşzamanlı gönderimi kapsamaz.

## 12.3 · Katalog, etki taslağı ve tekrarlanan kayıt

**Katalog.** Her serviste benzersiz `id`, `repository`, `team` ve `criticality` bulunur. Henüz sahibi olmayan servis `"team": null` ile yazılır. Sahipsiz servis incelenecekler listesine girer ve hiçbir ekibe uyarı gönderilmez. Gerçek ekip kimlikleri paylaşılan kataloğa yazılmaz. Bu kimlikler yerel bir dosyada tutulur:

```powershell
# lab-local/team-ids.json → {"services": {"billing": "ari:cloud:identity::team/<uuid>"}}
python catalog.py check --team-ids lab-local/team-ids.json
python prepare_alerts.py archguard.json examples/services.json lab-local/jira-report.json --team-ids lab-local/team-ids.json
```

`catalog.py check`, paylaşılan örnek katalogda bir ekip kimliği bulursa hata verir. Aynı adı taşıyan iki ekip kimlikleriyle ayrı tutulur ve isimden birleştirilmez.

**Graph.** Proje ve takım sorgularında sayfalar sırayla izlenir. Tekrar eden imleç, sayfa sınırı ve izin hatası (`teamsV2 403`) açık bir hatayla durur. Eksik bir yanıt sahipliği doğrulanmış saymaz. Uygulama Graph'a hiçbir şey yazmaz. Kodda `mutation` bulunmadığı testle denetlenir, ve hiçbir akış ilişkilerin Graph'ta var olduğunu varsaymaz.

**Etki taslağı.** `python impact_draft.py archguard.json --team-ids lab-local/team-ids.json` her ekip için tek bir taslak üretir. Taslaktaki her servis, kanıtına göre üç sınıftan birine girer:
- **doğrudan:** Servisin kodu değişen alanı okuyor ya da yasaklı bağımlılığı kendisi kuruyor.
- **zincirleme:** Servise olaylar üzerinden ulaşılıyor ve zincirin her halkası kodda bulundu.
- **varsayımsal:** Zincirin bir halkasının kod kanıtı yok. Bu sınıf yalnızca listelenir, ekibe gönderilmez.

Aynı döngü farklı servislerden başlayarak bulunduysa tek kez sayılır. Her kalem kuralı, nedeni, yolu, kanıtı ve önerilen sonraki adımı içerir. Taslak yalnızca ekip kimliği bağlı ve kanıtlı etkisi olan ekipler için "gönderilebilir" olur.

**Tekrarlanan kayıt.** Her Jira kaydı depo, PR ve ekipten türetilen kararlı bir etiket taşır: `ag-rec-<PR>-<ekip>`. Aynı PR'ı yazan çalışanlar ortak bir kayıt defterini paylaşır. Bu defter üç işe yarar:
- Aynı anda yalnızca bir çalışan yazar.
- Oluşturulan kayıt kimlikleri saklanır. Böylece gecikmiş arama dizini bir kaydı gizleyemez.
- Yanıtı gelmeyen bir oluşturma isteği unutulmaz. Kayıt, kararlı etiketiyle bulunana kadar yeniden oluşturulmaz.

Otomasyon tek kilit dosyasıyla çalışır. Yarım kalan oluşturmayı, bir sonraki çalıştırmada aynı PR için uzlaştırır. Başka bir PR, bir kişi kontrol edene kadar bekler.

**Onaylar.** Kart oluşturmak, projenin bildirim şemasına göre bildirim gönderir; bu yüzden ayrı bir onay gerekir (`create` ve `notify`). Kart güncellemek (`update`) de ayrı bir onaydır. Otomasyonda bu onaylar `automation.json` içindeki `approvals` alanından okunur. Jira sayfasında, önizlenen listeden sonra uygulama düğmesine basmak onay sayılır. İstemcide iş akışı geçişi yapan bir çağrı yoktur.

`node jira-graph/test/kan-rehearsal.cjs` 15 Aralık'taki Billing denemesini yerelde tekrarlar ve sonucu `lab-local/kan-rehearsal.json` dosyasına yazar. Prova şu adımlardan geçer: onaysız gönderim reddedilir, kart oluşturulur, aynı rapor işlem üretmez, düzeltilmiş analiz kartı "Resolved" yapar ve `ag-resolved` etiketini ekler. Bu süreçte iş akışı durumu değişmez, geçiş çağrısı yapılmaz ve hiçbir şey gönderilmez.

Atlassian belgeleri [hazır sorgular](https://developer.atlassian.com/platform/teamwork-graph/curated-queries/),
[izinler](https://developer.atlassian.com/platform/teamwork-graph/scopes/) ve
[kurulum kısıtları](https://developer.atlassian.com/platform/teamwork-graph/limitations-and-considerations/)
hakkında ayrıntı verir.
