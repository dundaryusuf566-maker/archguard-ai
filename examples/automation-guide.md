# Aşama 8.7 · Yerel PR simülasyonu

English: [docs/en/Automation-Guide.md](../docs/en/Automation-Guide.md)

Canlı gönderim kapalı. Aşağıdaki testler geçici bir Git deposu oluşturur.
Go, TypeScript ve Python analizleri gerçek dosyalar üzerinde çalışır.
Bitbucket rapor servisi, Forge yorum istemcisi ve Jira yanıtları simüle edilir.
Testler ödeme, API belirteci veya çalışan bir Jira sitesi gerektirmez.

Proje kökünde TypeScript bağımlılıkları ve güncel Go analiz aracı hazırken
PowerShell üzerinden çalıştırın.

```powershell
python -m unittest discover -q
$env:ARCHGUARD_LOCAL_DEMO='1'
node --test test_automation.cjs jira-graph/test/*.test.cjs forge/test/review.test.cjs
Remove-Item Env:ARCHGUARD_LOCAL_DEMO
```

Sonuçlar Git dışında kalan `lab-local/automation-demo.json` dosyasına yazılır.
Dosyadaki kayıt numaraları ve takım kimlikleri sentetiktir. `writes` alanı
simüle edilmiş Jira işlemlerini, `externalWrites` gerçek dış yazmaları gösterir.

## Senaryo

1. Başlangıç sürümünde zorunlu olan currency alanı önerilen commit'te kaldırılır.
   Analiz çalışma klasöründeki kaydedilmemiş değişiklikleri kullanmaz.
2. Code Insights raporuna hedef ve kaynak commit kimlikleri eklenir.
   Yerel çalışan ayrı politikayla ve özel takım kataloğuyla analizi tekrarlar.
3. Önizlemede dört takım bulunur. Güncelliğini kaybetmiş PR işlemi durdurur.
   Simülasyonda güncel derleme dört uyarı ve bir PR yorumu oluşturur.
4. Aynı derleme tekrarlandığında yeni yazma yapılmaz. Uyumlu commit
   geldiğinde aynı yorum ve dört uyarı güncellenir. Eski bir sonuç atlanır.
5. Yanıtı kaybolan yazma işlemi ayrıca sınanır. Durum belirsizse yeni yazma
   başlamaz. Gerçek bir kesintide uygulamayı yeniden başlatmadan önce Jira
   kayıtlarıyla yerel işlem günlüğü karşılaştırılmalıdır.

## Canlı kullanımdan önceki sınırlar

`automation.cjs` güvenilen ayrı bir çalışma ortamı için hazırlanmıştır.
PR kodundan veya PR'ın değiştirebildiği bir pipeline adımından çalıştırmayın.
Çevrimdışı test yerine bu dosyayı doğrudan çalıştırmak ağ yapılandırması ister.
Canlı yapılandırma, kimlik bilgileri ve zamanlanmış görev oluşturulmadı.
Yazma hem yapılandırmadaki enableWrites hem de --apply seçimini gerektirir.
Takımlar önceden onaylanmış kimlik listesinden doğrulanır. Bu çalışan canlı
Teamwork Graph üyeliği sorgulamaz.

Yerel sayaç HTTP isteklerini ve her Git fetch işlemini birer birim sayar.
Bir sonraki birim yerel limitin %75'ine ulaşacaksa istekten önce durur.
Sayaç kendiliğinden sıfırlanmaz. Atlassian'ın gerçek fatura, Rovo kredisi,
Forge tüketimi veya Bitbucket derleme dakikalarını ölçmez.

Mevcut Forge bildirim filtresi 5–9 numaralı pilot derlemelerle sınırlıdır.
Test yorum işlevini doğrudan çağırır. Gerçek olay teslimi, hesap izinleri,
yeni PR'ların canlı algılanması ve farklı makinelerin eşzamanlı yazması
bu simülasyonda doğrulanmaz.
