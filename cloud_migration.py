import sqlite3
import os
import sys
import psycopg2
from psycopg2.extras import RealDictCursor

# --- Yapılandırma ---
# Yerel SQLite dosya adı
DB_NAME = 'gaziantep_neto.db'

# Supabase Connection String (Render/Supabase panelinden alınır)
# Örn: postgresql://postgres:Sifre@db.xxxx.supabase.co:5432/postgres
DB_URL = "BURAYA_SUPABASE_CONNECTION_STRING_GIRIN"

def migrate():
    if not os.path.exists(DB_NAME):
        print(f"Hata: {DB_NAME} bulunamadı!")
        return

    if "BURAYA" in DB_URL:
        print("Hata: Lütfen cloud_migration.py içindeki DB_URL kısmına Supabase bağlantı adresinizi girin!")
        return

    print("Bulut veritabanına bağlanılıyor...")
    try:
        cloud_conn = psycopg2.connect(DB_URL)
        cloud_conn.autocommit = True
        cloud_cur = cloud_conn.cursor()
    except Exception as e:
        print(f"Bulut bağlantı hatası: {e}")
        return

    print("Yerel veritabanına bağlanılıyor...")
    local_conn = sqlite3.connect(DB_NAME)
    local_conn.row_factory = sqlite3.Row
    
    tables = ['users', 'announcements', 'exams', 'exam_keys', 'teachers', 'schedules', 'global_settings', 'schedule_metadata']
    
    for table in tables:
        print(f"Aktarılıyor: {table}...")
        try:
            # Önce buluttaki tabloyu temizle (isteğe bağlı)
            # cloud_cur.execute(f"DELETE FROM {table}")
            
            rows = local_conn.execute(f"SELECT * FROM {table}").fetchall()
            if not rows:
                print(f"  - {table} boş, atlanıyor.")
                continue

            # Sütun adlarını al
            cols = rows[0].keys()
            col_str = ", ".join(cols)
            placeholders = ", ".join(["%s"] * len(cols))
            
            insert_query = f"INSERT INTO {table} ({col_str}) VALUES ({placeholders}) ON CONFLICT DO NOTHING"
            
            data = [tuple(r) for r in rows]
            cloud_cur.executemany(insert_query, data)
            print(f"  - {len(rows)} satır başarıyla aktarıldı.")
        except Exception as e:
            print(f"  - {table} aktarılırken hata oluştu: {e}")

    local_conn.close()
    cloud_cur.close()
    cloud_conn.close()
    print("\nVeri göçü tamamlandı! ✅")

if __name__ == "__main__":
    print("=== NETO BULUT VERİ GÖÇÜ (SQLite -> PostgreSQL) ===")
    migrate()
