FROM python:3.11-slim

WORKDIR /app

# Create non-root user (compatible with Hugging Face Spaces)
RUN useradd -m -u 1000 user
ENV HOME=/home/user \
    PATH="/home/user/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/home/user/.cache/huggingface \
    NLTK_DATA=/home/user/nltk_data

COPY requirements.txt .

# Install CPU-only PyTorch first to keep the image small, then remaining dependencies
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements.txt

COPY --chown=user:user . .

RUN mkdir -p /app/data/chroma_db /home/user/.cache/huggingface /home/user/nltk_data && \
    chown -R user:user /app /home/user

USER user

# Pre-download NLTK stopwords, embedding model, and build ChromaDB during image build
RUN python -c "import nltk; nltk.download('stopwords', download_dir='/home/user/nltk_data', quiet=True)" && \
    python src/vector_rag.py

# Use baked-in model cache at runtime for fast startup
ENV HF_HUB_OFFLINE=1

EXPOSE 7860

CMD ["sh", "-c", "uvicorn web.backend.api:app --host 0.0.0.0 --port ${PORT:-7860}"]
