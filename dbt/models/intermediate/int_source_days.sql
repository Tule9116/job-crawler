-- Successful crawl days per source, with the neighbouring successful days.
-- A failed or BLOCKED crawl loads nothing into raw, so it never appears here.

with days as (
    select distinct source, crawled_date as crawl_date
    from {{ ref('stg_jobs') }}
)

select
    source,
    crawl_date,
    lag(crawl_date)  over (partition by source order by crawl_date) as prev_crawl_date,
    lead(crawl_date) over (partition by source order by crawl_date) as next_crawl_date,
    crawl_date = min(crawl_date) over (partition by source)         as is_first_day,
    crawl_date = max(crawl_date) over (partition by source)         as is_latest_day
from days
