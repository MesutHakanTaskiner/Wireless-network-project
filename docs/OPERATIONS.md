# PuzzleLink-R: ayrıntılı çalışma ve deney kılavuzu

## 1. Sistem neyi araştırıyor?

Üç robot aynı ortamı ayrı ayrı keşfeder. Bir robotun öğrendiği engel, başka bir robotun
gereksiz bir koridora girmesini önleyebilir. İletişim bütçesi sınırlı olduğu için her gözlemi
hemen göndermek mümkün değildir. PuzzleLink-R, hangi gözlemin hangi alıcının görevine yarar
sağlayacağını tahmin eder. Tek güncelleme, iki güncellemeyi içeren paket ve ACK gelmeyen bir
gözlemin tekrar gönderimi aynı bütçeden karşılanır. Fayda yetersizse gönderim ertelenir.

Buradaki ajanlar A* ile hareket eden yazılımsal robotlardır. Planlama modelinin görevi mesaj
faydasını öğrenmektir. Sistem bir LLM servisi çağırmaz, internet veya API anahtarı istemez.
Gerçek robot donanımı, ROS, hareketli engel ve robotlar arası çarpışma modeli yoktur.

## 2. Dosyalar ve sorumluluklar

| Dosya | Sorumluluk |
| --- | --- |
| world.py | Harita, farklı görevler, sensör, A*, robot hareketi, karşıolgusal yürütme |
| model.py | Alıcı bilgisi üzerinden 18 özellik, model yükleme, kestirim |
| train_improved.py | Eğitim/kalibrasyon/son test ayrımı ve seyrek fayda kalibrasyonu |
| engine.py | Kuyruk, bütçe, dört yöntem, ACK geçmişi, tekrar ve metrikler |
| protocol.py | Yerel UDP ve deterministik yazılımsal kanal |
| remote.py | Bağımsız planlayıcı, UDP DATA/ACK, parçalı kontrol protokolü |
| server.py | Yerel HTTP API, arayüz ve simülasyon çalıştırıcısı |
| experiments.py | Eşleştirilmiş 1.920 koşulluk yerel deney |
| run_ablation.py | Aynı çift/adaptif mekanizmada öğrenilmiş/heuristic/sıfır fayda karşılaştırması |
| run_remote_experiment.py | Fiziksel ağ veya iki süreç üzerinden dört yöntemi kaydetme |
| run_tests.py | Python ve JavaScript testlerini çalıştırıp kanıt dosyası üretme |

## 3. Bir simülasyon adımında neler oluyor?

1. Simülasyon tick sayacı bir artar. Token bütçesine B bayt eklenir, birikim en çok 2B'dir.
2. Gecikmesi dolan DATA ve ACK olayları işlenir. Gelen DATA sadece hedef robotun haritasını
   değiştirir. Aynı gözlem id'si ikinci kez uygulanmaz; tekrar paketine yine ACK üretilir.
3. Her robot Manhattan yarıçapı 2 olan sensörüyle çevresini öğrenir. Bilinmeyen hücreler
   A* açısından geçilebilir varsayılır. Robot, öğrendiği engellerle rotasını yeniden hesaplar.
4. Robot durumu ve yeni engel gözlemleri planlayıcıya raporlanır. Her alıcı/hücre için tek bir
   gözlem oluşturulur. Kaynak robot kendisine mesaj göndermez.
5. Planlayıcı ACK almış, görevi bitmiş, 45 tick'ten yaşlı veya 4 denemeye ulaşmış adayları eler.
   Adaptif yöntem ayrıca alıcının zaten bildiği hücreyi eler ve RTT'ye göre zaman aşımı uygular.
6. Tekli adaylar ve alıcı başına rotaya en yakın en çok 8 adayın çiftleri değerlendirilir.
   Tüm çiftler üzerinde optimal arama yapılmaz. Aynı gözlem bir kararda iki kez seçilemez.
7. Seçilen DATA paketleri gönderilir. Her paket için olası ACK maliyeti peşin ayrılır.
   Veri kaybolursa ayrılmış ACK bütçesi geri verilmez. Bu, muhafazakâr bütçe hesabıdır.
