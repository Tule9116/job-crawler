-- Pass-through of mart.mart_pipeline_health for analysts (no PII in it).
select * from {{ ref('mart_pipeline_health') }}
