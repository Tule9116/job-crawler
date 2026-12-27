-- Warning, not failure: active IT jobs of a source fell by more than half since its previous
-- crawl day. Usually a parser or layout problem (the crawl "succeeded" but found fewer jobs),
-- not a real market change. Check the bronze pages of that run.
{{ config(severity='warn') }}

select *
from (
    select
        source,
        snapshot_date,
        active_jobs,
        lag(active_jobs) over (partition by source order by snapshot_date) as prev_active_jobs
    from {{ ref('mart_daily_counts') }}
)
where prev_active_jobs > 0
  and active_jobs < 0.5 * prev_active_jobs
