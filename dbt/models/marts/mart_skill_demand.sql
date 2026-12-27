-- How many active IT jobs ask for each skill, per source per day.
-- Skills are grouped case-insensitively ("python" = "Python"); the label is the most used spelling.

with job_skills as (
    select
        f.snapshot_date,
        f.source,
        f.job_key,
        f.job_fingerprint,
        lower(s)    as skill_key,
        s           as skill
    from {{ ref('fct_job_daily') }} as f
    cross join unnest(f.skills) as s
    where f.is_it
),

totals as (
    select snapshot_date, source, count(distinct job_fingerprint) as active_unique_jobs
    from {{ ref('fct_job_daily') }}
    where is_it
    group by snapshot_date, source
)

select
    j.snapshot_date,
    j.source,
    j.skill_key,
    approx_top_count(j.skill, 1)[offset(0)].value               as skill,
    count(distinct j.job_key)                                   as jobs,
    count(distinct j.job_fingerprint)                           as unique_jobs,
    round(safe_divide(count(distinct j.job_fingerprint), t.active_unique_jobs), 4) as share_of_jobs
from job_skills as j
join totals as t using (snapshot_date, source)
group by j.snapshot_date, j.source, j.skill_key, t.active_unique_jobs
