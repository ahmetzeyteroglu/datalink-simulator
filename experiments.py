# experiments.py
# Rapordaki tablo ve grafikleri üreten deney betiği.
# Her deney, simülatörün kendi fonksiyonlarını (arq.py, app.py) çok kez farklı
# seed'lerle çalıştırıp ortalamasını alır. Sonuçlar results/ klasörüne
# CSV ve PNG olarak yazılır. Aynı betik her çalıştırıldığında aynı sonuçları verir.
# Çalıştırmak için: python experiments.py

import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from encoding import text_to_bits
from app import run_simulation, compute_metrics

# Ortak deney ayarları
MESSAGE = "Veri iletisimi dersi donem projesi test mesaji 123"   # 50 karakter = 400 bit
BIT_RATE = 1000            # kanal hızı (bit/s)
PROPAGATION_DELAY = 50     # tek yön yayılma gecikmesi (ms)
FRAME_SIZE = 8             # çerçeve başına veri biti
WINDOW_SIZE = 4            # Go-Back-N pencere boyutu
MAX_ATTEMPTS = 50          # deneme hakkı (iletim yarıda kesilmesin diye yüksek)
RUNS = 300                 # her nokta için çalıştırma sayısı
CRC_BITS = 8               # CRC-8 çerçeveye 8 bit ekler

RESULTS_DIR = "results"


# Stop-and-Wait için teorik throughput (bit/s).
# n bitlik çerçevenin bozulmadan geçme olasılığı (1 - p)^n'dir.
# Ortalama gönderim sayısı 1 / (1 - P_f), her gönderim n/R + 2d saniye sürer.
def theoretical_saw_throughput(error_rate, frame_size, check_bits, bit_rate, delay_ms):
    frame_bits = frame_size + check_bits
    frame_error = 1 - (1 - error_rate) ** frame_bits
    one_send = frame_bits / bit_rate + 2 * delay_ms / 1000
    average_time = one_send / (1 - frame_error)
    return frame_size / average_time


# Verilen ayarlarla simülasyonu RUNS kez çalıştırıp ortalama sonuçları döndürür.
def average_run(bits, protocol, method, error_rate, frame_size, window_size, delay_ms):
    total_throughput = 0.0
    total_efficiency = 0.0
    corrupted_count = 0
    for i in range(RUNS):
        result = run_simulation(bits, protocol, method, error_rate, frame_size,
                                window_size, MAX_ATTEMPTS, i * 100000,
                                BIT_RATE, delay_ms)
        metrics = compute_metrics(bits, result, frame_size)
        total_throughput += metrics["throughput"]
        total_efficiency += metrics["channel_efficiency"]
        # Protokol "teslim edildi" dedi ama veri gönderilenden farklı: fark edilmeyen hata.
        if result["success"] and result["received_bits"] != bits:
            corrupted_count += 1
    return {
        "throughput": total_throughput / RUNS,
        "efficiency": total_efficiency / RUNS,
        "corrupted_rate": corrupted_count / RUNS,
    }


# Satır listesini CSV dosyasına yazar.
def save_csv(file_name, rows):
    path = os.path.join(RESULTS_DIR, file_name)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


# Grafiğin ortak biçimini ayarlayıp PNG olarak kaydeder.
def save_figure(figure, axis, file_name, x_label, y_label):
    axis.set_xlabel(x_label)
    axis.set_ylabel(y_label)
    axis.grid(alpha=0.3)
    axis.legend()
    figure.tight_layout()
    figure.savefig(os.path.join(RESULTS_DIR, file_name), dpi=200)
    plt.close(figure)


# Deney 1: Stop-and-Wait simülasyonu teoriyle örtüşüyor mu? (+ Go-Back-N)
def experiment_theory(bits):
    error_rates = [0.0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.08, 0.10]
    rows = []
    for p in error_rates:
        saw = average_run(bits, "Stop-and-Wait", "crc", p, FRAME_SIZE, WINDOW_SIZE,
                          PROPAGATION_DELAY)
        gbn = average_run(bits, "Go-Back-N", "crc", p, FRAME_SIZE, WINDOW_SIZE,
                          PROPAGATION_DELAY)
        theory = theoretical_saw_throughput(p, FRAME_SIZE, CRC_BITS, BIT_RATE,
                                            PROPAGATION_DELAY)
        rows.append({"error_rate": p,
                     "saw_sim": round(saw["throughput"], 1),
                     "saw_theory": round(theory, 1),
                     "gbn_sim": round(gbn["throughput"], 1)})
    save_csv("exp1_theory.csv", rows)

    figure, axis = plt.subplots(figsize=(7, 4.2))
    x = [row["error_rate"] * 100 for row in rows]
    axis.plot(x, [row["saw_sim"] for row in rows], "o-", color="#257de0",
              label="Stop-and-Wait (simülasyon)")
    axis.plot(x, [row["saw_theory"] for row in rows], "k--",
              label="Stop-and-Wait (teori)")
    axis.plot(x, [row["gbn_sim"] for row in rows], "s-", color="#f47230",
              label="Go-Back-N, W=4 (simülasyon)")
    axis.set_ylim(bottom=0)
    save_figure(figure, axis, "exp1_theory.png", "Bit hata olasılığı (%)",
                "Throughput (bit/s)")
    return rows


