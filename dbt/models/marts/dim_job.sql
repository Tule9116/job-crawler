{#-
  One row per job (job_key) with its life cycle and latest content. Contains recruiter PII,
  so it lives in `mart` (restricted). Analysts read the masked view analytics.jobs_current.

  first_seen    first crawl day it appeared (the "new" day)
  expired_date  first successful crawl day of its source on which it was missing (NULL = active)
  repost_of_job_key
                an older job of the same source with the same fingerprint (company + title +
                cities) that was still listed within repost_window_days before this one appeared.
                Counting only rows where it is NULL gives unique jobs.
-#}

with life as (
    select
        f.job_key,
        any_value(f.source)                     as source,
        any_value(f.source_job_id)              as source_job_id,
        min(f.snapshot_date)                    as first_seen,
        max(f.snapshot_date)                    as last_seen,
        count(*)                                as days_seen,
        array_agg(f order by f.snapshot_date desc limit 1)[offset(0)] as latest
    from {{ ref('fct_job_daily') }} as f
    group by f.job_key
),

-- recruiter contact from the latest day it was shown (stg keeps it only if the source shows it)
contacts as (
    select
        job_key,
        array_agg(struct(recruiter_name, recruiter_email) order by crawled_date desc limit 1)[offset(0)] as contact
    from {{ ref('stg_jobs') }}
    where recruiter_name is not null or recruiter_email is not null
    group by job_key
),

islands as (
    select job_key, countif(start_reason = 'reappeared') as times_reappeared
    from {{ ref('dim_job_history') }}
    group by job_key
),

with_status as (
    select
        l.*,
        d.next_crawl_date                       as expired_date,
        d.next_crawl_date is null               as is_active
    from life as l
    join {{ ref('int_source_days') }} as d
      on d.source = l.source and d.crawl_date = l.last_seen
),

reposts as (
    -- for each job, the most recent older job with the same fingerprint inside the window
    select
        cur.job_key,
        array_agg(prior.job_key order by prior.first_seen desc, prior.job_key desc limit 1)[offset(0)] as repost_of_job_key
    from with_status as cur
    join with_status as prior
      on  prior.latest.job_fingerprint = cur.latest.job_fingerprint
      and prior.job_key != cur.job_key
      and (prior.first_seen < cur.first_seen
           or (prior.first_seen = cur.first_seen and prior.source_job_id < cur.source_job_id))
      and prior.last_seen >= date_sub(cur.first_seen, interval {{ var('repost_window_days') }} day)
    group by cur.job_key
)

select
    s.job_key,
    s.source,
    s.source_job_id,
    s.latest.job_fingerprint                    as job_fingerprint,
    s.latest.is_it                              as is_it,
    s.latest.title                              as title,
    s.latest.company_id                         as company_id,
    s.latest.company_name                       as company_name,
    s.latest.url                                as url,
    s.latest.cities                             as cities,
    s.latest.skills                             as skills,
    s.latest.job_levels                         as job_levels,
    coalesce(lvl.level_group, 'Other')          as level_group,
    lvl.level_order                             as level_order,
    s.latest.experience                         as experience,
    s.latest.experience_min_years               as experience_min_years,
    s.latest.contract_type                      as contract_type,
    s.latest.category                           as category,
    s.latest.is_salary_negotiable               as is_salary_negotiable,
    s.latest.salary_min                         as salary_min,
    s.latest.salary_max                         as salary_max,
    s.latest.salary_currency                    as salary_currency,
    s.latest.salary_min_vnd                     as salary_min_vnd,
    s.latest.salary_max_vnd                     as salary_max_vnd,
    s.latest.published_date                     as published_date,
    s.latest.expires_date                       as expires_date,
    s.first_seen,
    s.last_seen,
    s.days_seen,
    s.expired_date,
    s.is_active,
    coalesce(i.times_reappeared, 0)             as times_reappeared,
    r.repost_of_job_key,
    r.repost_of_job_key is not null             as is_repost,
    ct.contact.recruiter_name                          as recruiter_name,
    ct.contact.recruiter_email                         as recruiter_email
from with_status as s
left join reposts as r on r.job_key = s.job_key
left join islands as i on i.job_key = s.job_key
left join contacts as ct on ct.job_key = s.job_key
-- a job can have several levels; keep the highest mapped one ("All levels" only if nothing else)
left join (
    select x.job_key, m.level_group, m.level_order
    from with_status as x
    cross join unnest(x.latest.job_levels) as lv
    join {{ ref('job_level_map') }} as m on m.raw_level = lv
    where true   -- BigQuery: QUALIFY needs a WHERE, GROUP BY or HAVING
    qualify row_number() over (
        partition by x.job_key order by m.level_group = 'All levels', m.level_order desc
    ) = 1
) as lvl on lvl.job_key = s.job_key
