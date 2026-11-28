# Veri Bağı Katmanı Simülatörü

Kullanıcının girdiği mesajı bitlere çevirip gürültülü bir kanaldan geçiren,
hata kontrolü (Parity, CRC) yapan ve ARQ protokolleriyle
(Stop-and-Wait, Go-Back-N) iletimi simüle eden bir Streamlit uygulaması.

## Kurulum (Windows / PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Çalıştırma

Proje klasöründe bir terminal açın (VS Code: `Ctrl+ö` veya Terminal → New Terminal):

```powershell
.venv\Scripts\python.exe -m streamlit run app.py   # arayüzü açar
.venv\Scripts\python.exe -m pytest -v              # testleri çalıştırır
```

Arayüz tarayıcıda `http://localhost:8501` adresinde açılır. Kapatmak için
terminalde `Ctrl+C` basın.

> Not: Bilgisayar yeniden başlatıldıktan sonra ilk açılış birkaç dakika
> sürebilir (paketler ilk kez yükleniyor). Sonraki açılışlar birkaç saniyedir.

## Kullanım

Sol menüden ayarları değiştirin; sonuçlar anında yenilenir.

| Ayar | Ne işe yarar |
|------|--------------|
| Mesaj | Gönderilecek metin |
| Protokol | Stop-and-Wait veya Go-Back-N |
| Hata kontrol yöntemi | CRC-8 veya çift parity |
| Bit hata olasılığı | Kanalda her bitin bozulma olasılığı |
| Çerçeve boyutu | Her çerçevedeki veri biti sayısı |
| Pencere boyutu | Go-Back-N'de cevap beklemeden gönderilen çerçeve sayısı |
| En fazla deneme | Bir çerçeve bu kadar denemede geçemezse iletim durur |
| Sabit seed | Aynı ayarlarla aynı sonucu almak için (sunumda kullanışlı) |
| Kanal hızı | Saniyede kanala konabilen bit sayısı |
| Yayılma gecikmesi | Bir bitin karşı tarafa varma süresi (tek yön) |

## Ölçütler

| Ölçüt | Tanım |
|-------|-------|
| Toplam süre | Tüm gönderimler + cevap beklemeleri (ms) |
| Throughput | Alıcıya **doğru** ulaşan veri biti / toplam süre (bit/s) |
| Kanal verimi | Doğru ulaşan veri biti / kanaldan geçen toplam bit |

Bozuk teslim edilen çerçeveler "doğru bit" sayılmaz. Kontrol bitleri (CRC-8
için çerçeve başına 8 bit) ve tekrar gönderimler kanal verimini düşürür.

**Zaman modeli:** bir gönderimin süresi = `bit sayısı / kanal hızı + 2 × yayılma
gecikmesi`. Stop-and-Wait bu süreyi her çerçevede öder. Go-Back-N bir turda
penceredeki çerçeveleri art arda gönderip tur başına bir kez bekler.

Denemeye değer senaryolar:

- **Go-Back-N'in üstünlüğü:** yayılma gecikmesini 0'dan 200 ms'ye çıkarın.
  Gecikme arttıkça Go-Back-N belirgin şekilde öne geçer (karşılaştırma
  grafikleri). Gecikme 0 iken ise hata varsa Stop-and-Wait daha iyidir:
  beklenecek bir şey olmadığı için GBN'in avantajı kalmaz, yalnızca atılan
  (DISCARD) çerçevelerin maliyeti kalır. Hatasız kanalda ikisi eşittir.
- **Go-Back-N'in bedeli:** hata oranını artırın; gri (DISCARD) parçalar
  çoğalır, kanal verimi düşer. 50 ms gecikmede yaklaşık %8 hatadan sonra
  Go-Back-N, Stop-and-Wait'in gerisine düşer. Bunun bir kısmı modelin
  basitleştirmesinden gelir: modelde gönderici hatayı tur bitince öğrenir,
  gerçek protokol daha erken öğrenir.
