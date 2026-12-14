"""Customer shopping, smart discovery, safe cart/checkout state machine, and admin service.

Security & safety guarantees:
- Strictly parameterized SQLite queries (no dynamic SQL values).
- Authoritative prices, discounts, delivery fees, and stock come only from `catalog_products`.
- `create_order` enforces `confirmed=True` and an active unmodified `pending_checkouts` snapshot.
- All orders are explicitly tagged `is_demo=1` (no real payment processing).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

FREE_DELIVERY_THRESHOLD_INR = 999.0
STANDARD_DELIVERY_FEE_INR = 79.0

_QUERY_STOP_WORDS = {
    "i",
    "me",
    "my",
    "we",
    "want",
    "need",
    "looking",
    "for",
    "find",
    "show",
    "get",
    "give",
    "suggest",
    "recommend",
    "a",
    "an",
    "the",
    "of",
    "with",
    "in",
    "on",
    "to",
    "under",
    "below",
    "less",
    "than",
    "around",
    "above",
    "over",
    "between",
    "rs",
    "inr",
    "rupees",
    "price",
    "good",
    "best",
    "some",
    "any",
    "please",
    "compare",
    "size",
    "color",
    "colour",
    "s",
    "year",
    "years",
    "old",
    "product",
    "products",
    "items",
    "clothes",
    "wear",
    "child",
    "children",
    "small",
    "medium",
    "large",
}

_SYNONYM_MAP: dict[str, list[str]] = {
    "headphones": ["headphone", "headphones", "earphone", "earphones", "earbuds", "tws", "headset", "anc", "audio"],
    "headphone": ["headphone", "headphones", "earphone", "earphones", "earbuds", "tws", "headset", "anc"],
    "earphones": ["earphone", "earphones", "earbuds", "neckband", "headphones", "audio"],
    "earbuds": ["earbuds", "tws", "earphones", "headphones"],
    "laptop": ["laptop", "laptops", "ultrabook", "notebook"],
    "laptops": ["laptop", "laptops", "ultrabook", "notebook"],
    "programming": ["coding", "programming", "developer", "dev", "laptop", "nvme", "16gb"],
    "coding": ["coding", "programming", "developer", "dev", "laptop", "16gb"],
    "phone": ["smartphone", "phone", "5g", "amoled", "oled"],
    "phones": ["smartphone", "phone", "5g", "amoled", "oled"],
    "smartphone": ["smartphone", "phone", "5g"],
    "watch": ["watch", "smartwatch", "chrono", "analog"],
    "shoes": ["shoes", "sneakers", "heels", "sandals", "running", "footwear", "pumps"],
    "sneakers": ["sneakers", "shoes", "trainer", "jogger", "running"],
    "shirt": ["shirt", "shirts", "oxford", "linen", "flannel", "polo", "overshirt", "t-shirt", "tee", "denim"],
    "shirts": ["shirt", "shirts", "oxford", "linen", "flannel", "polo", "overshirt", "t-shirt", "tee"],
    "dress": ["dress", "dresses", "midi", "gown", "frock", "kurti", "suit"],
    "dresses": ["dress", "dresses", "midi", "gown", "frock", "kurti", "suit"],
    "bag": ["bag", "handbag", "tote", "satchel", "backpack"],
    "bags": ["bag", "handbag", "tote", "satchel", "backpack"],
    "kids": ["kids", "junior", "frock", "childrens", "tiny", "play"],
    "home": ["home", "sofa", "bed", "lamp", "chair", "kitchen", "blender", "cooktop", "planter", "mug", "tiffin"],
    "kitchen": ["kitchen", "blender", "cooktop", "microwave", "stockpot", "wok", "spice", "mug", "tiffin", "chopping", "platter"],
    "furniture": ["sofa", "bed", "nightstand", "chair", "vanity", "swing"],
    "cricket": ["cricket", "bat", "helmet"],
}

_SIZE_ALIASES: dict[str, str] = {
    "extra small": "XS",
    "xs": "XS",
    "small": "S",
    "s": "S",
    "medium": "M",
    "m": "M",
    "large": "L",
    "l": "L",
    "extra large": "XL",
    "xl": "XL",
    "xxl": "XXL",
    "double xl": "XXL",
}

_COLOR_SYNONYMS: dict[str, list[str]] = {
    "red": ["red", "crimson", "ruby", "maroon", "scarlet", "wine", "burgundy"],
    "blue": ["blue", "sky", "navy", "cobalt", "indigo", "aqua", "turquoise", "periwinkle"],
    "green": ["green", "emerald", "olive", "mint", "peppermint", "teal", "botanical"],
    "white": ["white", "snow", "ivory", "cream", "chalk", "pearl", "off-white"],
    "black": ["black", "noir", "obsidian", "jet", "charcoal", "graphite"],
    "pink": ["pink", "rose", "blush", "coral", "peach"],
    "purple": ["purple", "lilac", "lavender"],
    "brown": ["brown", "tan", "camel", "espresso", "walnut", "cherry", "chestnut", "teak"],
    "silver": ["silver", "platinum", "steel"],
    "gold": ["gold", "champagne"],
    "grey": ["grey", "gray", "slate", "heather", "charcoal"],
    "gray": ["grey", "gray", "slate", "heather", "charcoal"],
    "yellow": ["yellow", "butter", "lemon", "solar"],
    "orange": ["orange"],
}

_ITEM_NOUN_TOKENS = {
    "shirt",
    "shirts",
    "t-shirt",
    "dress",
    "dresses",
    "frock",
    "kurti",
    "jeans",
    "shoes",
    "sneakers",
    "heels",
    "laptop",
    "laptops",
    "headphone",
    "headphones",
    "earphones",
    "earbuds",
    "watch",
    "smartwatch",
    "tablet",
    "tablets",
    "smartphone",
    "phones",
    "bag",
    "bags",
    "kitchen",
    "furniture",
    "sofa",
    "lamp",
    "cricket",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_json_list(raw: Any) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(x) for x in parsed if isinstance(x, (str, int, float))] if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def _word_in_text(word: str, text: str) -> bool:
    return bool(re.search(rf"\b{re.escape(word.lower())}\b", text.lower()))


def _serialize_catalog_row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    sizes = _safe_json_list(data.get("sizes_json"))
    colors = _safe_json_list(data.get("colors_json"))
    extra_images = _safe_json_list(data.get("extra_images_json"))
    images = [data["image_url"]] + [img for img in extra_images if img != data["image_url"]]
    stock_qty = int(data.get("simulated_stock_qty") or 0)
    reorder_level = int(data.get("reorder_level") or 8)

    relevant_specs: dict[str, str] = {
        "Brand": data["brand"],
        "Overview": data["fabric_or_spec"],
    }
    if data.get("warranty"):
        relevant_specs["Warranty"] = str(data["warranty"])
    if data.get("fit"):
        relevant_specs["Fit"] = str(data["fit"])
    if data.get("style"):
        relevant_specs["Style"] = str(data["style"])
    if data.get("age_group"):
        relevant_specs["Age Group"] = str(data["age_group"])
    if data.get("dimensions"):
        relevant_specs["Dimensions"] = str(data["dimensions"])
    if data.get("material"):
        relevant_specs["Material"] = str(data["material"])

    return {
        "id": data["id"],
        "title": data["title"],
        "brand": data["brand"],
        "department": data["department"],
        "category": data["category"],
        "subcategory": data["subcategory"],
        "olist_category": data["olist_category"],
        "price": float(data["price"]),
        "mrp": float(data["mrp"]),
        "discount_percent": int(data["discount_percent"]),
        "rating": float(data["rating"]),
        "review_count": int(data["review_count"]),
        "sizes": sizes,
        "colors": colors,
        "images": images,
        "warranty": data.get("warranty"),
        "fit": data.get("fit"),
        "style": data.get("style"),
        "age_group": data.get("age_group"),
        "dimensions": data.get("dimensions"),
        "material": data.get("material"),
        "relevant_specs": relevant_specs,
        "tag": data["tag"],
        "fabric_or_spec": data["fabric_or_spec"],
        "delivery_note": data["delivery_note"],
        "description": data["description"],
        "image_url": data["image_url"],
        "model_3d_url": data.get("model_3d_url"),
        "simulated_stock_qty": stock_qty,
        "reorder_level": reorder_level,
        "in_stock": stock_qty > 0,
        "low_stock": 0 < stock_qty <= reorder_level,
        "is_simulated_stock": bool(data.get("is_simulated_stock", 1)),
    }


def _extract_budget_from_text(text: str) -> float | None:
    if not text:
        return None
    normalized = text.lower().replace(",", "")
    match = re.search(
        r"(?:under|below|less\s+than|max|upto|up\s+to|budget)\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(k)?",
        normalized,
    )
    if not match:
        return None
    val = float(match.group(1))
    if match.group(2) == "k":
        val *= 1000.0
    return val


def _extract_tokens(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-z0-9\s-]", " ", text.lower())
    tokens: list[str] = []
    for raw in cleaned.split():
        if raw in _QUERY_STOP_WORDS or raw.isdigit():
            continue
        if raw.endswith("k") and raw[:-1].isdigit():
            continue
        tokens.append(raw)
    return tokens


def _normalize_category_filter(category: str | None) -> str | None:
    if not category:
        return None
    low = category.strip().lower()
    if low in {"all", "all categories", "all departments"}:
        return None
    if low in {"men", "mens", "men's", "men's shirts", "men fashion", "men's fashion"}:
        return "Men's Shirts"
    if low in {"women", "womens", "women's", "women's dresses", "women fashion", "women's fashion"}:
        return "Women's Dresses"
    if low in {"kids", "kid", "kids clothing", "kids' collection", "children"}:
        return "Kids Clothing"
    if low in {"electronics", "tech", "gadgets", "laptops", "headphones", "audio"}:
        return "Electronics"
    if low in {"home", "home & living", "home and living", "furniture", "decor", "kitchen"}:
        return "Home & Living"
    return category.strip()


def _resolve_single_product(conn: sqlite3.Connection, identifier: str) -> dict[str, Any] | None:
    clean = identifier.strip()
    if not clean:
        return None
    row = conn.execute(
        "SELECT * FROM catalog_products WHERE LOWER(id) = LOWER(?)",
        (clean,),
    ).fetchone()
    if row is not None:
        return _serialize_catalog_row(row)

    # Exact case-insensitive title match
    row = conn.execute(
        "SELECT * FROM catalog_products WHERE LOWER(title) = LOWER(?)",
        (clean,),
    ).fetchone()
    if row is not None:
        return _serialize_catalog_row(row)

    # Substring match ordered by closeness
    rows = conn.execute(
        """
        SELECT * FROM catalog_products
        WHERE LOWER(title) LIKE LOWER(?) OR LOWER(subcategory) LIKE LOWER(?) OR LOWER(brand) LIKE LOWER(?)
        ORDER BY rating DESC, review_count DESC
        LIMIT 5
        """,
        (f"%{clean}%", f"%{clean}%", f"%{clean}%"),
    ).fetchall()
    if rows:
        return _serialize_catalog_row(rows[0])

    # Token-overlap fallback
    tokens = _extract_tokens(clean)
    if not tokens:
        return None
    all_rows = [_serialize_catalog_row(r) for r in conn.execute("SELECT * FROM catalog_products").fetchall()]
    scored: list[tuple[int, float, dict[str, Any]]] = []
    for item in all_rows:
        hay = f"{item['title']} {item['brand']} {item['category']} {item['subcategory']} {item['fabric_or_spec']}".lower()
        hits = sum(1 for tok in tokens if tok in hay)
        if hits > 0:
            scored.append((hits, item["rating"], item))
    if not scored:
        return None
    scored.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
    return scored[0][2]


def _extract_size_from_text(text: str) -> str | None:
    if not text:
        return None
    low = text.lower()
    # Explicit age-clothing pattern handled separately; match garment sizes
    m = re.search(r"\b(?:size\s*(xs|s|m|l|xl|xxl|small|medium|large)|(xs|xl|xxl|small|medium|large)\s*size)\b", low)
    if m:
        raw = m.group(1) or m.group(2)
        if raw:
            return _SIZE_ALIASES.get(raw.strip(), raw.strip().upper())
    return None


def _extract_age_from_text(text: str) -> int | None:
    if not text:
        return None
    low = text.lower()
    m = re.search(r"\b(\d{1,2})\s*-?\s*(?:year|yr)s?(?:\s*-?\s*old)?\b|\bage\s*(\d{1,2})\b", low)
    if not m:
        return None
    raw = m.group(1) or m.group(2)
    return int(raw) if raw else None


def _extract_colors_from_text(text: str) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    for color_key in sorted(_COLOR_SYNONYMS.keys(), key=len, reverse=True):
        if _word_in_text(color_key, text):
            found.append(color_key)
    return found


def _age_matches_product(target_age: int, item: dict[str, Any]) -> bool:
    for sz in item.get("sizes", []):
        m = re.match(r"^\s*(\d{1,2})\s*-\s*(\d{1,2})\s*y\s*$", str(sz), re.IGNORECASE)
        if m and int(m.group(1)) <= target_age <= int(m.group(2)):
            return True
    age_grp = str(item.get("age_group") or "")
    m2 = re.search(r"(\d{1,2})\s*-\s*(\d{1,2})", age_grp)
    if m2 and int(m2.group(1)) <= target_age <= int(m2.group(2)):
        return True
    return False


def _size_matches_product(target_size: str, item: dict[str, Any]) -> bool:
    norm = _SIZE_ALIASES.get(target_size.strip().lower(), target_size.strip().upper())
    return any(str(s).strip().upper() == norm for s in item.get("sizes", []))


def _color_matches_product(target_colors: list[str], item: dict[str, Any]) -> bool:
    colors_text = " ".join(item.get("colors", []))
    title_text = f"{item.get('title', '')} {item.get('fabric_or_spec', '')}"
    for c in target_colors:
        terms = _COLOR_SYNONYMS.get(c.lower(), [c.lower()])
        if any(_word_in_text(term, colors_text) or _word_in_text(term, title_text) for term in terms):
            return True
    return False


def _resolve_and_validate_variant(
    product: dict[str, Any],
    selected_variant: str | None = None,
    selected_color: str | None = None,
) -> tuple[str, str, str | None]:
    """Validate selected size/option and colour strictly against SQLite product metadata."""
    sizes: list[str] = list(product.get("sizes") or ["Standard"])
    if selected_variant is not None and selected_variant.strip():
        raw_sz = selected_variant.strip()
        upper_sz = _SIZE_ALIASES.get(raw_sz.lower(), raw_sz).upper()
        matched_size = next(
            (s for s in sizes if s.strip().lower() == raw_sz.lower() or s.strip().upper() == upper_sz),
            None,
        )
        if matched_size is None:
            return (
                "",
                "",
                f"Invalid option/size '{selected_variant}' for {product['title']}. Available options: {', '.join(sizes)}.",
            )
    else:
        matched_size = sizes[0]

    colors: list[str] = list(product.get("colors") or [])
    if selected_color is not None and selected_color.strip():
        raw_col = selected_color.strip()
        if not colors:
            return (
                "",
                "",
                f"Product '{product['title']}' does not have separate colour variants.",
            )
        synonyms = _COLOR_SYNONYMS.get(raw_col.lower(), [raw_col.lower()])
        matched_color = next(
            (
                c
                for c in colors
                if c.strip().lower() == raw_col.lower()
                or any(_word_in_text(syn, c) for syn in synonyms)
            ),
            None,
        )
        if matched_color is None:
            return (
                "",
                "",
                f"Invalid colour '{selected_color}' for {product['title']}. Available colours: {', '.join(colors)}.",
            )
    else:
        matched_color = colors[0] if colors else ""

    return matched_size, matched_color, None


def search_products(
    conn: sqlite3.Connection,
    *,
    query: str | None = None,
    category: str | None = None,
    subcategory: str | None = None,
    max_price: float | None = None,
    min_price: float | None = None,
    min_rating: float | None = None,
    brand: str | None = None,
    feature_keywords: str | None = None,
    size: str | None = None,
    color: str | None = None,
    age_group: str | None = None,
    material: str | None = None,
    in_stock_only: bool = False,
    sort: str = "relevance",
    limit: int = 24,
    offset: int = 0,
) -> dict[str, Any]:
    """Search and filter the 100-item catalog using parameterized SQL + word-boundary ranking."""
    q_text = query or ""
    inferred_budget = max_price if max_price is not None else _extract_budget_from_text(q_text)
    inferred_size = size or _extract_size_from_text(q_text)
    inferred_age = _extract_age_from_text(age_group or q_text)
    inferred_colors = _extract_colors_from_text(color) if color else _extract_colors_from_text(q_text)
    normalized_cat = _normalize_category_filter(category)

    if not normalized_cat and inferred_age is not None and any(
        _word_in_text(w, q_text) for w in ("clothes", "clothing", "child", "kid", "kids", "boy", "girl", "dress", "frock")
    ):
        normalized_cat = "Kids Clothing"
    elif not normalized_cat and (
        "women's" in q_text.lower() or _word_in_text("women", q_text) or _word_in_text("womens", q_text)
    ):
        normalized_cat = "Women's Dresses"
    elif not normalized_cat and (
        "men's" in q_text.lower() or _word_in_text("men", q_text) or _word_in_text("mens", q_text)
    ):
        normalized_cat = "Men's Shirts"

    clauses: list[str] = ["1 = 1"]
    params: list[Any] = []

    if normalized_cat:
        clauses.append("(LOWER(category) = LOWER(?) OR LOWER(department) = LOWER(?))")
        params.extend([normalized_cat, normalized_cat])
    if subcategory:
        clauses.append("LOWER(subcategory) LIKE LOWER(?)")
        params.append(f"%{subcategory.strip()}%")
    if inferred_budget is not None:
        clauses.append("price <= ?")
        params.append(float(inferred_budget))
    if min_price is not None:
        clauses.append("price >= ?")
        params.append(float(min_price))
    if min_rating is not None:
        clauses.append("rating >= ?")
        params.append(float(min_rating))
    if brand:
        clauses.append("LOWER(brand) LIKE LOWER(?)")
        params.append(f"%{brand.strip()}%")
    if in_stock_only:
        clauses.append("simulated_stock_qty > 0")

    rows = conn.execute(
        f"SELECT * FROM catalog_products WHERE {' AND '.join(clauses)}",
        params,
    ).fetchall()

    items = [_serialize_catalog_row(r) for r in rows]

    if inferred_age is not None:
        items = [it for it in items if _age_matches_product(inferred_age, it)]
    if inferred_size:
        items = [it for it in items if _size_matches_product(inferred_size, it)]
    if inferred_colors:
        items = [it for it in items if _color_matches_product(inferred_colors, it)]
    if material and material.strip():
        mat_clean = material.strip()
        items = [
            it
            for it in items
            if _word_in_text(
                mat_clean,
                f"{it['title']} {it['fabric_or_spec']} {it['material'] or ''} {it['description']}",
            )
        ]

    combined_text = " ".join(part for part in [q_text, feature_keywords or ""] if part).strip()
    raw_tokens = _extract_tokens(combined_text)
    # Remove matched color, category-audience & age words from mandatory text tokens once filtered cleanly
    color_words_set = set(inferred_colors)
    skip_words = color_words_set | ({"men", "mens", "women", "womens"} if normalized_cat else set())
    tokens = [t for t in raw_tokens if t not in skip_words and not t.endswith("-year-old")]

    noun_tokens = [t for t in tokens if t in _ITEM_NOUN_TOKENS]

    if tokens:
        scored_items: list[tuple[int, float, dict[str, Any]]] = []
        for item in items:
            title_sub = f"{item['title']} {item['subcategory']} {item['brand']}".lower()
            spec_desc = f"{item['fabric_or_spec']} {item['description']} {item['style'] or ''} {item['material'] or ''}".lower()
            full_text = f"{title_sub} {item['category']} {spec_desc} {item['tag']}".lower()

            # Ensure explicit item noun (e.g. 'shirts', 'dress', 'kitchen') matches accurately
            if noun_tokens:
                noun_matched = False
                for nt in noun_tokens:
                    expanded = _SYNONYM_MAP.get(nt, [nt])
                    if _word_in_text(nt, title_sub) or any(_word_in_text(syn, title_sub) for syn in expanded):
                        noun_matched = True
                        break
                if not noun_matched:
                    continue

            score = 0
            matched_token = False
            for tok in tokens:
                expanded = _SYNONYM_MAP.get(tok, [tok])
                if _word_in_text(tok, title_sub):
                    score += 8
                    matched_token = True
                elif _word_in_text(tok, full_text):
                    score += 4
                    matched_token = True
                elif any(_word_in_text(syn, full_text) for syn in expanded):
                    score += 3
                    matched_token = True
            if matched_token:
                # Extra boost if apparel child query hits play sets / party dresses over sports gear
                if inferred_age is not None and item["subcategory"] in ("Kids Play Sets", "Kids Party Dresses"):
                    score += 5
                scored_items.append((score, item["rating"], item))
        items = [pair[2] for pair in sorted(scored_items, key=lambda x: (x[0], x[1], x[2]["review_count"]), reverse=True)]
    else:
        if inferred_age is not None:
            items.sort(
                key=lambda x: (
                    1 if x["subcategory"] in ("Kids Play Sets", "Kids Party Dresses") else 0,
                    x["rating"],
                    x["review_count"],
                ),
                reverse=True,
            )
        elif sort == "price_asc":
            items.sort(key=lambda x: (x["price"], -x["rating"]))
        elif sort == "price_desc":
            items.sort(key=lambda x: (-x["price"], -x["rating"]))
        elif sort == "rating":
            items.sort(key=lambda x: (-x["rating"], -x["review_count"]))
        elif sort == "discount":
            items.sort(key=lambda x: (-x["discount_percent"], -x["rating"]))
        else:
            items.sort(key=lambda x: (-x["rating"], -x["review_count"], x["id"]))

    if sort == "price_asc" and tokens:
        items.sort(key=lambda x: (x["price"], -x["rating"]))
    elif sort == "price_desc" and tokens:
        items.sort(key=lambda x: (-x["price"], -x["rating"]))
    elif sort == "rating" and tokens:
        items.sort(key=lambda x: (-x["rating"], -x["review_count"]))

    total = len(items)
    clamped_limit = max(1, min(int(limit), 100))
    clamped_offset = max(0, int(offset))
    paged = items[clamped_offset : clamped_offset + clamped_limit]

    alternatives: list[dict[str, Any]] = []
    alternatives_note: str | None = None
    if total == 0:
        if normalized_cat:
            alt_rows = conn.execute(
                "SELECT * FROM catalog_products WHERE LOWER(category) = LOWER(?) AND simulated_stock_qty > 0 ORDER BY price ASC, rating DESC LIMIT 4",
                (normalized_cat,),
            ).fetchall()
            alternatives = [_serialize_catalog_row(r) for r in alt_rows]
        if not alternatives and noun_tokens:
            all_serialized = [
                _serialize_catalog_row(r)
                for r in conn.execute("SELECT * FROM catalog_products WHERE simulated_stock_qty > 0 ORDER BY rating DESC").fetchall()
            ]
            for cand in all_serialized:
                cand_hay = f"{cand['title']} {cand['subcategory']} {cand['brand']}".lower()
                if any(
                    _word_in_text(syn, cand_hay)
                    for nt in noun_tokens
                    for syn in _SYNONYM_MAP.get(nt, [nt])
                ):
                    alternatives.append(cand)
                    if len(alternatives) >= 4:
                        break
        if alternatives:
            alternatives.sort(key=lambda x: (abs(x["price"] - (inferred_budget or x["price"])), -x["rating"]))
            alternatives_note = "No exact catalog match found for all filters; closest available alternatives are included."

    return {
        "total": total,
        "limit": clamped_limit,
        "offset": clamped_offset,
        "filters_applied": {
            "query": query,
            "category": normalized_cat,
            "subcategory": subcategory,
            "max_price": inferred_budget,
            "min_price": min_price,
            "min_rating": min_rating,
            "brand": brand,
            "size": inferred_size,
            "color": color or (", ".join(inferred_colors) if inferred_colors else None),
            "age": inferred_age,
            "material": material,
            "feature_keywords": feature_keywords,
            "sort": sort,
        },
        "items": paged,
        "alternatives": alternatives,
        "alternatives_note": alternatives_note,
        "inventory_notice": "Stock quantities shown are simulated prototype inventory.",
    }


def list_categories_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return category and subcategory breakdown with real product counts and price ranges."""
    cat_rows = conn.execute(
        """
        SELECT category, department, COUNT(*) AS product_count,
               MIN(price) AS min_price, MAX(price) AS max_price,
               ROUND(CAST(COALESCE(AVG(rating), 0) AS NUMERIC), 2) AS avg_rating,
               SUM(simulated_stock_qty) AS total_simulated_units
        FROM catalog_products
        GROUP BY category, department
        ORDER BY product_count DESC, category ASC
        """
    ).fetchall()

    sub_rows = conn.execute(
        """
        SELECT category, subcategory, COUNT(*) AS product_count,
               MIN(price) AS min_price, MAX(price) AS max_price
        FROM catalog_products
        GROUP BY category, subcategory
        ORDER BY category ASC, product_count DESC, subcategory ASC
        """
    ).fetchall()

    sub_by_cat: dict[str, list[dict[str, Any]]] = {}
    for s in sub_rows:
        sub_by_cat.setdefault(s["category"], []).append(
            {
                "subcategory": s["subcategory"],
                "product_count": int(s["product_count"]),
                "min_price": float(s["min_price"]),
                "max_price": float(s["max_price"]),
            }
        )

    categories = []
    for row in cat_rows:
        sample = conn.execute(
            "SELECT image_url FROM catalog_products WHERE category = ? ORDER BY rating DESC, review_count DESC LIMIT 1",
            (row["category"],),
        ).fetchone()
        categories.append(
            {
                "category": row["category"],
                "department": row["department"],
                "product_count": int(row["product_count"]),
                "min_price": float(row["min_price"]),
                "max_price": float(row["max_price"]),
                "avg_rating": float(row["avg_rating"] or 0.0),
                "total_simulated_units": int(row["total_simulated_units"] or 0),
                "hero_image_url": sample["image_url"] if sample else "",
                "subcategories": sub_by_cat.get(row["category"], []),
            }
        )

    return {"total_categories": len(categories), "categories": categories}


