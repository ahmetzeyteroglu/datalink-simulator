# app.py
# Streamlit arayüzü: kullanıcının mesajını bitlere çevirir, seçilen ARQ protokolüyle
# gürültülü kanaldan gönderir ve sonuçları Plotly grafiğiyle gösterir.
# Çalıştırmak için: streamlit run app.py
#
# Hesap yapan fonksiyonlar (run_simulation, received_text, ...) arayüzden ayrı tutuldu;
# böylece pytest onları Streamlit açmadan test edebilir.

import plotly.graph_objects as go
import streamlit as st

from encoding import text_to_bits, bits_to_text
from channel import find_error_positions
from arq import split_into_frames, stop_and_wait, go_back_n


# Grafik renkleri: ACK yeşil (kabul), NAK kırmızı (bozuk), DISCARD gri (atıldı).
RESULT_COLORS = {"ACK": "#0aac23", "NAK": "#dc3c3d", "DISCARD": "#8c8c8c"}
RESULT_LABELS = {"ACK": "ACK (kabul)", "NAK": "NAK (bozuk)", "DISCARD": "DISCARD (atıldı)"}

# Karşılaştırma grafiklerinde her protokolün sabit rengi.
PROTOCOLS = ["Stop-and-Wait", "Go-Back-N"]
PROTOCOL_COLORS = {"Stop-and-Wait": "#257de0", "Go-Back-N": "#f47230"}


# ---------------------------------------------------------------------------
# HESAP FONKSİYONLARI
# ---------------------------------------------------------------------------

# Seçilen protokolle simülasyonu çalıştırır ve arq.py'nin sonuç sözlüğünü döndürür.
# bit_rate: kanal hızı (bit/s), propagation_delay: tek yön yayılma gecikmesi (ms).
# Örnek: run_simulation(bits, "Go-Back-N", "crc", 0.01, 8, 4, 10, 42, 1000, 50)
def run_simulation(bits, protocol, method, error_rate, frame_size,
                   window_size, max_attempts, seed, bit_rate=1000, propagation_delay=0.0):
    if protocol == "Stop-and-Wait":
        return stop_and_wait(bits, frame_size=frame_size, error_rate=error_rate,
                             method=method, max_attempts=max_attempts, seed=seed,
                             bit_rate=bit_rate, propagation_delay=propagation_delay)
    elif protocol == "Go-Back-N":
        return go_back_n(bits, frame_size=frame_size, window_size=window_size,
                         error_rate=error_rate, method=method,
                         max_attempts=max_attempts, seed=seed,
                         bit_rate=bit_rate, propagation_delay=propagation_delay)
    else:
        raise ValueError("Protokol 'Stop-and-Wait' veya 'Go-Back-N' olmalı.")


# Alınan bitleri metne çevirir.
# İletim yarıda kesildiyse bit sayısı 8'in katı olmayabilir; eksik kalan son
# baytı atıp gelen kısmı çeviririz.
# Örnek: received_text([0, 1, 0, 0, 0, 0, 0, 1, 1, 0]) -> "A"
def received_text(bits):
    full_length = len(bits) - len(bits) % 8
    return bits_to_text(bits[:full_length])


# Alıcıya DOĞRU ulaşan veri biti sayısını bulur.
# Çerçeve çerçeve karşılaştırılır: tek biti bile bozuk olan çerçeve işe yaramaz,
# o yüzden hiç sayılmaz. Hiç gelmeyen çerçeveler de sayılmaz.
# Örnek: sent=[1,0,1,1, 0,0,1,0], received=[1,0,1,1, 0,1,1,0], frame_size=4 -> 4
#        (ilk çerçeve doğru, ikincide 1 bit bozuk)
def count_correct_bits(sent_bits, received_bits, frame_size):
    sent_frames = split_into_frames(sent_bits, frame_size)
    received_frames = split_into_frames(received_bits, frame_size)

    correct_bits = 0
    for i in range(len(received_frames)):
        if received_frames[i] == sent_frames[i]:
            correct_bits += len(sent_frames[i])
    return correct_bits


# İletimin başarım ölçütlerini hesaplar.
#   "correct_bits"       : alıcıya doğru ulaşan veri biti
#   "throughput"         : saniyede doğru teslim edilen veri biti (bit/s)
#   "channel_efficiency" : kanaldan geçen bitlerin ne kadarı işe yarayan veriydi (0-1)
#                          Kontrol bitleri, tekrar gönderimler, atılan ve bozuk
#                          teslim edilen çerçeveler bu oranı düşürür.
# Örnek: 16 bit doğru, 32 bit gönderildi, 200 ms sürdü
#   -> throughput = 16 / 0.2 = 80 bit/s, channel_efficiency = 16 / 32 = 0.5
def compute_metrics(sent_bits, result, frame_size):
    correct_bits = count_correct_bits(sent_bits, result["received_bits"], frame_size)

    throughput = 0.0
    if result["total_time"] > 0:
        throughput = correct_bits / (result["total_time"] / 1000)

    channel_efficiency = 0.0
    if result["total_bits_sent"] > 0:
        channel_efficiency = correct_bits / result["total_bits_sent"]

    return {
        "correct_bits": correct_bits,
        "throughput": throughput,
        "channel_efficiency": channel_efficiency,
    }


