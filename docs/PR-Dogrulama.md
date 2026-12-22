# ArchGuard AI · Bitbucket ve Forge PR doğrulaması (12.2)

Bu belge PR denetiminin hangi olaylarla tetiklendiğini, bir olayın hangi koşullarla kabul edildiğini ve canlı denemenin nasıl yapılacağını anlatır. Buradaki her şey yerelde doğrulandı. Canlı Bitbucket ve Forge üzerinde yeniden denenmedi: durum **yalnızca yerel doğrulama**dır.

## 1. Tetikleyiciler (12.2.1)

| Parça | Ne dinler | Koşul | Ne yapar |
|---|---|---|---|
| `archguard-pilot-push` (Forge tetikleyicisi) | `avi:bitbucket:push:repository` | Dal `pilot/currency-contract`, depo kimliği izin listesindeki depo | Commit'i 60 saniye gecikmeyle kuyruğa koyar. Derleme durumu hazır değilse en fazla 4 deneme yapar. |
| `archguard-build` (Forge tetikleyicisi) | Derleme durumu oluştu veya güncellendi | Durum `FAILED` veya `SUCCESSFUL`, adres izin listesindeki deponun 5–9 numaralı derlemesi | İşi kuyruğa koyar. |
| `archguard-review` (kuyruk tüketicisi) | `archguard-reviews` kuyruğu | Aynı anda tek iş (`reviews` anahtarı, sınır 1), 25 saniye zaman aşımı, her işten önce %75 bütçe ayırma | Raporu okur, olayı doğrular, PR yorumunu oluşturur veya günceller. |
| Code Insights raporu (pipeline) | PR pipeline'ı | `ARCHGUARD_PUBLISH_REPORT=1` olmadıkça kapalı | Commit'e `archguard-<derleme>` anahtarlı rapor yazar. İlk satır `AG87 <hedef> <kaynak>`, ikinci satır kararı veren politikadır. |

Forge izinleri: `read:repository:bitbucket`, `read:pullrequest:bitbucket`, `write:pullrequest:bitbucket`, `storage:app`.

**İzin listesi** `forge/src/allowlist.js` dosyasındadır: depo adı ve kimliği, pilot dalı, derleme aralığı (5–9) ve denetim hattı dosyası. Bu değerler daha önce işleyicilerin içine gömülüydü. Manifest filtresi aynı değerleri tekrarlar. `forge/test/events.test.cjs` testi ikisinin ayrışmadığını ve işleyicide pilot değeri kalmadığını denetler. 5–9 aralığı yeni PR'lar için kendiliğinden genişlemez: aralık dışındaki bir derleme yok sayılır. Aralığı değiştirmek, izin listesini ve manifesti birlikte düzenlemeyi ve Forge'a yeniden yüklemeyi gerektirir. Bu, aşağıdaki canlı deneme onayının parçasıdır.

## 2. Olay doğrulama (12.2.2)

Kuyruktaki her iş için sırayla şunlar denetlenir. İlk tutmayan koşulda işlem durur ve nedeni kaydedilir. Durma durumunda yazma isteği yapılmaz.

| Neden | Koşul |
|---|---|
| `filtered` / `repository` | Depo kimliği veya derleme numarası izin listesinde değil; benzer adlı başka bir çalışma alanı da reddedilir |
| `report-invalid` | Rapor yok; sonucu `PASSED` veya `FAILED` değil; başlıkta PR numarası yok; ilk satır iki commit'i sabitlemiyor |
| `closed` | PR açık değil (birleştirilmiş veya reddedilmiş) |
| `other-repository` | PR'ın kaynağı başka bir depo (çatal) |
| `stale-head` | Olayın commit'i, raporun kaynak commit'i ve PR'ın şu anki kaynak commit'i aynı değil |
| `stale-base` | Raporun hedef commit'i, PR'ın şu anki hedef commit'i değil |
| `duplicate` / `out-of-order` | Bu PR için aynı ya da daha yeni bir derleme zaten işlendi |

Eksik veya bozuk bir rapor hiçbir zaman "geçti" sayılmaz. Aynı commit için daha önce bir yorum varsa, yorum "⚪ Result not verified" olarak güncellenir.

## 3. Raporun bağlanması (12.2.3)

