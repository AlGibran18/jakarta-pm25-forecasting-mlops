"""Permintaan GET yang mencoba ulang gangguan sementara tanpa membocorkan API key."""

import time

import requests

TIMEOUT = (10, 45)  # detik: koneksi, jawaban
RETRY_DELAYS = (2, 5, 15)


def get_json(url, params, label):
    for attempt, delay in enumerate([*RETRY_DELAYS, None], 1):
        try:
            response = requests.get(url, params=params, timeout=TIMEOUT)
            if response.status_code == 200:
                return response.json()
            problem = f"HTTP {response.status_code}"
            temporary = response.status_code == 429 or response.status_code >= 500
        except requests.RequestException as error:
            # Hanya jenis galatnya: pesan asli memuat URL, termasuk API key bila ada.
            problem, temporary = type(error).__name__, True
        if not temporary or delay is None:
            raise RuntimeError(f"{label} gagal setelah {attempt} percobaan: {problem}")
        time.sleep(delay)