# Aynı ayarlarla iki protokolü de çalıştırıp ölçütlerini yan yana döndürür.
# Dönen sözlük: {"Stop-and-Wait": {"total_time": ..., "throughput": ..., ...},
#                "Go-Back-N":     {...}}
def compare_protocols(bits, method, error_rate, frame_size, window_size,
                      max_attempts, seed, bit_rate, propagation_delay):
    comparison = {}
    for protocol in PROTOCOLS:
        result = run_simulation(bits, protocol, method, error_rate, frame_size,
                                window_size, max_attempts, seed, bit_rate,
                                propagation_delay)
        metrics = compute_metrics(bits, result, frame_size)
        metrics["total_time"] = result["total_time"]
        metrics["total_transmissions"] = result["total_transmissions"]
        comparison[protocol] = metrics
    return comparison


# Hata oranı arttıkça iki protokolün ortalama throughput'unu hesaplar.
# Her hata oranı için "runs" kez farklı seed'le çalıştırılıp ortalama alınır.
# Seed'ler birbirinden uzak seçilir (i * 100000); yakın seed'ler neredeyse
# aynı rastgele sayıları ürettiği için ortalamayı yanıltır.
# Dönen sözlük: {"Stop-and-Wait": [throughput, ...], "Go-Back-N": [...]}
#   (listelerin sırası error_rates ile aynıdır)
def throughput_sweep(bits, method, frame_size, window_size, max_attempts,
                     bit_rate, propagation_delay, error_rates, runs):
    sweep = {}
    for protocol in PROTOCOLS:
        averages = []
        for error_rate in error_rates:
            total = 0.0
            for i in range(runs):
                result = run_simulation(bits, protocol, method, error_rate, frame_size,
                                        window_size, max_attempts, i * 100000,
                                        bit_rate, propagation_delay)
                total += compute_metrics(bits, result, frame_size)["throughput"]
            averages.append(total / runs)
        sweep[protocol] = averages
    return sweep


# Her çerçevenin kaç kez ACK, NAK ve DISCARD aldığını sayar (grafik için).
# Örnek: log = [{"frame": 0, "result": "NAK"},
#               {"frame": 0, "result": "ACK"},
#               {"frame": 1, "result": "ACK"}],  frame_count = 2
#   -> {"ACK": [1, 1], "NAK": [1, 0], "DISCARD": [0, 0]}
def count_results_per_frame(log, frame_count):
    # Her sonuç türü için çerçeve sayısı kadar sıfırdan oluşan bir liste.
    counts = {}
    for result in RESULT_COLORS:
        counts[result] = [0] * frame_count

    # Kaydın sonucu hangi listeye, çerçeve numarası listenin hangi elemanına bakılacağını söyler.
    for entry in log:
        counts[entry["result"]][entry["frame"]] += 1

    return counts


# Çerçeve başına gönderim sayısını yığılmış (stacked) çubuk grafik olarak çizer.
# Her çubuk bir çerçeve; renkli parçalar o çerçevenin ACK/NAK/DISCARD sayıları.
def build_frame_chart(counts, frame_count):
    frame_numbers = list(range(frame_count))
    figure = go.Figure()

    for result in RESULT_COLORS:
        figure.add_trace(go.Bar(
            x=frame_numbers,
            y=counts[result],
            name=RESULT_LABELS[result],
            marker_color=RESULT_COLORS[result],
            # Saydam kenar çizgisi parçalar arasında ince bir boşluk bırakır.
            marker_line_width=2,
            marker_line_color="rgba(0,0,0,0)",
            hovertemplate="Çerçeve %{x}<br>%{y} kez<extra>" + result + "</extra>",
        ))

    figure.update_layout(
        barmode="stack",
        bargap=0.3,
        title="Çerçeve başına gönderim",
        xaxis_title="Çerçeve numarası",
        yaxis_title="Gönderim sayısı",
        legend_orientation="h",
        legend_y=-0.2,
    )
    figure.update_xaxes(dtick=1)
    figure.update_yaxes(dtick=1)
    return figure


