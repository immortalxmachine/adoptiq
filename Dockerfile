# AdoptIQ: runs the pipeline, then serves the Streamlit CSM dashboard on port 8501 (mapped to 8560).
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8501
CMD ["sh", "-c", "python -m adoptiq.pipeline && streamlit run app/dashboard.py --server.port 8501 --server.address 0.0.0.0"]
