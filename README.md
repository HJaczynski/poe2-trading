# PoE 2 ring valuation and paper trading

This project is independent of Grinding Gear Games and has no GGG endorsement.
It accepts user-supplied ring records. The currency client reads historical
[public exchange data](https://www.pathofexile.com/developer/docs/reference#currencyexchange).
There is no trade-site crawler, account login or game automation.

## Replay asking prices

Use Python 3.12 from the repository root in an activated virtual environment.

```bash
python -m pip install -r requirements.txt
python demo_listings.py
python backtesting.py private/demo.jsonl --budget 20 --cap 5 --margin 1 --discount 35
python -m unittest -v
```

Open **private/replay.html** for the decision table. **private/replay.json**
also includes neighbor IDs, nearest standardized distance, fold cutoffs (Unix
seconds), unseen feature keys and observed fractions below each quantile.
JSON monetary fields use hundredths of a Divine except mae_div. CLI amounts and
HTML use Divines. Each run resets its simulated wallet and replaces these reports.

The demo invents 800 asks including occasional price cuts. Three expanding
windows score 600 later listings. In the initial run the wallet spent 19.85 of
20 div on 10 simulated buys. Mean absolute error was 0.911 div
(Q50 predictions). About 20.7% of asks were below
Q10. The quantiles are poorly calibrated. These numbers establish neither real
market accuracy nor profitability.

### Supply your own listings

Use one JSON object per line, one league and ring base per file. Use the first
observation of each distinct listing and avoid relists of identical items.
Supply only permitted data. No seller fields or credentials are needed.
Example with optional fields for known crafting slots and monitoring history

```json
{"id":"local-1","observed_at":"2025-09-01T01:15:00Z","tracked_until":"2025-09-02T03:00:00Z","league":"Rise of the Abyssal","listing":{"price":{"amount":100,"currency":"exalted"}},"item":{"baseType":"Gold Ring","ilvl":80,"rarity":"Rare","openPrefixes":1,"explicitMods":["+90 to maximum Life","+24% to Fire Resistance"],"extended":{"mods":{"explicit":[{"tier":"P3"}]}}}}
```

Use a trade-shaped item object or an English copied rare ring string with
Rarity, name, base, Item Level and modifier lines in the item field.
Outer metadata and price are required even with pasted text. observed_at
is when you first saw the listing. Every timestamp must include a UTC offset.
The parser handles a subset of English stat lines. It counts other modifier
patterns without learning their rolls. Tier tags come from extended.mods.explicit.
Open slots need explicit openPrefixes and openSuffixes values, otherwise -1
means unknown. Complex hybrids, unusual text or implicit annotations may need
manual normalization. Inspect feature_engineering.py before applying to new gear.

Supply ended_at for observed disappearance, or tracked_until for a listing
still present at the last check. Leave both out for untracked snapshots.
The cohort Kaplan–Meier 24h estimate is omitted for incomplete tracking
or insufficient follow-up. Future events are censored at the training cutoff.
A withdrawal counts as disappearance. This descriptive metric is separate
from the purchase rule.

### Currency conversion

Divine prices require no downloads. For other prices cache the previous
completed UTC hour for each observation. The example above uses Unix hour
1756684800. Pass an identifiable user agent following GGG's developer policy.

```bash
python currency_exchange.py 1756684800 --hours 1 --user-agent "OAuth YOUR_APP/1.0 (contact: YOUR_CONTACT)"
python backtesting.py private/listings.jsonl --folds 3
```

The downloader accepts 1–24 hours per call, skips cached hours and stops
on HTTP errors. Respect retry instructions before resuming. Conversion uses
the league-specific ratio of traded volumes against Divine Orbs. Supply divine,
div, exalted, chaos or the full currency metadata ID. No current-hour estimates,
interpolation or fallback between leagues. Missing rates or sub-precision prices
abort the import. Values are rounded half up to 0.01 div.

### How replay works

Split distinct observation times into folds + 1 blocks. Keep at least 100
records in the first block (400 distinct times recommended for three folds).
Refit on strictly earlier blocks only. CatBoost jointly estimates Q10, Q25,
Q50, Q75 and Q90 of asking prices. Sort outputs to remove quantile crossings.
Compare against the median of 50 nearest standardized historical feature vectors.
Both estimates use the same history and can share biases. No distance cutoff
is applied. Unseen feature keys trigger a skip. For other items the smaller
of Q10 and the comparable median must meet the spending, discount and margin
rules below. Simulated fills assume immediate availability. No resale is modeled.

## Original workflow for confirmed transactions


Estimate rare ring prices and automatically buy qualifying listings with a paper wallet.
All included data is fictional. Everything runs offline. There is no game connection,
website monitoring, account login or live purchasing. GGG restricts automated access
under [section 7](https://www.pathofexile.com/legal/terms-of-use-and-privacy-policy).

## Run from the repository root

Tested with Python 3.12 and scikit-learn 1.8. On Windows PowerShell run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe market.py --dashboard --wallet demo.db
.\.venv\Scripts\python.exe -m unittest -v
```

On Linux or macOS run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python market.py --dashboard --wallet demo.db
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

## Compare models and inspect the replay

Open dashboard.html after a run with --dashboard. This local file includes the
listing IDs and model outputs. Keep it private. The discount slider previews
qualification without changing the saved run or wallet. Re-run to refresh.

Both models are evaluated on every run. Use --model catboost for CatBoost
decisions or --model baseline for the default scikit-learn estimator.
On the fictional sample, CatBoost reduced mean absolute error from 0.736 to
0.662 div, but 32.5% of sales fell below its predicted 20th percentile.
Neither model is calibrated well enough to treat the lower estimate as a floor.

ADWIN monitors actual / (actual + predicted median) in holdout order, skipping
unsupported items. Values above 0.5 indicate underpricing by the model.
Alerts mark possible shifts in mean bias. The detector resets on each replay.
It cannot detect every change and does not stop orders or trigger retraining.

## Import completed sales

With the environment active, copy examples/transactions.csv to private/raw.csv
and fill it with at least 125 distinct sales. Create private/ first if needed.
Use a single league and ring base, ISO timestamps with UTC offsets such as
2026-10-12T18:30:00+02:00, and positive sale prices in Divines. Supply confirmed
transactions only. Keep unfilled asks in a separate listings file.

```bash
python import_sales.py private/raw.csv
python market.py --sales private/sales.csv --listings private/listings.csv --model catboost --wallet trial.db --dashboard
```

The importer checks IDs and cohort, sorts by UTC time and replaces private/sales.csv
with the normalized data. It cannot verify sales or infer missing modifiers. Use
a separate wallet per cohort. Python 3.12 is recommended.

## Monitor incoming observations with uv

This local monitor has no connection to the trade website. Use an English
rare ring copied manually or a permitted append-only JSONL export. It never
places orders. From the project root after uv init and uv add -r requirements.txt numpy

```powershell
uv run monitor.py --league "Your league" --base "Gold Ring"
```

Use a stable listing ID, enter the price in Divines, paste the item, then type
a single dot on its own line. Leave the ID blank to exit. Normalized records
are appended to private/observed.jsonl. Use a separate --log per league and base.
Run one writer per log. For a supplied file use the listing schema above,
in chronological order, with one complete newline-terminated object per line.

```powershell
uv run monitor.py --league "Your league" --base "Gold Ring" --follow private/inbox.jsonl
```

The existing input file is read from the beginning, then checked for appends
every 250 ms. Restart after rotation. Already recorded IDs are skipped. Invalid
records are skipped with diagnostics. Non-Divine prices require cached rates.
The log stores normalized asks, not outcome history. Use the original tracking
dataset for survival analysis. Avoid selecting only bargains for training.

The model needs 100 strictly earlier, varied observations. It retrains on
restart and every 25 additional earlier observations. A review signal requires
an ask at most 5 div, at least 1 div below both Q10 and the comparable median,
and at least 35% below both. These are experimental asking-price comparisons.

## One-shot search on an authorized compatible service

search_feed.py adds an optional network client. No marketplace service is
configured. Use only a service where you have permission to automate queries
and retain observations. Rate limits alone do not establish that permission.
The fetch response contract is tested with mocks only. No live bulk
provider has been verified. See the [GGG developer policy](https://www.pathofexile.com/developer/docs).

```powershell
uv run search_feed.py --service $env:AUTHORIZED_MARKET_ROOT --user-agent $env:MARKET_AGENT --league "Example" --base "Gold Ring" --sort indexed
```

The root must be HTTPS including any API version prefix. Supply your own
identifying agent. One invocation searches one base, deduplicates IDs against
the log and fetches at most ten IDs per batch. Only the returned search page
is considered. Use --sort price for ascending asks. The program sends no
account credentials, follows no redirects and places no orders. Use one process
per log. Currency conversion requires the same cache as the monitor.
Throttle state is in memory within the invocation. The client paces requests
from advertised windows and retries a 429 once with numeric Retry-After.
Other HTTP errors stop the run. There is no background polling.

### PoE 2 Trade preset

Use only within your GGG approval. Preview the query offline with a placeholder league

```powershell
uv run search_feed.py --ggg --league "Example" --base "Gold Ring" --divine-only --dry-run
```

For one live search set MARKET_AGENT to your approved application identity,
substitute the league and base, and remove --dry-run. The preset requests at
most 10 unseen IDs by default. Use --limit 1 through 100 within your allowance.
The limit counts IDs, not requests. A 10-ID run can issue one search and one
fetch, plus at most one retry per request on numeric Retry-After. The optional
--divine-only filter avoids needing hourly conversion data but biases the sample.
Keep a separate --log for each league and base. The preset was initially tested offline
against simulated responses only. It sends no account credentials.

For exact projectile skill levels, use the following PowerShell command after
setting MARKET_AGENT. Omit --projectile-level to search without that requirement.

```powershell
uv run search_feed.py --ggg --league "Conquerors of Wraeclast" --base "Gold Ring" --projectile-level 3 --log private/cow-gold.jsonl
```

This checks for at least one matching explicit, fractured or desecrated stat.
The live search returned zero for this combination during testing. The same
search without the modifier returned IDs. No matching item was fetched.
