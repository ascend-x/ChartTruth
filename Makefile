PYTHON ?= python3

.PHONY: setup lint test verify-stats dev-data data eval controls analyze report all all-small report-cached repro mutmut clean

setup:
	$(PYTHON) -m pip install -e ".[dev]"

lint:
	ruff check src tests
	mypy src

test:
	pytest -q

verify-stats:
	$(PYTHON) -m charttruth.cli verify-stats --n-per-type 200

dev-data:
	$(PYTHON) -m charttruth.cli generate --split dev --out data/dev --count 60

data:
	$(PYTHON) -m charttruth.cli generate --split test --out data/test --count 400

eval:
	$(PYTHON) -m charttruth.cli evaluate --data data/dev --results results

controls:
	$(PYTHON) -m charttruth.cli controls --data data/dev --results results

analyze:
	$(PYTHON) -m charttruth.cli analyze --data data/dev --results results

report:
	$(PYTHON) -m charttruth.cli report --results results --report report

all-small:
	$(PYTHON) -m charttruth.cli all-small

report-cached:
	$(PYTHON) -m charttruth.cli report-cached

repro:
	$(PYTHON) -m charttruth.cli repro

mutmut:
	mutmut run

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache data/dev-repro data/repro-a data/repro-b
