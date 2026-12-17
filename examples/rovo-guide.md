# ArchGuard ADR ajanı

Jira uygulamasına Confluence izni eklenmedi. GET eylemi veri yazmaz.
Bitbucket pilot sayacı Rovo tüketimini ölçmez. Canlı denemeden önce Rovo
erişimini, kredi durumunu ve geliştirme dağıtımını doğrulayın.

Jira proje sayfasındaki **ArchGuard AI → ArchGuard ADR** bölümünden
**Rovo erişimini kontrol et ve ajanı aç** düğmesine basın. Bu işlem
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
3. Aşağıda v1 yerine aldığınız sürümü kullanın. İlk komut dosya yazmaz.
   Bağlamı ve istisnaları kararla karşılaştırın. Yalnızca uygun bulursanız
   ikinci komutla yeni bir pilot dosyası oluşturup üçüncü komutla deneyin.

```powershell
python rovo_adr.py review lab-local/rovo-v1.json lab-local/draft.txt
python rovo_adr.py review lab-local/rovo-v1.json lab-local/draft.txt --approve lab-local/pilot-v1.md
python archguard.py examples/published.json examples/proposed.json --adr lab-local/pilot-v1.md
```

Denetim yerel paketin sürümünü ve alıntıyı karşılaştırır. Kaynağın hâlâ
güncel olduğunu veya metnin doğru yorumlandığını garanti etmez. Desteklenen
kapsam ADR-017, Türkçe zorunlu alan koruma kararı ve PaymentCompleted v1 ile
sınırlıdır. Onaylı dosya varsayılan PR politikasını değiştirmez.
