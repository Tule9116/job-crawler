{#-
  SCD Type 2 built from daily snapshots (gaps and islands), not from `dbt snapshot`.

  A new version starts when:
    - the job is seen for the first time, or
    - it comes back after missing a successful crawl day of its source (a "gap"), or
    - its attr_hash differs from the previous day.
  Seen again the next day with the same content -> same version, no new row.

  valid_to is exclusive: the first successful crawl day of the source on which this version
  was no longer there. NULL while the version is still current.
-#}

with daily as (
    select f.*, d.prev_crawl_date
    from {{ ref('fct_job_daily') }} as f
    join {{ ref('int_source_days') }} as d
      on d.source = f.source and d.crawl_date = f.snapshot_date
),

flagged as (
    select
        *,
        case
            when lag(snapshot_date) over w is null then 'first_seen'
            when lag(snapshot_date) over w != prev_crawl_date then 'reappeared'   -- came back after a gap
            when lag(attr_hash) over w != attr_hash then 'changed'                -- content changed
        end as start_reason
    from daily
    window w as (partition by job_key order by snapshot_date)
),

numbered as (
    select
        *,
        countif(start_reason is not null) over (partition by job_key order by snapshot_date) as version
    from flagged
),

versions as (
    select
        job_key,
        version,
        any_value(source)                       as source,
        max(start_reason)                       as start_reason,   -- only the first day of a version has one
        min(snapshot_date)                      as valid_from,
        max(snapshot_date)                      as last_seen,
        count(*)                                as days_seen,
        -- the content is identical inside a version, so take it from its last day
        array_agg(struct(
            title, company_name, cities, skills, job_levels, experience, contract_type, category,
            salary_min, salary_max, salary_currency, salary_min_vnd, salary_max_vnd,
            is_salary_negotiable, expires_date, attr_hash
        ) order by snapshot_date desc limit 1)[offset(0)] as attrs
    from numbered
    group by job_key, version
),

ended as (
    select
        v.*,
        d.next_crawl_date                                           as valid_to,
        lead(v.valid_from) over (partition by v.job_key order by v.version) as next_version_from
    from versions as v
    join {{ ref('int_source_days') }} as d
      on d.source = v.source and d.crawl_date = v.last_seen
)

select
    to_hex(md5(concat(job_key, '|', cast(version as string))))     as job_version_key,
    job_key,
    source,
    version,
    valid_from,
    valid_to,
    last_seen,
    days_seen,
    valid_to is null                                                as is_current,
    start_reason,
    case
        when valid_to is null then null
        when next_version_from = valid_to then 'changed'
        else 'disappeared'
    end                                                             as end_reason,
    attrs.*
from ended
