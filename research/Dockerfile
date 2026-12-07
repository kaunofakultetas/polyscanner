############################################################
#  [*] Research image — the django image + modeling libs
#
#  Throwaway-container image for research/ studies: the
#  production polyscanner-django image (duckdb, pyarrow,
#  pandas, numpy, matplotlib) plus the statistics and ML
#  libraries the studies need. Never used by the stack.
#
#    sudo docker build -t polyscanner-research research/
############################################################

FROM polyscanner-django

# LightGBM's OpenMP runtime — not in the slim base image
RUN apt-get update                                              \
    && apt-get install -y --no-install-recommends libgomp1      \
    && rm -rf /var/lib/apt/lists/*

# statsmodels 0.15: the first release that imports under
# pandas 3; pytz: DuckDB needs it to hand TIMESTAMPTZ columns
# to pandas
RUN pip install --no-cache-dir                  \
    scipy==1.16.2                               \
    scikit-learn==1.7.2                         \
    statsmodels==0.15.0                         \
    lightgbm==4.6.0                             \
    pytz==2026.4
