-- Warning: on a source's latest day, a field is filled for far fewer jobs than its 7-day average.
-- Typical cause: the site renamed or stopped sending a field (silent schema drift).
-- What to do: open that day's bronze page, compare with an older one, fix the parser,
-- bump parser_version, then `python -m crawler reparse` the affected days.
{{ config(severity='warn') }}

with long_format as (
    select snapshot_date, source, field, pct
    from {{ ref('mart_field_completeness') }}
    unpivot (pct for field in (pct_company, pct_cities, pct_skills, pct_levels,
                               pct_category, pct_expires, pct_it))
),

compared as (
    select
        *,
        avg(pct) over (
            partition by source, field order by snapshot_date
            rows between 7 preceding and 1 preceding
        ) as avg_prev_7,
        max(snapshot_date) over (partition by source) as latest_day
    from long_format
)

select source, snapshot_date, field, pct, round(avg_prev_7, 3) as avg_prev_7
from compared
where snapshot_date = latest_day
  and avg_prev_7 >= 0.2                 -- only fields that are normally filled
  and pct < 0.5 * avg_prev_7            -- and dropped by more than half
