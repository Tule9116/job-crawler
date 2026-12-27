{#-
  One row per job per day it was seen (a daily snapshot). No PII.
  Incremental: each run rebuilds only the last few days' partitions (insert_overwrite),
  so the cost stays flat as history grows. After a reparse of an older day, run
  `dbt build --select fct_job_daily+ --full-refresh` (or raise var reprocess_days).
  attr_hash changes when anything a user would notice changes; SCD2 versions are cut on it.
  BigQuery sandbox (no billing) has no DML, so insert_overwrite cannot run there:
  with BQ_SANDBOX=true in .env the model is rebuilt as a plain table every run instead.
-#}
{{ config(
    materialized=('table' if env_var('BQ_SANDBOX', 'false') | lower == 'true' else 'incremental'),
    incremental_strategy='insert_overwrite',
    partition_by={'field': 'snapshot_date', 'data_type': 'date'},
    cluster_by=['source', 'job_key'],
    on_schema_change='append_new_columns'
) }}

select
    crawled_date                                                    as snapshot_date,
    job_key,
    source,
    source_job_id,
    job_fingerprint,
    is_it,
    title,
    company_id,
    company_name,
    url,
    cities,
    skills,
    job_levels,
    experience,
    experience_min_years,
    contract_type,
    category,
    salary_min,
    salary_max,
    salary_currency,
    salary_min_vnd,
    salary_max_vnd,
    is_salary_negotiable,
    published_date,
    expires_date,
    to_hex(md5(to_json_string(struct(
        title, company_name, cities, skills, job_levels, experience, contract_type,
        category, salary_min, salary_max, salary_currency, is_salary_negotiable, expires_date
    ))))                                                            as attr_hash,
    crawled_at,
    parser_version
from {{ ref('stg_jobs') }}
{% if is_incremental() %}
where crawled_date >= date_sub(_dbt_max_partition, interval {{ var('reprocess_days') }} day)
{% endif %}
