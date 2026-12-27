-- SCD2 versions of a job must not overlap: each version must end on or before the next one starts.
select job_key, version, valid_from, valid_to, next_from
from (
    select
        job_key, version, valid_from, valid_to,
        lead(valid_from) over (partition by job_key order by version) as next_from
    from {{ ref('dim_job_history') }}
)
where next_from is not null
  and (valid_to is null or valid_to > next_from)
