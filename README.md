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
  Gecikme 0 iken iki protokol aynı sürede biter; gecikme arttıkça Go-Back-N
  belirgin şekilde hızlanır (karşılaştırma grafikleri).
- **Go-Back-N'in bedeli:** hata oranını artırın; gri (DISCARD) parçalar
  çoğalır, kanal verimi düşer. Throughput eğrisinde iki protokol yüksek hata
  oranında birbirine yaklaşır.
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
| `tests/` | pytest testleri |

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
