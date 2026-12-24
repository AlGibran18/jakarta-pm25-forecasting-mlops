"""Fitur cuaca per kelompok; hanya memakai cuaca pada atau sebelum jam prakiraan `t`.

Kelompoknya terpisah agar eksperimen dapat menjelaskan sumber perbaikannya. Variabel sesaat
diambil pada `t`. Hujan adalah jumlah selama jam sebelumnya, jadi nilainya pada `t` juga sudah
selesai terjadi.
"""

import numpy as np
import pandas as pd

WEATHER_GROUPS = {
    "wind": ["wind_speed", "wind_u", "wind_v"],
    "rain": ["rain_3h", "rain_24h"],
    "air": ["temperature", "humidity", "pressure"],
    "boundary_layer": ["boundary_layer_height"],
}
WEATHER_COLUMNS = [column for columns in WEATHER_GROUPS.values() for column in columns]


def weather_features(weather):
    """Fitur untuk setiap jam cuaca. Jam harus berurutan tanpa celah agar jumlahnya benar."""
    hourly = weather.set_index("timestamp")
    if not (hourly.index.to_series().diff().dropna() == pd.Timedelta(hours=1)).all():
        raise ValueError("Data cuaca harus per jam tanpa celah")
    speed, rain = hourly["wind_speed_10m"], hourly["precipitation"]
    # Arah menyatakan asal angin; u positif berarti bertiup ke timur dan v positif ke utara.
    angle = np.deg2rad(hourly["wind_direction_10m"])
    return pd.DataFrame(
        {
            "wind_speed": speed,
            "wind_u": -speed * np.sin(angle),
            "wind_v": -speed * np.cos(angle),
            "rain_3h": rain.rolling(3).sum().round(1),
            "rain_24h": rain.rolling(24).sum().round(1),
            "temperature": hourly["temperature_2m"],
            "humidity": hourly["relative_humidity_2m"],
            "pressure": hourly["surface_pressure"],
            "boundary_layer_height": hourly["boundary_layer_height"],
        }
    )


def add_weather_features(df, weather):
    """Tambahkan fitur cuaca pada jam prakiraan. Nilai yang kosong di sumbernya tetap NaN."""
    features = weather_features(weather)
    if not df["timestamp"].isin(features.index).all():
        raise ValueError("Ada jam prakiraan di luar periode data cuaca")
    return df.join(features, on="timestamp")
