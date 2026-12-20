# ArchGuard pilotu · ilk tur (yerel)

Bu tur yalnızca yerel örneklerle yapılır. PR yorumu, Jira kartı, bildirim, Rovo ve Confluence kullanılmaz; senaryolar ağ erişimi kapalıyken çalışır.

## Sıra önemli

Elle ölçümü araçtan **önce** al. Araç çıktısını gördükten sonra alınan ölçüm "önceden görülmüş" diye işaretlenir.

```powershell
python pilot.py scope init
# lab-local\pilot\scope.json içinde "owner" alanına sorumlunun adını yaz
python pilot.py scope check

python pilot.py baseline start currency
# Dosyaları elle incele: hangi servisler etkileniyor, önce hangi ekibe haber verilmeli?
python pilot.py baseline answer currency --services billing,invoice --team Faturalama --note "..."

python pilot.py run
python pilot.py compare
```

`baseline start layer` ile katman ihlali senaryosu için de ölçüm alınabilir.

## İkinci üye (hazır olduğunda)

```powershell
python pilot.py member add "Ad Soyad"
# Kişi README'deki kurulumu kendi bilgisayarında tekrarlar ve bir uyarıyı kendi sözleriyle açıklar.
python pilot.py member done "Ad Soyad" --setup ok --explained "billing, currency alanını okuduğu için doğrudan etkileniyor"
```

## Karar

```powershell
python pilot.py issue add "Kalan sorun" --owner "Sorumlu" [--critical]
python pilot.py decide accept --by "Sorumlu" --note "..."
python pilot.py report
```

Rapor `lab-local/pilot/report.md` dosyasına yazılır. Yerel kabul, salt okunur deneme ve yazma yetkisi ayrı ayrı değerlendirilir. İkinci üye ve canlı test yoksa salt okunur deneme "beklemede", yazma yetkisi "verilmedi" görünür. Bu turda başka bir sonuç beklenmez.
