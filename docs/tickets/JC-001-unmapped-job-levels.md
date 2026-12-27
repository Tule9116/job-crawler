# JC-001: Two job levels are not mapped to a level group

- **From:** on-call (dbt warning `warn_unmapped_job_levels` on the first full run)
- **Type:** bug
- **Opened:** 2026-12-06

## Request
`dbt build` on 2026-12-06 finished with `WARN 2 warn_unmapped_job_levels`. Two level names that
the sites use are not in `dbt/seeds/job_level_map.csv`:

| raw level | source | jobs |
|---|---|---|
| `thực tập sinh/sinh viên` | vietnamworks | 2 |
| `thực tập` | topdev | 2 |

Jobs with these levels fall into level group `Other`, so `mart_salary_by_level` shows an `Other`
row instead of counting them as interns.

## Acceptance criteria
- [x] Both values map to the right level group in the seed.
- [x] `dbt build` passes with no `warn_unmapped_job_levels` warning.
- [x] `mart_salary_by_level` has no `Other` row caused by these values.

## Plan
- File: `dbt/seeds/job_level_map.csv`
- Add 2 rows (raw_level, level_group, level_order):
  - `thực tập,Intern,0`
  - `thực tập sinh/sinh viên,Intern,0`
- Run: `bash run_daily.sh` (it runs `dbt build` = seed + run + test)

## Done
- Seed loaded: log line `1 of 49 OK loaded seed file staging.job_level_map [INSERT 15]`
- Test now passes: `22 of 49 PASS warn_unmapped_job_levels` (was WARN 2 on 2026-12-06)
- Checked `mart.mart_salary_by_level` on 2026-12-13:
  `select level_group, count(*) from mart.mart_salary_by_level group by 1`
  → Intern, Fresher, Staff, Manager (2 rows each: vietnamworks + all). No `Other` row.
