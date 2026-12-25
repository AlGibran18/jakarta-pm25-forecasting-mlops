# Perintah umum proyek. Jalankan `make help` untuk daftar target.
.DEFAULT_GOAL := help
PYTHON ?= python
RUN_NAME ?= local-$(shell date +%Y%m%d-%H%M%S)
DVC_FILES = data/raw/air_quality_raw.csv.dvc data/processed/features.csv.dvc \
	data/raw/openaq_jakarta_central.csv.dvc data/processed/features_openaq.csv.dvc \
	data/raw/openaq_jakarta_south.csv.dvc data/processed/features_openaq_south.csv.dvc \
	data/raw/weather_era5.csv.dvc

.PHONY: help install lint type format test coverage check hooks data train tune-real train-real spikes weather-experiment spikes-final second-station dashboard up down live-demo

help:  ## Tampilkan daftar target
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install:  ## Pasang seluruh dependensi pengembangan
	$(PYTHON) -m pip install -r requirements-dev.txt

lint:  ## Periksa gaya dan kesalahan kode (ruff), tanpa mengubah file
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

type:  ## Periksa tipe pada modul inti (mypy)
	$(PYTHON) -m mypy

format:  ## Rapikan kode dan urutkan import secara otomatis
	$(PYTHON) -m ruff check --fix .
	$(PYTHON) -m ruff format .

test:  ## Jalankan pytest (memerlukan data DVC, lihat `make data`)
	$(PYTHON) -m pytest

coverage:  ## Jalankan pytest dengan batas cakupan yang sama dengan CI
	$(PYTHON) -m pytest --cov --cov-fail-under=80

check: lint type coverage  ## Lint, tipe, dan tes, sama seperti yang dijalankan CI

hooks:  ## Aktifkan pemeriksaan otomatis sebelum setiap commit
	$(PYTHON) -m pre_commit install

data:  ## Tarik dataset dari remote DVC untuk CI (dvc_ci_store)
	dvc pull -r ci_remote $(DVC_FILES)

train:  ## Latih model dan catat ke MLflow (RUN_NAME dapat diubah)
	$(PYTHON) -m src.models.train --run_name "$(RUN_NAME)"

tune-real:  ## Pilih fitur dan hiperparameter model data nyata (hanya data validasi)
	$(PYTHON) -m src.models.tune

train-real:  ## Latih model data nyata terpilih dan nilai pada data uji
	$(PYTHON) -m src.models.train_openaq --run_name "$(RUN_NAME)"

spikes:  ## Bandingkan cara memperingatkan lonjakan (hanya data validasi)
	$(PYTHON) -m src.models.spikes

weather-experiment:  ## Uji apakah cuaca membantu memperingatkan lonjakan (hanya data validasi)
	$(PYTHON) -m src.models.weather_experiment

spikes-final:  ## Uji akhir peringatan lonjakan dengan konfigurasi beku (data uji)
	$(PYTHON) -m src.models.spikes_final

second-station:  ## Uji model pada stasiun Jakarta Selatan (data uji)
	$(PYTHON) -m src.models.second_station

live-demo:  ## Coba alur drift dan promosi dengan data simulasi, tanpa API key
	$(PYTHON) -m src.monitoring.live run --demo

dashboard:  ## Bangun dashboard publik dari model production lalu buka di localhost:8080
	$(PYTHON) -m src.dashboard.build --output build/site
	$(PYTHON) -m http.server 8080 --bind 127.0.0.1 --directory build/site

up:  ## Jalankan layanan inti dengan Docker Compose
	docker compose up -d --build --wait

down:  ## Hentikan layanan Docker Compose
	docker compose down
