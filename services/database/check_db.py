import asyncio
import os
import sys
import psycopg

# Parse structural variables from environment configurations
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
TARGET_DB = os.getenv("DB_NAME", "assistly_tasks")

async def verify_and_create_database():
    """
    Connects to the default system database ('postgres') to verify 
    if 'assistly_tasks' exists. If not, creates it programmatically.
    """
    print(f" [*] Verifying database connectivity on {DB_HOST}:{DB_PORT}...")
    
    # Connection string to default system database for infrastructure verification
    sys_conn_str = f"host={DB_HOST} port={DB_PORT} user={DB_USER} password={DB_PASSWORD} dbname=postgres"
    
    attempts = 0
    max_attempts = 15
    
    while attempts < max_attempts:
        try:
            # Connect synchronously/asynchronously using psycopg 3 drivers
            conn = await psycopg.AsyncConnection.connect(sys_conn_str, autocommit=True)
            async with conn.cursor() as cur:
                # Check if the target database exists in the system catalog
                await cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (TARGET_DB,))
                exists = await cur.fetchone()
                
                if not exists:
                    print(f" [!] Database '{TARGET_DB}' does not exist. Creating it now...")
                    # SQL command to create database cannot be executed inside a transaction block
                    await cur.execute(f"CREATE DATABASE {TARGET_DB};")
                    print(f" [✓] Database '{TARGET_DB}' successfully established.")
                else:
                    print(f" [✓] Verified: Database '{TARGET_DB}' exists and is reachable.")
                
            await conn.close()
            return True
            
        except psycopg.OperationalError:
            attempts += 1
            print(f" [!] Database engine not ready yet. Retrying ({attempts}/{max_attempts})...")
            await asyncio.sleep(2)
            
    print(" [!] CRITICAL: Failed to connect to the database cluster after maximum retries.")
    sys.exit(1)

if __name__ == "__main__":
    asyncio.run(verify_and_create_database())