# Servis sahipliği ve inceleme sırası

`examples/services.json` örnek ekipler içerir. Her anahtar Go veya TypeScript
kökünün altındaki servis dizininin adıdır. İki kökte aynı isim aynı servisi
belirtir. Her servisin bir `team` ve bir `criticality` değeri olmalıdır.

Proje kökünde yerel deneme için aşağıdaki komutu çalıştırın.

```sh
python archguard.py examples/published.json examples/proposed.json --go-root examples/producers --consumers examples/consumers --catalog examples/services.json --json-out review.json
```

Bu örnekte `currency` kaldırıldığı için çıkış kodu 1 beklenir. Kod 0 temiz
analizi, 2 ise girdi veya çalışma hatasını gösterir. Katalog isteğe bağlıdır.

Komuta `--html-out ArchGuard.html` ekleyerek etkileşimli haritayı oluşturabilirsiniz.
Bu seçenek `pr` modunda da çalışır. HTML dosyasını tarayıcıda çevrimdışı açın.
Bulgu ve servis seçimi, seçilen bulgunun en kısa etki yolunu ve puanını gösterir.
JSON indirme düğmesi tüm raporu verir. Dosya servis adları, ekipler ve kaynak
yollarını içerdiği için paylaşmadan önce içeriği kontrol edin.

## Pilot puanlama politikası

| Ölçüt | Puan |
|---|---:|
| Doğrudan alan okuması | 60 |
| Olası ikinci derece etki | 35 |
| Olası üçüncü derece etki | 25 |
| Olası dördüncü veya daha uzak etki | 15 |
| critical | +40 |
| important | +20 |
| standard | +0 |
| Katalogda bulunamayan servis | +40 |

Her servis için en kısa yolu, her ekip için en yüksek servis puanını
kullanıyoruz. Kaynak servisleri ayrı listeliyoruz. Eksik servisleri
`review.uncatalogued` altında gösteriyoruz. Tüketicisi belirlenemeyen
bulguların sözleşmeleri `review.unassessed` listesine girer.

Puan yalnızca inceleme sırasını belirler. Arıza olasılığını ölçmez ve
ADR ihlalinin sonucunu değiştirmez. PR dalındaki katalog değişebildiğinden
bu rapor erişim yetkisi veya otomatik onay kararı için kullanılmamalıdır.
