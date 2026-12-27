-- Monthly salary (million VND) by level, from IT jobs listed in the last 30 days that show a salary.
-- Reposts are left out so one job is not counted twice. USD is converted at var('usd_vnd').
-- Few jobs show a salary (most are "negotiable"), so always read `jobs` next to the numbers.

with recent as (
    select
        j.*,
        case
            when salary_min_vnd is not null and salary_max_vnd is not null
                then (salary_min_vnd + salary_max_vnd) / 2
            else coalesce(salary_max_vnd, salary_min_vnd)
        end / 1e6                                       as salary_mid_m_vnd
    from {{ ref('dim_job') }} as j
    join {{ ref('int_source_days') }} as d
      on d.source = j.source and d.is_latest_day
    where j.is_it
      and not j.is_repost
      and not j.is_salary_negotiable
      and j.last_seen >= date_sub(d.crawl_date, interval 30 day)
),

by_source as (
    select source, level_group, level_order, salary_mid_m_vnd   -- dim_job has one row per job
    from recent
    where salary_mid_m_vnd is not null
),

both_sources as (
    select * from by_source
    union all
    select 'all' as source, level_group, level_order, salary_mid_m_vnd from by_source
)

select
    source,
    level_group,
    any_value(level_order)                                      as level_order,
    count(*)                                                    as jobs,
    round(approx_quantiles(salary_mid_m_vnd, 4)[offset(1)], 1)  as p25_m_vnd,
    round(approx_quantiles(salary_mid_m_vnd, 4)[offset(2)], 1)  as median_m_vnd,
    round(approx_quantiles(salary_mid_m_vnd, 4)[offset(3)], 1)  as p75_m_vnd,
    current_date('Asia/Ho_Chi_Minh')                            as computed_on
from both_sources
group by source, level_group
