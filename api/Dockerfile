# ---------------------------------------------------------------------------------------------
# Imagen de la API: Python 3.12 + FastAPI + modelos de NLP
# Los DATOS (carpeta recursos/) no se copian a la imagen: docker-compose los monta como volumen.
# ---------------------------------------------------------------------------------------------
FROM python:3.12-slim

WORKDIR /app
ENV PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/hf_cache \
    CARPETA_RECURSOS=/app/recursos \
    TOKENIZERS_PARALLELISM=false

# 1) PyTorch. Por defecto la versión CPU (ligera, funciona en cualquier computadora).
#    Para usar una GPU NVIDIA, docker-compose.gpu.yml cambia TORCH_INDEX a cu130 o cu128 (versión con CUDA).
#    Se intenta la misma versión de Colab; si no existe en ese índice, se instala la más reciente.
ARG TORCH_INDEX=cpu
RUN pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/${TORCH_INDEX} \
 || pip install torch --index-url https://download.pytorch.org/whl/${TORCH_INDEX}

# 2) Librerías (con las mismas versiones que la libreta)
COPY requirements.txt .
RUN pip install -r requirements.txt

# 3) Modelo de spaCy para lematizar palabras en 6.5 / 6.6 ("elecciones" → "elección")
RUN pip install https://github.com/explosion/spacy-models/releases/download/es_core_news_md-3.8.0/es_core_news_md-3.8.0-py3-none-any.whl

# 4) Modelo de Sentence Transformers: se descarga AL CONSTRUIR la imagen y queda dentro de ella,
#    así el contenedor arranca sin internet y sin esperar la descarga de ~1.1 GB cada vez.
RUN python -c "from sentence_transformers import SentenceTransformer; \
SentenceTransformer('sentence-transformers/paraphrase-multilingual-mpnet-base-v2', device='cpu')"

# 5) Código de la API (al final: si solo cambia el código, los pasos anteriores se reutilizan de la caché)
COPY app ./app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=120s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/salud', timeout=4)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
