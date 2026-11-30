# Yöntem ve ölçüm sözleşmesi

## Deney ortamı

Python grid-world, 23 × 23 hücre, dört yönlü A*, gürültüsüz Manhattan radius=2 algılama,
üç bağımsız yerel harita. Harita aileleri depo, labirent ve dağınık engellerdir.
Görevler hem sabit köşe hedeflerini hem seed ile belirlenen erişilebilir rastgele
başlangıç/hedefleri kapsar. Hedef bir koşul boyunca sabittir, koşullar arasında değişebilir.
Bilinmeyen hücreler geçilebilir varsayılır. Gerçek dünya statiktir.

## Kontrol edilen deney

3 layout × 2 kayıp {.05,.35} × 2 gecikme {0,3} × 2 bütçe {400,1000} × 2 görev türü
× 10 seed {1000..1009} × 4 yöntem = 1.920 koşul. Her yöntem 480 eşleştirilmiş koşul görür.
Koşul en çok 150 tick sürer. Aynı seed/layout/kayıp/gecikme/bütçe/görev/kanal modu ile
çalışan yöntemler eşleştirilir. Robotlar tek bir koşulun içindedir; bağımsız tekrar sayılmaz.

FIFO'ya farklar için %95 percentile bootstrap kullanılır: 1.500 yeniden örnekleme,
random_state=42, cluster birimi map seed. Aynı seed'in tüm layout/görev/ağ koşulları birlikte
çekilir. 10 bağımsız seed, önceki 3 seed'lik pilottan daha kapsamlıdır; evrensel genelleme
veya fiziksel Wi-Fi performansı kanıtı olarak sunulmaz.

Ek ML kontrolü 10 seed × 3 layout × 2 görev × 3 fayda politikası = 180 koşuldur.
Kayıp .15, gecikme 2, bütçe 700 sabittir. Aynı çift/adaptif scheduler; öğrenilmiş tahmin,
0.5*route_hits + 23*max(0,predicted_detour) heuristic ve sıfır skorla ayrı çalıştırılır.
Bu kontrol, öğrenilmiş skorun etkisini çift paketleme/tekrar mekanizmasından ayırmayı amaçlar.
Heuristic'in daha iyi olduğu maliyet ölçütleri de raporlanır.

## Model değerlendirmesi

Eğitim 100..125, kalibrasyon/model seçimi 200..209, geliştirme tanılaması 300..307,
son test 400..411 harita seed'leridir. Final deney 1000..1009'dur. Split birimi tüm haritadır.
Eğitim/kalibrasyon ve son test köşe/rastgele görevler içerir. Veriler NPZ, veri checksum'ı
ve model seçimi kayıtları metadata.json olarak saklanır.

Etiket aynı durumdan başlayan teslimsiz ve aday tek/çift teslimli seyrüsefer hareket sayısı
farkıdır. Horizon=100, bitmeyen yürütme maliyeti 100+kalan Manhattan mesafesidir.
Gradient boosting ve random forest adaylarının eşik/ölçek katsayıları kalibrasyonda seçilir.
Seçim: kalibrasyonda en az %5 sıfır olmayan çıktı ve MAE <= 1.5*sıfır-model MAE şartıyla
en düşük RMSE; uygulanabilir aday yoksa sıfır olmayan en düşük MAE. Son test bu seçimde kullanılmaz.

Sıfır tahmin MAE/RMSE, model MAE/RMSE ve R² birlikte raporlanır. MAE'de sıfır kestirici
hâlâ daha iyi olabilir. Seyrek fayda dağılımında tek bir ölçüt üstünlük kanıtı sayılmaz.
Kalibrasyonun son testten önce kilitlenmesi, geliştirme tanılamalarının ayrı açıklanması ve
ML'siz kontroller bu sürümdeki başlıca yöntem iyileştirmeleridir.

## Kanal ve güvenilirlik

DATA ve ACK için sanal kayıp = min(.95, taban_kayıp + .10*d/(2*23) + .012*engel_sayısı).
Sanal AP (11,11), d Manhattan mesafesidir. Gecikme D, D>0 ise 0/1 tick deterministik jitter eklenir.
Rasgele sonuç SHA-256(seed,yön,id/deneme) ile üretilir. Aynı anahtar aynı sonucu verir;
farklı çift paketleme anahtarları aynı tekil kayıp örneğini paylaşmak zorunda değildir.
Kanal kapalı modu mesafe/engel katkısını ve gecikmeyi tamamen kapatır.

