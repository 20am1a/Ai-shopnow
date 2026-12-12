"""Deterministic synthetic sample data for Step 1 development and demos."""

from typing import Any

from app.db_adapter import sync_postgres_sequence

SYNTHETIC_DISTRIBUTORS = [
    (1, "DIST-001", "Sunrise Distribution Hub", "Maharashtra", "Pune", "Rohan Kulkarni", 1),
    (2, "DIST-002", "Sahyadri Trade Partners", "Maharashtra", "Nashik", "Meera Deshmukh", 1),
    (3, "DIST-003", "Deccan Supply Network", "Karnataka", "Bengaluru Urban", "Vikram Nair", 1),
    (4, "DIST-004", "Cauvery Wholesale Mart", "Karnataka", "Mysuru", "Ananya Rao", 1),
    (5, "DIST-005", "Sabarmati Logistics Corp", "Gujarat", "Ahmedabad", "Karan Patel", 1),
]

SYNTHETIC_RETAILERS = [
    (1, "RET-101", "Starlight Provision Mart", "Maharashtra", "Pune", 1, 0, None, 18500.0, "Gold"),
    (2, "RET-102", "Riverview Daily Needs", "Maharashtra", "Pune", 1, 0, None, 12400.0, "Silver"),
    (3, "RET-103", "Hillcrest General Store", "Maharashtra", "Pune", 1, 0, None, 9200.0, "Standard"),
    (4, "RET-104", "Greenpark Superette", "Maharashtra", "Pune", 1, 1, "2026-12-08", 4500.0, "Gold"),
    (5, "RET-105", "Valley Corner Grocers", "Maharashtra", "Nashik", 2, 0, None, 14800.0, "Silver"),
    (6, "RET-106", "Orchard Fresh Traders", "Maharashtra", "Nashik", 2, 0, None, 11300.0, "Standard"),
    (7, "RET-107", "OrangeCity Mini Mart", "Maharashtra", "Nagpur", 2, 0, None, 8900.0, "Standard"),
    (8, "RET-108", "Central Avenue Stores", "Maharashtra", "Nagpur", 2, 1, "2026-12-09", 3200.0, "Silver"),
    (9, "RET-201", "TechPark Express Mart", "Karnataka", "Bengaluru Urban", 3, 0, None, 21000.0, "Gold"),
    (10, "RET-202", "GardenLane Provisions", "Karnataka", "Bengaluru Urban", 3, 0, None, 15600.0, "Silver"),
    (11, "RET-203", "Metro Square Grocers", "Karnataka", "Bengaluru Urban", 3, 1, "2026-12-10", 6000.0, "Gold"),
    (12, "RET-204", "Heritage Bazaar Shop", "Karnataka", "Mysuru", 4, 1, "2026-12-07", 2100.0, "Silver"),
    (13, "RET-301", "Westgate Family Store", "Gujarat", "Ahmedabad", 5, 0, None, 16200.0, "Gold"),
    (14, "RET-302", "Riverfront Goods Mart", "Gujarat", "Ahmedabad", 5, 1, "2026-12-06", 5400.0, "Silver"),
    (15, "RET-303", "DiamondHub Retail Point", "Gujarat", "Surat", 5, 0, None, 13700.0, "Standard"),
]

SYNTHETIC_PRODUCTS = [
    ("SKU-BEV-101", "Sparkle Citrus Drink 500ml", "Beverages", 40.0, 420, 100),
    ("SKU-SNK-102", "Harvest Crisp Biscuits 200g", "Snacks", 30.0, 680, 150),
    ("SKU-BEV-103", "PureWave Mineral Water 1L", "Beverages", 20.0, 95, 200),
    ("SKU-PAN-104", "MorningRoast Instant Coffee 100g", "Pantry", 185.0, 140, 50),
    ("SKU-PAN-105", "GoldenGrain Rolled Oats 500g", "Pantry", 120.0, 210, 60),
    ("SKU-HOM-106", "FreshMint Herbal Soap 125g", "Personal Care", 45.0, 310, 80),
]

