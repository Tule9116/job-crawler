{#-
  Active IT jobs for analysts. The `analytics` dataset is an authorized dataset on `mart`, so
  analysts can query this view without any access to mart.dim_job itself.
  Recruiter PII is masked:  hr.lan@company.vn -> ***@company.vn,  Nguyễn Thị Lan -> N.T.L.
-#}

select
    job_key,
    source,
    title,
    company_name,
    url,
    cities,
    skills,
    level_group,
    experience_min_years,
    contract_type,
    is_salary_negotiable,
    salary_min_vnd,
    salary_max_vnd,
    published_date,
    expires_date,
    first_seen,
    days_seen,
    is_repost,
    regexp_replace(recruiter_email, r'^[^@]+', '***')          as recruiter_email_masked,
    (
        select string_agg(concat(upper(left(w, 1)), '.'), '' order by pos)
        from unnest(split(trim(recruiter_name), ' ')) as w with offset as pos
        where w != ''
    )                                                           as recruiter_initials
from {{ ref('dim_job') }}
where is_active and is_it
  and source not in unnest({{ var('retired_sources') | tojson }}) -- JC-004: retired sources are still in dim_job, but we don't want them in this view
