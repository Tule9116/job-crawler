{#-
  One row per job per crawl day, both sources, cleaned.
  - dedupe: if a day was loaded twice, keep the latest crawl
  - cities: "Thành phố Hồ Chí Minh" (TopDev) and "Hồ Chí Minh" (VietnamWorks) become the same value
  - salary_*_vnd: monthly salary in VND so both sources compare
  - is_it: VietnamWorks is already filtered to IT by the API; TopDev is filtered here by category
  - job_fingerprint: same company + title + cities. A new id with an old fingerprint is a repost.
-#}

{% set columns %}
    source, source_job_id, title, company_id, company_name, url, cities, skills, job_levels,
    experience, contract_type, category, salary_min, salary_max, salary_currency,
    is_salary_negotiable, published_date, expires_date, recruiter_name, recruiter_email,
    run_id, crawled_date, crawled_at, parser_version
{% endset %}

with unioned as (
    select {{ columns }} from {{ source('raw', 'topdev_jobs') }}
    union all
    select {{ columns }} from {{ source('raw', 'vietnamworks_jobs') }}
),

deduped as (
    select *
    from unioned
    where true   -- BigQuery: QUALIFY needs a WHERE, GROUP BY or HAVING
    qualify row_number() over (
        partition by source, source_job_id, crawled_date
        order by crawled_at desc
    ) = 1
),

cleaned as (
    select
        concat(source, '-', source_job_id)                            as job_key,
        source,
        source_job_id,
        trim(title)                                                   as title,
        company_id,
        trim(company_name)                                            as company_name,
        url,
        array(
            select distinct trim(regexp_replace(c, r'(?i)^(thành phố|tp\.?|tỉnh)\s+', ''))
            from unnest(cities) as c
            where trim(c) != ''
            order by 1
        )                                                             as cities,
        array(
            select distinct trim(s)
            from unnest(skills) as s
            where trim(s) != ''
            order by 1
        )                                                             as skills,
        array(
            select distinct lower(trim(l))
            from unnest(job_levels) as l
            where trim(l) != ''
            order by 1
        )                                                             as job_levels,
        experience,
        safe_cast(regexp_extract(experience, r'\d+') as int64)        as experience_min_years,
        contract_type,
        category,
        salary_min,
        salary_max,
        salary_currency,
        coalesce(is_salary_negotiable, true)                          as is_salary_negotiable,
        published_date,
        expires_date,
        nullif(trim(recruiter_name), '')                              as recruiter_name,
        nullif(lower(trim(recruiter_email)), '')                      as recruiter_email,
        run_id,
        parser_version,
        crawled_date,
        crawled_at
    from deduped
)

select
    *,
    case salary_currency
        when 'VND' then salary_min
        when 'USD' then salary_min * {{ var('usd_vnd') }}
    end                                                               as salary_min_vnd,
    case salary_currency
        when 'VND' then salary_max
        when 'USD' then salary_max * {{ var('usd_vnd') }}
    end                                                               as salary_max_vnd,
    case source
        when 'vietnamworks' then true
        when 'topdev' then category in unnest({{ var('topdev_it_categories') | tojson }})
        else false
    end                                                               as is_it,
    to_hex(md5(concat(
        source, '|',
        lower(coalesce(company_name, '')), '|',
        trim(regexp_replace(lower(title), r'[^\p{L}\p{N}]+', ' ')), '|',
        array_to_string(cities, ',')
    )))                                                               as job_fingerprint
from cleaned
