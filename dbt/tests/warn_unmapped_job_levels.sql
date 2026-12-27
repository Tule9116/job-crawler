-- Warning: a level name that seeds/job_level_map.csv does not know yet. Add it to the seed.
{{ config(severity='warn') }}

select distinct lv as unmapped_level
from {{ ref('fct_job_daily') }}
cross join unnest(job_levels) as lv
where snapshot_date >= date_sub(current_date('Asia/Ho_Chi_Minh'), interval 7 day)
  and lv not in (select raw_level from {{ ref('job_level_map') }})
