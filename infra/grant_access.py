"""Dataset-level access control for BigQuery, as code. Adds missing entries; never removes any.

    python infra/grant_access.py --dry-run     # show what would change
    python infra/grant_access.py               # apply

Who can do what (see docs/ARCHITECTURE.md, section 7):
    raw        crawler: edit        transformer: read
    ops        crawler: edit        transformer: edit
    staging    transformer: edit
    mart       transformer: edit    PII readers: read          (contains recruiter contacts)
    analytics  transformer: edit    analysts: read             (masked views only)
    + `analytics` is an authorized dataset on `mart`: its views can read mart for the analysts,
      who themselves have no access to mart.

People are read from the environment (.env, never committed), comma-separated with a prefix:
    ANALYST_MEMBERS=user:someone@example.com,group:analysts@example.com
    PII_READER_MEMBERS=user:dpo@example.com
"""

import argparse
import os
import sys

from dotenv import load_dotenv
from google.cloud import bigquery

# Legacy names on purpose: BigQuery stores dataViewer/dataEditor as READER/WRITER in dataset ACLs,
# so comparing with these keeps the script idempotent.
VIEWER, EDITOR = "READER", "WRITER"


def members(env_name: str) -> list[tuple[str, str]]:
    """'user:a@x,group:b@x' -> [('userByEmail','a@x'), ('groupByEmail','b@x')]"""
    kinds = {"user": "userByEmail", "serviceAccount": "userByEmail", "group": "groupByEmail",
             "domain": "domain"}
    out = []
    for item in filter(None, (s.strip() for s in os.getenv(env_name, "").split(","))):
        kind, _, value = item.partition(":")
        if kind not in kinds or not value:
            sys.exit(f"{env_name}: '{item}' must look like user:name@domain or group:name@domain")
        out.append((kinds[kind], value))
    return out


def plan(project: str) -> dict[str, list[bigquery.AccessEntry]]:
    crawler = ("userByEmail", f"jc-crawler@{project}.iam.gserviceaccount.com")
    transformer = ("userByEmail", f"jc-transformer@{project}.iam.gserviceaccount.com")

    def entries(role, who):
        return [bigquery.AccessEntry(role, kind, value) for kind, value in who]

    authorized = bigquery.AccessEntry(
        None, "dataset",
        {"dataset": {"projectId": project, "datasetId": "analytics"}, "targetTypes": ["VIEWS"]},
    )
    return {
        "raw": entries(EDITOR, [crawler]) + entries(VIEWER, [transformer]),
        "ops": entries(EDITOR, [crawler, transformer]),
        "staging": entries(EDITOR, [transformer]),
        "mart": entries(EDITOR, [transformer]) + entries(VIEWER, members("PII_READER_MEMBERS")) + [authorized],
        "analytics": entries(EDITOR, [transformer]) + entries(VIEWER, members("ANALYST_MEMBERS")),
    }


def key(entry: bigquery.AccessEntry) -> tuple:
    return (entry.role, entry.entity_type, repr(entry.entity_id))


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    project = os.environ["GCP_PROJECT_ID"]
    client = bigquery.Client(project=project)

    for dataset_id, wanted in plan(project).items():
        dataset = client.get_dataset(f"{project}.{dataset_id}")
        current = list(dataset.access_entries)
        have = {key(e) for e in current}
        missing = [e for e in wanted if key(e) not in have]
        for e in missing:
            who = e.entity_id if isinstance(e.entity_id, str) else "authorized dataset analytics"
            print(f"{'would add' if args.dry_run else 'add'}  {dataset_id:<10} {e.role or 'VIEWS'}  {who}")
        if missing and not args.dry_run:
            dataset.access_entries = current + missing
            client.update_dataset(dataset, ["access_entries"])
        if not missing:
            print(f"ok    {dataset_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
