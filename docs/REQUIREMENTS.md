# Belgelerden çıkarılan tüm kısıtlar

Kaynaklar: `CSE 476 575 F26 Term project guidelines.pdf` (1 sayfa) ve
`PuzzleLink-R-Proposal.pdf` (1 sayfa ve bir mimari şekli). Her iki belge metin ve sayfa
görüntüsü üzerinden incelendi. Kullanıcı değişikliği: şimdilik tek bilgisayar, çalışan
uygulama ve ajanların görüldüğü düzgün arayüz.

Dersin öğretim üyesi: Prof. Dr. Hasari Çelebi.

## Ders yönergesi: zorunluluklar

| ID | Kısıt | Durum / kanıt |
| --- | --- | --- |
| G01 | AI/ML ve mobil iletişim ağları uygulaması | Görev faydasını öğrenen model, robotlar, UDP ve kanal benzetimi |
| G02 | İnternet mekanizmasını AI ajanları için yeniden tasarlama | Uygulama katmanı mesaj önceliklendirmesi ve güvenilirlik |
| G03 | Seçilebilir alanlar: application, transport, network, data link, physical veya yeni katman | Öneri uygulama katmanını seçer; diğer tüm katmanları değiştirme zorunluluğu yok |
| G04 | Routing, forwarding, addressing, protocols vb. mekanizmalar seçilebilir | UDP üzerinde DATA/ACK ve planlayıcı protokolü |
| G05 | Proje konusunu öğretim üyesi onaylamalı | Onay durumu sağlanan belgelerden bilinmiyor; kullanıcı/öğretim üyesi doğrulamalı |
| G06 | Kod yazılması zorunlu | Python ve JavaScript kaynakları mevcut |
| G07 | Bireysel veya grup olabilir | Öneride 3 kişilik grup seçilmiş |
| G08 | Öneri en çok 1 sayfa ve 1 mimari şekli | Sağlanan öneri 1 sayfa, Figure 1 tek mimari şekil |
| G09 | Öneri teslimi 19 Ekim 2026, 10 puan | Tarih belgeden çıkarıldı; e-posta gönderimi yapılmadı |
| G10 | Öneri alıcısı Arif Burak Dikmen, a.dikmen2022@gtu.edu.tr | Yönergedeki teslim adresi; iletişim kurulmadı |
| G11 | Sunum en çok 30 dakika | `DEMO.md` içinde 28 dakika anlatım + 2 dakika pay planı |
| G12 | Sunum dersin son 7 haftasında | Kesin sınıf tarihi belgede yok; program kullanıcı tarafından doğrulanmalı |
| G13 | Sunum 30 puan | Teslim gereksinimi kaydedildi; sunum henüz yapılmadı |
| G14 | Final raporu 25 Aralık 2026, 60 puan | Üretilen rapor yerel sürümün sonuçları ve kaynak kodlarını içerir |
| G15 | Tüm sonuçlar ve kodlar tek rapor içinde | Rapor: yöntem, sonuç tabloları, tüm ham deney satırları, kaynak kod ekleri ve gömülü CSV/JSON |

## Önerinin teknik taahhütleri

