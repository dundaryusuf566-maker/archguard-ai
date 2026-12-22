# Demo · Bir PR'ın hikâyesi

Beş dakikalık gösterim için. Bütün adımlar yerel örneklerle ve ağ erişimi olmadan çalışır.

**1. Değişiklik.** Ödemeler ekibinden bir geliştirici, `PaymentCompleted v1` olayından `currency` alanını kaldıran bir PR açar. Kod derlenir, ekibin kendi testleri geçer.

```powershell
python archguard.py examples/published.json examples/proposed.json --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/demo.json
```

**2. ArchGuard ne diyor.** Sonuç başarısız: ADR-017 §3'e göre yayımlanmış bir sürümün zorunlu alanı aynı sürümde kaldırılamaz. `billing` servisi `currency` alanını doğrudan okuyor (`examples/consumers/billing/invoice-handler.ts:4`). Zincirleme olarak `invoice`, `reporting`, `ledger` ve `notifications` etkilenebilir.

**3. Kime haber verilir.** Öncelik sırası yakınlık ve kritikliğe göre: önce Billing (billing doğrudan, kritik), sonra Accounting, Data ve Communications. Sahibi katalogda olmayan bir servis hiçbir ekibe gönderilmez, incelenecekler listesine düşer.

**4. Ne önerilir.** Alanı geri ekle ya da `v2` olarak yeni sürüm yayımla. Düzeltme önizlemesi ve kanıt satırları inceleme sayfasında: `python tools/project.py demo`.

**5. Neyi yapmaz.** Bu gösterimde hiçbir şey gönderilmez. GitHub'da aynı sonuç PR yorumu ve kod tarama uyarısı olur; bu akış 22 Aralık 2026'da canlı denendi (aşağıda). Bitbucket'ta aynı sonuç Code Insights raporu olur, Jira'da ekip başına tek bir taslak kart; ikisi de ayrı onay ister ve 0.13.0-rc.1'de canlı olarak yeniden denenmedi.

## İngilizce, gerçek bir Git deposunda (Tur 7)

`archguard demo --storefront`, `lab-local/storefront` altında bir Git deposu kurar: AsyncAPI 3 ile tanımlanan tek bir Kafka konusunda dört dilde (Go, Python, TypeScript, Kotlin) dört servis ve bir PR. `archguard scan --base main` üç bulguyla başarısız olur; her biri alanı okuyan satırı ve haber verilecek takımı gösterir: `totalAmount` sayı → metin (`billing`, `loyalty`), `TRY`'siz `currency` (`billing`), isteğe bağlı `shippingAddress.postalCode` (`shipping`). Veri ve bütün metinler İngilizce; bkz. [examples/storefront](../examples/storefront/README.md). Tanıtım videosu bu hikâyeyi izler.

## GitHub'da canlı deneme (22 Aralık 2026)

[PR #1](https://github.com/dundaryusuf566-maker/archguard-ai/pull/1) mağaza demosunu GitHub Actions'ta çalıştırdı. Bozucu commit'te denetim başarısız oldu, tek bir yorum üç bulguyu okuyan satırlarla yazdı ve kod taramasında üç uyarı açıldı. Aynı çalıştırmanın tekrarı ikinci yorum yazmadı. Düzeltme commit'inde denetim geçti, aynı yorum "Resolved" oldu ve üç uyarı kapandı. Tek depoda, aynı depodan açılan tek PR'dır; çatal (fork) PR'ı, GitLab, Bitbucket, Jira ve Rovo canlı denenmedi.

Pilotun beş senaryosu (`python pilot.py run`) aynı hikâyeyi temiz PR, katman ihlali, eksik ekip ve hizmet kesintisiyle tamamlar.