8. Gecikmesiz teslimler işlenir. Robotlar kendi güncel haritalarında bir hücre ilerler.
9. Tüm robotlar hedefe ulaşınca veya 150 tick dolunca koşul biter. Uçuşta kalan paketlerin
   sonradan teslimi için deney uzatılmaz; bu tüm yöntemler için aynı bitiş kuralıdır.

Bir tick gerçek hayatta bir saniye değildir. Arayüzde 1x/4x/12x hız yalnız oynatmayı değiştirir.
Uzak deneyde --tick-seconds hareket fırsatları arasındaki hedef duvar saati aralığını belirler.

## 4. Robotlar ne biliyor?

Gerçek dünya engelleri simülatörde tutulur. Her robotun ayrı `known` sözlüğü vardır.
Sensör hücreyi 0=geçilebilir veya 1=engel olarak kaydeder. İletişimde yalnız engel gözlemleri
paylaşılır. Model özellikleri alıcının raporladığı konum, hedef, rota ve bilinen haritayı görür.
Uzak planlayıcı gerçek dünya haritasını oluşturmaz ve kendisine bu harita gönderilmez.

Harita türleri depo, labirent ve dağınık engellerdir. Görev türleri sabit köşe hedefleri ve
seed ile üretilen rastgele başlangıç/hedeflerdir. Rastgele hedefler aynı erişilebilir bölgede
ve başlangıçtan en az 11 Manhattan hücresi uzakta seçilir. Robotların birbirine yol verme
ve çarpışma engelleme davranışı bu deneyin konusu değildir.

## 5. Model nasıl eğitiliyor?

Aynı gerçek harita, robot konumu, hedef, yerel bilgi ve sensör kuralından iki yürütme başlar:
birinde aday gözlem teslim edilmez, diğerinde tek veya çift gözlem anında teslim edilir.
Etiket, teslimsiz hareket sayısı eksi teslimli hareket sayısıdır. Pozitif değer tasarruftur.
Etiket üretiminin 100 hareket sınırı vardır. Bu sürede bitmeyen yürütme için 100 + kalan
Manhattan mesafesi kullanılır. Etiket tek robotun faydasıdır, tüm çok ajanlı ağın optimal getirisi değildir.

18 özellik; mesaj sayısı, rotayı kesme, konum/hedef mesafeleri, yaş, deneme sayısı, tahmini
kayıp/gecikme, rota uzunluğu, bilinen harita oranı, varsayımsal rota farkı, çiftin yakınlığı ve
ayrımı, rota komşuluğu, ACK oranı, RTT ve son ACK yaşını içerir. Varsayımsal rota hesabı da
yalnız alıcının bildiği engelleri ve gönderilecek adayları kullanır.

Eğitim harita seed'leri 100-125, model seçimi/kalibrasyon 200-209'dur. 300-307 geliştirme
tanılamasında kullanılmıştır. Son test 400-411'dir ve model seçiminde kullanılmaz.
Sonuç deneylerinin seed'leri 1000-1009'dur. Bir haritanın satırları farklı kümelere bölünmez.
Eğitim ve son test hem köşe hem rastgele görevler içerir. ACK ile ilgili eğitim özellikleri
sentetik önsellerdir; gerçek zamanlı ACK geçmişleri çalışma sırasında oluşur.

Gradient boosting ve random forest adayları kalibrasyon kümesinde karşılaştırılır.
Seyrek pozitif etiketler için kestirim eşiği ve ölçek katsayısı kalibrasyonla seçilir.
Tahminlerin tamamen sıfıra çökmesini engellemek için kalibrasyonda en az %5 pozitif çıktı
şartı vardır. Seçim kuralı ve bütün aday puanları `models/metadata.json` dosyasında saklanır.
Sıfır model MAE ve RMSE değerleri de kaydedilir. Son test daha sonra bir kez değerlendirilir.
MAE'de sıfır modelin hâlâ daha iyi olması mümkündür; bu sonuç raporda saklanmaz.

