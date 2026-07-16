import os
import psycopg2
from psycopg2.extras import RealDictCursor
from werkzeug.security import generate_password_hash

DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = os.environ.get("DB_PORT", "5432")
DB_USER = os.environ.get("DB_USER", "postgres")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "postgres")
DB_NAME = os.environ.get("DB_NAME", "tripbook")

def get_db_connection():
    db_url = os.environ.get("DATABASE_URL")
    if db_url:
        return psycopg2.connect(db_url)
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME
    )

def execute_query(query, params=None, fetch=None):
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params or ())
            res = None
            if fetch == 'all':
                rows = cur.fetchall()
                res = [dict(r) for r in rows]
            elif fetch == 'one':
                row = cur.fetchone()
                res = dict(row) if row else None
            conn.commit()
            return res
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def init_db():
    # Check if a core table like 'users' already exists to prevent duplicate execution errors
    try:
        table_check = execute_query("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_schema = 'public' 
                  AND table_name = 'users'
            );
        """, fetch='one')
        if table_check and table_check['exists']:
            return # Already initialized!
    except Exception:
        pass

    schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
    if not os.path.exists(schema_path):
        raise FileNotFoundError(f"schema.sql not found at {schema_path}")
        
    with open(schema_path, 'r', encoding='utf-8') as f:
        schema_sql = f.read()

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def seed_db():
    # Check if we already have data
    existing_users = execute_query("SELECT COUNT(*) FROM Users;", fetch='one')
    if existing_users and existing_users['count'] > 0:
        return  # Database already seeded

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # 1. Cities
            cur.executemany(
                "INSERT INTO City (city_name, state_name, country_name) VALUES (%s, %s, %s);",
                [
                    ("تهران", "تهران", "ایران"),
                    ("مشهد", "خراسان رضوی", "ایران"),
                    ("اصفهان", "اصفهان", "ایران"),
                    ("شیراز", "فارس", "ایران")
                ]
            )

            # 2. Stations
            cur.executemany(
                "INSERT INTO Station (station_name, city_id, station_type, address) VALUES (%s, %s, %s, %s);",
                [
                    ("فرودگاه مهرآباد", 1, "فرودگاه", "تهران، میدان آزادی، خیابان معراج"),
                    ("راه آهن تهران", 1, "راه آهن", "تهران، میدان راه آهن"),
                    ("پایانه جنوب", 1, "پایانه اتوبوسرانی", "تهران، بزرگراه بعثت"),
                    ("فرودگاه مشهد", 2, "فرودگاه", "مشهد، بلوار فرودگاه"),
                    ("راه آهن مشهد", 2, "راه آهن", "مشهد، میدان راه آهن"),
                    ("پایانه امام رضا", 2, "پایانه اتوبوسرانی", "مشهد، بزرگراه کلانتری"),
                    ("راه آهن اصفهان", 3, "راه آهن", "اصفهان، بزرگراه کشوری"),
                    ("پایانه کاوه", 3, "پایانه اتوبوسرانی", "اصفهان، خیابان کاوه"),
                    ("فرودگاه شیراز", 4, "فرودگاه", "شیراز، میدان الله"),
                    ("راه آهن شیراز", 4, "راه آهن", "شیراز، ابتدای ورودی شهر")
                ]
            )

            # 3. Companies
            cur.executemany(
                "INSERT INTO Company (company_name, company_type, support_phone, support_email) VALUES (%s, %s, %s, %s);",
                [
                    ("هواپیمایی ماهان", "هوایی", "02148380", "info@mahan.aero"),
                    ("شرکت ریلی رجا", "ریلی", "1539", "info@raja.ir"),
                    ("تعاونی سیر و سفر", "جاده‌ای", "0218850", "support@seirosafar.ir"),
                    ("ایران ایر", "هوایی", "0214662", "info@iranair.com")
                ]
            )

            # 4. Vehicles
            # (Note: uq_vehicle_company is on vehicle_id, company_id)
            cur.executemany(
                "INSERT INTO Vehicle (company_id, vehicle_code, vehicle_type, model_name, capacity) VALUES (%s, %s, %s, %s, %s);",
                [
                    (1, "AIR-MH-737", "هواپیما", "Boeing 737", 30),
                    (2, "TRN-RJ-ALB", "قطار", "ترن البرز", 40),
                    (3, "BUS-SS-VOL", "اتوبوس", "Volvo B11R", 25),
                    (4, "AIR-IA-320", "هواپیما", "Airbus A320", 30)
                ]
            )

            # 5. Seats for each vehicle
            # Mahan (1) - 30 seats: A1..A30
            for i in range(1, 31):
                cur.execute(
                    "INSERT INTO Seat (vehicle_id, seat_number, seat_class, is_active) VALUES (%s, %s, %s, %s);",
                    (1, f"A{i}", "Economy" if i > 6 else "Business", True)
                )
            # Raja (2) - 40 seats: T1..T40
            for i in range(1, 41):
                cur.execute(
                    "INSERT INTO Seat (vehicle_id, seat_number, seat_class, is_active) VALUES (%s, %s, %s, %s);",
                    (2, f"T{i}", "Compartment", True)
                )
            # Seir-o-Safar (3) - 25 seats: B1..B25
            for i in range(1, 26):
                cur.execute(
                    "INSERT INTO Seat (vehicle_id, seat_number, seat_class, is_active) VALUES (%s, %s, %s, %s);",
                    (3, f"B{i}", "VIP" if i <= 10 else "Standard", True)
                )
            # Iran Air (4) - 30 seats: IA1..IA30
            for i in range(1, 31):
                cur.execute(
                    "INSERT INTO Seat (vehicle_id, seat_number, seat_class, is_active) VALUES (%s, %s, %s, %s);",
                    (4, f"IA{i}", "Economy" if i > 6 else "Business", True)
                )

            # 6. Routes
            # origin_station_id, destination_station_id
            cur.executemany(
                "INSERT INTO Route (origin_station_id, destination_station_id, distance_km, estimated_duration) VALUES (%s, %s, %s, %s);",
                [
                    (1, 4, 800.00, 90),     # Tehran Airport -> Mashhad Airport (90 min)
                    (3, 8, 450.00, 360),    # Tehran Bus -> Isfahan Bus (360 min)
                    (10, 2, 950.00, 720),   # Shiraz Rail -> Tehran Rail (720 min)
                    (4, 9, 1200.00, 110)    # Mashhad Airport -> Shiraz Airport (110 min)
                ]
            )

            # 7. Trips
            # company_id, vehicle_id, route_id, departure, arrival, base_price, status
            # When these are inserted, the trigger trg_create_trip_seats automatically populates Trip_Seat!
            cur.executemany(
                "INSERT INTO Trip (company_id, vehicle_id, route_id, departure_datetime, arrival_datetime, base_price, status) VALUES (%s, %s, %s, %s, %s, %s, %s);",
                [
                    (1, 1, 1, "2026-07-20 08:30:00", "2026-07-20 10:00:00", 2500000.00, "Scheduled"),
                    (3, 3, 2, "2026-07-22 21:00:00", "2026-07-23 02:30:00", 850000.00, "Scheduled"),
                    (2, 2, 3, "2026-07-25 18:45:00", "2026-07-26 06:30:00", 1200000.00, "Scheduled"),
                    (4, 4, 4, "2026-07-28 13:15:00", "2026-07-28 15:05:00", 2800000.00, "Scheduled")
                ]
            )

            # 8. Users (Admin and Customer)
            admin_hash = generate_password_hash("adminpass", method="pbkdf2:sha256")
            customer_hash = generate_password_hash("customerpass", method="pbkdf2:sha256")
            
            # Insert Admin
            cur.execute(
                "INSERT INTO Users (first_name, last_name, national_code, phone, email, password_hash, birth_date, gender, status, role) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s);",
                ("مدیر", "سیستم", "0000000000", "09120000000", "admin@tripbook.com", admin_hash, "1990-01-01", "مرد", "Active", "admin")
            )
            
            # Insert Customer (creates Wallet balance = 0 via trigger trg_create_user_wallet)
            cur.execute(
                "INSERT INTO Users (first_name, last_name, national_code, phone, email, password_hash, birth_date, gender, status, role) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING user_id;",
                ("علی", "احمدی", "0012345678", "09123456789", "customer@tripbook.com", customer_hash, "2005-08-12", "مرد", "Active", "customer")
            )
            customer_id = cur.fetchone()[0]

            # Let's give the customer initial wallet balance of 5,000,000 to purchase tickets
            cur.execute(
                "UPDATE Wallet SET balance = 5000000.00 WHERE user_id = %s;",
                (customer_id,)
            )

        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def backup_db(file_path):
    """
    Backs up the database into a single self-contained SQL file.
    It writes the contents of schema.sql first, then grabs data from all tables
    and writes INSERT INTO statements, resetting sequences afterwards.
    """
    # 1. Read schema.sql for DDL
    schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
    if not os.path.exists(schema_path):
        raise FileNotFoundError(f"schema.sql not found at {schema_path}")
        
    with open(schema_path, 'r', encoding='utf-8') as f:
        ddl_sql = f.read()

    backup_lines = []
    backup_lines.append("-- TripBook Database Backup Dump")
    backup_lines.append("-- Generated via Python DB Manager")
    backup_lines.append("\n" + ddl_sql + "\n")

    # List tables in dependency order to prevent foreign key errors during inserts
    tables = [
        "City",
        "Station",
        "Company",
        "Vehicle",
        "Route",
        "Trip",
        "Seat",
        "Trip_Seat",
        "Users",
        "Wallet",
        "Reservation",
        "Ticket",
        "Payment",
        "Financial_Transaction"
    ]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Temporarily disable triggers to avoid trigger side effects during direct restore
            backup_lines.append("SET session_replication_role = 'replica';\n")

            for table in tables:
                cur.execute(f"SELECT * FROM {table};")
                rows = cur.fetchall()
                if not rows:
                    continue
                
                # Get column names
                colnames = [desc[0] for desc in cur.description]
                cols_str = ", ".join(colnames)
                
                backup_lines.append(f"-- Data for table {table}")
                for row in rows:
                    vals = []
                    for val in row:
                        if val is None:
                            vals.append("NULL")
                        elif isinstance(val, (int, float)):
                            vals.append(str(val))
                        elif isinstance(val, bool):
                            vals.append("TRUE" if val else "FALSE")
                        else:
                            # String, datetime, date, etc.
                            escaped_val = str(val).replace("'", "''")
                            vals.append(f"'{escaped_val}'")
                    vals_str = ", ".join(vals)
                    backup_lines.append(f"INSERT INTO {table} ({cols_str}) VALUES ({vals_str});")
                
                backup_lines.append("")

            backup_lines.append("SET session_replication_role = 'origin';\n")

            # Reset sequences for tables with SERIAL primary keys
            backup_lines.append("-- Resetting primary key sequences")
            for table in tables:
                # Check if there is an identity or serial column
                cur.execute(f"""
                    SELECT column_name 
                    FROM information_schema.columns 
                    WHERE table_name = '{table.lower()}' 
                      AND (column_default LIKE 'nextval%' OR is_identity = 'YES') 
                    LIMIT 1;
                """)
                col = cur.fetchone()
                if col:
                    pk_col = col[0]
                    seq_reset_sql = f"SELECT setval(pg_get_serial_sequence('{table}', '{pk_col}'), COALESCE(MAX({pk_col}), 1)) FROM {table};"
                    backup_lines.append(seq_reset_sql)

    except Exception as e:
        raise e
    finally:
        conn.close()

    # Write to backup file
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(backup_lines))

def restore_db(file_path):
    """
    Restores the database by executing the SQL script contained in file_path.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Backup file not found at {file_path}")
        
    with open(file_path, 'r', encoding='utf-8') as f:
        restore_sql = f.read()

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(restore_sql)
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()
