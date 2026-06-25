.PHONY: install test benchmark demo

install:
	pip install -e ".[dev]"

test:
	pytest -q

benchmark:
	python benchmarks/compare.py

demo:
	python demo/app.py
