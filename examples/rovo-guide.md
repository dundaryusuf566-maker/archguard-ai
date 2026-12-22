# ArchGuard ADR ajanı

English: [docs/en/Rovo-Guide.md](../docs/en/Rovo-Guide.md)

Jira uygulamasına Confluence izni eklenmedi. GET eylemi veri yazmaz.
Bitbucket pilot sayacı Rovo tüketimini ölçmez. Canlı denemeden önce Rovo
erişimini, kredi durumunu ve geliştirme dağıtımını doğrulayın.

Jira proje sayfasındaki **ArchGuard AI → ArchGuard ADR** bölümünden
**Check Rovo access and open the agent** düğmesine basın. Bu işlem
`rovo.isEnabled()` sonucuna göre hareket eder. Erişim yoksa veya
doğrulanamıyorsa sohbet açılmaz. Erişim varsa `archguard-adr` ajanı
metin gönderilmeden açılır. Sohbetin açılması tek başına kural üretimini
doğrulamaz. Ajanın adını ve yanıtını ayrıca kontrol edin.

Kredi tahsisatı ve sohbet erişimi ayrı ayrı kontrol edilir. Bu düğme
kredileri ölçmez ve %75 sınırında otomatik durdurma sağlamaz.

1. Proje kökünde `python sync_adr.py --window` çalıştırın. **Rovo metni hazırla**
   ile ADR-017'nin numaralı bölümlerini alın. Hazır kural satırları dışarıda
   kalır. Dosyayı paylaşmadan önce hassas içerik açısından inceleyin.
2. Jira'da ajan kullanıma açıldığında **ArchGuard ADR** sohbetine kaynak
   paketinin içeriğini ve “Karardaki zorunlu alan kuralını öner” isteğini girin.
   Tek satırlık yanıtı `lab-local/draft.txt` olarak kaydedin.
3. Aşağıda v1 yerine aldığınız sürümü kullanın. İlk komut pilot dosyası
   yazmaz; taslağı değerlendirir ve sonucu özetiyle birlikte
   `lab-local/rovo-log.jsonl` dosyasına kaydeder. Çıktıda karar
   (önerilebilir / insan incelemesi / reddedildi), kanıt paragrafı, önerilen
   etki, belirsizlikler, açık `ARCHGUARD_RULE` satırıyla karşılaştırma ve iki
   kuralın örnek değişiklikteki bulguları yer alır. Yalnızca "önerilebilir"
   taslak onaylanabilir. Taslak açık kuraldan farklıysa ikinci komuta
   `--owner-approved-by "Ad Soyad"` ekleyin; karar sahibinin adı pilot
   dosyasının başlığına yazılır. Üçüncü komut pilot dosyasını dener.

```powershell
python rovo_adr.py review lab-local/rovo-v1.json lab-local/draft.txt
python rovo_adr.py review lab-local/rovo-v1.json lab-local/draft.txt --approve lab-local/pilot-v1.md
python archguard.py examples/published.json examples/proposed.json --adr lab-local/pilot-v1.md
```

Denetim yerel paketin sürümünü ve alıntıyı karşılaştırır. Kaynağın hâlâ
güncel olduğunu veya metnin doğru yorumlandığını garanti etmez. Desteklenen
kapsam ADR-017, Türkçe zorunlu alan koruma kararı ve PaymentCompleted v1 ile
sınırlıdır. Onaylı dosya varsayılan PR politikasını değiştirmez.

## Canlı denemeden önce

Rovo ile canlı deneme, yalnızca aşağıdaki bilgiler doğrulanınca ve proje
sahibi onay verince yapılır. Yeni site ya da ücretli deneme açılmaz.

```powershell
copy examples\rovo-readiness.example.json lab-local\rovo-readiness.json
python rovo_adr.py readiness
```

Komut eksik her bilgiyi listeler ve canlı aşamayı bekletir (çıkış 1).
Ajan olmadan da akış sınanabilir: `python rovo_adr.py evaluate` açık,
belirsiz, çelişkili ve talimat içeren 10 örnek taslağı değerlendirir.
`python adr.py sources` hangi kural kaynağının kullanıldığını ve son
eşitlemenin başarılı olup olmadığını gösterir.
