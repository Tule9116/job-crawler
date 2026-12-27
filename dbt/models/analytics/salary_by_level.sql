-- Pass-through of mart.mart_salary_by_level for analysts (no PII in it).
select * from {{ ref('mart_salary_by_level') }}
