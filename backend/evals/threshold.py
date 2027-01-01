"""Picks how sure the model must be, using only practice reviews. Run: python -m evals.threshold

Five rounds. Each time, all reviews of some products are held back, and the model is asked about them.
"""
import csv
from pathlib import Path

from sklearn.model_selection import GroupKFold

from app.model import Model


def main():
    with (Path(__file__).parents[1] / "data" / "real_practice.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    got = []
    for keep, hold in GroupKFold(5).split(rows, groups=[r["product"] for r in rows]):
        m = Model(reviews=[(rows[i]["message"], rows[i]["reason"]) for i in keep])
        for i in hold:
            out = m.read(rows[i]["message"])
            got.append((out["sure"], out["reason"] == rows[i]["reason"]))
    print("sure at least   answers itself   right when it does")
    for t in (0, 0.5, 0.6, 0.7, 0.8):
        k = [ok for s, ok in got if s >= t]
        print(f"{t:>12}   {len(k) / len(got):>14.0%}   {sum(k) / len(k):>18.0%}")


if __name__ == "__main__":
    main()
