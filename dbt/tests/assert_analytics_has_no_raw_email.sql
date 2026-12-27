-- The analyst view must never show a full email address.
select job_key, recruiter_email_masked
from {{ ref('jobs_current') }}
where recruiter_email_masked is not null
  and not starts_with(recruiter_email_masked, '***@')