def get_product_details(conn: sqlite3.Connection, product_id_or_title: str) -> dict[str, Any]:
    """Retrieve a single product record plus reviews and similar items."""
    item = _resolve_single_product(conn, product_id_or_title)
    if item is None:
        return {
            "found": False,
            "message": f"No product found matching '{product_id_or_title}'.",
        }

    reviews = [
        dict(r)
        for r in conn.execute(
            "SELECT reviewer_name, rating, title, comment, created_at FROM catalog_reviews WHERE product_id = ? ORDER BY rating DESC, id ASC LIMIT 6",
            (item["id"],),
        ).fetchall()
    ]
    related_rows = conn.execute(
        """
        SELECT * FROM catalog_products
        WHERE category = ? AND id != ?
        ORDER BY CASE WHEN subcategory = ? THEN 0 ELSE 1 END, rating DESC
        LIMIT 4
        """,
        (item["category"], item["id"], item["subcategory"]),
    ).fetchall()

    return {
        "found": True,
        "product": item,
        "reviews": reviews,
        "related_products": [_serialize_catalog_row(r) for r in related_rows],
    }


def compare_products(
    conn: sqlite3.Connection,
    identifiers: list[str],
) -> dict[str, Any]:
    """Compare 2 to 4 catalog products side-by-side from SQLite records."""
    resolved: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    missing: list[str] = []

    for ident in identifiers[:4]:
        match = _resolve_single_product(conn, ident)
        if match is None:
            missing.append(ident)
        elif match["id"] not in seen_ids:
            seen_ids.add(match["id"])
            resolved.append(match)

    if len(resolved) < 2:
        return {
            "found": False,
            "products": resolved,
            "missing": missing,
            "message": "Please specify at least two valid products to compare.",
        }

    cheapest = min(resolved, key=lambda x: x["price"])
    highest_rated = max(resolved, key=lambda x: (x["rating"], x["review_count"]))
    highest_discount = max(resolved, key=lambda x: x["discount_percent"])

    return {
        "found": True,
        "compared_count": len(resolved),
        "products": resolved,
        "highlights": {
            "best_value_id": cheapest["id"],
            "best_value_title": cheapest["title"],
            "best_value_price": cheapest["price"],
            "highest_rated_id": highest_rated["id"],
            "highest_rated_title": highest_rated["title"],
            "highest_rated_score": highest_rated["rating"],
            "biggest_discount_id": highest_discount["id"],
            "biggest_discount_percent": highest_discount["discount_percent"],
        },
        "missing": missing,
    }


