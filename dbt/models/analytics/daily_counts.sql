-- Pass-through of mart.mart_daily_counts for analysts (no PII in it).
select * from {{ ref('mart_daily_counts') }}
