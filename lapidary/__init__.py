import os

# numpy's BLAS reserves memory for every CPU thread at import, and nothing here needs it
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

__version__ = "0.2.1"
