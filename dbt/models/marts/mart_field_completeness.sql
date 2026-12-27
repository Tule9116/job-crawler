-- How complete each important field is, per source per crawl day (all jobs, not only IT).
-- Catches "silent" schema drift that the parser contract cannot: the key still exists but the
-- site stopped filling it (e.g. skills now always empty). See tests/warn_field_completeness_drop.sql.

select
    snapshot_date,
    source,
    any_value(parser_version)                                       as parser_version,
    count(*)                                                        as jobs,
    round(avg(if(company_name is not null, 1, 0)), 3)               as pct_company,
    round(avg(if(array_length(cities) > 0, 1, 0)), 3)               as pct_cities,
    round(avg(if(array_length(skills) > 0, 1, 0)), 3)               as pct_skills,
    round(avg(if(array_length(job_levels) > 0, 1, 0)), 3)           as pct_levels,
    round(avg(if(category is not null, 1, 0)), 3)                   as pct_category,
    round(avg(if(expires_date is not null, 1, 0)), 3)               as pct_expires,
    round(avg(if(not is_salary_negotiable, 1, 0)), 3)               as pct_salary_shown,
    round(avg(if(is_it, 1, 0)), 3)                                  as pct_it
from {{ ref('fct_job_daily') }}
group by snapshot_date, source
