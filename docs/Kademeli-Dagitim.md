# Kademeli dağıtım planı · 0.13.0-rc.1

Bu plan hiçbir şeyi çalıştırmaz. Her basamak, bir önceki başarılı olduğunda ve proje sahibi o basamak için açıkça onay verdiğinde başlar. Başarısız olan basamakta durulur ve bir önceki duruma dönülür.

| Basamak | Hedef | İzinler | Maliyet | Başarı ölçütü | Geri dönüş | Onay |
|---|---|---|---|---|---|---|
| 0 · Yerel | Proje sahibinin bilgisayarı | Yok | Yok | Yayın öncesi doğrulama tam; pilot yerel kabul | `current.json` ile önceki sürüm | Verildi (13.1 yerel kabul) |
| 1 · Depo | GitHub özel depo veya mevcut Bitbucket deposu | Depo yazma (proje sahibi) | Yok | Dal ve etiket görünür; geçmiş taraması temiz | Yeni numara (`rc.2`); zorla gönderme yok | Bekliyor ([Yayın kararı](Yayin-Karari.md)) |
| 2 · Salt okunur | Mevcut Bitbucket deposu, tek test PR'ı; mevcut Forge uygulaması | PR ve pipeline okuma | Derleme dakikası (`quota.py` ile önce okunur) | Rapor üretilir, hiçbir şey yazılmaz; ağ hedefleri yalnızca Bitbucket | Hattı kapat (`ARCHGUARD_PUBLISH_REPORT=0`) | Bekliyor (B2) |
| 3 · Tek hedefli yazma | Aynı test PR'ına tek Code Insights raporu; KAN'da tek kart | Code Insights yazma; Jira kart oluşturma (bildirim dahil) | Forge çağrısı, derleme dakikası | Tek rapor, tek kart; tekrar yok; yanlış ekip yok | Raporu sil, kartı kapat; kuyruk `reconcile` | Bekliyor (J2) |
| 4 · Rovo | Mevcut sitede tek ADR taslağı | Confluence okuma | Rovo kredisi (`rovo_adr.py readiness`) | Taslak değerlendirmesi kayıtlı; kural kendiliğinden etkinleşmez | Pilot dosyasını kullanma | Bekliyor (C2) |
| 5 · İkinci ekip | İkinci üye, kendi hesabıyla | İnceleme rolü | Yok | Kurulumu tekrarlar, bir uyarıyı açıklar | Kullanıcı erişimini kaldır | Bekliyor (13.1.4) |

**Kurallar**

- Yeni Atlassian sitesi, ücretli deneme veya ödeme yöntemi eklenmez.
- Her canlı basamaktan önce `python quota.py status --needs ...` çıkış kodu 0 olmalı.
- Canlı basamak, kuyruk üzerinden ve tek iş olarak çalışır; sonucu bilinmeyen yazma tekrarlanmaz.
- Her basamağın sonucu `docs/Yol-Haritasi.md` ve `CHANGELOG.md` dosyalarına kanıtıyla yazılır; "canlı doğrulandı" ancak o zaman denir.
