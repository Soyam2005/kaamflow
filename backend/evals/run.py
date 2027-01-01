"""How often does each reader understand a message? Run: python -m evals.run
Add --mistakes to see every message it got wrong.

Compares the old keyword reader, KaamFlow's own model, and a language model if one is set up.
Add real messages to the files here as you find them. Never copy these into app/training.py.
"""
import csv
from pathlib import Path

from app import config, reader
from app.config import SURE


def score(name, read, file, show=False):
    rows = list(csv.DictReader((Path(__file__).parent / file).open(encoding="utf-8")))
    good, sure, sure_right = {k: 0 for k in ("reason", "wants") if k in rows[0]}, 0, 0
    print(f"\n{name}")
    for r in rows:
        out = read(r["message"])
        for k in good:
            good[k] += (out[k] or "") == r[k]
        if out.get("sure", 1) >= SURE:
            sure += 1
            sure_right += out["reason"] == r["reason"]
        if show and out["reason"] != r["reason"]:
            print(f"  wanted {r['reason']}, got {out['reason']} ({out.get('sure', 1):.0%} sure) | {r['message']}")
    n = len(rows)
    print(f"  reason: {good['reason']} of {n} right ({good['reason'] / n:.0%})")
    if "wants" in good:
        print(f"  wish:   {good['wants']} of {n} right ({good['wants'] / n:.0%})")
    if sure < n:
        print(f"  when sure: {sure_right} of {sure} right ({sure_right / sure:.0%}). The other {n - sure} are checked against the customer's choice or go to a manager")


if __name__ == "__main__":
    import sys

    show = "--mistakes" in sys.argv
    readers = [("Keywords (the first version)", reader.by_keywords), ("KaamFlow's own model", reader.by_model)]
    if config.LLM_API_KEY and config.LLM_MODEL:
        readers.append((config.LLM_MODEL, reader.by_llm))
    for title, file in (("REAL REVIEWS, English, from Flipkart", "real_reviews.csv"), ("WRITTEN FOR THIS PROJECT, Hindi, Hinglish and English", "messages.csv")):
        print("\n==", title)
        for name, read in readers:
            score(name, read, file, show)