def get_product_reviews(conn: sqlite3.Connection, product_id_or_title: str) -> dict[str, Any]:
    """Return customer review ratings and verified sample comments for a product."""
    item = _resolve_single_product(conn, product_id_or_title)
    if item is None:
        return {
            "found": False,
            "message": f"No product found matching '{product_id_or_title}'.",
        }
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT reviewer_name, rating, title, comment, created_at FROM catalog_reviews WHERE product_id = ? ORDER BY rating DESC, id ASC",
            (item["id"],),
        ).fetchall()
    ]
    return {
        "found": True,
        "product_id": item["id"],
        "product_title": item["title"],
        "average_rating": item["rating"],
        "total_reviews_badge": item["review_count"],
        "sample_reviews_count": len(rows),
        "reviews": rows,
    }


def check_product_availability(
    conn: sqlite3.Connection,
    product_id_or_title: str,
    quantity: int = 1,
) -> dict[str, Any]:
    """Verify simulated prototype inventory before adding or checking out."""
    item = _resolve_single_product(conn, product_id_or_title)
    if item is None:
        return {
            "found": False,
            "available": False,
            "message": f"No product found matching '{product_id_or_title}'.",
        }
    qty_req = max(1, int(quantity))
    available_qty = int(item["simulated_stock_qty"])
    can_fulfill = available_qty >= qty_req
    return {
        "found": True,
        "product_id": item["id"],
        "product_title": item["title"],
        "unit_price": item["price"],
        "requested_quantity": qty_req,
        "available_quantity": available_qty,
        "available": can_fulfill,
        "low_stock": item["low_stock"],
        "delivery_note": item["delivery_note"],
        "is_simulated_stock": True,
        "message": (
            f"{item['title']} has {available_qty} simulated unit(s) in stock — available for {qty_req} unit(s)."
            if can_fulfill
            else f"{item['title']} only has {available_qty} simulated unit(s) available (requested {qty_req})."
        ),
    }


