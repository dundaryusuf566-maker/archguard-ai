# Zorunlu alanları geri yükleme

Proje kökünde önce önizlemeyi çalıştırın.

```powershell
python repair.py examples/published.json examples/proposed.json
```

İlk dosya güvenilir yayımlanmış sözleşme, ikincisi düzenlenecek öneridir.
Gerçek PR için aynı sözleşmenin ortak atadaki sürümünü ayrı bir dosyaya
alın ve ikinci yol olarak kendi çalışma kopyanızı kullanın.
Önizleme hedefi değiştirmez. Örnekteki ihlali sonraki testler için koruyun.

Motor aynı sözleşmenin üst düzey zorunlu alanlarını karşılaştırır.
Silinen alanın yayımlanmış tanımını geri getirir. Tanım hâlâ aynıysa
yalnızca zorunlu alan listesine ekler. Öneri dosyadaki tüm eksik zorunlu
alanları kapsar. Bir tanım çakışıyorsa veya karmaşık şema kısıtları varsa
elle inceleme ister. Sözleşmenin tamamı silinmişse dosyayı Git'ten inceleyin.

Farkı ve üreticinin alanları gerçekten gönderdiğini kontrol edin.
Uygulamak için aynı komuta önizlemede gösterilen `--approve` seçeneğini
ve kodunu ekleyin. Kod dosya içeriklerine, hedef yoluna ve sonuca bağlıdır.
Bu bir değişiklik kontrolüdür, kullanıcı kimlik doğrulaması sağlamaz.
Motor geçici dosyayı yeniden ayrıştırır, beklenen alan değişikliklerini
ve zorunlu alan uyumluluğunu doğrular. Başarılıysa hedefi tek işlemde
değiştirir. Eşzamanlı düzenleme yapmayın. Geri dönüş için Git veya ayrı
bir yedek kullanın.

Sonrasında aynı PR analizini ve servis testlerini yeniden çalıştırın.
Bu denetim servis kodunu değiştirmez ve çalışma zamanı davranışını garanti
etmez. Alanın kaldırılması kasıtlıysa yeni bir olay sürümü değerlendirin.
