# VOLT | Güç bütçesi altında LLM inference

**Energy-aware her yükte aynı hizmet kalitesini korumadı.** 64 sanal GPU ve 10.000 istekle, üç rakibini birden karma trafikte 30 seed'in 18'inde geçti. Normal ve ani trafikte daha az enerji tüketti, ancak gecikme koşulunu hiçbir seed'de karşılamadı. Sonuçlar simülasyona ait, veri merkezinden ölçülmüş enerji değil.

İlk deneyde yalnızca energy-aware yeni istekleri biriktirmek için bekliyordu. [Kontrollü deneyde](#scheduler-ve-batching-etkilerini-ayırmak) aynı kuralı dört politikaya da uyguladık. Aynı paketleme kuralıyla energy-aware ile deadline-aware arasında ölçülebilir fark kalmadı.

## İlk deney raporu

Her politikaya aynı istekler ve güç sınırları verildi. Her karşılaştırmada gözlem aralığı sıfırdan son politika kuyruğunu boşaltana kadar sürdü. Erken bitiren GPU'lar kalan sürede boşta güç çekti. `comparisons[].energy_aware_wins` şu koşulların **hepsini** gerektirir:

- Karşılaştırılan politikalar aynı sayıda, sıfırdan fazla istek tamamlar. Güç kaynaklı ret veya iptal yoktur. Kapasite reddi yalnızca ortak profil ve beyan edilmiş token sınırına bağlıdır.
- Energy-aware en az rakibi kadar isteği SLO içinde tamamlar. P95 uçtan uca gecikme, ortalama TTFT ve ortalama TPOT artmaz.
- Toplam enerji kesin olarak düşer. Tolerans veya ağırlıklı kalite puanı kullanılmaz.

### 64 GPU, bütçenin yarıya düşmesi

`scenarios/half.csv` ilk 15 saniye 22,4 kW, sonraki 10 saniye 11,2 kW, ardından tekrar 22,4 kW verir. Bir GPU boşta 50 W, aktifken 350 W çeker. Boşta taban yükü 3.200 W olduğundan kesinti sırasında en çok `floor((11200 - 3200) / (350 - 50)) = 26` GPU çalışabilir. 26 GPU çalışırken küme 11 kW çeker.

Karma trafik, seed 42, ortak süre 52,213547 s. Her politika 10.000 isteği ve 1.019.447 çıktı token'ını tamamladı. Ret ve iptal yoktu. Ortak süreye göre hız 191,52 istek/s ve 19.524,57 token/s oldu.

| Politika | Enerji, kJ | J/SLO | SLO içinde | İhlal | TTFT, ms | TPOT, ms | P95, ms | GPU aktif | KV dolu |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FIFO | 1.022,84 | 133,03 | 7.689 | 2.311 | 712,88 | 5,407 | 3.734,96 | %85,36 | %2,068 |
| Least-loaded | 1.023,39 | 133,31 | 7.677 | 2.323 | 710,44 | 5,409 | 3.736,11 | %85,42 | %2,067 |
| Deadline-aware | 1.023,07 | 112,96 | 9.057 | 943 | 359,66 | 5,353 | 2.564,52 | %85,39 | %2,115 |
| Energy-aware | 995,01 | 107,94 | 9.218 | 782 | 347,91 | 5,268 | 2.509,82 | %82,59 | %2,094 |

`--control` her politikayı ayrıca sabit tam güçte çalıştırır ve istekleri kimlikleriyle eşleştirir. Böylece normal batching beklemesiyle güç kesintisinin etkisi ayrılır. Sayılar tekil **isteklerdir**. Trafikte kullanıcı kimliği yoktur.

| Politika | Duraklatılan GPU | Kesinti sırasında en uzun kuyruk | Tam güce göre geç biten | Yeni SLO ihlali | İhlalden kurtulan |
|---|---:|---:|---:|---:|---:|
| FIFO | 38 | 749 | 4.907 | 2.169 | 55 |
| Least-loaded | 38 | 755 | 4.990 | 2.189 | 62 |
| Deadline-aware | 38 | 333 | 4.540 | 855 | 78 |
| Energy-aware | 31 | 321 | 3.154 | 713 | 27 |

Örneğin energy-aware, 2928 numaralı isteği GPU 41'de duraklattı. Tam güçte 15,045311 s'de bitecek istek 15,439050 s'de bitti ve 15,368687 s hedefini kaçırdı. 3011 numaralı istek ise duraklatılmadı. 15,150703 s'de geldi, GPU 5'e atanana kadar 752,779 ms bekledi. Kuyruğun değişmesi bazı istekleri öne geçirdiği için yeni ihlal sayısı, toplam ihlallerin farkı değildir.

### Yük ve seed duyarlılığı

Her satır 0'dan 29'a kadar aynı 30 seed'i kullanır. 42 numaralı ayrıntılı örnek bu taramaya dahil değildir. Tasarruf yüzdesi her seed'in kendi FIFO sonucuna göredir.

| Trafik | Medyan enerji tasarrufu | En az / en çok | FIFO'ya karşı başarı | Least-loaded'a karşı | Deadline-aware'a karşı | Üçüne karşı aynı anda |
|---|---:|---:|---:|---:|---:|---:|
| Normal | %25,69 | %25,12 / %25,99 | 0/30 | 0/30 | 0/30 | 0/30 |
| Ani artış | %19,82 | %19,18 / %20,46 | 0/30 | 0/30 | 0/30 | 0/30 |
| Karma | %2,85 | %2,11 / %3,66 | 30/30 | 30/30 | 18/30 | 18/30 |

Ani artışta seed 42 ile energy-aware, FIFO'ya göre %19,71 daha az enerji harcadı ama 62 ek SLO ihlali üretti. P95 7.172,301 ms'den 7.242,812 ms'ye çıktı. Energy-aware kuyruğu 2.662 isteğe ulaştı. Kesinti olmasaydı zamanında bitecek 2.123 istek geç kaldı.

**Tasarrufun kaynağı:** Energy-aware tek başına en çok 8 ms istek biriktirebilir. Seed 42'de `--coalesce-us 0` ile bu beklemeyi kapatınca FIFO'ya göre enerji farkı her üç yükte de mutlak %0,04'ün altında kaldı. Bu, tasarrufu yalnızca GPU seçim puanına bağlamamak için önemli. Bu deneyde batching kuralı politikanın parçası.

## Scheduler ve batching etkilerini ayırmak

### Deney düzeni

Her seed için aynı gelişleri, istekleri, gerçek çıktı uzunluklarını ve SLO'ları bir kez ürettik. Her hücre soğuk GPU'larla, boş kuyrukla başladı. Scheduler yalnızca giriş uzunluğunu, beyan edilen sınırı ve zaman bilgilerini gördü. `sweep.blood` içindeki tarama 30 seed (0–29) × 3 trafik türü × 3 güç çizelgesi × 6 batching kuralı × 4 scheduler = **6.480 koşum** içerir. Her koşumda 64 sentetik GPU, 5.000 µs temel geliş aralığı ve 10.000 istek var. Hepsi tamamlandı. Aynı trafik ve seed için çıktı token sayısı değişmedi.

- `full`: sürekli 22,4 kW. `half`: ilk deneydeki gibi 15–25 s arasında 11,2 kW. `split`: 12,5–17,5 ve 22,5–27,5 s arasında 11,2 kW. İki kesinti senaryosunun toplam kısıtlı süresi, zaman merkezi ve izin verilen maksimum enerjisi aynı. Gerçek tüketim farklı olabilir.
- Bütün hücreler 90 s üzerinden ölçüldü. En geç biten koşum 78,444 s sürdü. Her hücrede 288 kJ boşta güç tabanı var. İlk raporda süre seed'e göre değiştiğinden yüzdeleri doğrudan karşılaştırmayın. Aynı seed'deki mutlak joule farkları boşta süre eklenince değişmez.
- `single` her isteği ayrı başlatır. `greedy` yalnızca hazır istekleri paketler. `window` aynı paketleme kuralıyla en çok 8 ms biriktirir. Bu üç kuralda scheduler sırayı ve yeni batch için boş GPU'yu seçer. `greedy` ve `window` sıradaki isteği en son açılan batch'e ekler. Dizi veya KV sınırına gelince yeni GPU gerekir. Başlamış batch'e ekleme yapılmaz.
- `policy-now` ve `policy-window` özgün GPU puanını ve paketlemeyi korur, beklemeyi sırasıyla herkes için kapatır ve açar. `legacy` ilk rapordaki birleşik karardır. Bekleme açıkken `--coalesce-us` üst sınırdır. Kuyruk batch boyuna ulaştığında veya sıranın başındaki işin tahmini boş zamanı bittiğinde bekleme sona erer. `--coalesce-us 0` tek istekli çalışma anlamına gelmez.
- Sonuçlar eşleşmiş 30 farkın **aritmetik ortalaması**. Tasarruf her seed için `100 × (referans − aday) / referans`, süre ve SLO farkları `aday − referans`. SLO farkı 10.000 istekte zamanında biten ek istek sayısıdır. Başarı, ilk rapordaki bütün koşulların **aynı seed'de** karşılanmasıdır. Aşağıdaki P95 farkları havuzlanmış isteklerden hesaplanmadı.

### Kuyrukta hazır istekleri paketlemek ile beklemek farklı kararlar

Tek kesintide `single` yerine `greedy` kullanmak 360 eşleşmenin tamamında enerji tasarrufu sağladı. FIFO'da normal, ani ve karma trafikte sırasıyla %6,76, %25,75 ve %30,00 tasarruf oldu. P95 sırasıyla 3,82, 8,62 ve 20,98 saniye azaldı. Ancak aynı sırayla TPOT 0,288, 1,467 ve 1,431 ms uzadı. Modelde eşzamanlı her ek dizi decode adımını %12 uzatır. Hiçbir politika bu geçişte tüm kalite koşullarını birlikte sağlayamadı.

Aşağıda **scheduler sabit**, karşılaştırma `window` ile `greedy` arasında. Tek kesinti, energy-aware. Süreler ms. J/SLO her seed'in toplam enerjisinin zamanında biten istek sayısına oranıdır.

| Trafik | İstek/batch | Tasarruf | J/SLO | Δ TTFT | Δ TPOT | Δ P95 | Δ SLO | Başarı |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Normal | 1,15 → 2,35 | %22,23 | 94,61 → 73,56 | +24,26 | +0,453 | +14,13 | +2,2 | 0/30 |
| Ani artış | 1,92 → 3,60 | %15,28 | 143,76 → 121,99 | +19,49 | +0,257 | +17,43 | −8,8 | 0/30 |
| Karma | 2,52 → 3,05 | %2,53 | 126,68 → 122,37 | −11,01 | −0,081 | −73,89 | +82,1 | 16/30 |

Bekleme her üç çizelgede ve dört politikada da enerjiyi düşürdü. Bu, düşük enerji ile eşit kalitenin birlikte sağlandığı anlamına gelmiyor. Normal ve ani trafikte tek kesintide yukarıdaki 60 eşleşmenin hepsinde TPOT uzadı. 8 ms sınırı yalnızca istek biriktirme içindir. Paylaşılan prefill ve kuyruk süreleri nedeniyle TTFT artışı 8 ms'yi geçebilir. Karma trafikte tasarruf %1,99–3,28 arasındaydı. P95 10 seed'de, TTFT 8 seed'de kötüleşti ve 9 seed'de daha az istek zamanında bitti. Bu kümeler örtüşüyor.

### Scheduler tek başına ne değiştiriyor?

Tek kesintide **`window` sabit**, referans FIFO. Süreler ms.

| Trafik | Aday | Tasarruf | Δ TTFT | Δ P95 | Δ SLO | Başarı |
|---|---|---:|---:|---:|---:|---:|
| Normal | Least-loaded | −%0,058 | +0,13 | +0,78 | +1,4 | 0/30 |
| Normal | Deadline-aware veya energy-aware | %0,031 | −0,05 | +0,23 | +1,9 | 5/30 |
| Ani artış | Least-loaded | −%0,015 | −3,58 | −13,43 | +5,5 | 4/30 |
| Ani artış | Deadline-aware veya energy-aware | %0,018 | −0,62 | +63,38 | −45,9 | 0/30 |
| Karma | Least-loaded | < %0,001 ek tüketim | −0,62 | −3,30 | +1,5 | 3/30 |
| Karma | Deadline-aware veya energy-aware | %0,332 | −419,53 | −1.332,81 | +1.502,6 | 30/30 |

**Enerji puanının tek başına üstün olduğu hipotezi desteklenmedi.** `single`, `greedy` ve `window` altında deadline-aware ile energy-aware 810 eşleşmenin hepsinde aynı ölçümleri verdi. İkisi de mutlak deadline sırasını kullanıyor. Özdeş boş GPU'lar arasında ikisi de yükleme maliyeti düşük olanı seçer. Enerji puanı ancak açık batch'leri de seçebildiğinde farklı kararlar verebilir. `policy-now` ile karma trafikte energy-aware, deadline-aware'dan ortalama 44,5 J **fazla** tüketti ve 0/30 başarı elde etti. `policy-window` ile %2,10 tasarruf ve 16/30 başarı gördük. Bu ikinci karşılaştırmada scheduler paketlemeyi de değiştiriyor.

`single` ile aynı trafik ve seed'de tüm politikaların ve güç çizelgelerinin enerjileri eşitti. Bütün GPU'lar bir kez yüklendi, aynı miktarda seri iş yaptı ve duraklatma sırasında yalnızca boşta güç çekti. Buna rağmen karma yükte tek kesintide deadline sırası FIFO'ya göre P95'i 430 ms azalttı ve ortalama 894 ek isteği zamanında bitirdi.

İlk deneydeki karma yük farkını iki adıma bölebiliriz. FIFO `policy-now` → energy-aware `policy-now` ile **0,266 kJ**, ardından energy-aware `policy-window` ile **28,308 kJ** ek tasarruf var. Bu sırayla toplam 28,574 kJ farkın %99,07'si bekleme adımında oluşuyor. Sıra önemli. Ortak paketlemede `greedy` → `window` tasarrufu FIFO'da 25,492 kJ, energy-aware'da 28,864 kJ. Aradaki 3,372 kJ fark iki kararın etkileşimi. Tasarrufun sabit bir oranını her durumda tek bir karara atfedemeyiz.

### Aynı süreli kesintiler aynı sonucu vermedi

Ani trafikte energy-aware ve `window` sabitken:

| Güç | Ortalama tepe kuyruk | P95, ms | SLO içinde | J/SLO |
|---|---:|---:|---:|---:|
| Tam | 1.582 | 2.298 | 7.298 | 91,47 |
| Tek kesinti | 2.635 | 7.122 | 5.222 | 121,99 |
| İki kesinti | 1.911 | 2.699 | 6.587 | 98,82 |

Tek kesinti tam güce göre %4,59 daha az enerji tüketti ama zamanında biten istek başına maliyet arttı. Kesintiyi bölmek tek kesintiye göre %2,12 daha fazla enerji harcarken P95'i 4,42 s düşürdü. İki kısa kesinti arasında tam güç geri geldiği için trafik artışıyla örtüşme değişti. Bu sonuç her kesintiyi bölmenin yararlı olacağını göstermez. Normal trafikte aynı değişiklik P95'i 0,39 ms uzattı. Karma trafikte `window` ile `greedy` karşılaştırmasının başarı sayısı tam güçte 30/30, iki kısıtlı çizelgede de 16/30 oldu.

Bunlar sentetik, homojen bir havuzun sonuçları. Güç modeli batch genişliğine göre aktif watt değerini değiştirmiyor. Kazanç, aktif GPU süresinden geliyor. 30 seed üretilen trafiklerin değişkenliğini gösterir, gerçek donanımın belirsizliğini ölçmez.

### Kontrollü deneyi tekrarlama

```sh
make baseline    # 654e52f sürümünden 90 JSON satırının SHA-256 özetiyle karşılaştırır
make study       # .data/study.csv ve .data/contrasts.csv
sha256sum .data/study.csv .data/contrasts.csv

# Özel deney: altı kuraldan istediklerinizi tekrarlanan --batching ile seçin.
bin/volt --workload mixed --seed 10 --horizon-us 90000000 --power scenarios/split.csv \
  --batching single --batching greedy --batching window --control
```

`study.csv` her koşumu ayrı verir. `contrasts.csv` 540 karşılaştırmayı içerir. `vs` hangi tek alanın referans değerine döndüğünü gösterir: scheduler, batching veya güç. `legacy` birleşik referanstır. `cheaper` yalnızca enerjisi azalan, `wins` ayrıca kaliteyi koruyan seed sayısıdır. Blood 0.0.20 ile WSL2'de elde edilen SHA-256 özetleri:

```text
f46dfe62a8bce7dcc4df0aa229dfa5514f75d785a08accd8458965a1892ea088  .data/study.csv
a4ca9ec2ae986569327cf82165761f0eb4c18576a987a28a9f4eb4b6655bff36  .data/contrasts.csv
```

`--batching` olmadan eski JSON biçimi ve kararlar korunur. Seçim yapıldığında JSON'da `groups[].batching`, `groups[].runs` ve `groups[].comparisons` bulunur. Tüm gruplar aynı iş yükünü ve ortak ölçüm süresini kullanır. `--control` seçilen kuralla tam güçte tekrar oynatır. `--study` yalnızca sabit tarama içindir, başka seçenek kabul etmez.

### Çalışma süresi ve bellek

WSL2, Ubuntu 24.04, i5-12450H, Blood 0.0.20, Clang 18.1.3. `make benchmark` her boyutta tek bir native süreç çalıştırır. Sentetik karma yük üretimi, 64 GPU'da dört ayrı politika, tam güç, seed 42, P95 ve JSON çıktısı dahildir. Derleme, `--details` ve `--control` hariçtir. Bunlar tek koşum ölçümleridir.

| İstek | Duvar saati | Tepe RSS, KiB |
|---:|---:|---:|
| 10.000 | 0,02 s | 2.688 |
| 100.000 | 0,14 s | 7.680 |
| 1.000.000 | 1,77 s | 57.856 |

`make bench` ayrı bir Blood mikrobenchmark'ıdır. Hazır 1.000 istek, ani artış ve energy-aware için beş örnekte medyan 306.689 ns/iterasyon, P95 325.669 ns/iterasyon ölçüldü. Tablodaki RSS yalnızca `bin/volt` sürecinin GNU time ölçümüdür.

## Yeniden çalıştırma

Çekirdek, scheduler'lar, trafik üretimi, testler, raporlama ve CLI Blood ile yazıldı. Simülasyon fiziksel GPU, ağ erişimi veya gerçek zamanlı bekleme gerektirmez. Python yalnızca harici ölçüm ve iz formatlarını dönüştürür.

Linux x86-64-v3 veya WSL2 altında [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20), Clang 16+, Make, Git ve GNU time gerekir. Derleyici sürümü `package.blood` içinde, test bağımlılığı `verify` ise `package.lock` içinde sabit. Bu makinede `tools/blood`, WSL kullanıcısının `~/.local/opt/volt` kurulumunu bulur. Başka bir bilgisayarda PATH üzerindeki `blood` ve `BLOOD_CC` kullanılabilir.

Windows sürücüsünde WSL'nin DrvFS izinleri, salt okunur bağımlılık dosyalarını çalıştırılabilir gösterir. Blood bu farkı haklı olarak reddeder. `make` hedefleri `rsync` ve `flock` ile yalnızca Blood kaynaklarını ve kilidi Linux önbelleğine eşler. Bağımlılık doğrulaması açık kalır. `bin/volt` proje dizinine yazılır. Komutları proje kökünden, WSL kabuğunda çalıştırın:

```sh
make deps                 # İlk kurulumda verify paketini getirir
make test check build
bin/volt --help
bin/volt --gpus 1 --profile profiles/hand.json --trace scenarios/hand.csv --scheduler fifo --details
bin/volt --gpus 1 --profile profiles/hand.json --trace scenarios/capacity.csv --details
bin/volt --gpus 64 --workload mixed --requests 10000 --seed 42 --power scenarios/half.csv --control --details > mixed.json
make bench
make benchmark
```

Dört politikayı tek çalıştırmada karşılaştırmak için `--scheduler` vermeyin. Ayrı çalıştırmalarda `--horizon-us` ile aynı asgari gözlem süresini seçin. Son istek bu süreyi aşarsa simülasyon işi kesmeden tamamlar. Karşılaştırmadan önce çıktıdaki `horizon_us` değerlerini eşitleyin.

```sh
mkdir -p .data
for mix in normal burst mixed; do
  for seed in $(seq 0 29); do
    bin/volt --workload "$mix" --seed "$seed" --requests 10000 --gpus 64 --power scenarios/half.csv
  done
done > .data/seed-sweep.jsonl
```

### Girdiler ve karar kuralları

- Varsayılan sentetik GPU: 24 GiB VRAM, 16 GiB model, KV için token başına 128 KiB, 32.768 token bağlam, 8 eşzamanlı dizi. Soğuk yükleme 300 ms, prefill token başına 80 µs. Tek dizide decode adımı 4 ms, ek dizi başına %12 uzar. `--profile` aynı şemadaki başka bir JSON profilini havuzun tamamına uygular.
- `normal` geliş aralığını `0..2 × gap_us` aralığından eşit olasılıkla seçer. `burst` isteklerin ortadaki üçte birinde aralığı sekize böler. `mixed` yaklaşık dörtte bir uzun istek içerir. Kısa isteklerde 32–352 giriş, 16–96 çıktı, 128 çıktı sınırı ve 0,6–1,5 s SLO vardır. Uzun isteklerde bunlar 512–2.048, 96–384, 512 ve 3–6 s'dir.
- `--trace` CSV başlığı `arrival_us,input_tokens,output_tokens,max_new_tokens,slo_us`. Zaman sıfırdan itibaren µs, geliş sırası azalmayan, SLO gelişe göre süredir. `output_tokens` yalnızca yürütme motorundadır. Scheduler beyan edilmiş `max_new_tokens` sınırını bilir, gerçek bitiş uzunluğunu bilmez. Her dizi için giriş ve beyan edilen üst sınır kadar KV yeri ayrılır. Tek başına sığmayan iş reddedilir, geçici dolulukta kuyrukta kalır.
- `--power` CSV başlığı `at_us,budget_mw`. İlk zaman sıfır, devamı kesin artan olmalıdır. Boşta güç tabanının altı fiziksel olarak olanaksız sayılır. Kesintide yüksek numaralı aktif GPU'lar önce durur. Kısmi adım ve KV korunur. Boşalan güç önce duraklatılmış işlere gider. Son bütçe tek bir aktif GPU'ya bile yetmiyorsa çalışanlar iptal, bekleyen ve yeni işler ret alır.
- FIFO geliş sırası ve ilk uygun GPU'yu kullanır. Least-loaded aynı sırada en az dizi atanmış açık batch'i veya boş GPU'yu seçer, eşitlikte geçmiş atama sayısına bakar. Deadline-aware en yakın mutlak bitiş hedefini ve tahmini en erken bitirecek GPU'yu seçer. Energy-aware aynı hedef sırasını kullanır. Tahmini ek dinamik enerjiye, batch'in en erken hedefindeki tahmini gecikmenin aktif güçle çarpımının sekiz katını ekler. Tahmin dizi başına `min(64, max_new_tokens)` token'dır. 8 ms biriktirme süresi tahmini kalan süreyle sınırlıdır.
- Batch başladıktan sonra yeni dizi eklenmez. Prefill maliyeti toplam girişle orantılıdır. İlk token ilk decode adımının sonunda çıkar. Kısa diziler tamamlandıkça batch daralır. Motor ilk token'a veya sıradaki dizi çıkışına atlar ve aradaki token basamaklarının KV alanını toplar. Aynı anda önce mevcut işin adımı tamamlanır, sonra güç değişir, duran işler sürer, yeni işler alınır. Eşit öncelikte ilk gelen istek öndedir.

### Rapor alanları ve doğrulama

`runs[].windows` her bütçe döneminde aktif GPU, askıdaki GPU ve kuyruk tepe değerlerini ve enerjiyi gösterir. `--details` ile `requests` sonuca bağlanma sırasındadır. `id` sıfır tabanlı geliş sırasıdır. `waited` başlangıca kadar bekleyen, `interrupted` başladıktan sonra durdurulan istek sayısıdır. İkisi örtüşebilir. `control.slower` aynı istek tam güçte daha erken bittiyse artar.

`mean_ttft_us` gelişten ilk token'a kadardır. `mean_tpot_us`, en az iki token üreten tamamlanmış isteklerde `(bitiş − ilk token) / (çıktı − 1)` değerlerinin aritmetik ortalamasıdır. P95 en yakın sıra yöntemiyle tamamlanmış uçtan uca sürelerden hesaplanır. `slo_violations` yalnızca geç tamamlanan işlerdir. Ret ve iptal ayrıdır. Paydası sıfır olan oran `null` döner.

`gpu_utilization` model yükleme dahil aktif GPU süresinin toplam GPU süresine oranıdır. `kv_occupancy` prefill sonunda yazılan girişleri ve ardından üretilen token'ları sayar. `kv_reserved` ayrılan üst sınırı sayar. İkisi de zaman ağırlıklı ve KV kapasitesine göredir. Her aralıkta `mW × µs = nJ` hesabı tam sayıyla yapılır. `joules_per_slo` boşta tüketim dahil toplam enerjiyi zamanında biten istek sayısına böler. Güç yalnızca GPU'lar içindir, CPU, ağ ve soğutma dahil değildir.

Tek GPU örneğinde 1 ms boşta, 12 ms aktif süre vardır. `10 W × 0,001 s + 50 W × 0,012 s = 0,61 J`. İki istek 10 ve 13 ms'de biter. Ortalama TTFT 9 ms, TPOT 2 ms, P95 11 ms, bir istek SLO içindedir. Kapasite örneğinde dört isteğin biri reddedilir.

27 Blood testi ve 256 seed'lik ek özellik taraması geçti. `verify` iki istek, tek GPU ve açık/kapalı güç kapısının 70 erişilebilir durumunu taradı. Bu küçük modelin denetimidir, tüm simülatörün ispatı değildir. Aynı seed ile çoklu batching ve tam güç kontrolü içeren ayrıntısız JSON çıktısı iki çalıştırmada bayt düzeyinde aynıydı.

## Gerçek iz ve yerel kalibrasyon

```sh
python3 tools/azure.py
bin/volt --gpus 64 --trace .data/azure.csv
bin/volt --gpus 64 --trace .data/azure.csv --profile profiles/rtx4050.json
```

[Microsoft Azure konuşma izi](https://github.com/Azure/AzurePublicDataset/blob/77ed9f007086c68a9780a2091a1259523fef508d/AzureLLMInferenceDataset2023.md), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [Splitwise, ISCA 2024](https://www.microsoft.com/en-us/research/publication/splitwise-efficient-generative-llm-inference-using-phase-splitting/). Dönüştürücü sabit bir revizyondaki dosyanın SHA-256 değerini doğrular, ilk zaman damgasını sıfıra çeker ve sıra ile token sayılarını korur. 19.366 isteğin hiçbiri atılmadı. 8.192 çıktı sınırı ve 10 s SLO deney varsayımıdır, Microsoft ölçümü değildir.

Sentetik profilde dört politika da 4.088.665 token üretti ve bütün SLO'ları karşıladı. Energy-aware, FIFO'dan %0,91 daha az enerji kullandı ama P95 1.893,28 ms'den 1.971,42 ms'ye çıktı. Yerel profilin 64 sanal kopyasında bir istek bağlam sınırını aştı. Geri kalan 19.365 istek de 10 s hedefini kaçırdı. Bu profilde J/SLO tanımsızdır.

`profiles/rtx4050.json` mevcut yerel `bench_win.py` defterindeki `Q02-winner-final` koşumundan türetildi. Yeni model çalıştırılmadı. Aynı özel kayıtla yeniden üretmek için:

```sh
python3 tools/calibrate.py "$LEDGER" --name Q02-winner-final --context 16384 --kv-bytes 24208 --snapshot-power -o profiles/rtx4050.json
```

- RTX 4050 Laptop, Inkling-2-Mini IQ4_XS, llama.cpp b12728, karma CPU/GPU yürütme, q8_0 KV ve tek dizi. Sunucuda 50,6 prefill token/s ve altı koşumda medyan 14,44 decode token/s. 30,39 s süreç başlangıcından sağlık kontrolüne kadar geçen süredir, saf model yükleme süresi değildir.
- 6.141 MiB VRAM ve 5.743 MiB cihaz tepe kullanımı ölçüldü. Aynı bağlam ve mikro-batch için GPU KV tahsisi 378,25 MiB. 16.384 token'a bölündüğünde 24.208 bayt/token eder. Kalan 5.365 MiB rezerv başka GPU kullanımını da kapsar. Doğrusal yaklaşım [kayan pencere KV tahsisini](https://github.com/ggml-org/llama.cpp/blob/ea7229481/src/llama-kv-cache-iswa.cpp#L69-L81) tam modellemez.
- 17,70 W ve 29,61 W başlangıç ve bitişteki iki `nvidia-smi` örneğidir. Boşta ve aktif dönemlerin zaman ortalamaları değildir. Bu nedenle yerel profilin enerji sonucu fiziksel ölçüm olarak kullanılamaz. Ayrı güç ölçümleri için `--snapshot-power` yerine `--power-mw IDLE ACTIVE` verilebilir.

[Vidur](https://github.com/microsoft/vidur) iz ve profil yaklaşımı için referanstır. [ConServe](https://arxiv.org/abs/2612.21567) ayrık prefill/decode güç kontrolünü, [ETCInfer](https://arxiv.org/abs/2609.15230) soğutma ve termal kontrolü ele alır. VOLT bu sistemlerin yeniden üretimi değildir. Aynı GPU'da statik batch, iki güç seviyesi ve doğrusal süreler kullanır.
