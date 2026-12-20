# ArchGuard AI · Yayın kararı (12.0.5, 14.0'da güncellendi)

Bu belge uzak depoya gönderme (push) ve etiketleme kararını hazırlar. Kararı proje sahibi verir. Bu belgeyi hazırlayan çalışma hiçbir şey göndermedi ve etiket oluşturmadı.

## Şu anki durum

- Sürüm adayı: `0.13.0-rc.1` (önceki aday `0.12.0-rc.1`, `8a28aec`). Yayın öncesi doğrulama, sürüm kaydı ve karar `python tools/release_candidate.py preflight | record | decide` ile yapılır; kayıt `lab-local/release/0.13.0-rc.1/record.md` dosyasına yazılır. Önceki paket devir provası için `lab-local/release/previous/` klasöründe; daha eski `de33328` paketi `lab-local/release/archive/` altına taşındı ve bu adaya ait değildir.
- Devir provası (`python tools/release.py handover`) iki paketi yan yana kurar. Örnek PR analizini ağ ve bulut erişimi kapalıyken çalıştırır. Ardından yeni sürüme geçer ve önceki sürüme geri döner. Sonuç aşağıdaki "Prova kaydı" bölümüne yazılır.
- Yerel dal `release/11.4-sources`. 12 commit (`pilot/currency-contract`) Bitbucket'ta zaten var; geri kalanı hiçbir yere gönderilmedi (20 Aralık 14.0 öncesi: 44 commit). Güncel sayı: `git rev-list --count origin/pilot/currency-contract..HEAD`.
- Kayıtlı uzak depo yalnızca Bitbucket: `archguard-ai-pilot/archguard-ai` (`origin`). GitHub'da depo yok.
- `python tools/release.py history-check` gönderilecek bütün geçmişi tarar. Bulduğu tek sorun, eski bir testteki sahte değerdi. Bu değer incelendi ve [tools/history-exemptions.txt](../tools/history-exemptions.txt) dosyasında gerekçesiyle kayıtlı. Gerçek bir sır bulunmadı.

## Verilen kararlar (20 Aralık 2026)

