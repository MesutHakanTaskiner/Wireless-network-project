# Canlı gösterim ve sunum hazırlığı

## 3 dakikalık gösterim

1. `python run.py` çalıştırın. PuzzleLink-R, labirent, seed 1000 ile başlayın.
2. “Tek adım” ile üç bağımsız haritanın algılayıcı çevresinde büyüdüğünü gösterin.
3. “Başlat” seçin. R1 bilgisi / R2 bilgisi / R3 bilgisi sekmelerinden birini açın.
4. Kuyrukta yeni/ACK bekleyen mesajları ve DATA/ACK/kayıp günlüğünü gösterin.
5. Duraklatın. Kayıp %35, gecikme 3, bütçe 400 seçip “Uygula & sıfırla” yapın.
6. FIFO ile aynı seed'i tekrar çalıştırın. Farklı koşulların aynı anda değiştirilmesinin
   adil karşılaştırma sağlamadığını açıklayın; ölçümlü karşılaştırma sekmesini açın.
7. “Deney karşılaştırması”nda 1.920 çalıştırma ve basit yöntemin daha iyi olduğu koşulları gösterin.
8. Fiziksel Wi-Fi ölçümü yerine yerel UDP ve sanal kayıp/gecikme kullandığınızı belirtin.

## En çok 30 dakikalık ders sunumu akışı

Bu dosya konuşma/slide içerik planıdır; oluşturulmuş PowerPoint sunumu değildir.

| Süre | Konu | Gösterilecek kanıt |
| --- | --- | --- |
| 0-3 dk | Problem, neden her mesajı göndermiyoruz? | Önerinin problem tanımı, kısıtlı bütçe |
| 3-6 dk | Katman katkısı ve mimari | Robot gateway, UDP, controller, ACK/state |
| 6-10 dk | Bilgi modeli ve A* | Farklı robot bilgi haritaları |
| 10-14 dk | Supervised etiketler ve model | Eşleştirilmiş yürütme, split, MAE/R², sıfır baseline |
| 14-18 dk | Tekli/çiftli seçim ve adaptive retry | Skor, ACK rezervasyonu, timeout |
| 18-22 dk | Deney tasarımı | Faktörler, aynı seed, 4 yöntem |
| 22-25 dk | Sonuçlar ve olumsuz örnekler | Tablo, FIFO hızlı/yavaş koşulları, güven aralığı |
| 25-28 dk | Canlı demo ve sınırlamalar | Yerel UDP, 3 ajan, eksik physical Wi-Fi aşaması |
| 28-30 dk | Sorular / süre payı | Rapor ve ham CSV |

## Teslimden önce kullanıcı tarafından doğrulanacaklar

- Konu için öğretim üyesi onayı ve sınıf sunum tarihi.
- Öneri ile yerel sürüm arasındaki tek bilgisayar kapsam değişikliğinin kabulü.
- Raporun ekip tarafından okunması ve gerçek iki bilgisayar deneyi istenirse yapılması.
- Ekip katkı dağılımı ve sunum slaytlarının hazırlanması. Katkı dağılımı uydurulmadı.
- 25 Aralık 2026 final raporu teslimi. Bu çalışma dosyaları kimseye göndermez.

## Uzak planlayıcı gösterimi

OPERATIONS.md içindeki iki süreç komutlarıyla önce loopback üzerinde deneyin.
Gerçek iki laptopta Laptop 2 scheduler, Laptop 1 gateway/arayüz çalıştırır.
Fiziksel temel koşulda Kanal=Benzetim kapalı seçin. Gerçek ortam sonuçlarını
yerel benzetim sonuçlarından ayrı klasörlerde tutun. DATA/ACK RTT'nin uygulama
tick işleme süresini de içerdiğini anlatın. Uzak kontrol baytlarını toplam maliyetten düşmeyin.