SYNTHETIC_FIELD_VISITS = [
    (1, "Neha Joshi", "2026-12-09", "QR Onboarding", "Store owner requested new QR sticker for billing counter.", 0),
    (4, "Neha Joshi", "2026-12-08", "Stock & QR Audit", "Verified counter QR code scan and checked beverage shelf.", 1),
    (5, "Arjun Mehta", "2026-12-07", "Payment & QR Check", "Counter display relocated; QR sticker missing.", 0),
    (8, "Arjun Mehta", "2026-12-09", "Routine Visit", "QR scan completed during morning delivery.", 1),
    (9, "Priya Iyer", "2026-12-10", "Order Follow-up", "Discussed pending festive stock order; QR needs activation.", 0),
    (11, "Priya Iyer", "2026-12-10", "QR Verification", "QR scan verified with store manager.", 1),
    (13, "Devendra Shah", "2026-12-06", "Distributor Sync", "Retailer awaiting replacement POS standee with QR.", 0),
    (15, "Devendra Shah", "2026-12-09", "First Onboarding", "Captured retailer store profile; scheduled QR demo.", 0),
]

SYNTHETIC_FOLLOW_UP_TASKS = [
    (1, "Replace damaged QR counter standee", "Neha Joshi", "2026-12-12", "High", "Open"),
    (2, "Demonstrate QR scan workflow to cashier", "Neha Joshi", "2026-12-13", "Medium", "Open"),
    (5, "Deliver replacement QR poster with Nashik batch", "Arjun Mehta", "2026-12-12", "High", "In Progress"),
    (9, "Activate QR portal and confirm pending order", "Priya Iyer", "2026-12-12", "High", "Open"),
    (13, "Confirm POS standee delivery from Sabarmati Hub", "Devendra Shah", "2026-12-14", "Medium", "Open"),
    (11, "Send monthly loyalty summary", "Priya Iyer", "2026-12-15", "Low", "Completed"),
]

# Synthetic demo orders linked to synthetic retailers and products.
SYNTHETIC_ORDERS = [
    ("ORD-5001", 1, 1, "2026-12-08", 250, 10000.0, "Pending", 1),
    ("ORD-5002", 2, 2, "2026-12-09", 400, 12000.0, "Pending", 1),
    ("ORD-5003", 5, 5, "2026-12-09", 100, 12000.0, "Pending", 1),
    ("ORD-5004", 9, 5, "2026-12-10", 150, 18000.0, "Pending", 1),
    ("ORD-5005", 10, 2, "2026-12-10", 300, 9000.0, "Pending", 1),
    ("ORD-5006", 13, 6, "2026-12-10", 200, 9000.0, "Pending", 1),
    ("ORD-5007", 4, 3, "2026-12-07", 150, 3000.0, "Dispatched", 1),
    ("ORD-5008", 11, 1, "2026-12-06", 150, 6000.0, "Delivered", 1),
]


def seed_sample_data(conn: Any) -> None:
    """Populate synthetic sample rows idempotently per table."""
    existing_distributors = conn.execute("SELECT COUNT(*) FROM distributors").fetchone()[0]
    if existing_distributors == 0:
        conn.executemany(
            """
            INSERT INTO distributors (id, code, name, state, district, contact_name, active)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            SYNTHETIC_DISTRIBUTORS,
        )
        conn.executemany(
            """
            INSERT INTO retailers (
                id, code, name, state, district, distributor_id,
                qr_scanned, last_scan_date, pending_order_value, tier
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            SYNTHETIC_RETAILERS,
        )
        sync_postgres_sequence(conn, "distributors")
        sync_postgres_sequence(conn, "retailers")
        conn.executemany(
            """
            INSERT INTO products (sku, name, category, unit_price, stock_qty, reorder_level)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            SYNTHETIC_PRODUCTS,
        )
        conn.executemany(
            """
            INSERT INTO field_visits (retailer_id, rep_name, visit_date, purpose, notes, qr_verified)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            SYNTHETIC_FIELD_VISITS,
        )
        conn.executemany(
            """
            INSERT INTO follow_up_tasks (retailer_id, title, assigned_to, due_date, priority, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            SYNTHETIC_FOLLOW_UP_TASKS,
        )

    existing_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    if existing_orders == 0:
        conn.executemany(
            """
            INSERT INTO orders (
                order_code, retailer_id, product_id, order_date,
                quantity, amount, status, is_synthetic
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            SYNTHETIC_ORDERS,
        )
    conn.commit()
