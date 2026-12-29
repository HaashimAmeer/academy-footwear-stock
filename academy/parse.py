"""Pull product and stock records out of Academy pages and API responses."""
import json

DECODER = json.JSONDecoder()


def walk(node):
    """Yield every dict inside a JSON value."""
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, dict):
            yield n
            stack.extend(n.values())
        elif isinstance(n, list):
            stack.extend(n)


def store_number(value):
    """'0033', '033', 'store-33' and 33 are all the same store."""
    return int(str(value).lower().replace("store-", ""))


def json_arrays(text, key):
    """Decode every array stored under `key` in a page, in plain or escaped JSON."""
    for source in (text, text.replace('\\"', '"').replace("\\\\", "\\") if '\\"' + key in text else ""):
        pos, needle = 0, f'"{key}":'
        while (pos := source.find(needle, pos)) != -1:
            pos += len(needle)
            try:
                value, _ = DECODER.raw_decode(source[pos:].lstrip())
            except ValueError:
                continue
            if isinstance(value, list):
                yield value


def page_skus(html):
    """Color/size records on a product page, one per itemId."""
    found = {}
    for array in json_arrays(html, "sKUs"):
        for sku in array:
            if isinstance(sku, dict) and sku.get("itemId"):
                found.setdefault(str(sku["itemId"]), sku)
    return list(found.values())


def size_name(attributes):
    """{"Shoe Size": "10", "Shoe Width": "D", "Color": "Black"} -> size, width, color. Missing parts are blank."""
    clean = {k: "" if v in (None, "None") else str(v).strip() for k, v in attributes.items()}
    return {"size": clean.get("Shoe Size") or clean.get("Size", ""), "width": clean.get("Shoe Width", ""), "color": clean.get("Color", "")}


def product_sizes(html, product):
    """{item_id: size, width, color} from a product page. Other products on the page are ignored."""
    found = {}
    for sku in page_skus(html):
        if str(sku.get("parentPartNumber")) == str(product):
            named = size_name({a.get("name"): a.get("value") for a in sku.get("defining_attribute") or []})
            if any(named.values()):
                found[str(sku["itemId"])] = named
    return found


def listing_sizes(html):
    """{item_id: size, width, color} for the few versions a category page names."""
    return {str(d["skuId"]): size_name(d["definingAttributes"]) for array in json_arrays(html, "products") for d in walk(array)
            if d.get("skuId") and isinstance(d.get("definingAttributes"), dict) and d["definingAttributes"]}


def listed_stores(sku, field="inventory_pick"):
    return {store_number(s) for s in sku.get(field) or []}


def store_stock(response):
    """Rows from /api/product/inventoryaware.

    units is None when the site gives no number. That can mean sold out or never
    carried, so it is not turned into 0.

    The site puts different things in the same field, told apart by storeInvType. BOPIS is stock in
    that store that can be ordered for pickup. LSI is also in that store ("Available Today") but
    comes without the pickup option. STS (ship to store) is a pool any store can order from: the
    same 356 units of one size came back for three stores. BOPIS and LSI count as the store's own.
    """
    rows = {}
    for d in walk(response):
        if "partNumber" not in d or "availableQuantity" not in d or "inventoryStatus" not in d:
            continue
        store = (d.get("deliveryMessage") or {}).get("storeDeliveryMessage") or {}
        qty, kind = store.get("availableQuantity"), store.get("storeInvType")
        qty = None if qty in (None, "") else int(float(qty))
        rows[str(d["partNumber"])] = {
            "item_id": str(d["partNumber"]),
            "sku_id": d.get("skuId"),
            "store_units": qty if kind in ("BOPIS", "LSI") else None,
            "ship_to_store_units": qty if kind == "STS" else None,
            "store_inventory_type": kind,
            "store_status": store.get("key"),
            "online_units": int(float(d["availableQuantity"])),
            "online_status": d["inventoryStatus"],
        }
    return list(rows.values())


def listing(html):
    """(site's own totals, products) from a category page. Sponsored products are flagged,
    because the site mixes them in whether or not they match the filter."""
    start = html.find('"searchMetadata":')
    meta = DECODER.raw_decode(html[start + 17:])[0] if start != -1 else {}
    products = {}
    for array in json_arrays(html, "products"):
        for o in array:
            pid = isinstance(o, dict) and o.get("parentPartNumber")
            if not pid:
                continue
            skus = o.get("skuIds") or []
            if isinstance(skus, str):
                skus = json.loads(skus.replace("'", '"'))
            row = {"product_id": str(pid), "name": " ".join((o.get("name") or "").split()),
                   "brand": o.get("facet_Brand"), "category": o.get("primaryCatgroupName"),
                   "price_min": o.get("minProductPrice"), "price_max": o.get("maxProductPrice"),
                   "url": f"/p/{o.get('seoURL')}", "sku_count": len(skus),
                   "sponsored": bool(o.get("isSponsoredProductAd"))}
            old = products.get(row["product_id"])
            if old is None or old["sponsored"]:
                products[row["product_id"]] = row
    return meta, list(products.values())


def filter_counts(html, name):
    """{value: count} the site publishes for one of its own filters, e.g. facet_Brand."""
    for array in json_arrays(html, "filters"):
        for f in array:
            if isinstance(f, dict) and f.get("facetValue") == name:
                return {d["title"]: d["count"] for d in f.get("data", []) if d.get("count")}
    return {}