def get_product_recommendations(
    conn: sqlite3.Connection,
    need_description: str,
    *,
    budget: float | None = None,
    category: str | None = None,
    min_rating: float = 4.3,
    limit: int = 5,
) -> dict[str, Any]:
    """Recommend catalog products tailored to natural language requirements and budget."""
    extracted_budget = budget if budget is not None else _extract_budget_from_text(need_description)

    inferred_cat = _normalize_category_filter(category)
    if not inferred_cat:
        low_desc = need_description.lower()
        if any(w in low_desc for w in ("laptop", "headphone", "earphone", "earbud", "phone", "tablet", "watch", "speaker", "programming", "coding")):
            inferred_cat = "Electronics"
        elif any(w in low_desc for w in ("kurti", "saree", "dress", "gown", "handbag", "heels", "women")):
            inferred_cat = "Women's Dresses"
        elif any(w in low_desc for w in ("men", "oxford", "polo", "linen", "flannel", "denim jacket")):
            inferred_cat = "Men's Shirts"
        elif any(w in low_desc for w in ("kid", "kids", "child", "children", "boy", "girl", "frock", "cricket bat", "school", "year-old", "years old")):
            inferred_cat = "Kids Clothing"
        elif any(w in low_desc for w in ("sofa", "bed", "lamp", "chair", "kitchen", "blender", "microwave", "tiffin", "planter")):
            inferred_cat = "Home & Living"

    result = search_products(
        conn,
        query=need_description,
        category=inferred_cat,
        max_price=extracted_budget,
        min_rating=min_rating,
        in_stock_only=True,
        sort="relevance",
        limit=max(1, min(int(limit), 10)),
    )

    # Relax category or rating slightly if strict filter returned empty
    if result["total"] == 0 and inferred_cat:
        result = search_products(
            conn,
            query=need_description,
            max_price=extracted_budget,
            min_rating=4.0,
            in_stock_only=True,
            sort="relevance",
            limit=max(1, min(int(limit), 10)),
        )

    return {
        "need_description": need_description,
        "inferred_category": inferred_cat,
        "budget_inr": extracted_budget,
        "recommended_count": len(result["items"]),
        "recommendations": result["items"],
        "alternatives": result.get("alternatives", []),
        "inventory_notice": "Recommendations reflect real SQLite catalog prices and simulated prototype inventory.",
    }


def find_similar_or_cheaper_products(
    conn: sqlite3.Connection,
    *,
    product_id_or_title: str | None = None,
    mode: str = "similar",
    category: str | None = None,
    max_price: float | None = None,
    color: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Find similar, cheaper, cheapest, or higher-rated alternatives strictly from catalog_products."""
    target = _resolve_single_product(conn, product_id_or_title) if product_id_or_title else None
    resolved_cat = _normalize_category_filter(category) or (target["category"] if target else None)
    clean_mode = (mode or "similar").strip().lower()
    clamped_limit = max(1, min(int(limit), 10))

    clauses = ["simulated_stock_qty > 0"]
    params: list[Any] = []
    if resolved_cat:
        clauses.append("LOWER(category) = LOWER(?)")
        params.append(resolved_cat)
    if target is not None:
        clauses.append("id != ?")
        params.append(target["id"])
        if clean_mode == "cheaper":
            clauses.append("price < ?")
            params.append(float(target["price"]))
    if max_price is not None:
        clauses.append("price <= ?")
        params.append(float(max_price))

    rows = conn.execute(
        f"SELECT * FROM catalog_products WHERE {' AND '.join(clauses)}",
        params,
    ).fetchall()
    items = [_serialize_catalog_row(r) for r in rows]

    if color and color.strip():
        cols = _extract_colors_from_text(color) or [color.strip().lower()]
        color_filtered = [it for it in items if _color_matches_product(cols, it)]
        if color_filtered:
            items = color_filtered

    # Fallback: if no cheaper items exist in same category with max_price, relax target.price cap
    if not items and target is not None and clean_mode == "cheaper":
        alt_rows = conn.execute(
            "SELECT * FROM catalog_products WHERE LOWER(category) = LOWER(?) AND id != ? AND simulated_stock_qty > 0 ORDER BY price ASC LIMIT ?",
            (target["category"], target["id"], clamped_limit),
        ).fetchall()
        items = [_serialize_catalog_row(r) for r in alt_rows]

    if clean_mode in ("cheaper", "cheapest"):
        items.sort(key=lambda x: (x["price"], -x["rating"]))
    elif clean_mode in ("better_rated", "better"):
        items.sort(key=lambda x: (-x["rating"], -x["review_count"], x["price"]))
    elif target is not None:
        items.sort(
            key=lambda x: (
                0 if x["subcategory"] == target["subcategory"] else 1,
                abs(x["price"] - target["price"]),
                -x["rating"],
            )
        )
    else:
        items.sort(key=lambda x: (-x["rating"], x["price"]))

    picked = items[:clamped_limit]
    return {
        "found": len(picked) > 0,
        "mode": clean_mode,
        "reference_product_id": target["id"] if target else None,
        "reference_product_title": target["title"] if target else None,
        "category": resolved_cat,
        "count": len(picked),
        "items": picked,
        "message": (
            f"Found {len(picked)} {clean_mode.replace('_', ' ')} option(s)"
            + (f" compared to {target['title']}." if target else ".")
            if picked
            else "No matching alternative products were found in stock."
        ),
    }


def _record_audit_log(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    action: str,
    actor: str,
    details: dict[str, Any],
    checkout_id: str | None = None,
    order_code: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO order_audit_logs (
            session_id, checkout_id, order_code, action, actor, details_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session_id,
            checkout_id,
            order_code,
            action,
            actor,
            json.dumps(details, default=str),
            _now_iso(),
        ),
    )


def _invalidate_active_checkouts(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    actor: str,
    reason: str,
) -> int:
    active_rows = conn.execute(
        "SELECT checkout_id FROM pending_checkouts WHERE session_id = ? AND status = 'AWAITING_CONFIRMATION'",
        (session_id,),
    ).fetchall()
    if not active_rows:
        return 0
    now = _now_iso()
    conn.execute(
        """
        UPDATE pending_checkouts
        SET status = 'INVALIDATED', resolved_at = ?
        WHERE session_id = ? AND status = 'AWAITING_CONFIRMATION'
        """,
        (now, session_id),
    )
    for row in active_rows:
        _record_audit_log(
            conn,
            session_id=session_id,
            checkout_id=row["checkout_id"],
            action="CHECKOUT_INVALIDATED",
            actor=actor,
            details={"reason": reason},
        )
    return len(active_rows)


def _get_cart_version(conn: sqlite3.Connection, session_id: str) -> int:
    try:
        row = conn.execute(
            "SELECT cart_version FROM cart_states WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    except Exception:
        return 0
    return int(row["cart_version"]) if row is not None else 0


def _bump_cart_version(conn: sqlite3.Connection, session_id: str) -> int:
    now = _now_iso()
    conn.execute(
        """
        INSERT INTO cart_states (session_id, cart_version, updated_at)
        VALUES (?, 1, ?)
        ON CONFLICT (session_id) DO UPDATE SET
            cart_version = cart_states.cart_version + 1,
            updated_at = excluded.updated_at
        """,
        (session_id, now),
    )
    return _get_cart_version(conn, session_id)


_CART_ANAPHORA_WORDS = {
    "this",
    "this one",
    "this product",
    "this item",
    "that",
    "that one",
    "that product",
    "that item",
    "it",
    "the item",
    "the product",
    "current",
    "current product",
    "last",
    "last one",
    "last item",
    "same",
    "same one",
}


def _resolve_cart_target_product(
    conn: sqlite3.Connection,
    session_id: str,
    identifier: str,
) -> dict[str, Any] | None:
    """Resolve an item already in the customer's cart before scanning the full catalog."""
    clean = (identifier or "").strip()
    if not clean:
        return None
    cart_rows = conn.execute(
        """
        SELECT cp.*
        FROM shopping_cart sc
        JOIN catalog_products cp ON cp.id = sc.product_id
        WHERE sc.session_id = ?
        ORDER BY sc.updated_at DESC, sc.id DESC
        """,
        (session_id,),
    ).fetchall()
    if cart_rows:
        low = clean.lower()
        if low in _CART_ANAPHORA_WORDS:
            return _serialize_catalog_row(cart_rows[0])
        serialized = [_serialize_catalog_row(r) for r in cart_rows]
        for item in serialized:
            if item["id"].lower() == low or item["title"].lower() == low:
                return item
        for item in serialized:
            hay = (
                f"{item['title']} {item['brand']} {item['category']} "
                f"{item['subcategory']} {item['fabric_or_spec']}"
            ).lower()
            if low in hay:
                return item
        raw_tokens = _extract_tokens(clean)
        normalized_tokens: list[str] = []
        for tok in raw_tokens:
            normalized_tokens.append(tok)
            if tok.endswith("es") and len(tok) > 3:
                normalized_tokens.append(tok[:-2])
            elif tok.endswith("s") and len(tok) > 2:
                normalized_tokens.append(tok[:-1])
        if normalized_tokens:
            best_hits = 0
            best_item: dict[str, Any] | None = None
            for item in serialized:
                hay = (
                    f"{item['title']} {item['brand']} {item['category']} "
                    f"{item['subcategory']} {item['fabric_or_spec']}"
                ).lower()
                hits = sum(1 for tok in set(normalized_tokens) if tok in hay)
                if hits > best_hits:
                    best_hits = hits
                    best_item = item
            if best_item is not None and best_hits > 0:
                return best_item
    return _resolve_single_product(conn, clean)


def _compute_cart_hash(
    items: list[dict[str, Any]],
    customer_name: str,
    delivery_address: str,
    customer_phone: str = "",
) -> str:
    canonical = {
        "items": [
            {
                "product_id": i["product_id"],
                "selected_variant": i["selected_variant"],
                "selected_color": i.get("selected_color", ""),
                "quantity": int(i["quantity"]),
                "unit_price": float(i["unit_price"]),
            }
            for i in sorted(
                items,
                key=lambda x: (x["product_id"], x["selected_variant"], x.get("selected_color", "")),
            )
        ],
        "customer_name": customer_name.strip(),
        "customer_phone": customer_phone.strip(),
        "delivery_address": delivery_address.strip(),
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode("utf-8")).hexdigest()


def get_customer_profile(conn: sqlite3.Connection, session_id: str = "default") -> dict[str, Any]:
    """Read or initialize the customer delivery profile and preferred language."""
    row = conn.execute(
        "SELECT * FROM customer_profiles WHERE session_id = ?",
        (session_id,),
    ).fetchone()
    if row is None and session_id != "default":
        row = conn.execute(
            "SELECT * FROM customer_profiles WHERE session_id = 'default'"
        ).fetchone()
    if row is None:
        return {
            "session_id": session_id,
            "full_name": "Vijay",
            "email": "vijay@aishopnow-demo.in",
            "phone": "+91 98450 12345",
            "address_line": "42, 12th Main Road, Indiranagar",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560038",
            "preferred_language": "English",
            "formatted_address": "42, 12th Main Road, Indiranagar, Bengaluru, Karnataka - 560038",
        }
    data = dict(row)
    data["session_id"] = session_id
    data["formatted_address"] = (
        f"{data['address_line']}, {data['city']}, {data['state']} - {data['pincode']}"
    )
    return data


def update_customer_profile(
    conn: sqlite3.Connection,
    *,
    session_id: str = "default",
    full_name: str,
    email: str,
    phone: str,
    address_line: str,
    city: str,
    state: str,
    pincode: str,
    preferred_language: str = "English",
) -> dict[str, Any]:
    """Save customer shipping address and preferred voice language in SQLite."""
    now = _now_iso()
    conn.execute(
        """
        INSERT INTO customer_profiles (
            session_id, full_name, email, phone, address_line, city, state, pincode, preferred_language, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(session_id) DO UPDATE SET
            full_name = excluded.full_name,
            email = excluded.email,
            phone = excluded.phone,
            address_line = excluded.address_line,
            city = excluded.city,
            state = excluded.state,
            pincode = excluded.pincode,
            preferred_language = excluded.preferred_language,
            updated_at = excluded.updated_at
        """,
        (
            session_id,
            full_name.strip(),
            email.strip(),
            phone.strip(),
            address_line.strip(),
            city.strip(),
            state.strip(),
            pincode.strip(),
            preferred_language.strip(),
            now,
        ),
    )
    invalidated = _invalidate_active_checkouts(
        conn,
        session_id=session_id,
        actor="customer",
        reason="CUSTOMER_PROFILE_UPDATED",
    )
    if invalidated > 0:
        _bump_cart_version(conn, session_id)
    conn.commit()
    return get_customer_profile(conn, session_id=session_id)


def get_cart_summary(conn: sqlite3.Connection, session_id: str = "default") -> dict[str, Any]:
    """Compute authoritative cart lines and INR totals directly from SQLite catalog prices."""
    rows = conn.execute(
        """
        SELECT sc.id AS cart_item_id, sc.session_id, sc.product_id, sc.selected_variant, sc.selected_color,
               sc.quantity, cp.title, cp.brand, cp.category, cp.subcategory, cp.price, cp.mrp,
               cp.discount_percent, cp.image_url, cp.delivery_note, cp.simulated_stock_qty,
               cp.sizes_json, cp.colors_json
        FROM shopping_cart sc
        JOIN catalog_products cp ON cp.id = sc.product_id
        WHERE sc.session_id = ?
        ORDER BY sc.id ASC
        """,
        (session_id,),
    ).fetchall()

    items: list[dict[str, Any]] = []
    subtotal = 0.0
    total_mrp = 0.0
    total_units = 0
    stock_issues: list[str] = []

    for r in rows:
        qty = int(r["quantity"])
        unit_price = float(r["price"])
        mrp = float(r["mrp"])
        line_total = round(unit_price * qty, 2)
        stock_qty = int(r["simulated_stock_qty"])
        if qty > stock_qty:
            stock_issues.append(f"{r['title']} has only {stock_qty} simulated unit(s) left.")
        subtotal += line_total
        total_mrp += round(mrp * qty, 2)
        total_units += qty
        items.append(
            {
                "cart_item_id": int(r["cart_item_id"]),
                "product_id": r["product_id"],
                "title": r["title"],
                "brand": r["brand"],
                "category": r["category"],
                "subcategory": r["subcategory"],
                "selected_variant": r["selected_variant"],
                "selected_color": r["selected_color"],
                "available_sizes": _safe_json_list(r["sizes_json"]),
                "available_colors": _safe_json_list(r["colors_json"]),
                "quantity": qty,
                "unit_price": unit_price,
                "mrp": mrp,
                "line_total": line_total,
                "image_url": r["image_url"],
                "delivery_note": r["delivery_note"],
                "simulated_stock_qty": stock_qty,
            }
        )

    subtotal = round(subtotal, 2)
    delivery_fee = (
        0.0
        if subtotal == 0.0 or subtotal >= FREE_DELIVERY_THRESHOLD_INR
        else STANDARD_DELIVERY_FEE_INR
    )
    total_amount = round(subtotal + delivery_fee, 2)
    total_savings = max(0.0, round(total_mrp - subtotal, 2))
    cart_version = _get_cart_version(conn, session_id)
    cart_state_hash = _compute_cart_hash(items, "", "", "")

    pending = conn.execute(
        """
        SELECT checkout_id, cart_version, cart_hash, total_amount, customer_name, customer_phone, delivery_address, status, created_at
        FROM pending_checkouts
        WHERE session_id = ? AND status = 'AWAITING_CONFIRMATION'
        ORDER BY created_at DESC LIMIT 1
        """,
        (session_id,),
    ).fetchone()

    pending_dict = dict(pending) if pending else None
    confirmation_valid = bool(
        items
        and pending_dict is not None
        and int(pending_dict.get("cart_version") or 0) == cart_version
    )
    if pending_dict is not None and not confirmation_valid:
        pending_dict = None

    return {
        "session_id": session_id,
        "cart_version": cart_version,
        "cart_hash": cart_state_hash,
        "confirmation_valid": confirmation_valid,
        "requires_fresh_confirmation": bool(items and not confirmation_valid),
        "items": items,
        "item_count": total_units,
        "distinct_items": len(items),
        "subtotal": subtotal,
        "total_mrp": round(total_mrp, 2),
        "total_savings": total_savings,
        "delivery_fee": delivery_fee,
        "free_delivery_threshold": FREE_DELIVERY_THRESHOLD_INR,
        "total_amount": total_amount,
        "currency": "INR",
        "stock_issues": stock_issues,
        "pending_checkout": pending_dict,
    }


def add_to_cart(
    conn: sqlite3.Connection,
    *,
    session_id: str = "default",
    product_id_or_title: str,
    quantity: int = 1,
    selected_variant: str | None = None,
    selected_color: str | None = None,
    actor: str = "customer",
) -> dict[str, Any]:
    """Add an item to the cart using SQLite catalog price, variant/colour validation & stock checks."""
    qty = int(quantity)
    if qty < 1 or qty > 20:
        return {
            "success": False,
            "message": "Quantity must be between 1 and 20.",
            "cart": get_cart_summary(conn, session_id),
        }

    product = _resolve_single_product(conn, product_id_or_title)
    if product is None:
        return {
            "success": False,
            "message": f"Product '{product_id_or_title}' not found in catalog.",
            "cart": get_cart_summary(conn, session_id),
        }

    variant, color, variant_err = _resolve_and_validate_variant(
        product, selected_variant=selected_variant, selected_color=selected_color
    )
    if variant_err is not None:
        return {
            "success": False,
            "message": variant_err,
            "cart": get_cart_summary(conn, session_id),
        }

    existing = conn.execute(
        "SELECT quantity FROM shopping_cart WHERE session_id = ? AND product_id = ? AND selected_variant = ? AND selected_color = ?",
        (session_id, product["id"], variant, color),
    ).fetchone()
    new_qty = qty + (int(existing["quantity"]) if existing else 0)

    # Also ensure total units across all variants of same product don't exceed simulated stock
    total_other_qty = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM shopping_cart WHERE session_id = ? AND product_id = ? AND NOT (selected_variant = ? AND selected_color = ?)",
        (session_id, product["id"], variant, color),
    ).fetchone()[0]

    stock_qty = int(product["simulated_stock_qty"])
    if new_qty + int(total_other_qty) > stock_qty:
        return {
            "success": False,
            "message": (
                f"Cannot add {qty} unit(s) of {product['title']}: only {stock_qty} simulated unit(s) in stock"
                + (f" ({int(existing['quantity']) if existing else 0 + int(total_other_qty)} already in cart)." if (existing or total_other_qty) else ".")
            ),
            "cart": get_cart_summary(conn, session_id),
        }

    now = _now_iso()
    conn.execute(
        """
        INSERT INTO shopping_cart (session_id, product_id, selected_variant, selected_color, quantity, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(session_id, product_id, selected_variant, selected_color) DO UPDATE SET
            quantity = excluded.quantity,
            updated_at = excluded.updated_at
        """,
        (session_id, product["id"], variant, color, new_qty, now),
    )
    invalidated_count = _invalidate_active_checkouts(
        conn,
        session_id=session_id,
        actor=actor,
        reason="CART_ITEM_ADDED",
    )
    new_version = _bump_cart_version(conn, session_id)
    _record_audit_log(
        conn,
        session_id=session_id,
        action="CART_ADD",
        actor=actor,
        details={
            "product_id": product["id"],
            "variant": variant,
            "color": color,
            "added_qty": qty,
            "resulting_qty": new_qty,
            "cart_version": new_version,
        },
    )
    conn.commit()
    cart = get_cart_summary(conn, session_id)
    variant_desc = f"{variant}, {color}" if color else variant
    return {
        "success": True,
        "message": f"Added {qty} x {product['title']} ({variant_desc}) at ₹{int(product['price']):,} each to cart.",
        "added_product": product,
        "cart_version": new_version,
        "invalidated_previous_checkout": invalidated_count > 0,
        "fresh_confirmation_required": True,
        "cart": cart,
    }