# Deney 2: Parity ve CRC-8 hatayı ne sıklıkla kaçırıyor?
def experiment_detection(bits):
    error_rates = [0.001, 0.005, 0.01, 0.02, 0.03, 0.05]
    rows = []
    for p in error_rates:
        parity = average_run(bits, "Stop-and-Wait", "parity", p, FRAME_SIZE,
                             WINDOW_SIZE, PROPAGATION_DELAY)
        crc = average_run(bits, "Stop-and-Wait", "crc", p, FRAME_SIZE,
                          WINDOW_SIZE, PROPAGATION_DELAY)
        rows.append({"error_rate": p,
                     "parity_corrupted_pct": round(parity["corrupted_rate"] * 100, 1),
                     "crc_corrupted_pct": round(crc["corrupted_rate"] * 100, 1),
                     "parity_efficiency_pct": round(parity["efficiency"] * 100, 1),
                     "crc_efficiency_pct": round(crc["efficiency"] * 100, 1)})
    save_csv("exp2_detection.csv", rows)

    figure, axis = plt.subplots(figsize=(7, 4.2))
    x = [row["error_rate"] * 100 for row in rows]
    axis.plot(x, [row["parity_corrupted_pct"] for row in rows], "o-",
              color="#dc3c3d", label="Parity (çift)")
    axis.plot(x, [row["crc_corrupted_pct"] for row in rows], "s-",
              color="#0aac23", label="CRC-8")
    axis.set_ylim(0, 105)
    save_figure(figure, axis, "exp2_detection.png", "Bit hata olasılığı (%)",
                "Mesajın bozuk teslim edilme oranı (%)")
    return rows


# Deney 3: Yayılma gecikmesi arttıkça protokoller nasıl etkileniyor?
def experiment_delay(bits):
    delays = [0, 10, 25, 50, 100, 200]
    rows = []
    for d in delays:
        saw = average_run(bits, "Stop-and-Wait", "crc", 0.01, FRAME_SIZE,
                          WINDOW_SIZE, d)
        gbn = average_run(bits, "Go-Back-N", "crc", 0.01, FRAME_SIZE, WINDOW_SIZE, d)
        rows.append({"delay_ms": d,
                     "saw_throughput": round(saw["throughput"], 1),
                     "gbn_throughput": round(gbn["throughput"], 1)})
    save_csv("exp3_delay.csv", rows)

    figure, axis = plt.subplots(figsize=(7, 4.2))
    x = [row["delay_ms"] for row in rows]
    axis.plot(x, [row["saw_throughput"] for row in rows], "o-", color="#257de0",
              label="Stop-and-Wait")
    axis.plot(x, [row["gbn_throughput"] for row in rows], "s-", color="#f47230",
              label="Go-Back-N, W=4")
    axis.set_ylim(bottom=0)
    save_figure(figure, axis, "exp3_delay.png", "Tek yön yayılma gecikmesi (ms)",
                "Throughput (bit/s)")
    return rows


# Deney 4: Çerçeve boyutunun etkisi (CRC payı küçülür, çerçeve hatası artar).
def experiment_frame_size(bits):
    rows = []
    for frame_size in [8, 16, 32, 64]:
        for p in [0.001, 0.01, 0.03]:
            saw = average_run(bits, "Stop-and-Wait", "crc", p, frame_size,
                              WINDOW_SIZE, PROPAGATION_DELAY)
            rows.append({"frame_size": frame_size, "error_rate": p,
                         "throughput": round(saw["throughput"], 1),
                         "efficiency_pct": round(saw["efficiency"] * 100, 1)})
    save_csv("exp4_frame_size.csv", rows)
    return rows


if __name__ == "__main__":
    os.makedirs(RESULTS_DIR, exist_ok=True)
    message_bits = text_to_bits(MESSAGE)
    for name, experiment in [("Deney 1", experiment_theory),
                             ("Deney 2", experiment_detection),
                             ("Deney 3", experiment_delay),
                             ("Deney 4", experiment_frame_size)]:
        print(name)
        for row in experiment(message_bits):
            print("  ", row)
