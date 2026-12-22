# ArchGuard AI · Destek kılavuzu

Sürüm `0.13.0-rc.1` · 20 Aralık 2026

Bu kılavuz kurulumu, verinin nereye gittiğini, erişimin nasıl kaldırıldığını, kayıtların nasıl silindiğini ve sık görülen hataları tek yerde toplar. Ayrıntılar bağlantılı belgelerde.

## İletişim ve sorumluluk

| Konu | Sorumlu |
|---|---|
| Ürün, sürüm kararı ve yayın onayları | Proje sahibi · Yusuf Dundar |
| Kasa anahtarları, kullanıcı dizini, katalog ve kotalar | Yönetici rolündeki kişi (pilotta proje sahibi) |
| Taramalar, kuyruk ve olaylara ilk müdahale | Operatör rolündeki kişi (pilotta proje sahibi) |
| Kayıtların okunması ve denetim | Denetçi rolündeki kişi (henüz atanmadı) |

Bir hata bildirirken şunları ekleyin: `python tools/project.py doctor` çıktısı, `lab-local/check.json`, varsa hata veren komutun son satırları. Rapor, kasa veya `lab-local/` içeriğini paylaşmayın; müşteri kodu ve bulgular içerebilir.

## Kurulum

Gereksinimler ve ayrıntılar: [README · İlk çalıştırma](../README.tr.md#ilk-çalıştırma) ve [tam kurulum](../examples/readiness.md).

```powershell
python tools/project.py setup
python tools/project.py security
python tools/project.py doctor
python tools/project.py check --strict
```

Sürüm paketinden kurulum için paket önce doğrulanır, sonra temiz klasörde kurulur:

```powershell
python tools/release.py verify-package lab-local/release/ArchGuard-AI-0.13.0-rc.1.zip
python tools/release.py clean-check --package lab-local/release/ArchGuard-AI-0.13.0-rc.1.zip
```

Önceki sürüme dönüş yeniden kurulum gerektirmez: her sürüm `releases/<sürüm>-<commit>/` altında ayrı durur, etkin sürümü `current.json` gösterir. `python tools/release.py handover` bu dönüşü prova eder.

## Veri akışı

| Veri | Nerede durur | Dışarı çıkar mı |
|---|---|---|
| Taranan kaynak kod | Müşterinin deposu | Hayır. Yalnızca yerel okunur; analiz kodu ağa bağlanmaz (devir ve pilot provalarında ağ engeliyle sınandı). |
| Analiz raporları, önbellek, denetim kaydı | `lab-local/private/<müşteri>/<kuruluş>/vault.sqlite` (şifreli) | Hayır. |
| PR özeti | Bitbucket Code Insights | Yalnızca hat içinde ve `ARCHGUARD_PUBLISH_REPORT` açıksa. Rapor özeti ve satırları; kaynak kod gönderilmez. |
| Ekip uyarıları | Jira kartı | Yalnızca önizleme ve açık onaydan sonra; sürekli yazma kapalı. |
| Karar metni | Confluence ADR sayfası okunur | Rovo'ya yalnızca numaralı bölüm metni gider; kod ve hazır kural satırı gitmez. |
| Kota ve hazırlık bilgisi | `lab-local/quota.json`, `rovo-readiness.json` | Hayır; kişinin elle girdiği değerlerdir. |

Saklama süreleri ve sorumluları: `examples/retention.json`; özet [güvenlik kılavuzunda](../examples/security.md). Bütün ağ bağlantılarının ve kişisel veri içerebilecek çıktıların listesi: [Veri işleme](Veri-Isleme.md).

## Erişimi kaldırma

```powershell
python identity.py user revoke acme platform ayse                  # kullanıcının açık oturumları da kapanır
python identity.py session revoke acme platform OTURUM_KIMLIGI     # tek oturum
python identity.py show acme platform
```

Kaldırılan kullanıcının bir sonraki isteği reddedilir ve denetim kaydına "revoked-user" nedeniyle yazılır (`python tools/security_demo.py` bunu sınar). Anahtar şüphesinde: `python archguard.py secure acme platform rekey` ve ardından `retire-key` ([anahtar değişimi](../examples/security.md)).

## Kayıt silme

- Kasa içindeki kayıtlar kendi sürelerinde dolar (önbellek 1, rapor 30, denetim 90 gün). Dolanları silmek: `python archguard.py secure acme platform purge`.
- Kasa dışındaki yerel dosyalar: `python retention.py plan` silinecekleri listeler, hiçbir şey silmez. Listeyi inceledikten sonra `python retention.py apply --plan lab-local/retention-plan.json`. Denetim kayıtları, pilot kanıtı, kuyruk ve elle girilen ayarlar hiçbir zaman otomatik silinmez.
- Bir müşterinin bütün verisi: önce yukarıdaki erişimleri kaldırın, sonra `lab-local/private/<müşteri>/` klasörünü silin. SSD ve yedeklerde silinen içerik bir süre kalabilir (bilinen sınır I3).

## Hata giderme

| Belirti | Ne yapılır |
|---|---|
| `doctor` eksik araç diyor | Önerdiği kurulum komutunu çalıştırın (ör. `python tools/project.py api`, `rust`, `csharp`). |
| Katı testte "ATLANDI (başarısız sayıldı)" | Atlanma nedeni eksik bir araçtır; `doctor` ile kurun. |
| "Politika deposu başka bir işlem tarafından kullanılıyor" | Başka işlem yoksa `.lock` dosyasını silin (bilinen sınır P2). |
| "Bu anahtar kasayı açmıyor" | Yanlış `ARCHGUARD_VAULT_KEY`. Mesaj kasanın beklediği anahtar sürümünü yazar. |
| Panelde alarm | [Olay kılavuzu](Olay-Kilavuzu.md) her alarmın sonraki adımını verir. |
| Kuyrukta `needs-reconcile` | Dış yazmanın yapılıp yapılmadığını kontrol edip `python ops_queue.py reconcile` ile kaydedin. |
| Canlı iş başlamıyor, "kota bilinmiyor" | `python quota.py status` hangi kaynağın eksik olduğunu yazar. |
| ADR "son eşitleme başarısız" | `python adr.py sources` kaynakları gösterir; bağlantı düzelince `python sync_adr.py` yeniden eşitler. |

## Ekran görüntüleri

Belgelerde ve demolarda yalnızca `examples/` altındaki sentetik servisler (payments, billing, invoice, ledger, reporting, notifications) kullanılır. Müşteri kodu veya gerçek ekip adı içeren ekran görüntüsü paylaşılmaz.
