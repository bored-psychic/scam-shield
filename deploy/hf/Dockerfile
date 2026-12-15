# Scam Shield on a Hugging Face Docker Space (deploy/README.md).
# The image holds only the operating system, Tesseract and the Python packages. The app code, the built frontend, the models and the link lists
# are downloaded at start from a PRIVATE Hugging Face repo (start.sh, secret HF_TOKEN), so nothing private is baked into the image or this repo.
FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-kan libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# CPU-only torch (the default wheel pulls several GB of CUDA libraries), then the rest of the pinned packages.
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu \
    && grep -v -E '^(torch)==' /tmp/requirements.txt > /tmp/rest.txt \
    && pip install --no-cache-dir -r /tmp/rest.txt \
    && rm /tmp/requirements.txt /tmp/rest.txt

RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HUB_DISABLE_TELEMETRY=1
WORKDIR /home/user
COPY --chown=user start.sh /home/user/start.sh
EXPOSE 7860
CMD ["bash", "/home/user/start.sh"]
