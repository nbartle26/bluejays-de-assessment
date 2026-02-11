import os

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://user:password@host:port/dbname?sslmode=require"
)
