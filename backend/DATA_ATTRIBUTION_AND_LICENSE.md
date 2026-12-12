# Dataset Attribution & License Notice

## Historical E-Commerce Dataset — Olist Brazilian E-Commerce

- **Dataset Name:** Brazilian E-Commerce Public Dataset by Olist
- **Source:** Kaggle (`https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce`)
- **Provider / Attribution:** Olist Store (real commercial data anonymized by Olist, covering roughly 100,000 historical orders across Brazilian marketplaces between 2016 and 2018)
- **License:** Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (**CC BY-NC-SA 4.0**)

### License Conditions (`CC BY-NC-SA 4.0`)

1. **Attribution (BY):** You must give appropriate credit to **Olist** / Kaggle dataset contributors, provide a link to the license, and indicate if changes or aggregations were made.
2. **Non-Commercial (NC):** You may **not** use the Kaggle Olist dataset or derivatives for commercial purposes. This repository uses the dataset strictly for **educational, hackathon, and prototype research demonstrations**.
3. **Share-Alike (SA):** If you remix, transform, or build upon the dataset, you must distribute your contributions under the same **CC BY-NC-SA 4.0** license.

---

## Clear Separation of Data Layers in VoiceOps AI

To ensure transparency and prevent misleading analytics, VoiceOps AI separates its data into distinct layers:

1. **Historical Kaggle Olist Data** (`products`, `customers`, `orders`, `order_items`, `sellers`, `payments`, `reviews`)
   - Imported locally by the user from `backend/data/raw/olist/`.
   - Historical 2016–2018 snapshot only; **never committed to source control** (`.gitignore` excludes `backend/data/raw/` and `*.db`).
2. **Simulated Prototype Inventory & Stock Movements** (`inventory`, `stock_movements`)
   - Historical Olist CSVs do **not** include warehouse stock counts or live SKU inventory feeds.
   - All inventory quantities, reorder thresholds, and stock movements are **controlled prototype simulation data** and explicitly labeled as simulated.
3. **Legacy Synthetic Field Operations Demo DB** (`backend/data/voiceops.db`)
   - Retained separately during migration for safe rollback and zero data loss.