def remove_from_cart(
    conn: sqlite3.Connection,
    *,
    session_id: str = "default",
    product_id_or_title: str,
    selected_variant: str | None = None,
    selected_color: str | None = None,
    actor: str = "customer",
) -> dict[str, Any]:
    """Remove matching product line(s) from the shopping cart and invalidate pending checkout."""
    product = _resolve_cart_target_product(conn, session_id, product_id_or_title)
    target_id = product["id"] if product else product_id_or_title.strip()

    if selected_variant and selected_color is not None:
        res = conn.execute(
            "DELETE FROM shopping_cart WHERE session_id = ? AND product_id = ? AND selected_variant = ? AND selected_color = ?",
            (session_id, target_id, selected_variant.strip(), selected_color.strip()),
        )
    elif selected_variant:
        res = conn.execute(
            "DELETE FROM shopping_cart WHERE session_id = ? AND product_id = ? AND selected_variant = ?",
            (session_id, target_id, selected_variant.strip()),
        )
    else:
        res = conn.execute(
            "DELETE FROM shopping_cart WHERE session_id = ? AND product_id = ?",
            (session_id, target_id),
        )

    if res.rowcount == 0:
        return {
            "success": False,
            "message": f"'{product_id_or_title}' is not currently in your cart.",
            "cart": get_cart_summary(conn, session_id),
        }

    invalidated_count = _invalidate_active_checkouts(
        conn,
        session_id=session_id,
        actor=actor,
        reason="CART_ITEM_REMOVED",
    )
    new_version = _bump_cart_version(conn, session_id)
    _record_audit_log(
        conn,
        session_id=session_id,
        action="CART_REMOVE",
        actor=actor,
        details={
            "product_id": target_id,
            "variant": selected_variant,
            "color": selected_color,
            "cart_version": new_version,
        },
    )
    conn.commit()
    cart = get_cart_summary(conn, session_id)
    return {
        "success": True,
        "message": f"Removed {product['title'] if product else target_id} from cart.",
        "cart_version": new_version,
        "invalidated_previous_checkout": invalidated_count > 0,
        "fresh_confirmation_required": bool(cart["items"]),
        "cart": cart,
    }