- **Hedef:** GitHub, **herkese açık** depo (`dundaryusuf566-maker/archguard-ai`); depoyu proje sahibi açar ve gönderimi kendi bilgisayarından yapar. Bilinerek kabul edilenler: lisans henüz yok (15.0.4; lisanssız kod herkese açık olsa da kullanım hakkı vermez) ve belgelerde laboratuvar Atlassian site adları geçiyor (O6; sır değil, geçmişte de var). Geçmiş taraması (`history-check`) sır biçimli içerik bulmadı.
- **Commit yazarı:** Geçmiş olduğu gibi bırakıldı; commit kimlikleri ve sürüm kaydı geçerli kalır. Eski yer tutucu kimlikler `.mailmap` ile Yusuf Dündar'a eşlendi. Bu depoda sonraki commit'ler `Yusuf Dündar <237301549+dundaryusuf566-maker@users.noreply.github.com>` kimliğiyle yapılır (GitHub'ın gizli e-posta adresi).
- **Etiket:** `v0.13.0-rc.1` açıklamalı etiketi paketlenen commit'e (`cf900a7`) kondu. Mesajında içerik özeti, ZIP SHA-256, sürüm kaydı özeti ve karar var. Etiket imzasız (O5).
- **Dal:** `release/11.4-sources` → GitHub `main`.
- **Gönderim (20 Aralık 18:48):** Proje sahibi depoyu herkese açık olarak açtı ve kendi bilgisayarından gönderdi. GitHub'da `main` = `6462e34`, `v0.13.0-rc.1` etiketi (`c2ec2b9`) → `cf900a7`. Uzak depo `git ls-remote` ile doğrulandı. Zorla gönderme yapılmadı.
- **Yerel sürüm kararı:** yerel araç yayınla · bulut entegrasyonları bekle · GitHub desteği bekle (sürüm kaydı özeti `ec3484ab…`).

## Seçenekler (12.0.5'te hazırlanan)

### 1. Nereye gönderilecek?

| Seçenek | Ne olur | Not |
| --- | --- | --- |
| **A · GitHub, özel depo (önerilen)** | `dundaryusuf566-maker/archguard-ai` özel olarak açılır, dal ve etiket oraya gönderilir. | 15.0'daki GitHub uyarlamasının ön koşulu. Kod yalnızca senin davet ettiklerine görünür. |
| B · GitHub, herkese açık depo | Aynısı, herkes görebilir. | Yol haritası laboratuvar site adlarını içeriyor (bilinen sınır O6). Lisans kararı (15.0.4) verilmeden önerilmez. |
| C · Mevcut Bitbucket deposu | `release/11.4-sources` mevcut `origin`'e gönderilir. | Bitbucket Pipelines PR adımını çalıştırabilir. Kota ve yetki ayrıca kontrol edilmeli. Yeni site açılmaz. |

Depoyu oluşturmak, GitHub hesabında senin onayınla yapılacak ayrı bir işlem.

### 2. Commit yazarı (bilinen sınır O4)

Bütün commit'ler yer tutucu kimlikle yapıldı: gönderilmemiş commit'ler `ArchGuard <archguard@localhost>`, Bitbucket'taki 12 commit `ArchGuard <pilot@archguard.invalid>`. GitHub bunları hiçbir hesaba bağlamaz.

- **Önerilen:** Geçmişi olduğu gibi bırak. Gönderimden önce `git config user.name` ve `git config user.email` ile kendi kimliğini tanımla. E-posta için GitHub'ın gizli adresini (`...@users.noreply.github.com`) kullanabilirsin; adres GitHub → Settings → Emails sayfasında yazar. Sonraki commit'ler senin adınla görünür. İstersen eski kimlikleri senin adına eşleyen bir `.mailmap` dosyası eklenir; `git log` bu eşlemeyi gösterir, GitHub göstermez.
- **Alternatif:** Gönderilmemiş commit'lerin yazarı yeniden yazılır. Bu durumda commit kimlikleri değişir. Belgelerde, sürüm kaydında ve paket manifestinde geçen commit kimlikleri geçersiz olur; paket ve sürüm kaydı yeniden üretilmelidir. Bitbucket'taki 12 commit'e dokunulmaz.

### 3. Etiket

- **Önerilen:** Paketlenen commit'e açıklamalı etiket koy: `v0.13.0-rc.1`. Paketlenen commit, sürüm kaydındaki `commit` değeridir. Etiket mesajına paketin içerik özetini ve ZIP SHA-256 değerini yaz. Böylece özetler depoda da kayıtlı olur. Bu, bilinen sınır O5 için ikinci kayıttır.
- İmzalı etiket (GPG veya SSH anahtarı) 14.0 yayın kararında. Bunun için önce imza anahtarının kurulması gerekir.

### 4. Hangi dal?

- **Önerilen:** `release/11.4-sources` dalı GitHub'a `main` olarak gönderilir. Diğer yerel dallar (`feature/forge-pr-review`, `pilot/currency-contract`, eski `main`) bu dalın geçmişinde zaten var ya da eski pilot denemeleridir; gönderilmeleri gerekmez.

## Göndermeden önce (kontrol listesi)

Hepsi bu bilgisayarda, ağ gerektirmeden çalışır:

```
python tools/release.py inventory
python tools/release.py history-check
python tools/release.py version
python tools/release_candidate.py preflight   # paketi kendisi üretir
python tools/release_candidate.py record
```

Ayrıca: `git status` temiz olmalı. [Bilinen sınırlar](Bilinen-Sinirlar.md) yeniden okunmalı. `lab-local/` ve `.ci-bin/` Git'e girmemiş olmalı (envanter bunu denetler).

## Karar verildiğinde çalıştırılacak komutlar (A seçeneği için örnek)

Bu komutlar henüz çalıştırılmadı. Depo GitHub'da oluşturulduktan sonra, senin onayınla:

```
git config user.name "Ad Soyad"
git config user.email "GITHUB_GIZLI_EPOSTA"
git remote add github https://github.com/dundaryusuf566-maker/archguard-ai.git
git tag -a v0.13.0-rc.1 PAKETLENEN_COMMIT -m "ArchGuard AI 0.13.0-rc.1 · içerik özeti ÖZET · ZIP SHA-256 ÖZET"
git push github release/11.4-sources:main
git push github v0.13.0-rc.1
```

Gönderim Atlassian sitesine, Code Insights'a veya Jira'ya hiçbir şey yazmaz. GitHub, Bitbucket Pipelines dosyasını çalıştırmaz. GitHub Actions 15.0.1'de planlandı.

## Geri dönüş

- **Kurulu sürüm:** Her sürüm `releases/<sürüm>-<commit>/` altında ayrı kalır. Etkin sürümü `current.json` gösterir. Geri dönüş, önceki klasörü yeniden etkinleştirmektir; yeniden kurulum ve ağ gerekmez. Devir provası bunu sınar.
- **Depo:** Gönderilmiş bir commit geri alınacaksa `git revert` kullanılır. Zorla gönderme (`push --force`) ve etiketi silip yeniden yazma yapılmaz. Hatalı bir aday yerine yeni numara verilir (`0.12.0-rc.2`).

## Prova kaydı

| Tarih | Ortam | Sonuç |
| --- | --- | --- |
| 19 Aralık | Linux (bulut ortamı, iki test paketi) | Devir provasının bütün adımları geçti. Ağ engeli sınandı: Atlassian ve Bitbucket istekleri engellendi ve kaydedildi. Analiz sırasında ağ girişimi olmadı. Geri dönüşten sonraki rapor ilk raporla birebir aynıydı. |
| 19 Aralık | Windows 10.0.26300, Python 3.13, Go 1.27.5, Node 24 | 17 adımın hepsi geçti (24,8 sn). Önceki paket `de33328`, yeni paket `8a28aec`; içerik özetleri Linux'takiyle aynı. Ağ engeli sınandı, analiz sırasında 0 ağ girişimi oldu. Geri dönüşte eski kurulum bozulmamıştı ve rapor birebir aynıydı. Paketler arasındaki fark yalnızca sürüm araçlarında olduğu için prova, davranışı değişen bir sürümden dönmeyi sınamadı. |
