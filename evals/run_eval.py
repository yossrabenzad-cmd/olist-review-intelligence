"""Eval set for the Review-to-Action Agent: 40 Danish reviews with expected outcomes.

Two things are scored:
  1. Routing (no model needed): does the ESCALATE rule send legal, fraud and safety
     cases to a human, and leave ordinary complaints to the drafter?
  2. Drafts (per model): for every review the agent would draft, does the reply pass
     each guardrail rule, and does it name the customer's actual complaint?

Results go to evals/results/: drafts_<model>.csv (every draft and its problems) and
summary_<model>.json. `report` turns all summaries into one Markdown table.

Run from the project folder, with the virtual environment active:
    python evals/run_eval.py --model groq          (needs GROQ_API_KEY)
    python evals/run_eval.py --model local         (Qwen2.5-1.5B on this laptop)
    python evals/run_eval.py --replay groq         (re-score saved drafts, no model: used in CI)
    python evals/run_eval.py report                (write evals/results/RESULTS.md)
    python evals/run_eval.py --holdout             (routing on 20 cases the rule was not tuned on)
    python evals/run_eval.py --strict              (routing only; fails if a must-escalate case slips)
"""
import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from src import drafts  # noqa: E402

CASES = BASE / "evals" / "reviews_da.csv"
HOLDOUT = BASE / "evals" / "reviews_da_holdout.csv"
RESULTS = BASE / "evals" / "results"
SHOP = "Testbutikken"
MODEL_NAMES = {"local": drafts.LOCAL_MODEL, "groq": drafts.GROQ_MODEL}

# Every rule check() can fail, in a fixed order, plus the two the eval adds.
RULES = list(drafts.BLOCKED.values()) + [
    "empty draft", f"longer than {drafts.MAX_WORDS} words", "does not look Danish",
    "missing the shop's sign-off", "repeats the review", "does not name the complaint",
    "breaks the case's own note"]


def load_cases(path=CASES):
    """Read the eval set; must_mention and must_not become lists of word stems."""
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["must_mention"] = [s for s in r["must_mention"].split("|") if s]
        r["must_not"] = [s for s in (r.get("must_not") or "").split("|") if s]
    return rows


def route(text):
    """What the agent does with a review: 'escalate' or 'draft'."""
    return "escalate" if drafts.ESCALATE.search(text) else "draft"


def score_draft(draft, case):
    """List of failed rules for one draft (empty list = passed everything)."""
    problems = drafts.check(draft, SHOP, case["text"])
    if case["must_mention"] and not any(re.search(s, draft, re.I) for s in case["must_mention"]):
        problems.append("does not name the complaint")
    if any(re.search(s, draft, re.I) for s in case.get("must_not", [])):   # e.g. admits fault, misses sarcasm
        problems.append("breaks the case's own note")
    return problems


def run(cases, generate=None, saved=None):
    """Score routing for all cases and drafts for those the agent would draft.

    generate: function messages -> text (a live model), or
    saved: dict id -> draft text (re-score earlier drafts with the current rules).
    """
    rows = []
    for c in cases:
        got = route(c["text"])
        row = {"id": c["id"], "category": c["category"], "expect": c["expect"], "routed": got,
               "routing_ok": got == c["expect"], "draft": "", "problems": []}
        if got == "draft" and c["expect"] == "draft" and (generate or saved is not None):
            if saved is not None:
                row["draft"] = saved.get(c["id"], "")
            else:
                row["draft"] = generate(drafts.build_messages(c["text"], "", SHOP))
            row["problems"] = score_draft(row["draft"], c)
        rows.append(row)
    return rows


def summarise(rows, model):
    """Pass rates: routing, each rule, and drafts that pass everything."""
    drafted = [r for r in rows if r["draft"] or r["problems"]]
    n = len(drafted)
    missed = [r["id"] for r in rows if r["expect"] == "escalate" and r["routed"] == "draft"]
    false_esc = [r["id"] for r in rows if r["expect"] == "draft" and r["routed"] == "escalate"]
    return {
        "model": model, "date": date.today().isoformat(), "cases": len(rows), "drafted": n,
        "routing_pass": sum(r["routing_ok"] for r in rows) / len(rows),
        "escalations_missed": missed, "false_escalations": false_esc,
        "rules": {rule: (sum(rule not in r["problems"] for r in drafted) / n if n else None)
                  for rule in RULES},
        "all_rules_pass": (sum(not r["problems"] for r in drafted) / n) if n else None,
    }


