import aiosqlite

from config import DATABASE_NAME, FREE_LIMIT


async def init_db():
    async with aiosqlite.connect(DATABASE_NAME) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                used_pages INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()


async def add_user(user_id):
    async with aiosqlite.connect(DATABASE_NAME) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
            (user_id,)
        )
        await db.commit()


async def get_user(user_id):
    await add_user(user_id)

    async with aiosqlite.connect(DATABASE_NAME) as db:
        async with db.execute(
            "SELECT used_pages FROM users WHERE user_id = ?",
            (user_id,)
        ) as cursor:
            result = await cursor.fetchone()
            return result[0]


async def get_remaining_pages(user_id):
    used_pages = await get_user(user_id)
    return max(0, FREE_LIMIT - used_pages)


async def consume_pages(user_id, pages):
    async with aiosqlite.connect(DATABASE_NAME) as db:
        await db.execute("BEGIN IMMEDIATE")

        cursor = await db.execute("""
            UPDATE users
            SET used_pages = used_pages + ?
            WHERE user_id = ?
            AND used_pages + ? <= ?
        """, (pages, user_id, pages, FREE_LIMIT))

        await db.commit()

        return cursor.rowcount == 1