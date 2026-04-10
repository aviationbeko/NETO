import sqlite3
import psycopg2
from psycopg2.extras import RealDictCursor
import os

# Ayarlar
DB_NAME = 'gaziantep_neto.db'
# Supabase Connection String (IPv4 Uyumlu Pooler Adresi)
DB_URL = "postgresql://postgres.hltcuilvequfpmcxgvha:Osman2734565690@aws-1-eu-north-1.pooler.supabase.com:5432/postgres"

TABLES = [
    "users", "announcements", "exams", "exam_keys", 
    "teachers", "schedules", "global_settings", "schedule_metadata",
    "grades", "attendance", "messages", "homeworks", "cafeteria_menu"
]

def create_tables(pg_conn):
    cur = pg_conn.cursor()
    print("Tablolar oluşturuluyor (yoksa)...")
    
    schemas = [
        "CREATE TABLE IF NOT EXISTS users (id SERIAL PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, role TEXT, grade TEXT, branch TEXT)",
        "CREATE TABLE IF NOT EXISTS announcements (id SERIAL PRIMARY KEY, title TEXT, content TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS schedules (id SERIAL PRIMARY KEY, grade TEXT, branch TEXT, day TEXT, period INTEGER, subject TEXT, teacher TEXT)",
        "CREATE TABLE IF NOT EXISTS exams (id SERIAL PRIMARY KEY, title TEXT, date TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS teachers (id SERIAL PRIMARY KEY, name TEXT, subject TEXT)",
        "CREATE TABLE IF NOT EXISTS exam_keys (id SERIAL PRIMARY KEY, exam_id INTEGER, title TEXT, image_url TEXT, text_content TEXT, image_filename TEXT)",
        "CREATE TABLE IF NOT EXISTS global_settings (key TEXT PRIMARY KEY, value TEXT)",
        "CREATE TABLE IF NOT EXISTS schedule_metadata (grade TEXT, branch TEXT, last_update TIMESTAMP, PRIMARY KEY (grade, branch))",
        "CREATE TABLE IF NOT EXISTS grades (id SERIAL PRIMARY KEY, student_id INTEGER, subject TEXT, grade1 INTEGER, grade2 INTEGER, term_grade INTEGER)",
        "CREATE TABLE IF NOT EXISTS attendance (id SERIAL PRIMARY KEY, student_id INTEGER, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP, status TEXT)",
        "CREATE TABLE IF NOT EXISTS messages (id SERIAL PRIMARY KEY, sender_name TEXT, subject TEXT, content TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP, is_read INTEGER DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS homeworks (id SERIAL PRIMARY KEY, grade TEXT, branch TEXT, subject TEXT, title TEXT, description TEXT, due_date DATE)",
        "CREATE TABLE IF NOT EXISTS cafeteria_menu (id SERIAL PRIMARY KEY, date DATE UNIQUE, meal_1 TEXT, meal_2 TEXT, meal_3 TEXT, meal_4 TEXT)"
    ]
    
    for sql in schemas:
        cur.execute(sql)
    
    pg_conn.commit()
    cur.close()

def migrate():
    if not os.path.exists(DB_NAME):
        print(f"Hata: {DB_NAME} bulunamadı!")
        return

    try:
        print("Bulut veritabanına bağlanılıyor...")
        pg_conn = psycopg2.connect(DB_URL)
        pg_conn.autocommit = True
        
        # Tabloları oluştur
        create_tables(pg_conn)
        
        print("Yerel veritabanına bağlanılıyor...")
        sl_conn = sqlite3.connect(DB_NAME)
        sl_conn.row_factory = sqlite3.Row
        sl_cur = sl_conn.cursor()

        for table in TABLES:
            print(f"Aktarılıyor: {table}...")
            try:
                # Veriyi oku
                sl_cur.execute(f"SELECT * FROM {table}")
                rows = sl_cur.fetchall()
                if not rows:
                    print(f"  - {table} boş, atlanıyor.")
                    continue

                # Sütun isimlerini al
                columns = rows[0].keys()
                cols_str = ", ".join(columns)
                placeholders = ", ".join(["%s"] * len(columns))
                
                # PostgreSQL'e yaz
                pg_cur = pg_conn.cursor()
                
                # Önce tabloyu temizle (mükerrer kayıt olmasın diye)
                pg_cur.execute(f"TRUNCATE TABLE {table} CASCADE")
                
                # Veriyi yükle
                query = f"INSERT INTO {table} ({cols_str}) VALUES ({placeholders})"
                for row in rows:
                    pg_cur.execute(query, tuple(row))
                
                print(f"  - {len(rows)} kayıt başarıyla aktarıldı.")
                pg_cur.close()
            except Exception as e:
                print(f"  - {table} aktarılırken hata oluştu: {e}")

        sl_conn.close()
        pg_conn.close()
        print("\nVeri göçü başarıyla tamamlandı! ✅")
        print("Artık bulut üzerindeki sisteminizi kullanmaya başlayabilirsiniz.")

    except Exception as e:
        print(f"Bulut bağlantı hatası: {e}")

if __name__ == "__main__":
    print("=== NETO BULUT VERİ GÖÇÜ (SQLite -> PostgreSQL) ===")
    migrate()
