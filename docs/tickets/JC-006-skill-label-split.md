# JC-006: Skill labels split across days in skill_demand

- **From:** me (building the Looker dashboard, chart "Top skills")
- **Type:** bug
- **Opened:** 2026-12-28

## Request
On the Looker dashboard, grouping `analytics.skill_demand` by `skill` shows
"Business Analysis" and "Business analysis" as two rows. Cause: `mart_skill_demand`
picks the label with `approx_top_count(skill, 1)` per day,
so the label can change from day to day.
Also, Vietnamese and English names of one skill are separate rows
(e.g. "phân tích dữ liệu" and "Data analysis").

## Acceptance criteria
- [ ] Each `skill_key` has 1 label over all history.
- [ ] A dbt seed maps VN ↔ EN synonyms to one `skill_key`.
- [ ] Test: unique on skill_key

## Plan
<để trống, làm sau>

## Done
<để trống>