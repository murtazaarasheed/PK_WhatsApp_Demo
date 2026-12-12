#!/bin/bash
# Pakistan leads web page on http://localhost:8502
cd "$(dirname "$0")" && exec "${PYTHON:-python3}" -m streamlit run pk_pipeline/dashboard.py --server.port 8502 --server.address localhost
