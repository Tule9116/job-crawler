-- One row per day x stage x source from ops.pipeline_runs: the final status of the day
-- (latest attempt), how many attempts it took, and the 7-day success rate. Feeds the ops page.

with runs as (
    select *
    from {{ source('ops', 'pipeline_runs') }}
    where stage in ('crawl', 'transform')
),

per_day as (
    select
        run_date,
        stage,
        source,
        count(*)                                                        as attempts,
        array_agg(struct(status, `rows`, pages, duration_s, error, run_id)
                  order by started_at desc limit 1)[offset(0)]          as last_run
    from runs
    group by run_date, stage, source
)

select
    run_date,
    stage,
    source,
    attempts,
    last_run.status                                                     as status,
    last_run.status = 'SUCCESS'                                         as is_success,
    last_run.`rows`                                                     as rows_loaded,
    last_run.pages                                                      as pages,
    round(last_run.duration_s, 1)                                       as duration_s,
    left(last_run.error, 300)                                           as error_head,
    last_run.run_id                                                     as run_id,
    round(avg(if(last_run.status = 'SUCCESS', 1, 0)) over (
        partition by stage, source order by unix_date(run_date)
        range between 6 preceding and current row
    ), 3)                                                               as success_rate_7d
from per_day
