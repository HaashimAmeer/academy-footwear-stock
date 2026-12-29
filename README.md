# Academy footwear stock at 10 stores

This counts how many units of each shoe, in every size, are in stock at 10 Academy Sports + Outdoors stores. I collected it through String's fetch API on the night of December 28, 2026.

## The short version

- **What I counted:** 122,353 units across 1,604 different shoes. That's every shoe on each store's main list, in every size.
- **Is it efficient?** Partly. One call returns 29 shoes when I'm listing them, but stock takes one call per shoe per store. Counting every shoe once costs about $20, and tracking 80% of the units would cost about $9 a day.
- **Is the site hiding shoes?** Yes. Its pages only show 82% of the footwear it says these stores have, and some of the missing ones really are in stock.
- **Units sold:** not yet, since that needs at least two days of counts and I have one.

![The page, showing units by brand](docs/page.png)

**To look through the data**, download `site/index.html` and open it in a browser. It works offline, and it's built around what I think a fund would ask:

- **Brands:** how much of the shelf does each company hold, and what would it cost to track one every day?
- **Stores:** what does each store have more or less of than usual?
- **Shoes:** how many units are left at each store, and in which sizes?
- **Daily cost:** what does a daily budget get you? You can download the list of shoes to track and give it straight to the script.
- **Limits:** what the numbers can't tell you.

## What's in each store

| Store | Shoes | Units in store | Units of the 306 shoes all 10 stores list |
|---|---|---|---|
| Katy, TX (33) | 1,068 | 20,047 | 9,384 |
| Hixson, TN (28) | 852 | 13,836 | 8,369 |
| Orange Park, FL (101) | 962 | 13,834 | 7,653 |
| Little Rock, AR (93) | 794 | 12,609 | 8,139 |
| Hickory, NC (144) | 868 | 12,565 | 7,322 |
| Snellville, GA (107) | 814 | 11,726 | 7,202 |
| Auburn, AL (162) | 862 | 11,484 | 6,933 |
| Manhattan, KS (281) | 716 | 10,211 | 7,010 |
| Enid, OK (271) | 665 | 9,097 | 6,286 |
| Peoria, IL (344) | 529 | 6,944 | 5,266 |

The last column is the fairest way to compare stores, since it's the same shoes everywhere.

**Accessories aren't included.** Academy also files insoles, laces, socks and Crocs charms under footwear. I counted those too (178 products, 7,002 units), but I left them out of the totals here. They're still in the data files. I sort them by brand and product name, so a few could be in the wrong group.

I picked the 10 stores for variety - 10 different states, with a mix of big-city suburbs and smaller towns. They don't represent the whole chain, so I wouldn't use them to say how Academy is doing nationwide.

**Sizes have names for 88% of the units.** Academy's stock data identifies each size by an item number, so I read one product page per shoe to find out which size and color it is. I did this for the 423 most-stocked shoes, where every unit now has a name. The rest are counted but mostly show only the item number. This matters because a store with 20 pairs in every size is in a different spot from one with 20 pairs in just 6s and 14s.

## Is it efficient?

| What I tested | Result |
|---|---|
| Many shoes in one listing call | Works, 29 shoes per page |
| Many shoes in one stock call | Doesn't work, it comes back empty |
| Many stores in one stock call | Doesn't work, it returns no units |

So the cheapest way I found to get stock is one call per shoe per store, which returns every size for $0.0024. My full run was 9,086 calls, about $22 and 2.5 hours. Skipping accessories would bring that down to 8,130 calls and about $20. The whole project cost $25.11, tests included.

**What I'd run every day:** you don't need to count every shoe daily, because most of the stock sits in the popular ones.

| Shoes counted each day | Share of all units | Cost per day |
|---|---|---|
| Top 159 | 50% | $3.67 |
| Top 423 | 80% | $9.21 |
| Top 611 | 90% | $12.44 |
| All 1,604 | 100% | $19.51 |

I'd follow the top 423 every day and do a full count once a week to pick up new shoes. That's about $75 a week instead of $137. This ranking comes from one day of stock and not from sales, so I'd refresh it after each full count.

To run it, download the list from the page's Daily cost tab, then:

```bash
python3 collect.py stock --from academy-tracking-list-423-shoes.csv --budget 9.50
```

To avoid paying twice, every reply is saved, so a run that stops picks up where it left off. There's also a spending cap on each day.

## Is the site hiding shoes?

Yes. Academy says these stores list 11,016 footwear products between them, but its pages only showed me 9,086 (accessories included). I read every page, and a normal browser shows the same kind of gap, so it isn't the script missing something.

**Are the missing shoes really in the stores?** Some are. I took every case where nine stores list a shoe and the tenth doesn't, then asked the tenth store directly. **40 of those 136 shoes were in stock, 753 units in all.** Peoria had the most, with 20 shoes and 282 units. I kept these separate from the 122,353 total.

An earlier check of 60 products pointed the same way: 8 of the 30 that most other stores carry were in stock (5 of them shoes), and none of the 30 I picked at random were. So the totals here are probably low, but the 18% gap isn't all real stock either.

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

I caught this when three different stores all reported the same 356 units of one size. It matters a lot, because about 71% of the shoe units Academy reported were shared stock. If I'd mixed them in, warehouse movements would have looked like store sales. I worked these labels out from the data, not from Academy's documentation.

**Blank doesn't mean zero.** Sometimes Academy gives no number for a size. It could be sold out or never carried, so I left it blank instead of guessing.

## Getting to units sold

The idea is to count the same shoes on two days and look at what dropped. `collect.py compare` does this for each store and size, but there are a few things to know:

- **It's an estimate.** Deliveries, returns and transfers also change the count.
- **Small numbers make it harder.** About 85% of the sizes in stock have only 1 or 2 units, so a sale often turns a number into a blank. I report those separately.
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
python3 collect.py stock --from data/2026-12-28/stock.csv.gz --budget 24    # count the same shoes again another day
python3 collect.py sizes --budget 1.10    # name the sizes of the 423 most-stocked shoes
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
| `stock_by_size.csv.gz` | **Start here.** Everything in stock, one row per store, shoe, size, width and color |
| `sizes.csv.gz` | The size, width and color behind each item number |
| `stock.csv.gz` | One row per store and size: `store_units`, `ship_to_store_units`, `online_units` |
| `hidden.csv.gz`, `hidden_stock.csv.gz` | Shoes a store doesn't list but I asked about anyway: units per shoe, then per size |
| `overlap.csv.gz` | How many stores carry each shoe |
| `coverage*.json`, `audit.json`, `stock_summary.json` | The checks behind the numbers above |

The `probe*.py` files are the small experiments I ran to answer the efficiency questions.
