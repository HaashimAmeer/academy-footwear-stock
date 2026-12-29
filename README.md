# Academy footwear stock, 10 stores

How many units of each shoe and size are in stock at 10 Academy Sports + Outdoors stores, collected through String's fetch API. Standard-library Python, nothing to install.

Store lists were read on the morning of 28 December 2026. Units were counted from about 10 pm that night to 2 am.

To browse the data, download `site/index.html` and open it in a browser. Pick a store or a shoe to see its units, or open "Can I trust this?" for the limits. It is one file and works offline.

## Results

**129,355 units in store, across 1,782 different shoes.** Every shoe on each store's main list was counted, all sizes: 9,086 shoe/store pairs.

| Store | Shoes counted | Units in store | Units of the 341 shoes sold at all 10 |
|---|---|---|---|
| 33 Katy, TX | 1,172 | 20,825 | 9,655 |
| 101 Orange Park, FL | 1,066 | 14,612 | 7,941 |
| 28 Hixson, TN | 958 | 14,584 | 8,642 |
| 144 Hickory, NC | 968 | 13,301 | 7,580 |
| 93 Little Rock, AR | 882 | 13,117 | 8,431 |
| 107 Snellville, GA | 896 | 12,255 | 7,461 |
| 162 Auburn, AL | 964 | 12,188 | 7,193 |
| 281 Manhattan, KS | 814 | 11,008 | 7,322 |
| 271 Enid, OK | 756 | 9,857 | 6,564 |
| 344 Peoria, IL | 610 | 7,608 | 5,530 |

- Use the last column to compare stores fairly: it is the same shoes everywhere.
- 83% of sizes in stock have only 1 or 2 units.
- The 10 stores were chosen for variety (10 states, big-city suburbs and smaller towns). They do not represent the whole chain.
- **These totals are probably low.** The main lists showed 9,086 of the 11,016 shoes the site says these stores have (82%). See "Coverage".

## Three things that would have made the data wrong

**1. Warehouse stock looks like store stock.** The stock call puts both in the same field, told apart only by `storeInvType`:

| Label | Meaning | Counted as in store |
|---|---|---|
| `BOPIS` | In the store, can be ordered for pickup | Yes |
| `LSI` | In the store, no pickup option | Yes |
| `STS` | Ship-to-store: a pool many stores can order from | No, kept in its own column |

The same 356 units of one size came back for three stores. Across the full count, 70% of the units reported were `STS`. Mixed in, warehouse movements would look like store sales. The label meanings are inferred from the replies, not from Academy's documentation.

**2. The site hides shoes from its own store list.** Katy's list says 1,409 shoes but its pages show about 1,170. A normal browser shows the same kind of gap.

**3. Blank does not mean zero.** When the site gives no number, the row stays blank. It could be sold out or never carried.

## Coverage

How do we know nothing is missing? Each list is checked against the site's own total and its per-brand counts, and `audit` asks for stock on shoes a store did *not* list. Something is missing, and this is what we know about it:

- **Audit:** of 60 shoes their store did not list, 8 had units in store. All 8 were among the 30 that most other stores carry; none were among the 30 random ones.
- **Hidden-shoe check:** we then asked about every shoe that nine stores list and the tenth does not. **47 of 146 had units in store, 794 units in all.** Peoria had the most cases: 20 of 68, 282 units. This was run just after the full count, in the early hours of 29 December, and is kept in `hidden.csv.gz`, separate from the 129,355 total.
- **A second list** (`inventory_lsi`) recovers more shoes. With 41 more from category pages at Katy, it added 1,371 shoe/store pairs at five stores, bringing those stores to within 8 to 46 shoes of the site's brand counts. We counted a sample of 39 of the added pairs and 29 had no units, so the rest were left uncounted to save credit.
- **Peoria, Manhattan, Enid, Orange Park, Hickory** were not read from the second list, and are 134 to 205 shoes short. The site began refusing requests after about 30 quick pages. The collector now waits between requests and stops after repeated refusals.
- **Reliability:** all 9,125 stock calls succeeded, and 99.9% of listed sizes came back.

### Why are shoes missing?

The site does not say, but the evidence points to shoes being dropped after they are counted. Water Shoes at Katy is the clearest case: the site counted 9, the single page held 6 with no ads, and reloading gave the same 6. Its brand counts showed one HEYDUDE, one Magellan Outdoors and one SKECHERS missing. Every page of the main lists was read, so this is not a paging error.