- **Parity'nin zayıflığı:** Go-Back-N, Parity, %2 hata, seed 1 → mesaj bozuk
  teslim edilir, çünkü parity çift sayıda bit hatasını göremez. Aynı ayarlarla
  CRC-8 seçince mesaj doğru gelir.
- **CRC'nin maliyeti:** 8 bitlik çerçevede CRC-8 kanalın yarısını kullanır
  (kanal verimi en fazla %50 = 8/16). Çerçeve boyutunu 64 bite çıkarınca bu
  sınır yaklaşık %89'a (64/72) yükselir.
- **Pencere = 1:** Go-Back-N, Stop-and-Wait ile aynı sonucu verir.

## Modüller

| Dosya | Görevi |
|-------|--------|
| `encoding.py` | Metin <-> bit dönüşümü |
| `channel.py` | Gürültülü kanal (bitleri rastgele bozar) |
| `error_control.py` | Parity ve CRC ile hata tespiti |
| `arq.py` | Stop-and-Wait ve Go-Back-N protokolleri |
| `app.py` | Streamlit arayüzü (Plotly grafikleri) |
| `experiments.py` | Rapordaki deneyler (CSV + PNG üretir) |
| `results/` | `experiments.py` çıktıları |
| `tests/` | pytest testleri |

## Deneyler (rapor sonuçları)

Rapordaki tablo ve grafikler `experiments.py` ile üretilir:

```powershell
.venv\Scripts\python.exe experiments.py   # yaklaşık 1 dakika sürer
```

Her nokta, birbirinden uzak 300 farklı seed ile yapılan çalıştırmaların
ortalamasıdır. Betik her çalıştırmada aynı sonuçları verir. Ortak ayarlar:
400 bitlik mesaj, 1000 bit/s, 50 ms yayılma gecikmesi, 8 bitlik çerçeve,
Go-Back-N için pencere 4.

| Deney | Soru | Çıktı |
|-------|------|-------|
| 1 | Stop-and-Wait simülasyonu teorik throughput ile örtüşüyor mu? | `results/exp1_theory.csv`, `.png` |
| 2 | Parity ve CRC-8 hatayı ne sıklıkla kaçırıyor? | `results/exp2_detection.csv`, `.png` |
| 3 | Yayılma gecikmesi protokolleri nasıl etkiliyor? | `results/exp3_delay.csv`, `.png` |
| 4 | Çerçeve boyutunun throughput ve kanal verimine etkisi | `results/exp4_frame_size.csv` |

Öne çıkan sonuçlar:

- Stop-and-Wait simülasyonu teoriyle örtüşüyor; her noktada fark 0.3 bit/s'nin
  altında (ör. %2 hatada 49.8'e karşı 49.9 bit/s).
- %2 hatada parity mesajların %50'sini fark edilmeden bozuk teslim ediyor;
  CRC-8'de bu oran %0.
- Gecikme 0 iken Stop-and-Wait daha iyi (%1 hatada 424'e karşı 345 bit/s);
  50 ms'de Go-Back-N 2.3 kat, 200 ms'de 2.8 kat daha yüksek throughput veriyor.

## Yol Haritası (20 gün)

| Gün | Adım | Çıktı |
|-----|------|-------|
| 1 | Kurulum | venv, requirements, iskelet |
| 2–3 | `encoding.py` | Metni bitlere, bitleri metne çevirme + testler |
| 4–5 | `channel.py` | Bit hata olasılığı (BER) ile rastgele bit çevirme, `seed` desteği + testler |
| 6–8 | `error_control.py` | Çift/tek parity, CRC (polinom bölmesi) ekleme/kontrol + testler |
| 9–12 | `arq.py` | Stop-and-Wait, Go-Back-N (pencere, zaman aşımı, yeniden iletim) + testler |
| 13–16 | `app.py` | Mesaj girişi, BER ayarı, yöntem seçimi, Plotly grafikleri |
| 17–18 | Entegrasyon | Uçtan uca deneme, hata düzeltmeleri |
| 19–20 | Teslim | README, ekran görüntüleri, rapor/sunum |

Bağımlılık sırası: `encoding` → `channel` → `error_control` → `arq` → `app`
