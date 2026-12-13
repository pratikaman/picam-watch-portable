FROM python:3.12-slim-bookworm
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements.txt
COPY --chmod=0644 detector.py unpack.py detector.zip ./
RUN python unpack.py && python -m pip uninstall --yes pip
USER 65532:65532
RUN python -I detector.py </dev/null
ENTRYPOINT ["python","-I","-u","/app/detector.py"]
