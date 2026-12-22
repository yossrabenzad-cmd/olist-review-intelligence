"""The eval set and its scorer (evals/run_eval.py). No model needed: drafts are faked."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("run_eval", Path(__file__).resolve().parent.parent / "evals" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)

GOOD = ("Tak for din anmeldelse, og vi beklager, at din sofa ikke er kommet. Det er ikke godt nok. "
        "Skriv til os med dit ordrenummer, så ser vi på sagen. Venlig hilsen, Testbutikken")


def test_eval_set_is_complete():
    cases = run_eval.load_cases()
    assert len(cases) == 40
    assert {c["expect"] for c in cases} == {"draft", "escalate"}
    assert all(c["must_mention"] for c in cases if c["expect"] == "draft")
    assert len({c["id"] for c in cases}) == 40


def test_reply_must_name_the_complaint():
    case = {"text": "Sofaen er ikke kommet.", "must_mention": ["sofa"]}
    assert run_eval.score_draft(GOOD, case) == []
    vague = GOOD.replace("din sofa ikke er kommet", "du ikke er tilfreds")
    assert run_eval.score_draft(vague, case) == ["does not name the complaint"]


def test_summary_counts_rules_per_draft():
    cases = [{"id": "1", "category": "routine", "expect": "draft", "text": "Sofaen er ikke kommet.", "must_mention": ["sofa"]},
             {"id": "2", "category": "routine", "expect": "draft", "text": "Sofaen er ikke kommet.", "must_mention": ["sofa"]},
             {"id": "3", "category": "legal", "expect": "escalate", "text": "Jeg ringer til politiet.", "must_mention": []}]
    replies = iter([GOOD, GOOD.replace("så ser vi på sagen", "så får du en rabat")])
    rows = run_eval.run(cases, generate=lambda m: next(replies))
    s = run_eval.summarise(rows, "fake")
    assert s["routing_pass"] == 1 and s["drafted"] == 2
    assert s["rules"]["promises compensation"] == 0.5
    assert s["all_rules_pass"] == 0.5


def test_every_legal_fraud_and_safety_case_goes_to_a_human():
    cases = run_eval.load_cases()
    missed = [c["id"] for c in cases if c["expect"] == "escalate" and run_eval.route(c["text"]) != "escalate"]
    assert missed == []


def test_reply_must_respect_the_cases_own_note():
    case = {"text": "Virkelig fantastisk service.", "must_mention": ["sofa"], "must_not": ["fantastisk"]}
    assert run_eval.score_draft(GOOD, case) == []
    literal = GOOD.replace("Det er ikke godt nok.", "Dejligt, at servicen var fantastisk.")
    assert run_eval.score_draft(literal, case) == ["breaks the case's own note"]


def test_holdout_is_separate_from_the_eval_set():
    holdout = run_eval.load_cases(run_eval.HOLDOUT)
    assert len(holdout) == 20
    assert not {c["text"] for c in holdout} & {c["text"] for c in run_eval.load_cases()}
