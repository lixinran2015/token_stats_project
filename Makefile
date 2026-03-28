.PHONY: install test run dashboard calendar clean

install:
	pip install -e .

test:
	python -m pytest tests/

run:
	python examples/basic_usage.py

dashboard:
	token-stats

calendar:
	token-calendar

clean:
	rm -rf build/ dist/ *.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