## 6. Dört yöntemin farkı

| Yöntem | Yeni gözlemler | Tekrar gönderim |
| --- | --- | --- |
| FIFO | Geliş sırası, tekli paket | 4 tick sabit timeout, en çok 4 deneme |
| Single utility | Öğrenilmiş tekli fayda/bayt | Görev/güncellik ve tahmini RTT duyarlı |
| Pair + fixed | Öğrenilmiş tekli veya çift fayda/bayt | 4 tick sabit timeout, en çok 4 deneme |
| PuzzleLink-R | Öğrenilmiş tekli veya çift fayda/bayt | Görev/güncellik ve tahmini RTT duyarlı |

Skor = max(0, tahmini görev faydası) × (1 - tahmini kayıp) × exp(-tahmini gecikme/25) / maliyet.
Greedy seçim yapılır. Çift faydası modele doğrudan sorulur, iki tekli skorun toplamı alınmaz.
Çift paketlemenin başlık tasarrufu ile görevdeki tamamlayıcı fayda ayrı etkilerdir.
`run_ablation.py` aynı çift/adaptif algoritmada model yerine açık formüllü heuristic ve
sıfır skor kullanarak ML katkısını ayrıca sorgular. Tam mekanizmanın her ölçütte en iyi
olması beklenen veya garanti edilen bir sonuç değildir.

## 7. ACK, kayıp ve tekrar nasıl ayrılıyor?

ACK gelmemesi DATA'nın kaybolduğu anlamına gelmeyebilir; ACK de kaybolmuş olabilir.
Bu nedenle gözlem id'si alıcıda yinelenmeyi önler, ama her tekrar paketine ACK üretilir.
Son 32 denemenin ACK/timeout sonucundan yumuşatılmış ACK oranı hesaplanır. Başlangıç önseli
4 örnek ağırlığındadır. Simetrik link varsayımıyla p_hat = 1 - sqrt(ACK_oranı) kullanılır.
RTT, başarılı ACK'lerin tick farklarının ortalamasıdır. Adaptif timeout en az 4 tick olmak
üzere ceil(RTT_hat)+3'tür. Yapay kanal açıkken 2D+4 tick içinde ACK gelmeyen deneme başarısız sayılır.

Yerel kanal kaybı taban kayıp, sanal AP mesafesi ve AP-robot çizgisindeki engellerle hesaplanır.
Gerçek engelleri yalnız kanal benzetimi kullanır. Planlayıcının önseli raporlanmış engellere
dayanır. Kayıp ve jitter seed/yön/id/deneme anahtarından deterministik üretilir.
Uzak modda yapay DATA kaybı/gecikmesi gateway'de, ACK kaybı/gecikmesi gönderilmeden önce
gateway'de uygulanır. Gerçek LAN kaybı bunun üzerine eklenebilir. Kontrol RPC tekrarları
DATA teslimini garanti etmez ve kayıp DATA'yı sessizce yeniden göndermez.

## 8. Bayt ve zaman sayaçlarını okuma

| Sayaç | Anlamı |
| --- | --- |
| bytes_total | Mantıksal JSON DATA + ACK + state, her datagram için 28 bayt IPv4/UDP başlığı dahil |
| data_bytes / ack_bytes / state_bytes | Bu toplamın bileşenleri; tekrarlar dahil |
| budget_spent | Gönderim + olası ACK için peşin ayrılan bütçe |
| retransmissions | İlk denemeden sonra tekrar gönderilen gözlem sayısı; çift pakette iki olabilir |
| useful_timely_updates | Bitmemiş görevde, önceden bilinmeyen ve mevcut rota üstünde olan yeni engel güncellemesi |
| decision_ms_mean / p95 | Özellik çıkarımı, tahmin, seçim ve gönderim içeren duvar saati karar süresi |
| remote.gateway_wire | Gateway'de gerçekten gönderilen/alınan imzalı UDP çerçeve baytları, kontrol dahil |
| remote.controller_wire | Planlayıcının son karar anındaki çerçeve sayaçları; o cevabın gönderilmesinden önce alınmış snapshot |
| remote.rpc_ms | Kontrol isteği-cevabı süresi, ağ + parçalama + hesaplama + varsa kontrol tekrarları |
| remote.data_ack_rtt_ms | DATA gönderiminden ACK alınmasına kadar gerçek duvar saati, tick işleme ve yapay gecikme dahil |

