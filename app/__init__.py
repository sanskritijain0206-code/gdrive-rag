"""Google Drive RAG application."""
import os
import sys

# On macOS, FAISS and PyTorch each bring their own copy of the OpenMP library,
# and loading both can crash Python. These settings must be applied first.
if sys.platform == "darwin":
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    os.environ.setdefault("OMP_NUM_THREADS", "1")
