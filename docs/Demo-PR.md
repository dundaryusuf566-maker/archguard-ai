# Demo · Bir PR'ın hikâyesi

Beş dakikalık gösterim için. Bütün adımlar yerel örneklerle ve ağ erişimi olmadan çalışır.

**1. Değişiklik.** Ödemeler ekibinden bir geliştirici, `PaymentCompleted v1` olayından `currency` alanını kaldıran bir PR açar. Kod derlenir, ekibin kendi testleri geçer.

```powershell
python archguard.py examples/published.json examples/proposed.json --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/demo.json
```

**2. ArchGuard ne diyor.** Sonuç başarısız: ADR-017 §3'e göre yayımlanmış bir sürümün zorunlu alanı aynı sürümde kaldırılamaz. `billing` servisi `currency` alanını doğrudan okuyor (`examples/consumers/billing/invoice-handler.ts:4`). Zincirleme olarak `invoice`, `reporting`, `ledger` ve `notifications` etkilenebilir.

**3. Kime haber verilir.** Öncelik sırası yakınlık ve kritikliğe göre: önce Faturalama (billing doğrudan, kritik), sonra Muhasebe, Veri ve İletişim. Sahibi katalogda olmayan bir servis hiçbir ekibe gönderilmez, incelenecekler listesine düşer.

**4. Ne önerilir.** Alanı geri ekle ya da `v2` olarak yeni sürüm yayımla. Düzeltme önizlemesi ve kanıt satırları inceleme sayfasında: `python tools/project.py demo`.

**5. Neyi yapmaz.** Bu gösterimde hiçbir şey gönderilmez. Bitbucket'ta aynı sonuç Code Insights raporu olur, Jira'da ekip başına tek bir taslak kart; ikisi de ayrı onay ister ve 0.13.0-rc.1'de canlı olarak yeniden denenmedi.

Pilotun beş senaryosu (`python pilot.py run`) aynı hikâyeyi temiz PR, katman ihlali, eksik ekip ve hizmet kesintisiyle tamamlar.
