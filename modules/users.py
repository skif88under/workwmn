import html
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import BOT_NAME
from core.central_db import get_central_users_page


order = 4
ADMIN_ID = 8611309490
PAGE_SIZE = 15

logger = logging.getLogger(__name__)


def build_users_text(users, total: int, page: int) -> str:
    lines = [
        f"<b>Пользователи бота</b> <code>{html.escape(BOT_NAME)}</code>",
        f"Всего: <b>{total}</b>",
        "",
    ]

    start_number = page * PAGE_SIZE + 1
    for index, user in enumerate(users, start=start_number):
        tg_id = int(user["tg_id"])
        username = user["tagname"]

        if username:
            visible_name = str(username)
            if not visible_name.startswith("@"):
                visible_name = "@" + visible_name
        else:
            visible_name = f"Пользователь {tg_id}"

        visible_name = html.escape(visible_name)
        profile_link = f'<a href="tg://user?id={tg_id}">{visible_name}</a>'
        premium = " ⭐ Premium" if user["premium"] else ""
        lines.append(f"{index}. {profile_link} — <code>{tg_id}</code>{premium}")

    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    lines.extend(["", f"Страница {page + 1} из {pages}"])
    return "\n".join(lines)


def build_users_keyboard(page: int, total: int) -> InlineKeyboardMarkup:
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    buttons = []

    navigation = []
    if page > 0:
        navigation.append(
            InlineKeyboardButton(
                text="← Назад",
                callback_data=f"users:page:{page - 1}",
            )
        )
    if page + 1 < pages:
        navigation.append(
            InlineKeyboardButton(
                text="Далее →",
                callback_data=f"users:page:{page + 1}",
            )
        )
    if navigation:
        buttons.append(navigation)

    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def render_page():
    users, total = await get_central_users_page(0, PAGE_SIZE)
    return build_users_text(users, total, 0), build_users_keyboard(0, total)


async def setup(bot: Bot, dp: Dispatcher):
    @dp.message(Command("users"))
    async def users_command(message: Message):
        if not message.from_user or message.from_user.id != ADMIN_ID:
            return

        if message.chat.type != "private":
            await message.answer("Команду /users можно использовать только в личном чате с ботом.")
            return

        try:
            text, keyboard = await render_page()
        except Exception:
            logger.exception("Не удалось получить пользователей из центральной PostgreSQL")
            await message.answer(
                "Не удалось загрузить пользователей из центральной PostgreSQL. "
                "Проверь подключение к базе."
            )
            return

        await message.answer(text, reply_markup=keyboard, parse_mode="HTML")


    @dp.callback_query(F.data.startswith("users:page:"))
    async def users_page_callback(callback: CallbackQuery):
        if not callback.from_user or callback.from_user.id != ADMIN_ID:
            await callback.answer("Нет доступа.", show_alert=True)
            return

        try:
            page = int(callback.data.rsplit(":", 1)[1])
            if page < 0:
                raise ValueError

            offset = page * PAGE_SIZE
            users, total = await get_central_users_page(offset, PAGE_SIZE)
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)

            if page >= pages:
                page = max(0, pages - 1)
                users, total = await get_central_users_page(
                    page * PAGE_SIZE,
                    PAGE_SIZE,
                )

            await callback.message.edit_text(
                build_users_text(users, total, page),
                reply_markup=build_users_keyboard(page, total),
                parse_mode="HTML",
            )
            await callback.answer()
        except (ValueError, TypeError):
            await callback.answer("Некорректный номер страницы.", show_alert=True)
        except Exception:
            logger.exception("Не удалось открыть страницу пользователей")
            await callback.answer(
                "Не удалось загрузить пользователей из центральной базы.",
                show_alert=True,
            )