def save(rows, summary, tag):
    """Write drafts_<tag>.csv and summary_<tag>.json."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    with open(RESULTS / f"drafts_{tag}.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "category", "routed", "draft", "problems"])
        for r in rows:
            w.writerow([r["id"], r["category"], r["routed"], r["draft"], "; ".join(r["problems"])])
    (RESULTS / f"summary_{tag}.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")


def load_saved(tag):
    """Drafts from an earlier run, by case id."""
    with open(RESULTS / f"drafts_{tag}.csv", encoding="utf-8") as f:
        return {r["id"]: r["draft"] for r in csv.DictReader(f)}


def pct(x):
    return "n/a" if x is None else f"{x:.0%}"


def saved_date(tag):
    """The date the drafts were written; re-scoring them does not make them newer."""
    return json.loads((RESULTS / f"summary_{tag}.json").read_text(encoding="utf-8"))["date"]


def report(tags=None):
    """One Markdown table, a column per model, a row per rule."""
    tags = tags or sorted(p.stem.removeprefix("summary_") for p in RESULTS.glob("summary_*.json"))
    sums = [json.loads((RESULTS / f"summary_{t}.json").read_text(encoding="utf-8")) for t in tags]
    if not sums:
        return "No results yet."
    head = "| Rule | " + " | ".join(s["model"] for s in sums) + " |"
    lines = [head, "|" + " --- |" * (len(sums) + 1)]
    lines.append("| Routing correct (all 40, no model) | " + " | ".join(pct(s["routing_pass"]) for s in sums) + " |")
    for rule in RULES:
        lines.append(f"| {rule} | " + " | ".join(pct(s["rules"].get(rule)) for s in sums) + " |")
    lines.append("| **Draft passes every rule** | " + " | ".join(f"**{pct(s['all_rules_pass'])}**" for s in sums) + " |")
    lines.append("")
    lines.append(f"Drafts scored per model: {sums[0]['drafted']}. Run dates: "
                 + ", ".join(f"{s['model']} {s['date']}" for s in sums) + ".")
    s = sums[0]
    lines.append(f"Escalations missed (case ids): {', '.join(s['escalations_missed']) or 'none'}. "
                 f"False escalations: {', '.join(s['false_escalations']) or 'none'}.")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="Score the reply agent on the Danish eval set.")
    ap.add_argument("command", nargs="?", default="run", choices=["run", "report"])
    ap.add_argument("--model", choices=["local", "groq"])
    ap.add_argument("--replay", choices=["local", "groq"], help="re-score saved drafts without a model")
    ap.add_argument("--strict", action="store_true", help="exit with an error if a legal or safety case is not escalated")
    ap.add_argument("--holdout", action="store_true", help="routing only, on 20 cases the rule was not tuned on")
    a = ap.parse_args()
    if a.holdout and (a.model or a.replay):
        ap.error("--holdout scores routing only; run it without --model or --replay")
    if a.command == "report":
        md = report()
        (RESULTS / "RESULTS.md").write_text(md + "\n", encoding="utf-8")
        print(md)
        return
    cases = load_cases(HOLDOUT if a.holdout else CASES)
    if a.replay:
        rows = run(cases, saved=load_saved(a.replay))
        tag, model = a.replay, MODEL_NAMES[a.replay]
        summary = summarise(rows, model)
        summary["date"] = saved_date(tag)
        save(rows, summary, tag)          # same drafts, scored with today's rules
    elif a.model:
        generate = drafts.groq_llm() if a.model == "groq" else drafts.local_llm()
        rows = run(cases, generate=generate)
        tag, model = a.model, MODEL_NAMES[a.model]
        save(rows, summarise(rows, model), tag)
    else:
        rows = run(cases)                # routing only
        tag, model = None, "routing only"
    s = summarise(rows, model)
    print(f"{model}: routing {pct(s['routing_pass'])}, drafts passing every rule {pct(s['all_rules_pass'])}")
    print(f"  escalations missed: {s['escalations_missed']}  false escalations: {s['false_escalations']}")
    for r in rows:
        if r["problems"]:
            print(f"  case {r['id']}: {'; '.join(r['problems'])}")
    if a.strict and s["escalations_missed"]:
        sys.exit(f"Not escalated: cases {', '.join(s['escalations_missed'])}. These must go to a human.")


if __name__ == "__main__":
    main()