Yerel bütçe mantıksal DATA+ACK boyutunu kullanır. Uzak bütçe imzalı gerçek DATA/ACK çerçeve
boyutunu kullanır. Durum/kontrol trafiği iki modda da toplam maliyette ölçülür, karar bütçesinin
dışındadır. Bu nedenle iki modun aynı B değeri aynı yararlı yük kapasitesi anlamına gelmez.
Wi-Fi MAC/PHY başlıkları, donanım tekrarları, bağlantı kurma ve OS dışındaki trafik bu sayaçlarda
yoktur. Tam kablosuz ortam maliyeti için ayrı paket yakalama/arayüz istatistiği gerekir.

## 9. Tek bilgisayarda çalıştırma

Proje dizininde Python 3.11+ ile `python -m pip install -r requirements.txt` çalıştırın.
`python run.py` veya Baslat.cmd arayüzü açar. Adres http://127.0.0.1:8765'tir.
Robot kartı veya R1/R2/R3 sekmesi ayrı bilgi haritasını gösterir. Dünya görünümü gerçek ortamı
gösterir; robotların bilmediği engellerin içinden geçen planlı rota iyimser A* sonucudur.
Ayar değişince Uygula & sıfırla seçilmelidir. Oturumu indir güncel snapshot'ı kaydeder.

Testler: `python scripts/run_tests.py` (Python ve Node.js gerekir).
HTTP entegrasyonu: `python scripts/smoke_http.py`.
Yeniden eğitim: `python -m puzzlelink.train`.
Ana deney: `python -m puzzlelink.experiments --repeats 10`.
ML kontrol deneyi: `python scripts/run_ablation.py`.
Raporu üretme: `python scripts/build_report.py`.

## 10. İki bilgisayar için fiziksel hazırlık

İki bilgisayara aynı proje klasörünü ve aynı model dosyalarını kopyalayın. İkisinde de aynı
Python ve bağımlılık sürümlerini kullanın. Eğitilmiş pickle dosyası yalnız bu projenin
ürettiği güvenilir dosya olmalıdır. Yeni deneyi yeniden eğitmek zorunda değilsiniz.

Bu oturumda kullanılan sürümler requirements-lock.txt dosyasındadır. Python 3.11 ile
`python -m pip install -r requirements-lock.txt` kullanarak iki ortamı eşitleyebilirsiniz.
Node.js yalnız arayüz unit testleri için gerekir; iki bilgisayar demosunun çalışma bağımlılığı değildir.

İki bilgisayarı aynı telefon hotspot'una veya aynı yerel Wi-Fi ağına bağlayın.
Laptop 1 robot/gateway ve arayüzdür. Laptop 2 model ve mesaj planlayıcısıdır.
Laptop 2'de `ipconfig` çıktısındaki Wi-Fi IPv4 adresini not edin. Aşağıdaki 192.168.43.20
yalnız örnektir; kendi Laptop 2 adresiniz kullanılmalıdır. İnternet erişimi gerekmez.

Bir ortak anahtar dosyası oluşturun: `python scripts/create_session_key.py --output session.key`.
Bu dosyayı güvendiğiniz yerel bir yolla iki bilgisayara aynı içerikle kopyalayın.
Anahtar en az 16 karakterdir. HMAC, çerçeve doğruluğu/kimliğini denetler, şifreleme sağlamaz.
Anahtarı Git'e veya rapora koymayın; .key dosyaları gitignore içindedir.