| ID | Gereksinim | Yerel sürümde durum |
| --- | --- | --- |
| P01 | Proje adı: PuzzleLink-R, Task-Aware Message Scheduling and Retransmission for Wireless Robot Agents | Kod ve arayüzde kullanıldı |
| P02 | Grup: Mesut Hakan Taşkıner (254201001059), Sertuğ Kumru (254201001048), Seda Nur Kılıç (254201001066) | Önerideki grup bilgisi, rapora aktarıldı |
| P03 | Kapasitesi sınırlı ve güvenilir olmayan link üzerinde işbirlikçi robotlar | 3 robot, kontrollü kayıp/gecikme ve token bütçesi |
| P04 | Alıcının görevine göre tekli veya çiftli gözlem seçimi | Model, tekli ve en çok 2 gözlem içeren paketleri puanlar |
| P05 | Yeni gönderim, ACK'siz mesajı tekrar gönderme ve erteleme arasında seçim | Ortak aday kümesi, yeni/tekrar sayaçları, sıfır faydada erteleme |
| P06 | Katkı uygulama katmanında, UDP üzerinde | `protocol.py`, `engine.py` |
| P07 | IP routing, Wi-Fi MAC ve fiziksel protokoller değişmeyecek | OS UDP/IP kullanılıyor; alt katman değişikliği yok |
| P08 | Laptop 1 üç robot ve bağımsız haritalar | Yerel simülatör veya uzak mod gateway; 3 bağımsız `Robot.known` |
| P09 | Laptop 2 alıcı başına yeni/ACK'siz kuyruk ve planlayıcı | remote.py bağımsız UDP planlayıcı süreci; gerçek dünya haritası olmadan alıcı/konum anahtarlı kuyruk |
| P10 | Gateway yalnızca hedef robota uygular | DATA robot alanı ile ayrı harita güncellenir |
| P11 | ACK ve robot durumu geri bildirim | Gerçek UDP DATA, ACK ve state datagramları |
| P12 | Gerçek iki laptop, telefon hotspot üzerinden Wi-Fi/UDP | İki uç nokta ve iki süreç modu test edildi; fiziksel iki cihaz/hotspot ölçümü yapılmadı. OPERATIONS.md tam komutları ve deney planını içerir |
| P13 | Robot özelinde mesafe ve engel tabanlı sade kanal | Sanal AP mesafesi + görüş hattındaki engeller ile kayıp; adım tabanlı gecikme/jitter |
| P14 | Yazılımsal bozulma ile fiziksel Wi-Fi ölçümleri ayrılmalı | Arayüz, sonuç metadata ve raporda açık ayrım; fiziksel ölçüm yok |
| P15 | Hafif supervised model | Gradient boosting / random forest kalibrasyon karşılaştırması; seçilen model metadata.json içinde |
| P16 | Gözlem konumu/yaşı, alıcının rota/görev durumu, ACK geçmişi ve son link koşulları | 18 özellik; deneme sayısı, son 32 ACK/timeout olayı, ACK oranı, RTT ve son ACK yaşı kullanılır. Veri azsa raporlanmış haritaya dayalı kanal önseli kullanılır |
| P17 | Tek veya çiftin seyrüsefer faydasını öğrenme | Aynı regresör, aday sayısı ve çift ilişkisi özellikleriyle doğrudan çift tahmini; tekli skorların toplamı kullanılmaz |
| P18 | Eğitim etiketi alternatif teslim kararlarıyla eşleştirilmiş simülasyon | Aynı gerçek harita/konum/yerel bilgi için teslimli ve teslimsiz robot yürütmesi farkı |
| P19 | Görülmemiş harita ve görev senaryolarında değerlendirme | Eğitim 100..125, kalibrasyon 200..209, geliştirme 300..307, son test 400..411, deney 1000..1009. Köşe ve rastgele hedef görevleri |
| P20 | Python grid-world ve A* | `world.py` |
| P21 | Canlı görselleştirme | Türkçe web arayüzü, animasyonlu robotlar/rotalar, bireysel haritalar, kuyruk ve günlük |
| P22 | FIFO + fixed retransmission | `fifo` |
| P23 | Single-message utility + adaptive retransmission | `single` |
| P24 | Pair-aware utility + fixed retransmission | `pair_fixed` |
| P25 | Tam PuzzleLink-R yöntemi | `puzzlelink`: çiftli seçim ve görev/güncellik duyarlı tekrar |
| P26 | Kayıp, gecikme, iletişim bütçesi ve harita değiştirilmeli | Tam faktöriyel 3 düzen × 2 kayıp × 2 gecikme × 2 bütçe × 2 görev × 10 seed × 4 yöntem = 1.920 |
| P27 | Görev tamamlama oranı ve zamanı | Tamamlayanlar ortalaması ve başarısızlık cezalı süre ayrı kaydedilir |
| P28 | Faydalı güncellemelerin zamanında teslimi | `timely_deliveries`, `useful_deliveries`, `useful_timely_updates` ve teslim oranları; tanımlar yöntem belgesinde |
| P29 | ACK ve retry dahil toplam gönderilen bayt | JSON + UDP/IPv4 başlıkları; veri/ACK/state ayrı ve toplam |
| P30 | Tekrar sayısı ve karar gecikmesi | Gözlem bazında tekrar sayısı, kararda duvar saati mean/p95 |
| P31 | Basit yöntemlerin daha iyi olduğu durumlar da raporlanmalı | FIFO'ya karşı hızlı/yavaş koşul sayıları ve tüm ham satırlar raporda |
| P32 | Eğitilmiş model, tekrarlanabilir deney, canlı demo | Model artefaktı, komutlar, seed'ler, CSV/JSON, canlı uygulama |
| P33 | Kaynak kod, değerlendirme ve sınırlamalar final raporunda | `scripts/build_report.py` yeniden üretir |
| P34 | İki gözlemin birlikte teklerden daha fazla yarar sağlayabilmesi | Çift skoru doğrudan öğrenilir. Yalnız engel güncellemesi kullanan kapsamda “iki tekli de anlık rotayı değiştirmiyor ama çift değiştiriyor” iddiası kanıtlanmaz; bunu başardığı iddia edilmez |

## Uygulama kararları ve belge dışında eklenmeyen varsayımlar

- Ders yönergesi belirli programlama dili, arayüz çerçevesi, minimum deney sayısı, belirli
  ML algoritması, belirli grid boyutu, zorunlu rapor dili veya sayfa sayısı istemiyor.
- 23 × 23 grid, 10 seed, 150 adım, yerel HTTP arayüzü ve model hiperparametreleri uygulama
  kararlarıdır; dersin koyduğu kısıtlar gibi sunulmaz.
- Görev boyunca hedef sabittir; koşullar arasında köşe veya rastgele başlangıç/hedefler değişir. unknown=free iyimser planlama ve radius=2 sensör kullanılır.
- Statik dünya varsayımıyla sadece engel gözlemleri paylaşılır. Hareketli engeller, ölçüm
  gürültüsü, bilgi güvenilirliği, yol hakkı/robot çarpışmaları kapsam dışıdır.
- Gözlemler kuyrukta 45 adım yaş veya 4 denemede elenir. Kuyrukta aynı alıcı/hücre yinelenmez.
- Tüm adaylar tek bütçeyi kullanır. Bütçe DATA ve her deneme için ayrılan ACK maliyetidir;
  uplink durum raporları toplam maliyete dahildir fakat planlayıcı bütçesinin dışındadır.
- Model girişindeki loss/delay, son 32 ACK/timeout olayı ile güncellenen kalite kestirimidir.
  Başlangıç önseli yapılandırılan taban kayıp ve raporlanan haritaya dayanır. Gerçek Wi-Fi
  kalitesi ölçülmüş değildir. Gerçek engel haritası planlayıcıya kalite girdisi sağlamaz.

## Henüz dış dünyada tamamlanmamış teslimler

Konu onayının doğrulanması, fiziksel iki bilgisayar/hotspot deneyi, gerçek Wi-Fi ölçüm raporu,
sınıfta sunum ve raporun ders sistemine/ilgili kişiye teslimi. Kullanıcının şimdiki isteği
olan tek bilgisayar sürümü bu işlerin tamamlandığı anlamına gelmez.
