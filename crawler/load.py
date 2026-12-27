"""Load parsed jobs and run logs into BigQuery with load jobs (free; not streaming inserts)."""

from datetime import date

from google.cloud import bigquery

JOB_SCHEMA = [
    bigquery.SchemaField("source", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("source_job_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("title", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("company_id", "STRING"),
    bigquery.SchemaField("company_name", "STRING"),
    bigquery.SchemaField("url", "STRING"),
    bigquery.SchemaField("cities", "STRING", mode="REPEATED"),
    bigquery.SchemaField("skills", "STRING", mode="REPEATED"),
    bigquery.SchemaField("job_levels", "STRING", mode="REPEATED"),
    bigquery.SchemaField("experience", "STRING"),
    bigquery.SchemaField("contract_type", "STRING"),
    bigquery.SchemaField("category", "STRING"),
    bigquery.SchemaField("salary_min", "FLOAT64"),
    bigquery.SchemaField("salary_max", "FLOAT64"),
    bigquery.SchemaField("salary_currency", "STRING"),
    bigquery.SchemaField("is_salary_negotiable", "BOOL"),
    bigquery.SchemaField("published_date", "DATE"),
    bigquery.SchemaField("expires_date", "DATE"),
    bigquery.SchemaField("recruiter_name", "STRING", description="PII"),
    bigquery.SchemaField("recruiter_email", "STRING", description="PII"),
    bigquery.SchemaField("run_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("crawled_date", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("crawled_at", "TIMESTAMP", mode="REQUIRED"),
    # Added after the first version. New columns must be NULLABLE and go at the end:
    # old partitions simply read NULL ("additive" schema evolution).
    bigquery.SchemaField("parser_version", "STRING"),
]

# Schema evolution rule for raw: only ADD nullable columns. Never rename, drop or change a type
# in place; add a new column instead, and stop filling the old one.
EVOLVE = [bigquery.SchemaUpdateOption.ALLOW_FIELD_ADDITION]

RUN_SCHEMA = [
    bigquery.SchemaField("run_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("stage", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("source", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("run_date", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("status", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("started_at", "TIMESTAMP", mode="REQUIRED"),
    bigquery.SchemaField("finished_at", "TIMESTAMP"),
    bigquery.SchemaField("pages", "INT64"),
    bigquery.SchemaField("rows", "INT64"),
    bigquery.SchemaField("error", "STRING"),
    bigquery.SchemaField("duration_s", "FLOAT64"),
]


class BigQueryLoader:
    def __init__(self, project_id: str, location: str):
        self.client = bigquery.Client(project=project_id, location=location)
        self.project_id = project_id

    def _ensure_table(self, table_id: str, schema, partition_field: str, cluster=None) -> None:
        table = bigquery.Table(table_id, schema=schema)
        table.time_partitioning = bigquery.TimePartitioning(field=partition_field)
        if cluster:
            table.clustering_fields = cluster
        self.client.create_table(table, exists_ok=True)

    def load_jobs(self, source: str, crawled_date: date, rows: list[dict]) -> int:
        """Replace one day's partition of raw.<source>_jobs. Running it twice gives the same result."""
        table_id = f"{self.project_id}.raw.{source}_jobs"
        self._ensure_table(table_id, JOB_SCHEMA, "crawled_date")
        config = bigquery.LoadJobConfig(
            schema=JOB_SCHEMA,
            source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
            time_partitioning=bigquery.TimePartitioning(field="crawled_date"),
            schema_update_options=EVOLVE,   # a column added to JOB_SCHEMA is added to the table
        )
        destination = f"{table_id}${crawled_date:%Y%m%d}"
        job = self.client.load_table_from_json(rows, destination, job_config=config)
        job.result()
        return job.output_rows

    def append_runs(self, rows: list[dict]) -> None:
        table_id = f"{self.project_id}.ops.pipeline_runs"
        self._ensure_table(table_id, RUN_SCHEMA, "run_date", cluster=["stage", "source"])
        config = bigquery.LoadJobConfig(
            schema=RUN_SCHEMA,
            source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
            write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
            schema_update_options=EVOLVE,
        )
        self.client.load_table_from_json(rows, table_id, job_config=config).result()