# İki protokolün tek bir ölçütünü (ör. süre) yan yana çubuklarla çizer.
# value_key: compare_protocols sonucundaki anahtar, ör. "total_time".
def build_comparison_chart(comparison, value_key, title, unit):
    figure = go.Figure()
    for protocol in PROTOCOLS:
        value = comparison[protocol][value_key]
        figure.add_trace(go.Bar(
            x=[protocol],
            y=[value],
            name=protocol,
            marker_color=PROTOCOL_COLORS[protocol],
            text=[f"{value:.0f} {unit}"],
            textposition="outside",
            hovertemplate="%{x}<br>%{y:.1f} " + unit + "<extra></extra>",
        ))

    figure.update_layout(title=title, yaxis_title=unit, showlegend=False,
                         bargap=0.5, height=350)
    # Çubuğun üstündeki yazı kesilmesin diye üstte biraz boşluk bırak.
    largest = 0
    for protocol in PROTOCOLS:
        if comparison[protocol][value_key] > largest:
            largest = comparison[protocol][value_key]
    figure.update_yaxes(range=[0, largest * 1.2 + 1])
    return figure


# Hata oranına göre throughput eğrisini iki protokol için çizer.
def build_sweep_chart(error_rates, sweep):
    percentages = []
    for rate in error_rates:
        percentages.append(rate * 100)

    figure = go.Figure()
    for protocol in PROTOCOLS:
        figure.add_trace(go.Scatter(
            x=percentages,
            y=sweep[protocol],
            name=protocol,
            mode="lines+markers",
            line_width=2,
            marker_size=8,
            line_color=PROTOCOL_COLORS[protocol],
            hovertemplate="Hata %{x:.0f}%<br>%{y:.0f} bit/s<extra>" + protocol + "</extra>",
        ))

    figure.update_layout(
        title="Hata oranına göre throughput (ortalama)",
        xaxis_title="Bit hata olasılığı (%)",
        yaxis_title="Throughput (bit/s)",
        hovermode="x unified",
        legend_orientation="h",
        legend_y=-0.2,
    )
    figure.update_yaxes(rangemode="tozero")
    return figure


# ---------------------------------------------------------------------------
# ARAYÜZ
# ---------------------------------------------------------------------------