Her alıcı/hücre için tek gözlem id'si; duplicate teslimde tekrar harita uygulaması yok,
ama ACK yeniden üretilir. TTL=45 tick, en çok 4 deneme. Fixed timeout=4 tick.
Adaptif timeout=max(4,ceil(RTT_hat)+3). Son 32 ACK/timeout olayı, 4 örneklik önsel ve
simetrik link varsayımı p_hat=1-sqrt(ACK_rate) ile link kestirimi sağlar. Tam DATA kaybı
ile ACK kaybını ayırt eden bir fiziksel ölçüm yoktur.

## Bütçe ve sayaçlar

Token bucket başlangıç B, her tick B, kapasite 2B. DATA ve peşin ACK rezervasyonu ortak
bütçeden karşılanır; kayıp paketin ACK rezervasyonu iade edilmez. Yerel modda JSON+28 bayt,
uzak modda imzalı DATA/ACK çerçevesi+28 bayt kullanılır. Kontrol/state trafiği ayrıca ölçülür
ve toplam aktarımda görünür, karar bütçesinin dışındadır.

bytes_total, mantıksal DATA+ACK+state toplamıdır. Remote endpoint sayaçları gerçek imzalı
UDP datagramlarını ve kontrol tekrarlarını ayrıca sayar. Bu iki farklı ölçüm tek bir
fiziksel Wi-Fi toplamı gibi sunulmaz. MAC/PHY, bağlantı kurma ve donanım tekrarları yoktur.
Remote.controller_wire snapshot'ı son cevabın gönderilmesinden önceki ana aittir.

completion_rate=ulaşan robot/3. completion_time yalnız tamamlayanların bitirme tick ortalamasıdır.
penalized_completion_time bitmeyen her görev için 150 tick koyar. Hiç tamamlayan yoksa
completion_time null'dır. timely_deliveries, daha önce bilinmeyen hücrenin ilk teslimidir.
useful_deliveries anlık A* rotasını değiştiren paket sayısıdır. useful_timely_updates,
bitmemiş görevde yeni öğrenilen ve önceki rota üzerinde olan engel güncellemesi sayısıdır.
retransmissions paket değil gözlem bazındadır. decision_ms_mean/p95 duvar saatiyle ölçülür;
işlemci yükünden etkilenir. Oynatma hızı tick tabanlı sonuçları değiştirmez.

A* sonuçları sınırlı bir LRU önbelleğiyle hızlandırılır ve her çağrıda ayrı liste döner;
önbellek çıktısının değiştirilmesi sonraki robotların rotasını bozamaz. Deneyler aynı süreçte
sabit yöntem sırasıyla çalıştığı için önbellek sıcaklığı karar gecikmesini etkileyebilir.
Gecikme tabloları bu uygulama koşullarının ölçümüdür, izole model mikrobenchmark'ı değildir.

## Yerel ve uzak modun deneysel farkı

Yerel sürüm gerçek loopback UDP kullanır. Uzak sürüm, Laptop 1 gateway ile Laptop 2
planlayıcıyı ayırır. DATA ve ACK bağımsız UDP datagramlarıdır. Durum raporları ve karar
senkronizasyonu sıkıştırılmış/parçalanmış UDP RPC kullanır. Çerçeve en çok 1.200 bayttır,
tam kontrol mesajı en çok 256 KiB'dir. HMAC-SHA256 ortak anahtarla doğrulama sağlar,
şifreleme sağlamaz. Kontrol tekrarları aynı kararı ikinci kez çalıştırmaz ve kayıp DATA'yı
otomatik kurtarmaz. Kontrol başarısızlığında belirsiz karar durumundan devam edilmez,
oturumun sıfırlanması istenir. RPC gecikmesi ve gerçek DATA/ACK RTT farklı sayaçlardır.

Uplink state yerel deneyde güvenilir kabul edilir; uzak modda güvenilir kontrol RPC'si
üzerindedir. Bu deney platformunun bir varsayımıdır. Tam haritaların raporlanması ve RPC
senkronizasyonu kontrol maliyetini büyütebilir. Sıkıştırma olsa bile maliyet yok sayılmaz.
Sadece iki süreçli loopback testleri yapıldı; fiziksel iki bilgisayar/hotspot deneyi yapılmadı.

## Yeniden üretme ve birincil kaynaklar

Tam kurulum, algoritma akışı, metrik açıklamaları ve iki bilgisayar komutları OPERATIONS.md
dosyasındadır. Otomatik test kanıtları results/test_verification.json, http_verification.json,
remote_http_verification.json ve remote_run_verification.json dosyalarına yazılır.

- RFC 768, UDP: https://www.rfc-editor.org/rfc/rfc768
- RFC 8085, UDP reliability/message size guidelines: https://www.rfc-editor.org/rfc/rfc8085
- Scikit-learn regresyon: https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.GradientBoostingRegressor.html
- Basit baseline tanımı: https://scikit-learn.org/stable/modules/generated/sklearn.dummy.DummyRegressor.html
