import sqlite3

db_path = r'c:\Users\user\Desktop\NuralEnverTanerApp\gaziantep_neto.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='table';")
tables = cursor.fetchall()

for table_name, schema in tables:
    print(f"--- TABLE: {table_name} ---")
    print(schema)
    print("\n")

conn.close()
