FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    SM_SERVING=/app/data/serving SM_LAKE=/app/data/lake \
    HF_HOME=/app/.cache KMP_DUPLICATE_LIB_OK=TRUE OMP_NUM_THREADS=2
WORKDIR /app
COPY requirements.txt .
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
# bake the query encoder into the image so cold starts don't download it
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"
COPY app/ /app/app/
COPY data/ /app/data/
RUN useradd -m -u 1000 user && chown -R user /app
USER user
ENV PYTHONPATH=/app/app
EXPOSE 7860
CMD ["uvicorn", "supervisormatch.serving.api:app", "--host", "0.0.0.0", "--port", "7860"]