# Streamlit sayfasını çizer. Kullanıcı bir ayarı değiştirdikçe Streamlit bu
# fonksiyonu baştan çalıştırır, yani simülasyon her değişiklikte yenilenir.
def main():
    st.set_page_config(page_title="Veri Bağı Simülatörü", layout="wide")
    st.title("Veri Bağı Katmanı Simülatörü")
    st.caption("Mesaj → bitler → gürültülü kanal → hata kontrolü → ARQ ile yeniden gönderim")

    # --- Sol menü: ayarlar ---
    st.sidebar.header("Ayarlar")
    message = st.sidebar.text_input("Mesaj", "Merhaba")
    protocol = st.sidebar.radio("Protokol", ["Stop-and-Wait", "Go-Back-N"])

    method_label = st.sidebar.radio("Hata kontrol yöntemi", ["CRC-8", "Parity (çift)"])
    if method_label == "CRC-8":
        method = "crc"
    else:
        method = "parity"

    error_rate = st.sidebar.slider("Bit hata olasılığı", 0.0, 0.2, 0.02,
                                   step=0.005, format="%.3f")
    frame_size = st.sidebar.select_slider("Çerçeve boyutu (bit)", [8, 16, 32, 64], value=8)

    window_size = 4
    if protocol == "Go-Back-N":
        window_size = st.sidebar.slider("Pencere boyutu", 1, 8, 4)

    max_attempts = st.sidebar.number_input("En fazla deneme", 1, 50, 10)

    st.sidebar.subheader("Kanal")
    bit_rate = st.sidebar.select_slider("Kanal hızı (bit/s)",
                                        [1000, 10000, 100000, 1000000], value=1000)
    propagation_delay = st.sidebar.slider("Yayılma gecikmesi (ms, tek yön)", 0, 500, 50,
                                          step=10)

    use_seed = st.sidebar.checkbox("Sabit seed (aynı ayarlar → aynı sonuç)", value=True)
    seed = None
    if use_seed:
        seed = st.sidebar.number_input("Seed", 0, 10000, 42)

    if message == "":
        st.warning("Göndermek için bir mesaj yazın.")
        return

    # --- Simülasyon ---
    bits = text_to_bits(message)
    frame_count = len(split_into_frames(bits, frame_size))
    result = run_simulation(bits, protocol, method, error_rate, frame_size,
                            window_size, max_attempts, seed, bit_rate, propagation_delay)
    metrics = compute_metrics(bits, result, frame_size)

    # --- Özet sayılar ---
    column_1, column_2, column_3, column_4, column_5 = st.columns(5)
    column_1.metric("Çerçeve sayısı", frame_count)
    column_2.metric("Toplam gönderim", result["total_transmissions"])
    column_3.metric("Toplam süre", f"{result['total_time']:.0f} ms")
    column_4.metric("Throughput", f"{metrics['throughput']:.0f} bit/s",
                    help="Saniyede alıcıya DOĞRU ulaşan veri biti.")
    column_5.metric("Kanal verimi", f"%{metrics['channel_efficiency'] * 100:.0f}",
                    help="Kanaldan geçen bitlerin yüzde kaçı işe yarayan veriydi. "
                         "Kontrol bitleri, tekrarlar ve bozuk teslimler bu oranı düşürür.")

    # --- Alınan mesaj ---
    st.subheader("Alınan mesaj")
    text = received_text(result["received_bits"])
    if not result["success"]:
        st.error("Bir çerçeve deneme hakkı içinde geçemedi, iletim durduruldu. "
                 f"Gelen kısım: \"{text}\"")
    elif result["received_bits"] == bits:
        st.success(text)
    else:
        # Protokol "teslim edildi" diyor ama veri bozuk: hata kontrolü bazı hataları kaçırdı.
        wrong_bits = find_error_positions(bits, result["received_bits"])
        st.warning(f"Mesaj teslim edildi ama BOZUK: \"{text}\"\n\n"
                   f"{len(wrong_bits)} bit hatalı geldi ve hata kontrolü bunları yakalayamadı. "
                   "Parity çift sayıda bit hatasını göremez; CRC-8 ile deneyin.")

    # --- Grafik ---
    counts = count_results_per_frame(result["log"], frame_count)
    st.plotly_chart(build_frame_chart(counts, frame_count), width="stretch")

    # --- Protokol karşılaştırması ---
    st.subheader("Protokol karşılaştırması (aynı ayarlarla)")
    st.caption("Stop-and-Wait her çerçeveden sonra cevap bekler; Go-Back-N pencere dolusu "
               "çerçeveyi art arda gönderip tur başına bir kez bekler. Yayılma gecikmesi "
               "büyüdükçe bu fark belirginleşir.")
    comparison = compare_protocols(bits, method, error_rate, frame_size, window_size,
                                   max_attempts, seed, bit_rate, propagation_delay)
    left, right = st.columns(2)
    left.plotly_chart(build_comparison_chart(comparison, "total_time",
                                             "Toplam süre (az olan iyi)", "ms"),
                      width="stretch")
    right.plotly_chart(build_comparison_chart(comparison, "throughput",
                                              "Throughput (çok olan iyi)", "bit/s"),
                       width="stretch")

    error_rates = [0.0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08, 0.09, 0.10]
    sweep = throughput_sweep(bits, method, frame_size, window_size, max_attempts,
                             bit_rate, propagation_delay, error_rates, runs=20)
    st.plotly_chart(build_sweep_chart(error_rates, sweep), width="stretch")
    st.caption("Her nokta, o hata oranında 20 farklı seed ile yapılan çalıştırmaların "
               "ortalamasıdır.")

    # --- Ayrıntılar ---
    with st.expander("Gönderim kaydı (tablo)"):
        st.dataframe(result["log"], width="stretch")

    with st.expander("Karşılaştırma ve throughput eğrisi (tablo)"):
        comparison_rows = []
        for name in PROTOCOLS:
            comparison_rows.append({
                "Protokol": name,
                "Toplam süre (ms)": round(comparison[name]["total_time"]),
                "Throughput (bit/s)": round(comparison[name]["throughput"]),
                "Kanal verimi (%)": round(comparison[name]["channel_efficiency"] * 100),
                "Toplam gönderim": comparison[name]["total_transmissions"],
            })
        st.dataframe(comparison_rows, width="stretch")

        sweep_rows = []
        for i in range(len(error_rates)):
            sweep_rows.append({
                "Hata (%)": round(error_rates[i] * 100),
                "Stop-and-Wait (bit/s)": round(sweep["Stop-and-Wait"][i]),
                "Go-Back-N (bit/s)": round(sweep["Go-Back-N"][i]),
            })
        st.dataframe(sweep_rows, width="stretch")

    with st.expander("Gönderilen bitler"):
        bit_string = ""
        for bit in bits:
            bit_string += str(bit)
        st.code(bit_string)


# "streamlit run app.py" bu dosyayı ana program olarak çalıştırır.
# Testler ise dosyayı import eder; o zaman arayüz çizilmez, sadece fonksiyonlar gelir.
if __name__ == "__main__":
    main()
