-- A job has at most one current version, and only its latest version can be current.
select job_key, countif(is_current) as current_versions, max(version) as last_version,
       max(if(is_current, version, null)) as current_version
from {{ ref('dim_job_history') }}
group by job_key
having countif(is_current) > 1
    or (countif(is_current) = 1 and max(if(is_current, version, null)) != max(version))
