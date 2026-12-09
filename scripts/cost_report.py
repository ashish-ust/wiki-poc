"""This month's AWS spend by service, next to the docs/COSTS.md estimate. ``make cost-report``.

Cost Explorer charges $0.01 per API request; this script makes exactly one and asks first.

    python scripts/cost_report.py --env dev [--yes]
"""

from __future__ import annotations

import argparse
from datetime import UTC, date, datetime, timedelta

import _aws

# docs/COSTS.md, medium usage with Nova Lite (USD/month, before GST).
ESTIMATE_USD = 1.25
GST = 0.18


def month_range(today: date) -> tuple[str, str]:
    start = today.replace(day=1)
    end = today + timedelta(days=1)  # Cost Explorer's end date is exclusive
    return start.isoformat(), end.isoformat()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="cost_report.py")
    parser.add_argument("--env", default="dev", help="label only: costs are per account")
    parser.add_argument("--yes", action="store_true", help="skip the $0.01 confirmation")
    args = parser.parse_args(argv)
    print("Cost Explorer bills $0.01 for this request (one GetCostAndUsage call).")
    if not args.yes:
        _aws.confirm("Continue?", env="cost", yes=False)
    start, end = month_range(datetime.now(UTC).date())
    ce = _aws.session().client("ce", region_name="us-east-1")  # Cost Explorer is global
    resp = ce.get_cost_and_usage(
        TimePeriod={"Start": start, "End": end},
        Granularity="MONTHLY",
        Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
    )
    rows: list[tuple[str, float]] = []
    for period in resp["ResultsByTime"]:
        for group in period["Groups"]:
            amount = float(group["Metrics"]["UnblendedCost"]["Amount"])
            if amount >= 0.005:
                rows.append((group["Keys"][0], amount))
    rows.sort(key=lambda r: r[1], reverse=True)
    total = sum(a for _, a in rows)
    print(f"\nAWS spend {start} .. {end} (all environments in the account):\n")
    for service, amount in rows:
        print(f"  {service:<55} ${amount:8.2f}")
    print(f"  {'TOTAL':<55} ${total:8.2f}  (~${total * (1 + GST):.2f} with 18% GST)")
    print(f"\nEstimate (docs/COSTS.md, Nova Lite, medium usage): ${ESTIMATE_USD:.2f}/month")
    days = datetime.now(UTC).day
    projected = total / days * 30
    print(f"Projected for 30 days at this rate: ${projected:.2f}")
    if projected > ESTIMATE_USD * 2:
        print("warning: spend is above twice the estimate; see docs/COSTS.md 'What breaks it'")


if __name__ == "__main__":
    main()
