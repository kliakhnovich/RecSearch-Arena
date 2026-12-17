PYTHON ?= python3
export OPENBLAS_NUM_THREADS = 1
export MKL_NUM_THREADS = 1
export OMP_NUM_THREADS = 1
export VECLIB_MAXIMUM_THREADS = 1
export PYTHONDONTWRITEBYTECODE = 1

.PHONY: reproduce verify examples demo
reproduce:
	$(PYTHON) scripts/replay.py

verify:
	$(PYTHON) scripts/replay.py --verify-only

examples:
	$(PYTHON) examples/trace.py
	$(PYTHON) examples/shortlist.py
	$(PYTHON) examples/picks.py
	$(PYTHON) examples/movielens.py
	$(PYTHON) examples/history.py
	$(PYTHON) examples/exposure.py --work arxiv:2604.01417
	$(PYTHON) examples/pair.py
	$(PYTHON) examples/contradictions.py
	$(PYTHON) examples/overlap.py
	$(PYTHON) examples/protocol_overlap.py
	$(PYTHON) examples/setting.py
	$(PYTHON) examples/switches.py
	$(PYTHON) examples/discounted.py

demo:
	$(PYTHON) -m http.server 8000 --bind 127.0.0.1 --directory prototype/dist
