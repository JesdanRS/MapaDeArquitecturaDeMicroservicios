FROM python:3.13-slim

# git solo para clonar repositorios (sin shell, ver orquestador.py). El código
# analizado nunca se compila ni se ejecuta (RNF-23).
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/backend
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY tests ./tests
COPY pytest.ini .

RUN useradd --create-home analizador && mkdir -p /tmp/analisis && chown analizador /tmp/analisis
USER analizador

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
