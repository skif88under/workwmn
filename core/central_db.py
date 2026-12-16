import logging

import asyncpg

from aiogram.types import User

from config import BOT_NAME, DATABASE_URL


logger = logging.getLogger(__name__)
_pool: asyncpg.Pool | None = None


async def init_central_db() -> bool:
    """Подключается к общей PostgreSQL. SQLite при этом продолжает работать отдельно."""
    global _pool

    if not DATABASE_URL:
        logger.warning(
            "DATABASE_URL не задана — запись в общую PostgreSQL отключена. "
            "Бот продолжит использовать локальную SQLite."
        )
        return False

    _pool = await asyncpg.create_pool(
        dsn=DATABASE_URL,
        min_size=1,
        max_size=5,
        command_timeout=30,
    )

    async with _pool.acquire() as connection:
        await connection.fetchval("SELECT 1")
        await connection.fetch(
            "SELECT tg_id, bot, tagname, premium FROM bot_users LIMIT 0"
        )

    logger.info("Подключение к общей PostgreSQL успешно (bot=%s)", BOT_NAME)
    return True


async def register_central_user(user: User) -> None:
    """Добавляет пользователя в общую БД или обновляет его данные."""
    if _pool is None:
        return

    await _pool.execute(
        """
        INSERT INTO bot_users (tg_id, bot, tagname, premium)
        VALUES ($1, $2, $3, $4)
        ON CONFLICT (tg_id, bot)
        DO UPDATE SET
            tagname = EXCLUDED.tagname,
            premium = EXCLUDED.premium
        """,
        user.id,
        BOT_NAME,
        user.username,
        bool(user.is_premium),
    )


async def get_central_user_ids() -> list[int]:
    """Возвращает Telegram ID пользователей только текущего бота."""
    if _pool is None:
        raise RuntimeError(
            "Нет подключения к центральной PostgreSQL. "
            "Локальная SQLite не используется как источник аудитории."
        )

    rows = await _pool.fetch(
        "SELECT tg_id FROM bot_users WHERE bot = $1 ORDER BY tg_id",
        BOT_NAME,
    )
    return [row["tg_id"] for row in rows]


async def get_central_users_page(offset: int, limit: int):
    """Возвращает страницу пользователей и общее количество для текущего бота."""
    if _pool is None:
        raise RuntimeError("Нет подключения к центральной PostgreSQL.")

    async with _pool.acquire() as connection:
        total = await connection.fetchval(
            "SELECT COUNT(*) FROM bot_users WHERE bot = $1",
            BOT_NAME,
        )
        rows = await connection.fetch(
            """
            SELECT tg_id, tagname, premium
            FROM bot_users
            WHERE bot = $1
            ORDER BY tg_id
            OFFSET $2 LIMIT $3
            """,
            BOT_NAME,
            offset,
            limit,
        )

    return [dict(row) for row in rows], total


async def close_central_db() -> None:
    """Закрывает пул соединений с общей PostgreSQL."""
    global _pool

    if _pool is not None:
        await _pool.close()
        _pool = None
        logger.info("Соединение с общей PostgreSQL закрыто")
