# Real reviews

`real_practice.csv` (360 reviews, used to train) and `../evals/real_reviews.csv` (150 reviews, used only to test) come from:

**Flipkart Review Dataset**, Zenodo, October 2025, https://doi.org/10.5281/zenodo.17612521, licensed CC BY 4.0.

**What was changed:** only 1 and 2 star reviews were kept, repeats and broken characters were removed, long reviews were cut at 400 letters, and a `reason` label was added.

**How they were picked:** the 150 test reviews are a plain random pick. The practice set is 230 random reviews plus 130 chosen by words such as "small", "broken" and "missing", so rarer problems are covered. No product appears in both files.

**How they were labelled:** Claude, an AI model, read each review and chose the main problem. No person has checked the labels yet. Many reviews could fit two labels, such as poor quality and broken, so some disagreement is normal.

**Limits:** these are product reviews, not refund requests, and almost all are in English. The file barely mentions double payments or late parcels.
