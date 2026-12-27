-- Pass-through of mart.mart_skill_demand for analysts (no PII in it).
select * from {{ ref('mart_skill_demand') }}
