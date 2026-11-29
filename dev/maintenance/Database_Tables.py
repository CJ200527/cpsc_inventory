"""Database_Tables.py — Streamlined Schema Builder (PR to IAR Flow)
Creates all tables in dependency order: Users → Products → purchase_requests/pr_items → delivery/delivery_items → iar/iar_items → inventory/withdraw/return.
Two-stage PR approval: purchase_requests.status (director) + po_status (procurement office).
Delivery (DR) is the supply office's custody transfer; IAR is the production office's acceptance of it.
IAR numbering is yearly (IAR-YYYY-001); PO Date is staff-typed per IAR.
Run: python dev/maintenance/Database_Tables.py (requires XAMPP MySQL running).
"""

import mysql.connector

from ADD_DELIVERY_TABLES import create_delivery_tables
from ADD_IAR_DELIVERY_LINK import ensure_iar_delivery_link
from ADD_WITHDRAW_ITEM_PURPOSE import ensure_withdraw_item_purpose


def create_all_tables():
    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
    )
    cursor = conn.cursor()

    # Create Database if it doesn't exist
    cursor.execute("CREATE DATABASE IF NOT EXISTS production_inventory_db")
    cursor.execute("USE production_inventory_db")

    # 1. USERS TABLE
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(50) NOT NULL,
        password VARCHAR(255) NOT NULL,
        Firstname VARCHAR(50) NOT NULL,
        Lastname VARCHAR(50) NOT NULL,
        MI VARCHAR(4) NOT NULL,
        fullname VARCHAR(255) NOT NULL,
        Role VARCHAR(50) NOT NULL DEFAULT 'Staff',
        Contact_Number VARCHAR(11) NOT NULL,
        Approved_By BOOLEAN NOT NULL DEFAULT 0,
        profile_picture VARCHAR(255) NOT NULL DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    # 2. PRODUCTS TABLE (Just-in-Time / Auto-populated Catalog)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS products (
        product_id INT AUTO_INCREMENT PRIMARY KEY,
        product_name VARCHAR(100) NOT NULL,
        category VARCHAR(50) DEFAULT 'General',
        details TEXT,
        unit VARCHAR(20) DEFAULT 'pcs',
        starting_stock INT DEFAULT 0,
        current_stock INT DEFAULT 0,
        size VARCHAR(20) DEFAULT 'N/A',
        price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
        quantity INT NOT NULL DEFAULT 0,
        reorder_level INT DEFAULT 10,
        is_active TINYINT(1) DEFAULT 0,
        source VARCHAR(20) DEFAULT 'Encoded',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    # 3. PURCHASE REQUEST TABLES (PR Flow)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS purchase_requests (
        pr_id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        pr_number VARCHAR(50) NOT NULL UNIQUE,
        fund_source VARCHAR(50) DEFAULT 'Fund 05',
        date_requested TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status ENUM('Pending', 'Approved', 'Rejected') DEFAULT 'Pending',
        po_status ENUM('Pending', 'Approved', 'Rejected') DEFAULT 'Pending',
        source VARCHAR(20) DEFAULT 'Encoded',
        total_price DECIMAL(12, 2) DEFAULT 0.00,
        FOREIGN KEY (user_id) REFERENCES users(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS pr_items (
        pr_item_id INT AUTO_INCREMENT PRIMARY KEY,
        pr_id INT NOT NULL,
        user_id INT NOT NULL,
        product_id INT NOT NULL,
        item_name VARCHAR(100) NOT NULL,
        category VARCHAR(50),
        unit VARCHAR(20),
        details TEXT,
        size VARCHAR(20),
        price DECIMAL(10, 2) NOT NULL,
        quantity INT NOT NULL,
        total_price DECIMAL(12, 2) NOT NULL,
        fund_source VARCHAR(50) NOT NULL,
        FOREIGN KEY (pr_id) REFERENCES purchase_requests(pr_id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    # 4. DELIVERY (DR) — the supply office's delivery record. The IAR accepts
    # against it, so a delivered quantity can finally be compared with the
    # requested one. Created BEFORE iar because iar.delivery_id points here.
    # The DDL lives in ADD_DELIVERY_TABLES.py so this fresh-install path and
    # the live-database migration cannot drift apart.
    create_delivery_tables(cursor)

    # 5. IAR TABLES (Inspection & Acceptance Report — the production office's
    # acceptance of what the supply office delivered.
    # Mirrors the office paper: supplier, P.O. No., P.O. Date (staff-typed),
    # IAR No. (yearly IAR-YYYY-001, required unique), IAR Date, requisitioning
    # dept (withdraw.department), fund source (PR fund), item lines, inspection
    # checkboxes (is_partial), inspection/supply officers. The supplier/PO copy
    # here is the printed form's snapshot; delivery_id names the DR (created
    # above) whose goods are being accepted.)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS iar (
        iar_id INT AUTO_INCREMENT PRIMARY KEY,
        approved_by INT,
        pr_id INT NOT NULL,
        delivery_id INT DEFAULT NULL,
        user_id INT NOT NULL,
        iar_number VARCHAR(50) NOT NULL UNIQUE,
        po_reference_number VARCHAR(50),
        po_date DATE DEFAULT NULL,
        supplier_name VARCHAR(100) NOT NULL,
        inspected_by VARCHAR(100),
        supply_officer VARCHAR(100),
        is_partial TINYINT(1) DEFAULT 0,
        iar_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status ENUM('Pending', 'Received', 'Incomplete') DEFAULT 'Pending',
        FOREIGN KEY (approved_by) REFERENCES users(id),
        FOREIGN KEY (pr_id) REFERENCES purchase_requests(pr_id),
        FOREIGN KEY (delivery_id) REFERENCES delivery(delivery_id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS iar_items (
        iar_item_id INT AUTO_INCREMENT PRIMARY KEY,
        iar_id INT NOT NULL,
        pr_id INT NOT NULL,
        user_id INT NOT NULL,
        product_id INT NOT NULL,
        item_name VARCHAR(100) NOT NULL,
        ordered_quantity INT NOT NULL,
        received_quantity INT NOT NULL,
        category VARCHAR(50),
        details TEXT,
        unit VARCHAR(20),
        size VARCHAR(20),
        price DECIMAL(10, 2) NOT NULL,
        total_price DECIMAL(12, 2) NOT NULL,
        fund_source VARCHAR(50) NOT NULL,
        FOREIGN KEY (iar_id) REFERENCES iar(iar_id) ON DELETE CASCADE,
        FOREIGN KEY (pr_id) REFERENCES purchase_requests(pr_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    # Existing databases: the iar CREATE above is a no-op once the table is
    # there, so the link column is added by its own idempotent migration.
    ensure_iar_delivery_link(cursor)

    # 6. PHYSICAL LEDGER TABLE (ITEMS)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS items (
        item_id INT AUTO_INCREMENT PRIMARY KEY,
        iar_id INT,
        pr_id INT,
        user_id INT,
        product_id INT NOT NULL,
        item_number VARCHAR(50),
        item_name VARCHAR(100) NOT NULL,
        item_quantity INT NOT NULL DEFAULT 0,
        item_category VARCHAR(50),
        item_details TEXT,
        item_unit VARCHAR(20),
        item_size VARCHAR(20),
        item_price DECIMAL(10, 2) DEFAULT 0.00,
        item_total_price DECIMAL(12, 2) DEFAULT 0.00,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (iar_id) REFERENCES iar(iar_id),
        FOREIGN KEY (pr_id) REFERENCES purchase_requests(pr_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    # 7. WITHDRAW TABLES (RIS Workflow)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS withdraw (
        withdraw_id INT AUTO_INCREMENT PRIMARY KEY,
        ris_number VARCHAR(50) NOT NULL UNIQUE,
        user_id INT NOT NULL,
        department VARCHAR(100) NOT NULL,
        purpose TEXT NOT NULL,
        status ENUM('Pending', 'Approved', 'Rejected', 'Issued') DEFAULT 'Pending',
        issued_by INT DEFAULT NULL,
        received_by VARCHAR(100) DEFAULT NULL,
        date_requested TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        date_issued DATETIME DEFAULT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (issued_by) REFERENCES users(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS withdraw_items (
        withdraw_item_id INT AUTO_INCREMENT PRIMARY KEY,
        withdraw_id INT NOT NULL,
        product_id INT NOT NULL,
        item_name VARCHAR(100) NOT NULL,
        quantity INT NOT NULL,
        unit VARCHAR(20) DEFAULT NULL,
        unit_price DECIMAL(10, 2) DEFAULT 0.00,
        total_price DECIMAL(12, 2) DEFAULT 0.00,
        details TEXT DEFAULT NULL,
        purpose VARCHAR(255) DEFAULT NULL,
        FOREIGN KEY (withdraw_id) REFERENCES withdraw(withdraw_id) ON DELETE CASCADE,
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    # Existing databases: the CREATE above is a no-op once the table exists, so
    # the per-line purpose column is added by its own idempotent migration.
    ensure_withdraw_item_purpose(cursor)
    

    # 8. STOCK MOVEMENTS TABLE (Audit Trail)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stock_movements (
        movement_id INT AUTO_INCREMENT PRIMARY KEY,
        product_id INT NOT NULL,
        reference_type VARCHAR(20) NOT NULL,
        reference_id INT NOT NULL,
        quantity_change INT NOT NULL,
        balance_after INT NOT NULL,
        user_id INT DEFAULT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (product_id) REFERENCES products(product_id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)
    
# 8. RETURN TABLES (Linked to Withdraw for equipment/asset returns)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS `return` (
        return_id INT AUTO_INCREMENT PRIMARY KEY,
        return_number VARCHAR(50) NOT NULL UNIQUE,
        withdraw_id INT DEFAULT NULL,
        user_id INT NOT NULL,
        department VARCHAR(100) DEFAULT NULL,
        reason TEXT DEFAULT NULL,
        status ENUM('Pending', 'Approved', 'Rejected') DEFAULT 'Pending',
        approved_by INT DEFAULT NULL,
        date_returned TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (withdraw_id) REFERENCES withdraw(withdraw_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (approved_by) REFERENCES users(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS return_items (
        return_item_id INT AUTO_INCREMENT PRIMARY KEY,
        return_id INT NOT NULL,
        product_id INT NOT NULL,
        item_name VARCHAR(100) NOT NULL,
        returned_quantity INT NOT NULL,
        condition_status ENUM('Serviceable', 'Unserviceable') DEFAULT 'Serviceable',
        unit VARCHAR(20) DEFAULT NULL,
        unit_price DECIMAL(10, 2) DEFAULT 0.00,
        total_price DECIMAL(12, 2) DEFAULT 0.00,
        details TEXT DEFAULT NULL,
        FOREIGN KEY (return_id) REFERENCES `return`(return_id) ON DELETE CASCADE,
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    # Backfill for existing databases: po_status on older purchase_requests.
    try:
        cursor.execute("SHOW COLUMNS FROM purchase_requests LIKE 'po_status'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE purchase_requests ADD COLUMN po_status "
                           "ENUM('Pending', 'Approved', 'Rejected') DEFAULT 'Pending'")
            print("backfilled purchase_requests.po_status")
    except Exception as err:
        print(f"[po_status backfill] {err}")

    # Backfill for existing databases: import-origin marker (Encoded default,
    # 'Imported' on Excel imports; workflow ENUMs stay untouched).
    for _table in ("purchase_requests", "products"):
        try:
            cursor.execute(f"SHOW COLUMNS FROM {_table} LIKE 'source'")
            if not cursor.fetchone():
                cursor.execute(f"ALTER TABLE {_table} ADD COLUMN source "
                               "VARCHAR(20) DEFAULT 'Encoded'")
                print(f"backfilled {_table}.source")
        except Exception as err:
            print(f"[source backfill:{_table}] {err}")

    # Backfill for existing databases: per-line fund_source (PR fund moves
    # from the purchase_requests header to pr_items/iar_items lines).
    # Existing rows inherit the parent header value; new rows must supply
    # an explicit per-row fund (required, never auto-filled).
    try:
        cursor.execute("SHOW COLUMNS FROM pr_items LIKE 'fund_source'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE pr_items ADD COLUMN fund_source "
                           "VARCHAR(50) NULL")
            print("added pr_items.fund_source")
            cursor.execute("UPDATE pr_items pi "
                           "JOIN purchase_requests pr ON pr.pr_id = pi.pr_id "
                           "SET pi.fund_source = pr.fund_source "
                           "WHERE pi.fund_source IS NULL OR pi.fund_source = ''")
            print("backfilled pr_items.fund_source from header")
            cursor.execute("UPDATE pr_items SET fund_source = 'Fund 05' "
                           "WHERE fund_source IS NULL OR fund_source = ''")
            cursor.execute("ALTER TABLE pr_items MODIFY COLUMN fund_source "
                           "VARCHAR(50) NOT NULL")
    except Exception as err:
        print(f"[fund_source backfill:pr_items] {err}")

    try:
        cursor.execute("SHOW COLUMNS FROM iar_items LIKE 'fund_source'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE iar_items ADD COLUMN fund_source "
                           "VARCHAR(50) NULL")
            print("added iar_items.fund_source")
            cursor.execute("UPDATE iar_items ii "
                           "JOIN purchase_requests pr ON pr.pr_id = ii.pr_id "
                           "SET ii.fund_source = pr.fund_source "
                           "WHERE ii.fund_source IS NULL OR ii.fund_source = ''")
            print("backfilled iar_items.fund_source from header")
            cursor.execute("UPDATE iar_items SET fund_source = 'Fund 05' "
                           "WHERE fund_source IS NULL OR fund_source = ''")
            cursor.execute("ALTER TABLE iar_items MODIFY COLUMN fund_source "
                           "VARCHAR(50) NOT NULL")
    except Exception as err:
        print(f"[fund_source backfill:iar_items] {err}")

    # Drop for existing databases: iar.remarks retired (status says it all).
    try:
        cursor.execute("SHOW COLUMNS FROM iar LIKE 'remarks'")
        if cursor.fetchone():
            cursor.execute("ALTER TABLE iar DROP COLUMN remarks")
            print("dropped iar.remarks")
    except Exception as err:
        print(f"[remarks drop:iar] {err}")

    conn.commit()
    cursor.close()
    conn.close()
    print("Streamlined PR-to-IAR database & tables created successfully!")


if __name__ == "__main__":
    create_all_tables()