def update_cart_quantity(
    conn: sqlite3.Connection,
    *,
    session_id: str = "default",
    product_id_or_title: str,
    quantity: int,
    selected_variant: str | None = None,
    selected_color: str | None = None,
    actor: str = "customer",
) -> dict[str, Any]:
    """Update cart quantity cleanly (`0` removes line) using live simulated stock check."""
    qty = int(quantity)
    if qty <= 0:
        return remove_from_cart(
            conn,
            session_id=session_id,
            product_id_or_title=product_id_or_title,
            selected_variant=selected_variant,
            selected_color=selected_color,
            actor=actor,
        )

    product = _resolve_cart_target_product(conn, session_id, product_id_or_title)
    if product is None:
        return {
            "success": False,
            "message": f"Product '{product_id_or_title}' not found.",
            "cart": get_cart_summary(conn, session_id),
        }

    if qty > int(product["simulated_stock_qty"]):
        return {
            "success": False,
            "message": f"Only {product['simulated_stock_qty']} simulated unit(s) available for {product['title']}.",
            "cart": get_cart_summary(conn, session_id),
        }

    if selected_variant and selected_color is not None:
        target_row = conn.execute(
            "SELECT id, selected_variant, selected_color FROM shopping_cart WHERE session_id = ? AND product_id = ? AND selected_variant = ? AND selected_color = ?",
            (session_id, product["id"], selected_variant.strip(), selected_color.strip()),
        ).fetchone()
    elif selected_variant:
        target_row = conn.execute(
            "SELECT id, selected_variant, selected_color FROM shopping_cart WHERE session_id = ? AND product_id = ? AND selected_variant = ? LIMIT 1",
            (session_id, product["id"], selected_variant.strip()),
        ).fetchone()
    else:
        target_row = conn.execute(
            "SELECT id, selected_variant, selected_color FROM shopping_cart WHERE session_id = ? AND product_id = ? ORDER BY updated_at DESC, id DESC LIMIT 1",
            (session_id, product["id"]),
        ).fetchone()

    if target_row is None:
        return {
            "success": False,
            "message": f"{product['title']} is not currently in your cart.",
            "cart": get_cart_summary(conn, session_id),
        }

    conn.execute(
        "UPDATE shopping_cart SET quantity = ?, updated_at = ? WHERE id = ?",
        (qty, _now_iso(), target_row["id"]),
    )
    invalidated_count = _invalidate_active_checkouts(
        conn,
        session_id=session_id,
        actor=actor,
        reason="CART_QUANTITY_UPDATED",
    )
    new_version = _bump_cart_version(conn, session_id)
    _record_audit_log(
        conn,
        session_id=session_id,
        action="CART_UPDATE_QTY",
        actor=actor,
        details={
            "product_id": product["id"],
            "variant": target_row["selected_variant"],
            "color": target_row["selected_color"],
            "quantity": qty,
            "cart_version": new_version,
        },
    )
    conn.commit()
    cart = get_cart_summary(conn, session_id)
    return {
        "success": True,
        "message": f"Updated {product['title']} quantity to {qty}. Fresh confirmation required before ordering.",
        "updated_product": product,
        "cart_version": new_version,
        "invalidated_previous_checkout": invalidated_count > 0,
        "fresh_confirmation_required": True,
        "cart": cart,
    }


def update_cart_variant(
    conn: sqlite3.Connection,
    *,
    session_id: str = "default",
    product_id_or_title: str,
    new_size: str | None = None,
    new_color: str | None = None,
    current_variant: str | None = None,
    current_color: str | None = None,
    actor: str = "customer",
) -> dict[str, Any]:
    """Update selected size and/or colour of an existing cart line with strict catalog validation."""
    product = _resolve_cart_target_product(conn, session_id, product_id_or_title)
    if product is None:
        return {
            "success": False,
            "message": f"Product '{product_id_or_title}' not found.",
            "cart": get_cart_summary(conn, session_id),
        }

    if current_variant and current_color is not None:
        row = conn.execute(
            "SELECT * FROM shopping_cart WHERE session_id = ? AND product_id = ? AND selected_variant = ? AND selected_color = ?",
            (session_id, product["id"], current_variant.strip(), current_color.strip()),
        ).fetchone()
    elif current_variant:
        row = conn.execute(
            "SELECT * FROM shopping_cart WHERE session_id = ? AND product_id = ? AND selected_variant = ? LIMIT 1",
            (session_id, product["id"], current_variant.strip()),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM shopping_cart WHERE session_id = ? AND product_id = ? LIMIT 1",
            (session_id, product["id"]),
        ).fetchone()

    if row is None:
        return {
            "success": False,
            "message": f"{product['title']} is not currently in your cart.",
            "cart": get_cart_summary(conn, session_id),
        }

    target_size_req = new_size if (new_size and new_size.strip()) else row["selected_variant"]
    target_color_req = (
        new_color
        if (new_color and new_color.strip())
        else (row["selected_color"] or None)
    )
    resolved_size, resolved_color, err = _resolve_and_validate_variant(
        product, selected_variant=target_size_req, selected_color=target_color_req
    )
    if err is not None:
        return {
            "success": False,
            "message": err,
            "cart": get_cart_summary(conn, session_id),
        }

    qty = int(row["quantity"])
    now = _now_iso()
    conflict = conn.execute(
        "SELECT id, quantity FROM shopping_cart WHERE session_id = ? AND product_id = ? AND selected_variant = ? AND selected_color = ? AND id != ?",
        (session_id, product["id"], resolved_size, resolved_color, row["id"]),
    ).fetchone()

    if conflict is not None:
        merged_qty = qty + int(conflict["quantity"])
        if merged_qty > int(product["simulated_stock_qty"]):
            return {
                "success": False,
                "message": f"Only {product['simulated_stock_qty']} simulated unit(s) available for {product['title']}.",
                "cart": get_cart_summary(conn, session_id),
            }
        conn.execute(
            "UPDATE shopping_cart SET quantity = ?, updated_at = ? WHERE id = ?",
            (merged_qty, now, conflict["id"]),
        )
        conn.execute("DELETE FROM shopping_cart WHERE id = ?", (row["id"],))
    else:
        conn.execute(
            "UPDATE shopping_cart SET selected_variant = ?, selected_color = ?, updated_at = ? WHERE id = ?",
            (resolved_size, resolved_color, now, row["id"]),
        )

    invalidated_count = _invalidate_active_checkouts(
        conn,
        session_id=session_id,
        actor=actor,
        reason="CART_VARIANT_UPDATED",
    )
    new_version = _bump_cart_version(conn, session_id)
    _record_audit_log(
        conn,
        session_id=session_id,
        action="CART_UPDATE_VARIANT",
        actor=actor,
        details={
            "product_id": product["id"],
            "old_variant": row["selected_variant"],
            "old_color": row["selected_color"],
            "new_variant": resolved_size,
            "new_color": resolved_color,
            "cart_version": new_version,
        },
    )
    conn.commit()
    variant_label = f"{resolved_size}, {resolved_color}" if resolved_color else resolved_size
    cart = get_cart_summary(conn, session_id)
    return {
        "success": True,
        "message": f"Updated {product['title']} option to {variant_label}. Fresh confirmation required before ordering.",
        "updated_product": product,
        "cart_version": new_version,
        "invalidated_previous_checkout": invalidated_count > 0,
        "fresh_confirmation_required": True,
        "cart": cart,
    }


def clear_cart(conn: sqlite3.Connection, session_id: str = "default", actor: str = "customer") -> dict[str, Any]:
    """Empty the session cart and invalidate any awaiting checkout."""
    conn.execute("DELETE FROM shopping_cart WHERE session_id = ?", (session_id,))
    _invalidate_active_checkouts(
        conn,
        session_id=session_id,
        actor=actor,
        reason="CART_CLEARED",
    )
    _bump_cart_version(conn, session_id)
    conn.commit()
    return get_cart_summary(conn, session_id)


def validate_checkout(
    conn: sqlite3.Connection,
    *,
    session_id: str = "default",
    customer_name: str | None = None,
    customer_phone: str | None = None,
    delivery_address: str | None = None,
    actor: str = "customer",
) -> dict[str, Any]:
    """Validate cart lines, verify simulated inventory, and open a confirmation-pending checkout."""
    cart = get_cart_summary(conn, session_id)
    if not cart["items"]:
        return {
            "valid": False,
            "confirmation_required": False,
            "message": "Your shopping cart is empty. Add products before validating checkout.",
            "cart": cart,
        }
    if cart["stock_issues"]:
        return {
            "valid": False,
            "confirmation_required": False,
            "message": "Checkout blocked due to simulated stock limits: " + "; ".join(cart["stock_issues"]),
            "cart": cart,
        }

    profile = get_customer_profile(conn, session_id=session_id)
    final_name = (customer_name or profile["full_name"]).strip()
    final_phone = (customer_phone or profile["phone"]).strip()
    final_address = (delivery_address or profile["formatted_address"]).strip()

    _invalidate_active_checkouts(
        conn,
        session_id=session_id,
        actor=actor,
        reason="REPLACED_BY_NEW_CHECKOUT_VALIDATION",
    )

    cart_version = int(cart["cart_version"])
    cart_hash = _compute_cart_hash(cart["items"], final_name, final_address, final_phone)
    checkout_id = f"CHK-{uuid.uuid4().hex[:8].upper()}"
    estimated_delivery = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%a, %d %b %Y")
    now = _now_iso()

    item_lines_desc = "; ".join(
        f"{int(it['quantity'])} x {it['title']} ({it['selected_variant']}"
        f"{', ' + it['selected_color'] if it.get('selected_color') else ''}) = ₹{int(it['line_total']):,}"
        for it in cart["items"]
    )

    summary_payload = {
        "checkout_id": checkout_id,
        "cart_version": cart_version,
        "items": cart["items"],
        "subtotal": cart["subtotal"],
        "delivery_fee": cart["delivery_fee"],
        "total_amount": cart["total_amount"],
        "customer_name": final_name,
        "customer_phone": final_phone,
        "delivery_address": final_address,
        "estimated_delivery": estimated_delivery,
        "is_demo": True,
    }

    conn.execute(
        """
        INSERT INTO pending_checkouts (
            checkout_id, session_id, cart_version, cart_hash, summary_json, subtotal, delivery_fee,
            total_amount, customer_name, customer_phone, delivery_address, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'AWAITING_CONFIRMATION', ?)
        """,
        (
            checkout_id,
            session_id,
            cart_version,
            cart_hash,
            json.dumps(summary_payload),
            cart["subtotal"],
            cart["delivery_fee"],
            cart["total_amount"],
            final_name,
            final_phone,
            final_address,
            now,
        ),
    )
    _record_audit_log(
        conn,
        session_id=session_id,
        checkout_id=checkout_id,
        action="CHECKOUT_VALIDATED",
        actor=actor,
        details={
            "cart_version": cart_version,
            "item_count": cart["item_count"],
            "subtotal": cart["subtotal"],
            "delivery_fee": cart["delivery_fee"],
            "total_amount": cart["total_amount"],
            "customer_phone": final_phone,
        },
    )
    conn.commit()
    refreshed_cart = get_cart_summary(conn, session_id)

    return {
        "valid": True,
        "confirmation_required": True,
        "is_demo": True,
        "checkout_id": checkout_id,
        "cart_version": cart_version,
        "cart_hash": cart_hash,
        "customer_name": final_name,
        "customer_phone": final_phone,
        "delivery_address": final_address,
        "estimated_delivery": estimated_delivery,
        "items": cart["items"],
        "item_count": cart["item_count"],
        "subtotal": cart["subtotal"],
        "total_savings": cart["total_savings"],
        "delivery_fee": cart["delivery_fee"],
        "total_amount": cart["total_amount"],
        "cart": refreshed_cart,
        "message": (
            f"Checkout {checkout_id} (Cart v{cart_version}) validated for demo order: "
            f"{item_lines_desc}. Total ₹{cart['total_amount']:,.0f}, delivery to {final_name} "
            f"({final_phone}, {final_address}) expected by {estimated_delivery}. "
            f"Please confirm explicitly before placing the demo order."
        ),
    }