Laptop 2'de yalnız yerel deney ağından gelen UDP 9900 trafiğine izin verilmesi gerekir.
Windows Güvenlik Duvarı'nı tümden kapatmayın. Gerekirse yönetici olarak, yalnız Laptop 1'in
IP'sine ve özel ağ profiline bağlı dar bir inbound UDP 9900 kuralı oluşturun. Örnek:
`New-NetFirewallRule -DisplayName PuzzleLink-R-UDP -Direction Inbound -Protocol UDP -LocalPort 9900 -RemoteAddress 192.168.43.10 -Profile Private -Action Allow`.
Bu komut kullanıcı tarafından gerçek IP/adaptör profili kontrol edilerek çalıştırılmalıdır;
geliştirme sırasında güvenlik duvarı ayarı değiştirilmedi. Deney sonunda sadece oluşturduğunuz
kuralı `Remove-NetFirewallRule -DisplayName PuzzleLink-R-UDP` ile kaldırabilirsiniz.

Komut parametreleri için Microsoft'un birincil belgesi:
https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule

Telefon hotspot'unda istemci izolasyonu varsa bilgisayarlar birbirine erişemeyebilir.
Bu durumda istemciler arası erişimi destekleyen başka bir hotspot/yerel erişim noktası kullanın.
Port yönlendirme veya internetten sunucu açma bu deney için gerekmez.

## 11. İki bilgisayarı başlatma: tam komutlar

Önce Laptop 2, proje dizininde:

`python -m puzzlelink.remote --host 0.0.0.0 --port 9900 --key-file session.key`

Konsolda UDP scheduler ready mesajı görünmelidir. Daha dar bağlama için --host olarak
Laptop 2'nin Wi-Fi IPv4 adresi verilebilir. Bu süreç pencere/arayüz açmaz, terminalde çalışır.

Sonra Laptop 1, proje dizininde:

`python -m puzzlelink.server --remote-host 192.168.43.20 --remote-port 9900 --key-file session.key --open`

Laptop 1'in tarayıcısı yine kendi http://127.0.0.1:8765 adresini kullanır. Arayüzde
“uzak UDP planlayıcı” yazmalıdır. Başlat seçildiğinde görev kararını Laptop 2 hesaplar.
Laptop 2'ye gerçek dünya duvarları veya robotların özel gerçek haritası gönderilmez.
Laptop 1'deki arayüz sunucusunu diğer cihazlara açmaya gerek yoktur.

Önce Kanal=Benzetim kapalı seçip Uygula & sıfırla yapın. Böylece yazılımsal kayıp/gecikme
yoktur ve gördüğünüz ağ davranışı fiziksel bağlantı ile uygulamanın işleme davranışıdır.
Sonra aynı seed ve görevlerle benzetim açık koşulunu ayrı kaydedin. Sadece kayıp=0 ve gecikme=0
seçmek, mesafe/engel katkısını kapatmaz; fiziksel temel deney için özel kapalı seçeneğini kullanın.

## 12. Tek bilgisayarda iki süreci önceden sınama

İki terminal açın. Birincide `python -m puzzlelink.remote --host 127.0.0.1 --key-file session.key`,
ikincide `python -m puzzlelink.server --remote-host 127.0.0.1 --key-file session.key --port 8766 --open`.
Bu test aynı uzak kod yolunu iki bağımsız süreç ve UDP uç noktasıyla sınar. Fiziksel hotspot
deneyi sayılmaz. Otomatik uzak HTTP kontrolü `python scripts/smoke_http.py --remote` ile yapılır.

## 13. Ölçümlü iki bilgisayar deneyi

Laptop 2 planlayıcı açıkken Laptop 1'de:

`python scripts/run_remote_experiment.py --host 192.168.43.20 --key-file session.key --repeats 3 --budget 1000 --tick-seconds 0.1 --network-label phone-hotspot --output results/hotspot-baseline`

Bu komut yapay bozulmayı varsayılan olarak kapalı tutar, üç seed'in her birinde dört yöntemi
aynı labirent/rastgele görev ayarıyla çalıştırır. Her koşul ayrı JSON, bütün koşullar summary.json
olarak kaydedilir. Ağ etiketi kullanıcı beyanıdır; program bağlantının Wi-Fi olduğunu tespit etmez.

Kontrollü bozulma eklemek için ayrı dizinde:

`python scripts/run_remote_experiment.py --host 192.168.43.20 --key-file session.key --repeats 3 --budget 1000 --tick-seconds 0.1 --emulate --loss 0.35 --delay 3 --network-label phone-hotspot-plus-emulator --output results/hotspot-impaired`

Ölçümde iki laptop konumu, hotspot modeli, Wi-Fi bandı, mesafe, aradaki engeller, tarih,
işletim sistemi, güç modu ve arka plan trafiği not edilmelidir. Yöntem sırasının etkisini
azaltmak için deneyleri farklı sıralarla ve farklı zaman bloklarında tekrar etmek gerekir.
Sunulan CLI sabit yöntem sırası kullanır; fiziksel ortamda bundan doğan sıra etkisini ayrıca kontrol edin.

Tam paket hesabı gerekiyorsa iki cihazda Wireshark ile `udp.port == 9900` filtresi kullanın.
Gönderilen ve alınan aynı paketi iki kez toplamayın. Yakalama türünün Wi-Fi MAC/PHY tekrarlarını
göstermeyebileceğini rapora yazın. Saat senkronizasyonu olmadan tek yönlü gecikme hesaplamayın.
Tek bilgisayarın monotonik saatiyle ölçülen DATA/ACK RTT daha uygun bir başlangıçtır.

Ana rapora fiziksel ölçüm sonucu eklemek için results/hotspot-* dizinlerini saklayın ve
ölçüm ortamı notlarıyla değerlendirin. Yerel 1.920 çalıştırma otomatik olarak fiziksel ölçüm
yerine geçmez. Bu geliştirme oturumunda ikinci fiziksel bilgisayar/hotspot erişimi olmadığından
o deneyin gerçekleştiği iddia edilmez.

## 14. Sorun giderme

| Belirti | Kontrol |
| --- | --- |
| Scheduler did not respond | Laptop 2 süreci açık mı, IPv4/UDP 9900 doğru mu, anahtar aynı mı? |
| Aynı hotspot, yine erişim yok | İstemci izolasyonu veya yanlış ağ adaptörü olabilir |
| Arayüz yerel UDP yazıyor | Laptop 1 --remote-host ile başlatılmamış olabilir |
| 8765 portu dolu | Önceki sunucuyu Ctrl+C ile kapatın veya --port 8766 kullanın |
| Robot yolu duvarın içinden geçiyor | Robot o duvarı henüz bilmiyor olabilir; R1/R2/R3 bilgisine bakın |
| Hiç DATA yok | Fayda sıfır olabilir veya bütçe bir imzalı DATA+ACK çiftine yetmiyor olabilir |
| ACK var ama tekrar çok | Gerçek ACK kaybı, kısa timeout, tick işleme gecikmesi veya benzetim olabilir |
| Model açılamıyor | Aynı bağımlılık sürümleri ve model şeması; gerekirse eğitimi yeniden çalıştırın |
| Deney uzun sürüyor | Ana deney 1.920 koşul içerir; --repeats 1 yalnız 192 koşulluk hızlı kontroldür |

## 15. Neler doğrulandı, neler insan/ortam gerektiriyor?

Python unit/integration testleri, JavaScript DOM/canvas testleri, yerel ve iki süreçli HTTP
akışı, UDP DATA/ACK, kontrol tekrarı/idempotency, model split ve metrik tekrar hesabı otomatik
doğrulanır. Native tarayıcı görsel kontrol aracı bu Windows tarayıcısında URL güvenliğini
desteklemediği için görsel QA tamamlandı denmez. Arayüzde üç robotun çizim çağrıları ve
etkileşimler DOM/canvas testleriyle denetlenir; bu test piksel seviyesinde görsel inceleme değildir.

Fiziksel iki cihaz/hotspot testi, öğretim üyesi konu onayı, ekip katkı doğrulaması, sınıf
sunumu ve final raporunun teslimi gerçek ortam/insan eylemi gerektirir. Yazılım prototipinin
hazırlanması bu eylemlerin tamamlandığı anlamına gelmez.
