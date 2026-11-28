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


# ---------------------------------------------------------------------------
# HESAP FONKSİYONLARI
# ---------------------------------------------------------------------------

# Seçilen protokolle simülasyonu çalıştırır ve arq.py'nin sonuç sözlüğünü döndürür.
# Örnek: run_simulation(bits, "Go-Back-N", "crc", 0.01, 8, 4, 10, 42)
def run_simulation(bits, protocol, method, error_rate, frame_size,
                   window_size, max_attempts, seed):
    if protocol == "Stop-and-Wait":
        return stop_and_wait(bits, frame_size=frame_size, error_rate=error_rate,
                             method=method, max_attempts=max_attempts, seed=seed)
    elif protocol == "Go-Back-N":
        return go_back_n(bits, frame_size=frame_size, window_size=window_size,
                         error_rate=error_rate, method=method,
                         max_attempts=max_attempts, seed=seed)
    else:
        raise ValueError("Protokol 'Stop-and-Wait' veya 'Go-Back-N' olmalı.")


# Alınan bitleri metne çevirir.
# İletim yarıda kesildiyse bit sayısı 8'in katı olmayabilir; eksik kalan son
# baytı atıp gelen kısmı çeviririz.
# Örnek: received_text([0, 1, 0, 0, 0, 0, 0, 1, 1, 0]) -> "A"
def received_text(bits):
    full_length = len(bits) - len(bits) % 8
    return bits_to_text(bits[:full_length])


# Verimlilik = teslim edilen çerçeve sayısı / toplam gönderim sayısı.
# Hiç tekrar gönderim yoksa 1.0 (yüzde 100) olur.
# Örnek: 2 ACK, toplam 8 gönderim -> 0.25
def compute_efficiency(log):
    if len(log) == 0:
        return 0.0

    ack_count = 0
    for entry in log:
        if entry["result"] == "ACK":
            ack_count += 1
    return ack_count / len(log)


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
                            window_size, max_attempts, seed)

    # --- Özet sayılar ---
    column_1, column_2, column_3, column_4 = st.columns(4)
    column_1.metric("Çerçeve sayısı", frame_count)
    column_2.metric("Toplam gönderim", result["total_transmissions"])
    column_3.metric("Verimlilik", f"%{compute_efficiency(result['log']) * 100:.0f}")
    if result["success"]:
        column_4.metric("Durum", "Teslim edildi")
    else:
        column_4.metric("Durum", "Yarıda kesildi")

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

    # --- Ayrıntılar ---
    with st.expander("Gönderim kaydı (tablo)"):
        st.dataframe(result["log"], width="stretch")

    with st.expander("Gönderilen bitler"):
        bit_string = ""
        for bit in bits:
            bit_string += str(bit)
        st.code(bit_string)


# "streamlit run app.py" bu dosyayı ana program olarak çalıştırır.
# Testler ise dosyayı import eder; o zaman arayüz çizilmez, sadece fonksiyonlar gelir.
if __name__ == "__main__":
    main()