def cancel_pending_checkout(
    conn: sqlite3.Connection,
    *,
    session_id: str = "default",
    checkout_id: str | None = None,
    actor: str = "customer",
    reason: str = "Customer declined or cancelled checkout",
) -> dict[str, Any]:
    """Cancel an awaiting checkout without creating any order."""
    now = _now_iso()
    if checkout_id:
        res = conn.execute(
            """
            UPDATE pending_checkouts
            SET status = 'CANCELLED', resolved_at = ?
            WHERE checkout_id = ? AND session_id = ? AND status = 'AWAITING_CONFIRMATION'
            """,
            (now, checkout_id, session_id),
        )
    else:
        res = conn.execute(
            """
            UPDATE pending_checkouts
            SET status = 'CANCELLED', resolved_at = ?
            WHERE session_id = ? AND status = 'AWAITING_CONFIRMATION'
            """,
            (now, session_id),
        )
    _record_audit_log(
        conn,
        session_id=session_id,
        checkout_id=checkout_id,
        action="CHECKOUT_CANCELLED",
        actor=actor,
        details={"reason": reason, "cancelled_rows": res.rowcount},
    )
    conn.commit()
    return {
        "order_created": False,
        "cancelled": res.rowcount > 0,
        "message": "Pending checkout cancelled. No demo order was placed and your cart remains saved.",
        "cart": get_cart_summary(conn, session_id),
    }


def create_order(
    conn: sqlite3.Connection,
    *,
    session_id: str = "default",
    checkout_id: str | None = None,
    confirmed: bool = False,
    expected_cart_version: int | None = None,
    language_used: str = "English",
    actor: str = "customer",
) -> dict[str, Any]:
    """Create a demo order strictly gated on explicit confirmation, cart version, and atomic claim."""
    if confirmed is not True:
        _record_audit_log(
            conn,
            session_id=session_id,
            checkout_id=checkout_id,
            action="ORDER_BLOCKED_UNCONFIRMED",
            actor=actor,
            details={"confirmed_flag": confirmed},
        )
        conn.commit()
        return {
            "order_created": False,
            "confirmation_required": True,
            "is_demo": True,
            "error_code": "CONFIRMATION_REQUIRED",
            "message": (
                "Demo order NOT created because explicit customer confirmation was not provided. "
                "Please ask the customer to confirm 'Yes, confirm' after reviewing the read-back summary."
            ),
        }

    if checkout_id:
        pending = conn.execute(
            "SELECT * FROM pending_checkouts WHERE checkout_id = ? AND session_id = ?",
            (checkout_id, session_id),
        ).fetchone()
    else:
        pending = conn.execute(
            """
            SELECT * FROM pending_checkouts
            WHERE session_id = ? AND status = 'AWAITING_CONFIRMATION'
            ORDER BY created_at DESC LIMIT 1
            """,
            (session_id,),
        ).fetchone()

    if pending is None or pending["status"] != "AWAITING_CONFIRMATION":
        pending_status = pending["status"] if pending else None
        action_name = (
            "ORDER_BLOCKED_DUPLICATE_CONFIRMATION"
            if pending_status in ("CONFIRMED", "PROCESSING")
            else "ORDER_BLOCKED_NO_VALID_CHECKOUT"
        )
        _record_audit_log(
            conn,
            session_id=session_id,
            checkout_id=checkout_id,
            action=action_name,
            actor=actor,
            details={"pending_status": pending_status},
        )
        conn.commit()
        if pending_status in ("CONFIRMED", "PROCESSING"):
            return {
                "order_created": False,
                "confirmation_required": False,
                "is_demo": True,
                "error_code": "DUPLICATE_CONFIRMATION_BLOCKED",
                "message": "This demo order confirmation was already processed. No duplicate order was created.",
            }
        return {
            "order_created": False,
            "confirmation_required": True,
            "is_demo": True,
            "error_code": "NO_ACTIVE_CHECKOUT",
            "message": (
                "No valid confirmation-pending checkout found (your cart changed or confirmation expired). "
                "Please re-validate checkout and review the updated summary before confirming."
            ),
        }

    cart = get_cart_summary(conn, session_id)
    if not cart["items"]:
        return {
            "order_created": False,
            "error_code": "EMPTY_CART",
            "message": "Your cart is currently empty. Cannot create a demo order.",
        }

    live_version = int(cart["cart_version"])
    pending_version = (
        int(pending["cart_version"])
        if "cart_version" in pending.keys() and pending["cart_version"] is not None
        else live_version
    )
    if (
        expected_cart_version is not None and int(expected_cart_version) != live_version
    ) or pending_version != live_version:
        conn.execute(
            "UPDATE pending_checkouts SET status = 'INVALIDATED', resolved_at = ? WHERE checkout_id = ?",
            (_now_iso(), pending["checkout_id"]),
        )
        _record_audit_log(
            conn,
            session_id=session_id,
            checkout_id=pending["checkout_id"],
            action="ORDER_BLOCKED_STALE_CART_VERSION",
            actor=actor,
            details={
                "expected_cart_version": expected_cart_version,
                "pending_cart_version": pending_version,
                "live_cart_version": live_version,
            },
        )
        conn.commit()
        return {
            "order_created": False,
            "confirmation_required": True,
            "is_demo": True,
            "error_code": "STALE_CART_VERSION",
            "cart": cart,
            "message": (
                f"Your cart changed (now v{live_version} vs validated v{pending_version}). "
                "Previous confirmation is invalid; please review the updated cart summary and confirm again."
            ),
        }

    live_hash = _compute_cart_hash(
        cart["items"],
        pending["customer_name"],
        pending["delivery_address"],
        pending["customer_phone"] if "customer_phone" in pending.keys() else "",
    )
    if live_hash != pending["cart_hash"]:
        conn.execute(
            "UPDATE pending_checkouts SET status = 'INVALIDATED', resolved_at = ? WHERE checkout_id = ?",
            (_now_iso(), pending["checkout_id"]),
        )
        _record_audit_log(
            conn,
            session_id=session_id,
            checkout_id=pending["checkout_id"],
            action="ORDER_BLOCKED_CART_MODIFIED",
            actor=actor,
            details={"expected_hash": pending["cart_hash"], "live_hash": live_hash},
        )
        conn.commit()
        return {
            "order_created": False,
            "confirmation_required": True,
            "is_demo": True,
            "error_code": "CART_MODIFIED_AFTER_VALIDATION",
            "cart": cart,
            "message": (
                "Your cart or delivery address changed after checkout validation. "
                "Please re-validate checkout and repeat the updated order summary for confirmation."
            ),
        }

    if cart["stock_issues"]:
        return {
            "order_created": False,
            "error_code": "INSUFFICIENT_SIMULATED_STOCK",
            "message": "Demo order blocked: " + "; ".join(cart["stock_issues"]),
        }

    # Atomic single-winner lock prevents duplicate orders from rapid repeated confirmation turns.
    claim = conn.execute(
        """
        UPDATE pending_checkouts
        SET status = 'PROCESSING', resolved_at = ?
        WHERE checkout_id = ? AND session_id = ? AND status = 'AWAITING_CONFIRMATION'
        """,
        (_now_iso(), pending["checkout_id"], session_id),
    )
    if claim.rowcount != 1:
        _record_audit_log(
            conn,
            session_id=session_id,
            checkout_id=pending["checkout_id"],
            action="ORDER_BLOCKED_DUPLICATE_CLAIM",
            actor=actor,
            details={},
        )
        conn.commit()
        return {
            "order_created": False,
            "confirmation_required": True,
            "is_demo": True,
            "error_code": "DUPLICATE_CONFIRMATION_BLOCKED",
            "message": "This confirmation was already processed or superseded. No duplicate order was placed.",
        }

    order_code = f"DEMO-ORD-{datetime.now(timezone.utc).strftime('%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    estimated_delivery = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%a, %d %b %Y")
    now = _now_iso()

    pending_phone = pending["customer_phone"] if "customer_phone" in pending.keys() else ""
    conn.execute(
        """
        INSERT INTO demo_orders (
            order_code, session_id, checkout_id, cart_version, customer_name, customer_phone, delivery_address,
            subtotal, delivery_fee, total_amount, status, estimated_delivery,
            language_used, is_demo, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (
            order_code,
            session_id,
            pending["checkout_id"],
            live_version,
            pending["customer_name"],
            pending_phone,
            pending["delivery_address"],
            cart["subtotal"],
            cart["delivery_fee"],
            cart["total_amount"],
            "Confirmed (Demo Order)",
            estimated_delivery,
            language_used,
            now,
        ),
    )

    for line in cart["items"]:
        conn.execute(
            """
            INSERT INTO demo_order_items (
                order_code, product_id, product_title, selected_variant, selected_color, quantity, unit_price, line_total
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_code,
                line["product_id"],
                line["title"],
                line["selected_variant"],
                line.get("selected_color", ""),
                line["quantity"],
                line["unit_price"],
                line["line_total"],
            ),
        )
        conn.execute(
            """
            UPDATE catalog_products
            SET simulated_stock_qty = CASE
                WHEN simulated_stock_qty >= ? THEN simulated_stock_qty - ?
                ELSE 0
            END
            WHERE id = ?
            """,
            (line["quantity"], line["quantity"], line["product_id"]),
        )

    conn.execute(
        "UPDATE pending_checkouts SET status = 'CONFIRMED', resolved_at = ? WHERE checkout_id = ?",
        (now, pending["checkout_id"]),
    )
    conn.execute("DELETE FROM shopping_cart WHERE session_id = ?", (session_id,))
    _bump_cart_version(conn, session_id)
    _record_audit_log(
        conn,
        session_id=session_id,
        checkout_id=pending["checkout_id"],
        order_code=order_code,
        action="DEMO_ORDER_CREATED",
        actor=actor,
        details={
            "cart_version": live_version,
            "total_amount": cart["total_amount"],
            "items_count": cart["item_count"],
            "language_used": language_used,
            "payment_mode": "DEMO_NO_CHARGE",
        },
    )
    conn.commit()

    order = _fetch_demo_order_by_code(conn, order_code)
    post_order_cart = get_cart_summary(conn, session_id)
    return {
        "order_created": True,
        "is_demo": True,
        "payment_notice": "Demo order placed cleanly with zero real payment or card collection.",
        "order": order,
        "cart": post_order_cart,
        "message": (
            f"Demo order {order_code} confirmed for ₹{cart['total_amount']:,.0f}! "
            f"Estimated demo delivery: {estimated_delivery}."
        ),
    }


