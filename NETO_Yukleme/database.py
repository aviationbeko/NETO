import sqlite3
import os
import sys
from werkzeug.security import generate_password_hash

DB_NAME = 'gaziantep_neto.db'

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    schema_path = resource_path('schema.sql')
    with open(schema_path, 'r', encoding='utf-8') as f:
        conn.executescript(f.read())
    
    # Kullanıcının talep ettiği özel admin hesabı
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE username = 'netoadmin'")
    if not cur.fetchone():
        admin_pass = generate_password_hash('neto+pardus+!')
        cur.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)", 
                    ('netoadmin', admin_pass, 'admin'))
    
    conn.commit()
    conn.close()

if __name__ == '__main__':
    init_db()
    print("Veritabanı başarıyla oluşturuldu ve varsayılan yönetici eklendi.")
