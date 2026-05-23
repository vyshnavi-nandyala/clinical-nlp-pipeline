.PHONY: generate upload extract dbt-build dbt-test api streamlit test eval all

generate:
	python scripts/generate_notes.py --count 500 --seed 42

upload:
	python scripts/upload_to_s3.py

extract:
	python -m extraction.cli --mode batch

dbt-build:
	cd dbt && dbt build --select tag:clinical

dbt-test:
	cd dbt && dbt test

api:
	uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

streamlit:
	streamlit run streamlit/app.py

test:
	pytest tests/ -v

eval:
	python tests/eval/run_eval.py

all: generate upload extract dbt-build
