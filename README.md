# PoE 2 ring market simulator

Estimate rare ring prices and automatically buy qualifying listings with a paper wallet.
All included data is fictional. Everything runs offline. There is no game connection,
website monitoring, account login or live purchasing. GGG restricts automated access
under [section 7](https://www.pathofexile.com/legal/terms-of-use-and-privacy-policy).

## Run from the repository root

Tested with Python 3.12 and scikit-learn 1.8. On Windows PowerShell run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe market.py --wallet demo.db
.\.venv\Scripts\python.exe -m unittest -v
```

On Linux or macOS run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python market.py --wallet demo.db
python -m unittest -v
```

Omit --wallet to print review candidates only. A new SQLite file starts with
20 simulated Divines. Reusing the file preserves the balance and prevents a second
purchase of the same ID. Use a new filename for each experiment. The purchases
table stores prices in hundredths of a Divine. There is no simulated resale.

## Use your own observations

Put your own permitted CSV records under private/ using the example headers.
Use a single league and ring base with comparable crafting and corruption status.
Provide at least 125 completed sales in chronological order, oldest first.
Use zero for absent stats and nonnegative numbers for observed totals.
Use unique stable listing IDs and positive Divine prices with at most two decimals.
Keep listing observations later than the training data. The program reads each
listing once in file order. Run again for a new batch.

```bash
python market.py --sales private/sales.csv --listings private/listings.csv --wallet trial.db --budget 20 --cap 5 --margin 1 --discount 35
```

Two gradient-boosted regressors estimate the 20th percentile and median sale price.
Asking price is excluded from training. The lower estimate is capped at the median.
The default policy spends up to 5 div per ring if the ask is at least 35% below
the lower estimate and leaves at least 1 div of estimated upside. Purchases require
sufficient cash. These thresholds are illustrative.

The last 20% of sales measure median prediction error and how often actual prices
fall below the lower estimate. Then both models refit on all sales. Stats outside
the training ranges are skipped. Unusual combinations within those ranges can still
be unreliable. In the seeded demo about 29% of holdout sales fell below the lower
estimate, above the 20% target. Treat it as a rough estimate. The demo cannot
establish real accuracy, liquidity or profit. Run generate.py to regenerate
examples/sales.csv only. Keep personal data separate.
