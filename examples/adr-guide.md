# Mimari karar denetimi

English: [docs/en/ADR-Guide.md](../docs/en/ADR-Guide.md)

Varsayılan PR ve dosya analizi [ADR-017](ADR-017.md) kopyasını kullanır.
Bu kopya Confluence ile kendiliğinden eşitlenmez.

```powershell
python archguard.py examples/published.json examples/proposed.json --json-out archguard.json
python archguard.py examples/published.json examples/published.json --adr examples/ADR-017.md
```

İlk komut eksik `currency` için 1, ikincisi uyumlu değişiklik için 0 döndürür.
Girdi veya erişim hatasında kod 2 olur. Bu durumda eski raporu kullanmayın.

## Karar biçimi

Tek bir paragrafta `ARCHGUARD_RULE` ve ardından tek satır JSON bulunmalıdır.
Örnekteki altı alan zorunludur. Pilot, `pilot` veya `accepted` durumundaki
`preserve-required-fields` kontrolünü yüksek risk düzeyinde destekler.
Yalnızca sözleşme kimliği eşleşirse bulgu karara bağlanır. Diğer sözleşmelerde
genel zorunlu alan kontrolü sürer. Serbest metin yorumlanmaz.
JSON raporundaki `decision.sha256` yalnızca denetim satırının özetidir.

## İsteğe bağlı canlı okuma

Güvenilen bir ortamda `CONFLUENCE_EMAIL` ve `CONFLUENCE_API_TOKEN` değişkenlerini
gizli değer yöneticisinden sağlayın. Hesabın özel sayfaya erişimi ve kapsamlı
belirtecin `read:page:confluence` izni gerekir. Belirteci depoya, sohbetlere
veya güvenilmeyen PR işlemlerine vermeyin.

```powershell
python archguard.py examples/published.json examples/proposed.json --live-adr
```

Bu seçenek pilot sitedeki 65676 numaralı yayımlanmış ADR-017 sayfasını
bir kez okur. Erişim veya doğrulama hatasında yerel kopyaya dönmez.
Canlı rapor sayfa bağlantısını ve sürümünü içerir. Paylaşmadan önce
raporun hedef kitlesini kontrol edin.

## Yerel eşitleme

Güvenilen proje dizininde PowerShell ile aşağıdaki komutları çalıştırın.
Ortam değişkenleri ayarlanmamışsa ilk komut e-posta ve gizli belirteç ister.

```powershell
python sync_adr.py
if ($LASTEXITCODE -eq 0) {
    python archguard.py examples/published.json examples/proposed.json --synced-adr
}
```

Her eşitleme Confluence'a tek bir okuma isteği gönderir. Git dışında kalan
`lab-local/ADR-017.json` dosyasında sayfa bağlantısı, sürüm, standart JSON biçimine
getirilen kural ve bu satırın SHA-256 özeti bulunur. Özet yanlışlıkla yapılan
değişiklikleri yakalar, dijital imza değildir. Erişim hatası, eski sürüm veya
aynı sürümde farklı kural mevcut kopyayı değiştirmez. Hatalı eşitlemeden sonra
önceki kopya güncel kabul edilmemelidir.

`--synced-adr` hem dosya hem PR analizinde çevrimdışı çalışır. Eksik veya
bozuk kopyada analiz durur. Sonraki sayfa değişikliklerini almak için yeniden
eşitleyin veya her çalışmada doğrudan okumak için `--live-adr` kullanın.
