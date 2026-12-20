# ArchGuard AI · Olay kılavuzu

Son güncelleme: 20 Aralık 2026 · 13.0

Bu kılavuz, pilot sırasında en olası dört arızada ne yapılacağını anlatır: ilk müdahale, sorumlu, geri dönüş ve olayın kapandığını gösteren kanıt. Her senaryo `python tools/incident_drill.py` ile geçici bir klasörde kontrollü olarak tekrarlanır; prova hiçbir şey göndermez ve gerçek kasaya dokunmaz. Sonuç `lab-local/incident-drill.json` dosyasına yazılır.

Roller 12.1.2'deki görev matrisindendir: **operatör** taramaları ve kuyruğu yönetir, **yönetici** (admin) anahtarları, kataloğu ve kotaları yönetir, **denetçi** kayıtları okur.

Genel kural: **Sonucu bilinmeyen bir dış yazma (PR yorumu, Jira kartı, bildirim) hiçbir zaman kendiliğinden tekrarlanmaz.** Önce yazmanın gerçekleşip gerçekleşmediği kontrol edilir.

## 1 · Zaman aşımı

**Belirti** · Panelde `failure`, `repeated`, `interrupted` veya `open` uyarısı. `python ops_queue.py status` çıktısında `running` durumunda kalmış ya da `needs-reconcile` bekleyen iş.

| | |
|---|---|
| İlk müdahale | Hiçbir işi elle yeniden başlatma. Süresi dolan iş, kuyruğa eklendiği commit ve politika sürümüyle kendiliğinden sıraya döner (en çok 3 deneme). Art arda 3 geçici hata devreyi 60 saniye açar; bu sürede yeni tarama başlamaz. |
| Dış yazma varsa | İş `needs-reconcile` durumuna geçer ve aynı kuruluşun sıradaki işleri bekler. Bitbucket PR'ında veya Jira'da yazmanın olup olmadığına bak, sonra: `python ops_queue.py reconcile İŞ --found --by AD` (yazma var) ya da `--not-found` (yok; iş aynı commit ile yeniden sıraya girer). |
| Sorumlu | Operatör |
| Geri dönüş | Devre bekleme süresinden sonra tek deneme yapar; başarılıysa kapanır. Kök neden ağ veya araç zaman aşımıysa düzeltilene kadar yeni iş ekleme. |
| Kapanış kanıtı | `ops_queue.py status` çıktısında `needs-reconcile` sıfır; panelde devre `closed`; ilgili PR'da tek yorum. |

## 2 · Bozuk önbellek

**Belirti** · Önbellek dosyası yarım yazılmış ya da değiştirilmiş (disk dolması, kesinti). Kasa içindeki önbellek kaydı açılamıyor (panelde onarım sayısı).

| | |
|---|---|
| İlk müdahale | Bir şey yapma gerekmez: özeti tutmayan veya açılamayan önbellek kaydı kullanılmaz, kaynak yeniden taranır ve kayıt yenilenir. Sonuç, önbellek hiç olmasaydı alınacak sonuçla aynıdır. |
| Sorumlu | Operatör |
| Geri dönüş | Sorun sürüyorsa önbellek klasörünü silmek güvenlidir; ilk tarama soğuk olur. Disk dolmuşsa önce yer aç. |
| Kapanış kanıtı | Sonraki taramada önbellek isabeti var ve sonuç değişmedi (provada iki sonucun özeti karşılaştırılır). |

## 3 · Kota belirsizliği

**Belirti** · Panelde `quota_unknown`, `quota_near` veya `quota_stop`. `python quota.py status` çıktısında "bilinmiyor" ya da "eski ölçüm".

| | |
|---|---|
| İlk müdahale | Dış işlem başlatma. Araç bunu zaten yapmaz: canlı iş, kullandığı her kaynak (yerel bütçe, Forge, derleme dakikaları, Rovo) bilinmeden, güncel olmadan ve %75 sınırının altında olmadan başlamaz. Bekleyen iş kaybolmaz, aynı commit ile sırada kalır. |
| Sorumlu | Yönetici |
| Geri dönüş | Sağlayıcının kendi sayfasından değerleri oku ve `lab-local/quota.json` dosyasına okuma zamanıyla yaz (şablon: `examples/quota.example.json`). Yerel sayaç okunamıyorsa `automation.json` ve `automation-state.json` dosyalarını onar. Bilmediğin değeri sıfır yazma; boş bırak. |
| Kapanış kanıtı | `python quota.py status --needs local,forge` çıkış kodu 0. |

## 4 · Yanlış ekip bildirimi

**Belirti** · Bir ekip, sahibi olmadığı servis için uyarı veya Jira kartı aldığını bildiriyor.

| | |
|---|---|
| İlk müdahale | Servisin sahipliğini askıya al: katalogda `"team": null` yap ve yerel ekip kimliği dosyasından (`lab-local/team-ids.json`) kaldır. Sahibi olmayan servise hiçbir bildirim gitmez; servis incelenecekler listesine düşer. Yanlış ekibe açılmış kartı sil veya taşı (Jira'da elle; araç iş akışı geçişi yapmaz). |
| Sorumlu | Yönetici (katalog), ilgili ekip liderleri (doğru sahip) |
| Geri dönüş | Doğru sahip doğrulanınca katalogu düzelt ve `python catalog.py check` çalıştır. Aynı PR için yeniden çalıştırma, kararlı kayıt kimliği (`ag-rec-<PR>-<ekip>`) sayesinde doğru ekibe tek kart açar. |
| Kapanış kanıtı | `catalog.py check` temiz; uyarı planında servis doğru ekipte; yanlış ekipte açık kart yok. |

## Alarmlar ve sonraki adım

Panelde görünebilecek her alarmın yazılı bir sonraki adımı vardır (`observability.ALERT_ACTIONS`). Yeni bir alarm eklenip eylemi yazılmazsa testler başarısız olur.

| Alarm | Sonraki adım |
|---|---|
| `quota_near` | Yeni canlı işi ertele; kalanı `quota.py status` ile izle. |
| `quota_stop` | Canlı işler durdu; pencere yenilenene kadar yalnızca yerel tarama. |
| `quota_unknown` | Dış işlem yok; sayacı onar (§3). |
| `empty` | Son 24 saatte tarama yok; hattı ve zamanlanmış görevi kontrol et. |
| `failure` | Denetim kaydındaki nedeni oku; geçici hata kendiliğinden yeniden denenir (§1). |
| `slow` | `tools/load_profile.py` ile hedeflerle karşılaştır. |
| `memory_unknown` | `python tools/project.py perf` ile ölçüm aracını kur. |
| `memory` | Çalışma alanını böl veya işçi sayısını düşür. |
| `repeated` | Yeni iş ekleme; kök nedeni bul (§1). |
| `interrupted` | Sonraki tarama aynı commit ile başlar; dış yazma varsa kuyruğu kontrol et. |
| `open` | Bekleme süresi dolunca tek deneme yapılır (§1). |
| `half-open` | Sıradaki tarama başarılı olursa normale döner. |

## Yedek ve geri yükleme

`python tools/restore_drill.py` örnek bir kuruluşla provayı yapar: yedek ayrı klasöre alınır, tek başına doğrulanır (dosya özetleri, anahtar, denetim kaydı sayısı, yürürlükteki politika sürümü), yanlış anahtar ve değiştirilmiş dosya reddedilir, geri yüklemede yarım kalan dış yazma kendiliğinden tekrarlanmaz. Gerçek kasanın yedeği için aynı adımlar kullanılır; anahtar yedekle aynı yerde saklanmaz (bilinen sınır I1).