def _fetch_demo_order_by_code(conn: sqlite3.Connection, order_code: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM demo_orders WHERE LOWER(order_code) = LOWER(?)",
        (order_code.strip(),),
    ).fetchone()
    if row is None:
        return None
    items = [
        dict(item)
        for item in conn.execute(
            """
            SELECT doi.*, cp.image_url
            FROM demo_order_items doi
            LEFT JOIN catalog_products cp ON cp.id = doi.product_id
            WHERE doi.order_code = ?
            """,
            (row["order_code"],),
        ).fetchall()
    ]
    audits = [
        dict(a)
        for a in conn.execute(
            "SELECT action, actor, details_json, created_at FROM order_audit_logs WHERE order_code = ? ORDER BY id ASC",
            (row["order_code"],),
        ).fetchall()
    ]
    order_dict = dict(row)
    order_dict["is_demo"] = bool(order_dict.get("is_demo", 1))
    order_dict["items"] = items
    order_dict["audit_trail"] = audits
    order_dict["tracking_steps"] = [
        {"label": "Order Validated & Confirmed (Demo)", "done": True, "timestamp": order_dict["created_at"]},
        {"label": "Simulated Warehouse Packing", "done": True, "timestamp": "Simulated Prototype Stage"},
        {"label": "Dispatched to Local Courier Hub", "done": False, "timestamp": f"Est. {order_dict['estimated_delivery']}"},
        {"label": "Delivered (Demo Simulation)", "done": False, "timestamp": f"Target {order_dict['estimated_delivery']}"},
    ]
    return order_dict


def list_demo_orders(conn: sqlite3.Connection, session_id: str | None = "default", limit: int = 20) -> list[dict[str, Any]]:
    """Return customer demo orders with items and tracking status."""
    if session_id:
        rows = conn.execute(
            "SELECT order_code FROM demo_orders WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
            (session_id, max(1, min(limit, 100))),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT order_code FROM demo_orders ORDER BY created_at DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()
    result = []
    for r in rows:
        order = _fetch_demo_order_by_code(conn, r["order_code"])
        if order:
            result.append(order)
    return result


def get_order_status(
    conn: sqlite3.Connection,
    *,
    order_code: str | None = None,
    session_id: str = "default",
) -> dict[str, Any]:
    """Retrieve simulated demo order tracking or clearly identify historical Olist archive orders."""
    if order_code:
        demo = _fetch_demo_order_by_code(conn, order_code)
        if demo:
            return {
                "found": True,
                "source": "demo_orders",
                "is_demo": True,
                "is_historical_archive": False,
                "order": demo,
                "message": (
                    f"Simulated Demo Order {demo['order_code']} is '{demo['status']}' "
                    f"for ₹{demo['total_amount']:,.0f}. Expected demo delivery: {demo['estimated_delivery']}."
                ),
            }
        olist_row = conn.execute(
            """
            SELECT order_id, order_status, order_purchase_timestamp,
                   order_delivered_customer_date, order_estimated_delivery_date
            FROM orders
            WHERE LOWER(order_id) = LOWER(?) OR LOWER(order_id) LIKE LOWER(?)
            LIMIT 1
            """,
            (order_code.strip(), f"{order_code.strip()}%"),
        ).fetchone()
        if olist_row:
            return {
                "found": True,
                "source": "historical_olist_archive",
                "is_demo": False,
                "is_historical_archive": True,
                "historical_order": dict(olist_row),
                "message": (
                    f"Historical Kaggle Olist archive record {olist_row['order_id']} had status "
                    f"'{olist_row['order_status']}' (purchased {olist_row['order_purchase_timestamp']}). "
                    "Note: Olist records are historical 2016–2018 dataset records, not live shipment tracking."
                ),
            }
        return {
            "found": False,
            "is_demo": True,
            "message": f"No demo or historical archive order found matching '{order_code}'.",
        }

    orders = list_demo_orders(conn, session_id=session_id, limit=5)
    if orders:
        latest = orders[0]
        return {
            "found": True,
            "source": "demo_orders",
            "is_demo": True,
            "is_historical_archive": False,
            "latest_order": latest,
            "recent_orders": orders,
            "message": (
                f"You have {len(orders)} simulated demo order(s). Latest: {latest['order_code']} "
                f"({latest['status']}, ₹{latest['total_amount']:,.0f}, expected {latest['estimated_delivery']})."
            ),
        }

    return {
        "found": False,
        "source": "demo_orders",
        "is_demo": True,
        "recent_orders": [],
        "message": "No demo orders placed yet in this session. Ask me to add items to your cart and place a demo order!",
    }


def get_admin_dashboard(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return combined Admin insights across simulated 100-item storefront + optional historical Olist data."""
    cat_summary = conn.execute(
        """
        SELECT COUNT(*) AS total_products,
               COALESCE(SUM(simulated_stock_qty), 0) AS total_simulated_units,
               COALESCE(SUM(CASE WHEN simulated_stock_qty <= reorder_level THEN 1 ELSE 0 END), 0) AS low_stock_count,
               ROUND(CAST(COALESCE(AVG(price), 0) AS NUMERIC), 2) AS avg_price,
               ROUND(CAST(COALESCE(AVG(rating), 0) AS NUMERIC), 2) AS avg_rating,
               COALESCE(SUM(review_count), 0) AS total_catalog_reviews
        FROM catalog_products
        """
    ).fetchone()

    demo_summary = conn.execute(
        """
        SELECT COUNT(*) AS demo_orders_count,
               COALESCE(SUM(total_amount), 0.0) AS demo_revenue,
               COUNT(DISTINCT session_id) AS active_sessions
        FROM demo_orders
        """
    ).fetchone()

    low_stock_rows = [
        _serialize_catalog_row(r)
        for r in conn.execute(
            """
            SELECT * FROM catalog_products
            WHERE simulated_stock_qty <= reorder_level
            ORDER BY simulated_stock_qty ASC, price DESC
            """
        ).fetchall()
    ]

    category_breakdown = [
        dict(r)
        for r in conn.execute(
            """
            SELECT category,
                   COUNT(*) AS sku_count,
                   SUM(simulated_stock_qty) AS total_stock,
                   ROUND(CAST(COALESCE(AVG(price), 0) AS NUMERIC), 0) AS avg_price,
                   ROUND(CAST(COALESCE(AVG(rating), 0) AS NUMERIC), 2) AS avg_rating
            FROM catalog_products
            GROUP BY category
            ORDER BY sku_count DESC, category ASC
            """
        ).fetchall()
    ]

    recent_orders = list_demo_orders(conn, session_id=None, limit=12)
    recent_audits = [
        dict(r)
        for r in conn.execute(
            "SELECT id, session_id, checkout_id, order_code, action, actor, details_json, created_at FROM order_audit_logs ORDER BY id DESC LIMIT 20"
        ).fetchall()
    ]
    recent_reviews = [
        dict(r)
        for r in conn.execute(
            """
            SELECT cr.id, cr.product_id, cp.title AS product_title, cp.category,
                   cr.reviewer_name, cr.rating, cr.title, cr.comment, cr.created_at
            FROM catalog_reviews cr
            JOIN catalog_products cp ON cp.id = cr.product_id
            ORDER BY cr.id DESC LIMIT 12
            """
        ).fetchall()
    ]

    olist_orders_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    olist_products_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    olist_customers_count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]

    return {
        "storefront_metrics": {
            "total_products": int(cat_summary["total_products"]),
            "total_simulated_units": int(cat_summary["total_simulated_units"]),
            "low_stock_count": int(cat_summary["low_stock_count"]),
            "avg_price": float(cat_summary["avg_price"] or 0.0),
            "avg_rating": float(cat_summary["avg_rating"] or 0.0),
            "total_catalog_reviews": int(cat_summary["total_catalog_reviews"]),
            "demo_orders_count": int(demo_summary["demo_orders_count"]),
            "demo_revenue": round(float(demo_summary["demo_revenue"] or 0.0), 2),
            "active_sessions": int(demo_summary["active_sessions"]),
            "is_simulated_inventory": True,
            "is_demo_orders": True,
        },
        "historical_olist_status": {
            "dataset_imported": olist_orders_count > 0,
            "olist_orders_count": int(olist_orders_count),
            "olist_products_count": int(olist_products_count),
            "olist_customers_count": int(olist_customers_count),
            "is_historical_archive": True,
        },
        "category_breakdown": category_breakdown,
        "low_stock_alerts": low_stock_rows,
        "recent_demo_orders": recent_orders,
        "recent_audit_logs": recent_audits,
        "recent_reviews": recent_reviews,
    }


def adjust_catalog_stock(
    conn: sqlite3.Connection,
    *,
    product_id: str,
    new_stock_qty: int,
) -> dict[str, Any]:
    """Update simulated inventory level for an Admin prototype demonstration."""
    qty = max(0, int(new_stock_qty))
    res = conn.execute(
        "UPDATE catalog_products SET simulated_stock_qty = ? WHERE id = ?",
        (qty, product_id.strip()),
    )
    if res.rowcount == 0:
        return {"updated": False, "message": f"Product '{product_id}' not found."}
    _record_audit_log(
        conn,
        session_id="admin",
        action="ADMIN_STOCK_ADJUSTED",
        actor="admin",
        details={"product_id": product_id, "new_simulated_stock_qty": qty},
    )
    conn.commit()
    item = _resolve_single_product(conn, product_id)
    return {
        "updated": True,
        "is_simulated_stock": True,
        "product": item,
        "message": f"Updated simulated stock for {item['title']} to {qty} unit(s).",
    }
