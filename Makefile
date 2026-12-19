.PHONY: all notebooks clean
all:
	python run_all.py
notebooks:
	python run_all.py --notebooks
clean:
	rm -rf data/processed/* data/cloudnest.db models/* reports/figures/* powerbi/data/*
