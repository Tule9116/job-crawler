# One image, two Cloud Run Jobs:  jc-crawl (args: crawl)  and  jc-transform (args: transform)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DBT_SEND_ANONYMOUS_USAGE_STATS=false

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY crawler/ crawler/
COPY dbt/ dbt/

# No credentials in the image: on Cloud Run the attached service account is used.
RUN useradd --create-home app && chown -R app /app
USER app

ENTRYPOINT ["python", "-m", "crawler"]
CMD ["--help"]
