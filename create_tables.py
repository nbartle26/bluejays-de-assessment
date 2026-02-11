import psycopg2
from config import DATABASE_URL


def main():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()

    with open("schema.sql", "r") as f:
        sql = f.read()
        cur.execute(sql)

    conn.commit()
    cur.close()
    conn.close()
    print("Tables created successfully.")


if __name__ == "__main__":
    main()