- **Sabit commit'ler:** Analiz iki sabit commit üzerinde çalışır: PR'ın hedef ve kaynak commit'leri. Rapor ikisini de ilk satırında taşır.
- **Politika kimliği:** Her PR sonucu, kararı veren mimari politikanın kimliğini taşır (`policy`: sürümlü politika için kimlik, sürüm ve özet; eski biçim dosya için dosya adı ve SHA-256). Code Insights raporunun ikinci satırı bu bilgidir. Politika kimliği olmayan, sonucu belirsiz olan, commit kimliği bozuk olan ya da bulgusu olduğu hâlde "geçti" diyen bir rapor `publish_report.py` tarafından yayımlanmaz (çıkış kodu 2).
- **Güvenilen kod:** PR'ın kendi kopyaları karar vermez. Pipeline'ın denetim adımı şunları hedef dalın commit'inden alır: analiz aracı, Go analiz motoru, npm bağımlılıkları, mimari politika ve servis kataloğu. PR'dan gelen tek şey, iki sabit commit üzerinden okunan incelenen kaynaklardır. `tools/pipeline_sim.py` bunu kötü niyetli bir PR'la sınar. Bu PR hem zorunlu alanı kaldırır, hem `archguard.py`'yi her zaman geçecek biçimde değiştirir, hem politikayı boşaltır, hem de Go motorunu düzenler. Sonuç yine `FAILED` olur ve PR'ın kopyası hiç çalışmaz. Bu sınama bulut ortamında 5/5 geçti.
- **Denetim hattı değişikliği:** `bitbucket-pipelines.yml` PR'ın kendi dalından okunur; bunu kod içinden engellemek mümkün değildir (bilinen sınır B1). Bu yüzden Forge yorumu, PR'ın denetim hattı dosyasını hedef daldakiyle karşılaştırır. Dosya farklıysa ya da okunamıyorsa sonuç otomatik kabul edilmez ve yorum "⚠️ Check pipeline changed" olur.
- **Değişikliğin bedeli:** ArchGuard'ın kendisinde yapılan bir değişiklik, ana dala birleşene kadar PR kararında kullanılmaz. Değişiklik kalite adımındaki testlerle sınanır.

## 4. Yorum provası (12.2.4)

```powershell
node forge/test/rehearsal.cjs      # sonuç: lab-local/pr-rehearsal.json
```

Prova, sahte bir Bitbucket istemcisiyle 13 olayı sırayla oynatır. Gerçek bildirim gönderilmez. Prova her isteğin yöntemini ve hedefini kaydeder.

| Olay | Sonuç |
|---|---|
| PR #12 açıldı (derleme 6, sorun var) | Yorum oluşturuldu |
| Aynı olay ikinci kez | Atlandı: `duplicate` |
| Yeni commit, sorun sürüyor (derleme 7) | Aynı yorum güncellendi |
| Eski derleme geç geldi (derleme 5) | Atlandı: `out-of-order` |
| Eski commit için geç olay | Atlandı: `stale-head` |
| Hedef dal ilerledi, rapor eski hedefe göre | Atlandı: `stale-base` |
| Düzeltme doğrulandı (derleme 9) | Yorum "🟢 Resolved" olarak kapandı |
| İzin listesi dışındaki derleme / başka depo | Atlandı: `filtered` |
| PR birleştirildikten sonra olay | Atlandı: `closed` |
| PR #13 denetim hattı dosyasını değiştiriyor | Yorum "⚠️ Check pipeline changed" |
| PR #14 ilk derleme, ardından eksik rapor | Yorum oluşturuldu, sonra "⚪ Result not verified" |

Toplam 39 istek kaydedildi: 33 okuma, 3 yorum oluşturma, 3 yorum güncelleme. Gönderilen istek sayısı 0'dır. Her PR'ın tek yorumu var. Atlanan olayların hiçbiri yazma isteği üretmedi.

## 5. Sınırlı canlı sınama planı (12.2.5)

Canlı sınama yapılmadı. Yapılması için aşağıdakilerin **hepsi** gerekir. Herhangi biri eksikse durum "yalnızca yerel doğrulama" olarak kalır.

**Ön koşullar**

1. Yalnızca mevcut site ve mevcut `archguard-ai-pilot/archguard-ai` deposu kullanılır. Yeni site, yeni çalışma alanı ya da ücretli deneme açılmaz.
2. Bu deneme için tek bir test PR'ı belirlenir. Numarası ve dalı bu belgeye yazılır.
3. Proje sahibi açık onay verir. Onay şunları kapsamalıdır: izin listesindeki derleme aralığının değişmesi, Forge'a yeniden yükleme (`forge deploy`) ve bir PR yorumu yazılması.

**Denemeden önce toplanacak kanıt**

- `forge install list`: uygulamanın bu sitede etkin kurulu olduğu ve kurulum kimliği.
- Uygulamanın izinlerinin yukarıdaki dört izinle sınırlı olduğu.
- Pipeline dakikası ve Forge tüketimi: bütçe ayırma sayacının mevcut değeri ve %75 sınırına uzaklık.
- Depo ayarında `ARCHGUARD_PUBLISH_REPORT` değişkeninin değeri. Yalnızca denemede 1 yapılır.

**Durdurma sorumlusu ve yolu**

Durdurma sorumlusu proje sahibidir. Beklenmeyen bir yazma görülürse sırasıyla:

1. Depo değişkeni `ARCHGUARD_PUBLISH_REPORT` 0 yapılır.
2. `forge uninstall` ile uygulama siteden kaldırılır. Bu, iki tetikleyiciyi ve kuyruk tüketicisini birlikte durdurur.
3. Yazılan yorum elle silinir ve olay bu belgeye kaydedilir.

**Başarı ölçütü**

Test PR'ında tek yorum oluşur. Yeni commit aynı yorumu günceller. Yinelenen olay yeni yorum üretmez. Düzeltme sonrası yorum "Resolved" olur. Bunların dışında hiçbir yazma yapılmaz. Sonuçlar, istek sayıları ve olay kimlikleriyle birlikte bu bölüme eklenir.

**Önemli not:** `forge/src` altındaki 12.2 değişiklikleri yalnızca bu bilgisayarda. Sitede kurulu Forge uygulaması hâlâ önceki kodu çalıştırıyor. Yeniden yükleme de bu planın onayına bağlıdır.
