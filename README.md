# VOLT | Güç bütçesi altında LLM inference

**Energy-aware her yükte aynı hizmet kalitesini korumadı.** 64 sanal GPU ve 10.000 istekle, üç rakibini birden karma trafikte 30 seed'in 18'inde geçti. Normal ve ani trafikte daha az enerji tüketti, ancak gecikme koşulunu hiçbir seed'de karşılamadı. Sonuçlar simülasyona ait, veri merkezinden ölçülmüş enerji değil.

## Deney raporu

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

23 Blood testi ve 256 seed'lik ek özellik taraması geçti. `verify` iki istek, tek GPU ve açık/kapalı güç kapısının 70 erişilebilir durumunu taradı. Bu küçük modelin denetimidir, tüm simülatörün ispatı değildir. Aynı seed ile ani trafik deneyinin ayrıntılı JSON çıktısı iki çalıştırmada bayt düzeyinde aynıydı.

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
