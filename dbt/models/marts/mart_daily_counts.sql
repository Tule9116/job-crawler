-- IT jobs per source per successful crawl day: active, new, expired.
-- *_unique_* columns ignore reposts (same company + title + cities under a new id).
-- On a source's first day every job looks "new": is_baseline_day lets charts hide that day.

with days as (
    select * from {{ ref('int_source_days') }}
),

active as (
    select
        source,
        snapshot_date,
        count(*)                        as active_jobs,
        count(distinct job_fingerprint) as active_unique_jobs
    from {{ ref('fct_job_daily') }}
    where is_it
    group by source, snapshot_date
),

new_jobs as (
    select
        source,
        first_seen                      as day,
        count(*)                        as new_jobs,
        countif(not is_repost)          as new_unique_jobs,
        countif(is_repost)              as reposted_jobs
    from {{ ref('dim_job') }}
    where is_it
    group by source, first_seen
),

expired as (
    select source, expired_date as day, count(*) as expired_jobs
    from {{ ref('dim_job') }}
    where is_it and expired_date is not null
    group by source, expired_date
)

select
    d.crawl_date                                as snapshot_date,
    d.source,
    coalesce(a.active_jobs, 0)                  as active_jobs,
    coalesce(a.active_unique_jobs, 0)           as active_unique_jobs,
    coalesce(n.new_jobs, 0)                     as new_jobs,
    coalesce(n.new_unique_jobs, 0)              as new_unique_jobs,
    coalesce(n.reposted_jobs, 0)                as reposted_jobs,
    coalesce(e.expired_jobs, 0)                 as expired_jobs,
    d.is_first_day                              as is_baseline_day
from days as d
left join active   as a on a.source = d.source and a.snapshot_date = d.crawl_date
left join new_jobs as n on n.source = d.source and n.day = d.crawl_date
left join expired  as e on e.source = d.source and e.day = d.crawl_date