Likely reasons, best supported first. These are inferences, not confirmed:

1. **Shoes are removed after the search counts them**, perhaps because they cannot be ordered for pickup or have incomplete data. This best fits pages that come back short.
2. **The count is out of date** and still includes shoes that recently sold out. This could explain part of the gap.
3. **The list varies by visitor location.** The second list's total for Katy moved between 1,486 and 1,662 as requests came from different places. This may add some noise to the main lists.

Some of the missing shoes are real stock: about a third (32%) of the shoes that every other store lists had units at the store that does not list them. The 794 units found equal 0.6% of the main total. That is only the part we checked, not the full gap, because shoes listed at fewer than nine stores were not asked about.

## Efficiency

| Question | Answer |
|---|---|
| Can one call return many products? | Listing pages: yes, 29 shoes each. Stock call: no, joined product numbers come back empty |
| Can one call cover many stores? | No, joined store numbers return no units |
| So what does a unit count cost? | One call per shoe per store, all sizes included: $0.0024 |
| Every main-list shoe at 10 stores, once | 9,086 calls, about $22 and 2.5 hours at one call a second |
| This whole project, tests included | $24.10 |

Every reply is saved, so a restart never pays twice, larger runs reuse smaller ones, and `--budget` caps the day's spending.

### A cheaper daily count

Stock is concentrated in popular shoes, so a daily count does not need every shoe:

| Shoes counted each day | Share of all units | Calls | Cost per day |
|---|---|---|---|
| Top 171 | 50% | 1,642 | $3.94 |
| Top 469 | 80% | 4,243 | $10.18 |
| Top 688 | 90% | 5,827 | $13.98 |
| All 1,782 | 100% | 9,086 | $21.81 |

Suggested schedule: follow the top 469 every day, and count everything once a week to pick up new shoes and changes in popularity. The ranking comes from one day of stock, not sales, so it should be refreshed after each full count. `python3 collect.py plan` rebuilds this table.

## Units sold

`compare` lines up two dates by store and size. A drop is a rough guide to sales. Because most sizes have 1 or 2 units, a sale often leaves a blank instead of a lower number, so sizes that went blank are reported separately. Deliveries, returns and transfers also move the count, so this is an estimate. **Only one day has been collected so far**, so there is no sales figure yet.

**Past days cannot be filled in later.** The site only reports stock as it is now, and we know of no source for past unit counts by store. The history starts on the first day of collection, and a missed day is lost. A full count costs about $22 a day. A fixed sample is far cheaper: 50 shared shoes plus 15 per store is 650 calls, about $1.56 a day. Academy's quarterly reports could later be used to check whether the estimates track real sales.

## Run it

```bash
echo "STRING_API_KEY=your-string-key" > .env
python3 collect.py list           # every shoe at each store
python3 collect.py fill           # add the second list
python3 collect.py audit          # test for hidden shoes
python3 collect.py stock --shared 50 --own 15 --budget 3.45          # a sample first
python3 collect.py stock --main --shared 50 --own 15 --budget 24.20  # then every main-list shoe
python3 check.py              # health check, safe to use during a run
python3 collect.py hidden         # shoes nearly every other store lists
python3 collect.py plan           # the cheaper daily count, no requests
python3 collect.py report         # overlap between stores, no requests
python3 collect.py compare 2026-12-28 2026-12-29
python3 build_page.py 2026-12-28 # rebuild the page, no requests
python3 -m unittest discover tests
```

| File in `data/<date>/` | What it holds |
|---|---|
| `listing.csv.gz`, `filled.csv.gz` | Shoes per store from the pickup list, and those added after |
| `stock.csv.gz` | One row per store and size: `store_units`, `ship_to_store_units`, `online_units` |
| `hidden.csv.gz`, `hidden_stock.csv.gz` | Shoes a store does not list but was asked about: units per shoe, then per size |
| `overlap.csv.gz` | How many stores carry each shoe |
| `coverage*.json`, `audit.json`, `stock_summary.json` | The checks behind the numbers above |

`probe*.py` are the small experiments behind the efficiency table.

## Next

1. Count the same shoes on a second day, so changes can be reported.
2. Read the second list for the other five stores at the slower pace.
3. Widen the hidden-shoe check to shoes listed at eight or fewer stores: `collect.py hidden --listed-at 8`.
4. Ask Academy or a data partner about permission: its terms restrict automated collection, which matters before a fund relies on this.
