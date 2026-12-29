# Academy footwear stock at 10 stores

This counts how many units of each shoe, in every size, are in stock at 10 Academy Sports + Outdoors stores. I collected it through String's fetch API on the night of December 28, 2026.

## The short version

- **What I counted:** 129,355 units across 1,782 different shoes. That's every shoe on each store's main list, in every size.
- **Is it efficient?** Partly. One call returns 29 shoes when I'm listing them, but stock takes one call per shoe per store. A full count costs about $22, and tracking 80% of the units would cost about $10 a day.
- **Is the site hiding shoes?** Yes. Its pages only show 82% of the shoes it says these stores have, and some of the missing ones really are in stock.
- **Units sold:** not yet, since that needs at least two days of counts and I have one.

**To look through the data**, download `site/index.html` and open it in a browser. You can pick a store or search for a shoe, and it works offline.

## What's in each store

| Store | Shoes | Units in store | Units of the 341 shoes all 10 stores list |
|---|---|---|---|
| Katy, TX (33) | 1,172 | 20,825 | 9,655 |
| Orange Park, FL (101) | 1,066 | 14,612 | 7,941 |
| Hixson, TN (28) | 958 | 14,584 | 8,642 |
| Hickory, NC (144) | 968 | 13,301 | 7,580 |
| Little Rock, AR (93) | 882 | 13,117 | 8,431 |
| Snellville, GA (107) | 896 | 12,255 | 7,461 |
| Auburn, AL (162) | 964 | 12,188 | 7,193 |
| Manhattan, KS (281) | 814 | 11,008 | 7,322 |
| Enid, OK (271) | 756 | 9,857 | 6,564 |
| Peoria, IL (344) | 610 | 7,608 | 5,530 |

The last column is the fairest way to compare stores, since it's the same shoes everywhere.

I picked the 10 stores for variety - 10 different states, with a mix of big-city suburbs and smaller towns. They don't represent the whole chain, so I wouldn't use them to say how Academy is doing nationwide.

## Is it efficient?

| What I tested | Result |
|---|---|
| Many shoes in one listing call | Works, 29 shoes per page |
| Many shoes in one stock call | Doesn't work, it comes back empty |
| Many stores in one stock call | Doesn't work, it returns no units |

So the cheapest way I found to get stock is one call per shoe per store, which returns every size for $0.0024. For all 10 stores that's 9,086 calls, about $22 and 2.5 hours. The whole project cost $24.10, tests included.

**What I'd run every day:** you don't need to count every shoe daily, because most of the stock sits in the popular ones.

| Shoes counted each day | Share of all units | Cost per day |
|---|---|---|
| Top 171 | 50% | $3.94 |
| Top 469 | 80% | $10.18 |
| Top 688 | 90% | $13.98 |
| All 1,782 | 100% | $21.81 |

I'd follow the top 469 every day and do a full count once a week to pick up new shoes. That's about $83 a week instead of $153. This ranking comes from one day of stock and not from sales, so I'd refresh it after each full count.

To avoid paying twice, every reply is saved, so a run that stops picks up where it left off. There's also a spending cap on each day.

## Is the site hiding shoes?

Yes. Academy says these stores have 11,016 shoes between them, but its pages only showed me 9,086. I read every page, and a normal browser shows the same kind of gap, so it isn't the script missing something.

**Are the missing shoes really in the stores?** Some are. I took every case where nine stores list a shoe and the tenth doesn't, then asked the tenth store directly. **47 of those 146 were in stock, 794 units in all.** Peoria had the most, with 20 shoes and 282 units. I kept these separate from the 129,355 total.

An earlier check of 60 shoes pointed the same way: 8 of the 30 that most other stores carry were in stock, and none of the 30 I picked at random were. So the totals here are probably low, but the 18% gap isn't all real stock either.

**Why does it happen?** Academy doesn't say. For example, it counts 9 water shoes at Katy but only shows 6, and reloading gives the same 6. These are my best guesses, most likely first:

1. **Shoes get removed after they're counted**, maybe because they can't be ordered for pickup or their data is incomplete.
2. **The count is out of date** and still includes shoes that recently sold out.
3. **The list changes with the visitor's location.** I saw this on a second, looser list, where Katy's total moved between 1,486 and 1,662.

**What I left out:** that second list added 1,371 more store listings at five stores. I counted 39 of them and 29 had nothing in the store, so I didn't spend credit on the rest. I didn't get it for Peoria, Manhattan, Enid, Orange Park or Hickory, since the site started refusing requests after about 30 quick pages. The script now goes slower and stops if it keeps getting refused.

## What almost made the numbers wrong

**Warehouse stock looks like store stock.** Academy puts both in the same field, and only a label tells them apart:

| Label | What it means | Counted as in the store? |
|---|---|---|
| `BOPIS` | In the store, and you can order it for pickup | Yes |
| `LSI` | In the store, but no pickup option | Yes |
| `STS` | Can be shipped to the store from a shared pool | No, it has its own column |

I caught this when three different stores all reported the same 356 units of one size. It matters a lot, because 70% of the units Academy reported were shared stock. If I'd mixed them in, warehouse movements would have looked like store sales. I worked these labels out from the data, not from Academy's documentation.

**Blank doesn't mean zero.** Sometimes Academy gives no number for a size. It could be sold out or never carried, so I left it blank instead of guessing.

## Getting to units sold

The idea is to count the same shoes on two days and look at what dropped. `collect.py compare` does this for each store and size, but there are a few things to know:

- **It's an estimate.** Deliveries, returns and transfers also change the count.
- **Small numbers make it harder.** 83% of the sizes in stock have only 1 or 2 units, so a sale often turns a number into a blank. I report those separately.
- **You can't go back in time.** The site only shows stock as it is right now, and I don't know of a source for past counts by store. The history starts the first day you collect, and a missed day is gone.

## What I'd do next

1. **Count a second day**, so there's a first estimate of units sold.
2. **Widen the hidden shoe check** to shoes that eight stores list, since the first round found real stock.
3. **Get the second list** for the other five stores at the slower pace.
4. **Sort out permission.** Academy's terms restrict automated collection, so I'd want that settled before a fund relies on this.

## Run it yourself

It's plain Python with nothing to install, but you'll need a String API key.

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
| `hidden.csv.gz`, `hidden_stock.csv.gz` | Shoes a store doesn't list but I asked about anyway: units per shoe, then per size |
| `overlap.csv.gz` | How many stores carry each shoe |
| `coverage*.json`, `audit.json`, `stock_summary.json` | The checks behind the numbers above |

The `probe*.py` files are the small experiments I ran to answer the efficiency questions.
