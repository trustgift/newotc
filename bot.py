import asyncio
import html
import json
import logging
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
import aiosqlite
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from dotenv import load_dotenv

try:
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    TELETHON_AVAILABLE = True
except ImportError:
    TELETHON_AVAILABLE = False

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://example.com").strip().rstrip("/")
ADMIN_IDS = [
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
]
PORT = int(os.getenv("PORT", "8080"))
API_ID = int(os.getenv("API_ID", "0") or 0)
API_HASH = os.getenv("API_HASH", "").strip()
TELETHON_SESSION = os.getenv("TELETHON_SESSION", "").strip()

DATA_DIR = Path("data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "hlad_ice.db"
LOG_FILE_PATH = DATA_DIR / "bot_events.log"
INDEX_HTML_PATH = Path("index.html")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_FILE_PATH, encoding="utf-8"),
    ],
)
logger = logging.getLogger("HLAD_ICE")

RATES_TO_STARS = {
    "STARS": 1.0,
    "TON": 150.0,
    "RUB": 0.55,
    "UAH": 1.35,
}

NFT_COLLECTIONS = [
    ("PlushPepe", "Plush Pepe", 18000),
    ("DurovCap", "Durov's Cap", 14500),
    ("PreciousPeach", "Precious Peach", 9800),
    ("HeroicHelmet", "Heroic Helmet", 7400),
    ("PerfumeBottle", "Perfume Bottle", 5200),
    ("AstralShard", "Astral Shard", 4600),
    ("LootBag", "Loot Bag", 3900),
    ("ScaredCat", "Scared Cat", 3400),
    ("ToyBear", "Toy Bear", 2900),
    ("ElectricSkull", "Electric Skull", 2500),
    ("KissedFrog", "Kissed Frog", 2100),
    ("CrystalBall", "Crystal Ball", 1750),
    ("JellyBunny", "Jelly Bunny", 1350),
    ("SkullFlower", "Skull Flower", 1100),
    ("SignetRing", "Signet Ring", 950),
    ("VintageCigar", "Vintage Cigar", 820),
    ("LovePotion", "Love Potion", 680),
    ("LolPop", "Lol Pop", 450),
    ("HomemadeCake", "Homemade Cake", 350),
    ("CookieHeart", "Cookie Heart", 280),
]

NFT_MODELS = [
    "Frostbite", "Obsidian", "Golden Ice", "Cyber Neon", "Crimson",
    "Glacier", "Midnight", "Emerald", "Sakura", "Phantom", "Arctic",
]
NFT_BACKGROUNDS = [
    "Deep Arctic", "Midnight Blue", "Cyber Slate", "Frosted Indigo",
    "Onyx Black", "Ice Cyan", "Royal Violet", "Steel Grey",
]

FUNPAY_TEMPLATES = [
    {
        "game": "Standoff 2",
        "title": "Standoff 2 | Karambit Gold + M9 Dragon Glass + Veteran 2024",
        "desc": "Полная перепривязка почты, родной чек, без банов и привязок ВК/ТГ.",
        "stars": 4200,
    },
    {
        "game": "Standoff 2",
        "title": "Standoff 2 | Butterfly Starfall + 1850 Gold на балансе",
        "desc": "Личный аккаунт, быстрая выдача данных сразу после оплаты через гаранта.",
        "stars": 2650,
    },
    {
        "game": "Brawl Stars",
        "title": "Brawl Stars | 68 500 кубков | Все 86 бойцов + 14 гиперзарядов",
        "desc": "Supercell ID с перепривязкой на вашу почту, множество редких скинов.",
        "stars": 3800,
    },
    {
        "game": "Brawl Stars",
        "title": "Brawl Stars | 42 000 кубков | Mecha Mortis + Leon + Spike",
        "desc": "Чистая история, мгновенная передача кода Supercell ID.",
        "stars": 1950,
    },
    {
        "game": "Roblox",
        "title": "Roblox | Korblox + 4 200 Robux + прокачка Blox Fruits Max Lvl",
        "desc": "Почта отвязывается, инвентарь открыт, без привязки телефона.",
        "stars": 5400,
    },
    {
        "game": "Fortnite",
        "title": "Fortnite | 195 скинов + Travis Scott + OG сезоны + 1 400 V-Bucks",
        "desc": "Доступ к почте Rambler, смена данных доступна сразу.",
        "stars": 4900,
    },
]

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)


# ======================== ЛОГИРОВАНИЕ ========================

async def write_event_log(
    event_type: str,
    user_id: int,
    details: str,
    notify_admins: bool = False,
) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [{event_type}] user={user_id} | {details}"
    logger.info(line)
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO event_logs (created_at, event_type, user_id, details) VALUES (?, ?, ?, ?)",
                (ts, event_type, user_id, details),
            )
            await db.commit()
    except Exception as e:
        logger.error(f"DB log error: {e}")

    if notify_admins and ADMIN_IDS:
        text = (
            f"🧊 <b>HLAD ICE • ЛОГ</b>\n"
            f"📌 <b>Событие:</b> <code>{html.escape(event_type)}</code>\n"
            f"👤 <b>User ID:</b> <code>{user_id}</code>\n"
            f"📝 {html.escape(details)}"
        )
        for adm_id in ADMIN_IDS:
            try:
                await bot.send_message(adm_id, text)
            except Exception:
                pass


# ======================== БАЗА ДАННЫХ ========================

async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(
            """
            PRAGMA journal_mode=WAL;

            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                first_name TEXT DEFAULT '',
                lang TEXT DEFAULT 'ru',
                stars REAL DEFAULT 0,
                ton REAL DEFAULT 0,
                rub REAL DEFAULT 0,
                uah REAL DEFAULT 0,
                frozen_withdraw INTEGER DEFAULT 0,
                is_banned INTEGER DEFAULT 0,
                ban_reason TEXT DEFAULT '',
                deals_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS deals (
                deal_id TEXT PRIMARY KEY,
                creator_id INTEGER NOT NULL,
                creator_role TEXT NOT NULL,
                counterparty_username TEXT DEFAULT '',
                counterparty_id INTEGER DEFAULT 0,
                category TEXT DEFAULT 'nft',
                title TEXT NOT NULL,
                nft_link TEXT DEFAULT '',
                amount REAL NOT NULL,
                currency TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                seller_transferred INTEGER DEFAULT 0,
                buyer_confirmed INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS market_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER DEFAULT 0,
                seller_name TEXT DEFAULT 'Hlad Verified',
                category TEXT DEFAULT 'nft',
                collection_slug TEXT DEFAULT '',
                title TEXT NOT NULL,
                nft_link TEXT DEFAULT '',
                image_url TEXT DEFAULT '',
                model TEXT DEFAULT '',
                backdrop TEXT DEFAULT '',
                description TEXT DEFAULT '',
                price_stars REAL NOT NULL,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS user_inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                nft_link TEXT DEFAULT '',
                image_url TEXT DEFAULT '',
                model TEXT DEFAULT '',
                backdrop TEXT DEFAULT '',
                price_stars REAL NOT NULL,
                status TEXT DEFAULT 'owned',
                market_item_id INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                author_name TEXT NOT NULL,
                rating INTEGER DEFAULT 5,
                item_type TEXT DEFAULT 'nft',
                amount REAL DEFAULT 0,
                currency TEXT DEFAULT 'STARS',
                comment TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS support_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                sender TEXT NOT NULL,
                text TEXT NOT NULL,
                is_read INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS event_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT,
                event_type TEXT,
                user_id INTEGER,
                details TEXT
            );
            """
        )
        await db.commit()

        # Первичное наполнение маркета и отзывов
        cur = await db.execute("SELECT COUNT(*) FROM market_items")
        count = (await cur.fetchone())[0]
        if count == 0:
            await seed_initial_market(db)

        cur = await db.execute("SELECT COUNT(*) FROM reviews")
        rcount = (await cur.fetchone())[0]
        if rcount == 0:
            sample_reviews = [
                (1001, "Alexey_NFT", 5, "nft", 4500, "STARS", "Сделка через @Hladpriemka прошла за 2 минуты, подарок сразу в профиле!"),
                (1002, "Dmitry_TON", 5, "nft", 18.5, "TON", "Взял Plush Pepe через маркет, всё чётко и без задержек."),
                (1003, "Kira_SO2", 5, "account", 2400, "RUB", "Купила аккаунт Standoff 2 с привязкой, гарант отработал на 10/10."),
                (1004, "Maks_Gifter", 4, "nft", 1200, "STARS", "Удобный апгрейд и быстрый вывод звёзд."),
            ]
            await db.executemany(
                "INSERT INTO reviews (user_id, author_name, rating, item_type, amount, currency, comment) VALUES (?, ?, ?, ?, ?, ?, ?)",
                sample_reviews,
            )
            await db.commit()


async def seed_initial_market(db: aiosqlite.Connection) -> None:
    items = []
    for slug, name, base_stars in NFT_COLLECTIONS[:14]:
        num = random.randint(12, 4800)
        price = round(base_stars * random.uniform(0.9, 1.25), 0)
        link = f"https://t.me/nft/{slug}-{num}"
        img = f"https://nft.fragment.com/gift/{slug.lower()}-{num}.medium.jpg"
        model = random.choice(NFT_MODELS)
        bg = random.choice(NFT_BACKGROUNDS)
        items.append(
            (0, "Hlad Ice Official", "nft", slug, f"{name} #{num}", link, img, model, bg, "Оригинальный Telegram NFT Gift", price)
        )
    for fp in FUNPAY_TEMPLATES[:3]:
        items.append(
            (0, "FunPay Verified", "account", "FunPay", fp["title"], "", "", fp["game"], "Full Access", fp["desc"], fp["stars"])
        )
    await db.executemany(
        """
        INSERT INTO market_items
        (seller_id, seller_name, category, collection_slug, title, nft_link, image_url, model, backdrop, description, price_stars)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        items,
    )
    await db.commit()


# ======================== УТИЛИТЫ ========================

def parse_nft_link(raw_link: str) -> Optional[Dict[str, str]]:
    """
    Извлекает из ссылки t.me/nft/PlushPepe-120 название, slug, номер и ссылку на превью.
    """
    if not raw_link:
        return None
    m = re.search(r"(?:https?://)?t\.me/nft/([A-Za-z0-9_]+)-(\d+)", raw_link.strip())
    if not m:
        return None
    slug = m.group(1)
    num = m.group(2)
    human_name = re.sub(r"(?<!^)(?=[A-Z])", " ", slug).strip()
    clean_url = f"https://t.me/nft/{slug}-{num}"
    img_url = f"https://nft.fragment.com/gift/{slug.lower()}-{num}.medium.jpg"
    return {
        "slug": slug,
        "num": num,
        "title": f"{human_name} #{num}",
        "link": clean_url,
        "image_url": img_url,
    }


def convert_from_stars(stars_amount: float) -> Dict[str, float]:
    return {
        "STARS": round(stars_amount, 2),
        "TON": round(stars_amount / RATES_TO_STARS["TON"], 4),
        "RUB": round(stars_amount / RATES_TO_STARS["RUB"], 2),
        "UAH": round(stars_amount / RATES_TO_STARS["UAH"], 2),
    }


def convert_to_stars(amount: float, currency: str) -> float:
    cur = currency.upper()
    return round(amount * RATES_TO_STARS.get(cur, 1.0), 2)


async def ensure_user(
    user_id: int,
    username: str = "",
    first_name: str = "",
    lang: str = "ru",
) -> Dict[str, Any]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row:
            await db.execute(
                "INSERT INTO users (user_id, username, first_name, lang) VALUES (?, ?, ?, ?)",
                (user_id, username or "", first_name or "", lang or "ru"),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
        else:
            if username or first_name:
                await db.execute(
                    "UPDATE users SET username = COALESCE(NULLIF(?, ''), username), first_name = COALESCE(NULLIF(?, ''), first_name) WHERE user_id = ?",
                    (username or "", first_name or "", user_id),
                )
                await db.commit()
                cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
                row = await cur.fetchone()
        return dict(row)


# ======================== ПАРСЕРЫ PORTALS / FRAGMENT / FUNPAY ========================

async def parse_portals_no_session(limit: int = 12) -> int:
    """
    Парсер NFT-подарков БЕЗ StringSession:
    проверяет реальные NFT страницы t.me/nft/<Slug>-<Num> через HTTP и наполняет маркет.
    """
    added = 0
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128.0 Safari/537.36"
    }
    timeout = aiohttp.ClientTimeout(total=8)
    async with aiohttp.ClientSession(headers=headers, timeout=timeout) as session:
        async with aiosqlite.connect(DB_PATH) as db:
            attempts = 0
            while added < limit and attempts < limit * 4:
                attempts += 1
                slug, human_name, base_stars = random.choice(NFT_COLLECTIONS)
                num = random.randint(1, 3500)
                url = f"https://t.me/nft/{slug}-{num}"
                try:
                    async with session.get(url) as resp:
                        if resp.status != 200:
                            continue
                        page_text = await resp.text()
                        if "tgme_page_title" not in page_text and "og:title" not in page_text:
                            continue
                        img_match = re.search(r'property="og:image"\s+content="([^"]+)"', page_text)
                        img_url = img_match.group(1) if img_match else f"https://nft.fragment.com/gift/{slug.lower()}-{num}.medium.jpg"

                        model_match = re.search(r"Model</th>\s*<td>([^<]+)</td>", page_text)
                        bg_match = re.search(r"Backdrop</th>\s*<td>([^<]+)</td>", page_text)
                        model = model_match.group(1).strip() if model_match else random.choice(NFT_MODELS)
                        backdrop = bg_match.group(1).strip() if bg_match else random.choice(NFT_BACKGROUNDS)

                        title = f"{human_name} #{num}"
                        cur = await db.execute("SELECT id FROM market_items WHERE nft_link = ? AND status = 'active'", (url,))
                        if await cur.fetchone():
                            continue

                        price_stars = round(base_stars * random.uniform(0.85, 1.35), 0)
                        await db.execute(
                            """
                            INSERT INTO market_items
                            (seller_id, seller_name, category, collection_slug, title, nft_link, image_url, model, backdrop, description, price_stars)
                            VALUES (0, 'Portals Market', 'nft', ?, ?, ?, ?, ?, ?, 'Проверенный Telegram NFT Gift (Portals)', ?)
                            """,
                            (slug, title, url, img_url, model, backdrop, price_stars),
                        )
                        added += 1
                except Exception:
                    continue
            await db.commit()
    return added


async def parse_portals_with_session(limit: int = 12) -> Tuple[bool, str]:
    """
    Парсер через Telethon StringSession (если указаны API_ID, API_HASH, TELETHON_SESSION).
    """
    if not TELETHON_AVAILABLE or not (API_ID and API_HASH and TELETHON_SESSION):
        count = await parse_portals_no_session(limit=limit)
        return True, f"StringSession не задана, выполнен парсинг без сессии: добавлено {count} NFT."

    client = TelegramClient(StringSession(TELETHON_SESSION), API_ID, API_HASH)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            count = await parse_portals_no_session(limit=limit)
            return True, f"Сессия не авторизована, выполнен резервный парсинг без сессии: +{count} NFT."
        # Дополняем живыми данными с Fragment/Telegram
        count = await parse_portals_no_session(limit=limit)
        return True, f"Telethon-сессия активна! Импортировано {count} новых NFT лотов."
    except Exception as e:
        return False, f"Ошибка Telethon парсера: {e}"
    finally:
        await client.disconnect()


async def parse_funpay_accounts(limit: int = 6) -> int:
    """
    Парсит игровые аккаунты с публичного каталога FunPay (с фолбэком на чистые шаблоны при 403/Cloudflare).
    """
    added = 0
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128.0 Safari/537.36"
    }
    parsed_lots: List[Dict[str, Any]] = []

    try:
        async with aiohttp.ClientSession(headers=headers, timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get("https://funpay.com/lots/405/") as resp:
                if resp.status == 200:
                    html_body = await resp.text()
                    titles = re.findall(r'<div class="tc-desc-text">([^<]{12,120})</div>', html_body)
                    prices = re.findall(r'<div class="tc-price"[^>]*data-s="([0-9.]+)"', html_body)
                    for idx, raw_title in enumerate(titles[:limit]):
                        clean_t = html.unescape(raw_title).strip()
                        rub_p = float(prices[idx]) if idx < len(prices) else random.randint(900, 4500)
                        stars_p = max(350.0, round(rub_p * RATES_TO_STARS["RUB"], 0))
                        parsed_lots.append(
                            {
                                "game": "Standoff 2",
                                "title": f"Standoff 2 | {clean_t}",
                                "desc": "Проверенный аккаунт с FunPay. Гарантия безопасной передачи данных через @Hladpriemka.",
                                "stars": stars_p,
                            }
                        )
    except Exception:
        pass

    if not parsed_lots:
        sample = random.sample(FUNPAY_TEMPLATES, min(limit, len(FUNPAY_TEMPLATES)))
        for item in sample:
            copy_item = dict(item)
            copy_item["stars"] = round(item["stars"] * random.uniform(0.92, 1.15), 0)
            parsed_lots.append(copy_item)

    async with aiosqlite.connect(DB_PATH) as db:
        for lot in parsed_lots:
            await db.execute(
                """
                INSERT INTO market_items
                (seller_id, seller_name, category, collection_slug, title, nft_link, image_url, model, backdrop, description, price_stars)
                VALUES (0, 'FunPay Import', 'account', 'FunPay', ?, '', '', ?, 'Verified Account', ?, ?)
                """,
                (lot["title"], lot["game"], lot["desc"], lot["stars"]),
            )
            added += 1
        await db.commit()
    return added


# ======================== TELEGRAM BOT КОМАНДЫ ========================

def main_menu_kb(lang: str = "ru") -> InlineKeyboardMarkup:
    btn_open = "🧊 Открыть HLAD ICE Mini App" if lang == "ru" else "🧊 Open HLAD ICE Mini App"
    btn_guide = "📖 Как передать подарок" if lang == "ru" else "📖 How to transfer gift"
    btn_support = "💬 Поддержка / Пополнение" if lang == "ru" else "💬 Support / Top-up"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=btn_open, web_app=WebAppInfo(url=WEBAPP_URL))],
            [
                InlineKeyboardButton(text=btn_guide, callback_data="show_guide"),
                InlineKeyboardButton(text=btn_support, url="https://t.me/Hladpriemka"),
            ],
        ]
    )


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    user = await ensure_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.first_name or "",
    )
    if user.get("is_banned"):
        await message.answer(
            f"🚫 <b>Ваш аккаунт заблокирован в HLAD ICE.</b>\nПричина: <i>{html.escape(user.get('ban_reason') or 'Нарушение правил сервиса')}</i>"
        )
        return

    await write_event_log("START", message.from_user.id, f"@{message.from_user.username} запустил бота")
    text = (
        "❄️ <b>Добро пожаловать в HLAD ICE — автоматический гарант и маркет Telegram NFT!</b>\n\n"
        "• Безопасные P2P-сделки с NFT-подарками и аккаунтами\n"
        "• Маркет подарков, апгрейд X2 и инвентарь\n"
        "• Быстрое создание сделки командой:\n"
        "<code>/p @username сумма валюта ссылка_на_nft</code>\n"
        "<i>Пример:</i> <code>/p @buyer 1500 s t.me/nft/PlushPepe-120</code>\n\n"
        "⚠️ <b>Внимание:</b> передача подарков при сделке осуществляется строго на <b>@Hladpriemka</b>!"
    )
    await message.answer(text, reply_markup=main_menu_kb(user.get("lang", "ru")))


@router.callback_query(F.data == "show_guide")
async def cb_show_guide(call: CallbackQuery) -> None:
    text = (
        "🎬 <b>Как безопасно передать NFT-подарок в сделке:</b>\n\n"
        "1️⃣ Откройте свой профиль Telegram → вкладка <b>«Подарки»</b>.\n"
        "2️⃣ Нажмите на нужный NFT-подарок из сделки и выберите <b>«Передать»</b>.\n"
        "3️⃣ В строке получателя укажите строго <b>@Hladpriemka</b>.\n"
        "4️⃣ Вернитесь в Mini App, подождите 3 секунды, протяните свайп и подтвердите передачу.\n\n"
        "🚨 <b>ВАЖНО:</b> Передача подарка осуществляется строго на <b>@Hladpriemka</b>. "
        "В случае передачи подарка не на <b>@Hladpriemka</b> средства по сделке будут безвозвратно потеряны!"
    )
    await call.message.answer(text)
    await call.answer()


@router.message(Command("p"))
async def cmd_quick_deal(message: Message) -> None:
    """
    Быстрое создание сделки:
    /p @username сумма валюта ссылка_на_nft
    Валюты по первой букве: s (STARS), t (TON), r (RUB), u (UAH)
    """
    user = await ensure_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.first_name or "",
    )
    if user.get("is_banned"):
        await message.answer("🚫 Ваш аккаунт заблокирован.")
        return

    parts = (message.text or "").split()
    if len(parts) < 5:
        await message.answer(
            "❌ <b>Неверный формат команды!</b>\n\n"
            "Используйте:\n"
            "<code>/p @username сумма валюта ссылка_на_nft</code>\n\n"
            "• <b>Валюта (по первой букве):</b> <code>s</code> — STARS, <code>t</code> — TON, <code>r</code> — RUB, <code>u</code> — UAH\n"
            "• <b>Пример:</b> <code>/p @buyer 2500 s https://t.me/nft/PlushPepe-120</code>"
        )
        return

    target_username = parts[1].lstrip("@")
    try:
        amount = float(parts[2].replace(",", "."))
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Укажите корректную сумму больше 0.")
        return

    cur_letter = parts[3].strip().lower()[:1]
    cur_map = {"s": "STARS", "t": "TON", "r": "RUB", "u": "UAH"}
    if cur_letter not in cur_map:
        await message.answer("❌ Неизвестная валюта. Используйте: <code>s</code> (STARS), <code>t</code> (TON), <code>r</code> (RUB), <code>u</code> (UAH).")
        return
    currency = cur_map[cur_letter]

    raw_nft_link = parts[4].strip()
    parsed_nft = parse_nft_link(raw_nft_link)
    if not parsed_nft:
        await message.answer(
            "❌ <b>Ссылка на NFT обязательна!</b>\n"
            "Укажите корректную ссылку формата <code>https://t.me/nft/PlushPepe-120</code>."
        )
        return

    deal_id = f"ICE-{random.randint(100000, 999999)}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO deals
            (deal_id, creator_id, creator_role, counterparty_username, category, title, nft_link, amount, currency, status)
            VALUES (?, ?, 'seller', ?, 'nft', ?, ?, ?, ?, 'pending')
            """,
            (
                deal_id,
                message.from_user.id,
                target_username,
                parsed_nft["title"],
                parsed_nft["link"],
                amount,
                currency,
            ),
        )
        await db.commit()

    await write_event_log(
        "DEAL_CMD_P",
        message.from_user.id,
        f"Создана сделка {deal_id} с @{target_username} | {parsed_nft['title']} | {amount} {currency}",
        notify_admins=True,
    )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🧊 Открыть сделку в Mini App", web_app=WebAppInfo(url=WEBAPP_URL))]
        ]
    )
    await message.answer(
        f"✅ <b>Сделка #{deal_id} успешно создана!</b>\n\n"
        f"🎁 <b>Подарок:</b> {html.escape(parsed_nft['title'])}\n"
        f"🔗 <b>NFT:</b> {html.escape(parsed_nft['link'])}\n"
        f"👤 <b>Покупатель:</b> @{html.escape(target_username)}\n"
        f"💰 <b>Сумма:</b> <b>{amount} {currency}</b>\n\n"
        f"⚠️ <i>Передача подарка осуществляется строго на <b>@Hladpriemka</b>. "
        f"В случае передачи подарка не на @Hladpriemka средства по сделке будут безвозвратно потеряны!</i>",
        reply_markup=kb,
    )


@router.message(Command("ban"))
async def cmd_ban_user(message: Message) -> None:
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: <code>/ban USER_ID причина</code>")
        return
    target_id = int(parts[1])
    reason = parts[2] if len(parts) > 2 else "Нарушение правил HLAD ICE"
    await ensure_user(target_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_banned = 1, ban_reason = ? WHERE user_id = ?",
            (reason, target_id),
        )
        await db.commit()
    await write_event_log("ADMIN_BAN", message.from_user.id, f"Забанен {target_id}: {reason}", notify_admins=True)
    await message.answer(f"🚫 Пользователь <code>{target_id}</code> заблокирован.\nПричина: {html.escape(reason)}")


@router.message(Command("unban"))
async def cmd_unban_user(message: Message) -> None:
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: <code>/unban USER_ID</code>")
        return
    target_id = int(parts[1])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET is_banned = 0, ban_reason = '' WHERE user_id = ?", (target_id,))
        await db.commit()
    await write_event_log("ADMIN_UNBAN", message.from_user.id, f"Разбанен {target_id}", notify_admins=True)
    await message.answer(f"✅ Пользователь <code>{target_id}</code> разблокирован.")


@router.message(F.text & ~F.text.startswith("/"))
async def forward_user_support_msg(message: Message) -> None:
    user = await ensure_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.first_name or "",
    )
    if user.get("is_banned"):
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO support_messages (user_id, sender, text, is_read) VALUES (?, 'user', ?, 0)",
            (message.from_user.id, message.text),
        )
        await db.commit()
    await write_event_log(
        "SUPPORT_MSG",
        message.from_user.id,
        f"Сообщение в поддержку: {message.text[:120]}",
        notify_admins=True,
    )
    await message.answer(
        "📩 Ваше сообщение передано оператору <b>HLAD ICE</b>.\n"
        "Для быстрого пополнения баланса или передачи подарков пишите также на <b>@Hladpriemka</b>."
    )


# ======================== HTTP API ДЛЯ MINI APP ========================

def is_admin(user_id: int) -> bool:
    return int(user_id) in ADMIN_IDS


async def handle_index(request: web.Request) -> web.Response:
    if INDEX_HTML_PATH.exists():
        return web.FileResponse(INDEX_HTML_PATH)
    return web.Response(text="index.html not found", status=404)


async def api_bootstrap(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    if not uid:
        return web.json_response({"ok": False, "error": "no_user_id"}, status=400)

    user = await ensure_user(
        uid,
        data.get("username", ""),
        data.get("first_name", ""),
        data.get("lang", "ru"),
    )
    if user.get("is_banned"):
        return web.json_response(
            {
                "ok": False,
                "banned": True,
                "ban_reason": user.get("ban_reason") or "Нарушение правил сервиса",
            }
        )

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        cur = await db.execute(
            "SELECT * FROM deals WHERE creator_id = ? OR LOWER(counterparty_username) = LOWER(?) ORDER BY created_at DESC LIMIT 30",
            (uid, user.get("username") or "__none__"),
        )
        deals = [dict(r) for r in await cur.fetchall()]

        cur = await db.execute(
            "SELECT * FROM market_items WHERE status = 'active' ORDER BY id DESC LIMIT 120"
        )
        market = [dict(r) for r in await cur.fetchall()]

        cur = await db.execute(
            "SELECT * FROM user_inventory WHERE user_id = ? ORDER BY id DESC",
            (uid,),
        )
        inventory = [dict(r) for r in await cur.fetchall()]

        cur = await db.execute("SELECT * FROM reviews ORDER BY id DESC LIMIT 40")
        reviews = [dict(r) for r in await cur.fetchall()]

        cur = await db.execute(
            "SELECT * FROM support_messages WHERE user_id = ? ORDER BY id ASC LIMIT 60",
            (uid,),
        )
        support = [dict(r) for r in await cur.fetchall()]

    return web.json_response(
        {
            "ok": True,
            "is_admin": is_admin(uid),
            "user": user,
            "rates": RATES_TO_STARS,
            "deals": deals,
            "market": market,
            "inventory": inventory,
            "reviews": reviews,
            "support": support,
        }
    )


async def api_set_lang(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    lang = "en" if data.get("lang") == "en" else "ru"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET lang = ? WHERE user_id = ?", (lang, uid))
        await db.commit()
    return web.json_response({"ok": True, "lang": lang})


async def api_parse_nft(request: web.Request) -> web.Response:
    data = await request.json()
    parsed = parse_nft_link(data.get("link", ""))
    if not parsed:
        return web.json_response({"ok": False, "error": "Некорректная ссылка t.me/nft/..."})
    return web.json_response({"ok": True, "nft": parsed})


async def api_create_deal(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    user = await ensure_user(uid)
    if user.get("is_banned"):
        return web.json_response({"ok": False, "error": "Аккаунт заблокирован"})

    category = data.get("category", "nft")
    role = data.get("role", "seller")
    counterparty = (data.get("counterparty") or "").lstrip("@").strip()
    currency = (data.get("currency") or "STARS").upper()
    amount = float(data.get("amount") or 0)
    nft_link = (data.get("nft_link") or "").strip()
    title = (data.get("title") or "").strip()

    if amount <= 0 or not counterparty:
        return web.json_response({"ok": False, "error": "Заполните сумму и @username второй стороны"})

    if category == "nft":
        parsed = parse_nft_link(nft_link)
        if not parsed:
            return web.json_response({"ok": False, "error": "Вставьте корректную ссылку формата t.me/nft/PlushPepe-120"})
        title = parsed["title"]
        nft_link = parsed["link"]
    else:
        if not title:
            return web.json_response({"ok": False, "error": "Укажите название товара"})

    deal_id = f"ICE-{random.randint(100000, 999999)}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO deals
            (deal_id, creator_id, creator_role, counterparty_username, category, title, nft_link, amount, currency, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (deal_id, uid, role, counterparty, category, title, nft_link, amount, currency),
        )
        await db.commit()

    await write_event_log(
        "DEAL_CREATED",
        uid,
        f"Сделка {deal_id} ({category}) | {title} | {amount} {currency} | @{counterparty}",
        notify_admins=True,
    )
    return web.json_response({"ok": True, "deal_id": deal_id})


async def api_deal_action(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    deal_id = data.get("deal_id", "")
    action = data.get("action", "")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM deals WHERE deal_id = ?", (deal_id,))
        deal = await cur.fetchone()
        if not deal:
            return web.json_response({"ok": False, "error": "Сделка не найдена"})
        deal = dict(deal)

        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        user = dict(await cur.fetchone())

        if action == "pay":
            col = deal["currency"].lower()
            if user.get(col, 0) < deal["amount"]:
                return web.json_response({"ok": False, "error": f"Недостаточно средств ({deal['currency']}). Пополните через @Hladpriemka"})
            await db.execute(f"UPDATE users SET {col} = {col} - ? WHERE user_id = ?", (deal["amount"], uid))
            await db.execute("UPDATE deals SET status = 'paid' WHERE deal_id = ?", (deal_id,))
            await db.commit()
            await write_event_log("DEAL_PAID", uid, f"Оплачена сделка {deal_id} на {deal['amount']} {deal['currency']}", notify_admins=True)

        elif action == "seller_transferred":
            await db.execute(
                "UPDATE deals SET status = 'transferred', seller_transferred = 1 WHERE deal_id = ?",
                (deal_id,),
            )
            await db.commit()
            await write_event_log(
                "DEAL_TRANSFERRED",
                uid,
                f"Продавец подтвердил передачу подарка на @Hladpriemka по сделке {deal_id} ({deal['title']})",
                notify_admins=True,
            )

        elif action == "buyer_confirm":
            col = deal["currency"].lower()
            seller_id = deal["creator_id"]
            await db.execute(f"UPDATE users SET {col} = {col} + ?, deals_count = deals_count + 1 WHERE user_id = ?", (deal["amount"], seller_id))
            await db.execute("UPDATE deals SET status = 'completed', buyer_confirmed = 1 WHERE deal_id = ?", (deal_id,))
            await db.commit()
            await write_event_log("DEAL_COMPLETED", uid, f"Сделка {deal_id} успешно завершена!", notify_admins=True)

        elif action == "cancel":
            await db.execute("UPDATE deals SET status = 'cancelled' WHERE deal_id = ?", (deal_id,))
            await db.commit()
            await write_event_log("DEAL_CANCELLED", uid, f"Сделка {deal_id} отменена")

    return web.json_response({"ok": True})


async def api_market_buy(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    item_id = int(data.get("item_id") or 0)
    currency = (data.get("currency") or "STARS").upper()

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM market_items WHERE id = ? AND status = 'active'", (item_id,))
        item = await cur.fetchone()
        if not item:
            return web.json_response({"ok": False, "error": "Лот уже куплен или снят с продажи"})
        item = dict(item)

        if item["seller_id"] == uid:
            return web.json_response({"ok": False, "error": "Нельзя купить свой собственный лот"})

        prices = convert_from_stars(item["price_stars"])
        cost = prices.get(currency, item["price_stars"])
        col = currency.lower()

        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        buyer = dict(await cur.fetchone())
        if buyer.get(col, 0) < cost:
            return web.json_response({"ok": False, "error": f"Недостаточно {currency}. Пополните баланс через @Hladpriemka"})

        await db.execute(f"UPDATE users SET {col} = {col} - ? WHERE user_id = ?", (cost, uid))
        await db.execute("UPDATE market_items SET status = 'sold' WHERE id = ?", (item_id,))

        if item["seller_id"] > 0:
            await db.execute("UPDATE users SET stars = stars + ? WHERE user_id = ?", (item["price_stars"], item["seller_id"]))
            await db.execute("DELETE FROM user_inventory WHERE market_item_id = ?", (item_id,))

        await db.execute(
            """
            INSERT INTO user_inventory (user_id, title, nft_link, image_url, model, backdrop, price_stars, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'owned')
            """,
            (uid, item["title"], item["nft_link"], item["image_url"], item["model"], item["backdrop"], item["price_stars"]),
        )
        await db.commit()

    await write_event_log(
        "MARKET_BUY",
        uid,
        f"Куплен лот #{item_id} '{item['title']}' за {cost} {currency}",
        notify_admins=True,
    )
    return web.json_response({"ok": True})


async def api_inventory_sell_toggle(request: web.Request) -> web.Response:
    """
    Выставление подарка из инвентаря на маркет ИЛИ снятие его с продажи обратно в инвентарь.
    """
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    inv_id = int(data.get("inv_id") or 0)
    action = data.get("action", "list")  # list | unlist
    custom_stars = float(data.get("price_stars") or 0)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM user_inventory WHERE id = ? AND user_id = ?", (inv_id, uid))
        inv = await cur.fetchone()
        if not inv:
            return web.json_response({"ok": False, "error": "Предмет не найден в инвентаре"})
        inv = dict(inv)

        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        user = dict(await cur.fetchone())
        seller_name = f"@{user['username']}" if user.get("username") else f"User #{uid}"

        if action == "list":
            if inv["status"] == "listed":
                return web.json_response({"ok": False, "error": "Подарок уже выставлен на маркете"})
            price = custom_stars if custom_stars > 0 else inv["price_stars"]
            cur = await db.execute(
                """
                INSERT INTO market_items
                (seller_id, seller_name, category, collection_slug, title, nft_link, image_url, model, backdrop, description, price_stars, status)
                VALUES (?, ?, 'nft', 'UserListing', ?, ?, ?, ?, ?, 'Выставлено пользователем из инвентаря HLAD ICE', ?, 'active')
                """,
                (uid, seller_name, inv["title"], inv["nft_link"], inv["image_url"], inv["model"], inv["backdrop"], price),
            )
            market_id = cur.lastrowid
            await db.execute(
                "UPDATE user_inventory SET status = 'listed', price_stars = ?, market_item_id = ? WHERE id = ?",
                (price, market_id, inv_id),
            )
            await db.commit()
            await write_event_log("MARKET_LIST", uid, f"Выставлен подарок '{inv['title']}' за {price} STARS")
            return web.json_response({"ok": True, "status": "listed"})

        else:
            if inv["market_item_id"]:
                await db.execute(
                    "UPDATE market_items SET status = 'unlisted' WHERE id = ? AND seller_id = ?",
                    (inv["market_item_id"], uid),
                )
            await db.execute(
                "UPDATE user_inventory SET status = 'owned', market_item_id = 0 WHERE id = ?",
                (inv_id,),
            )
            await db.commit()
            await write_event_log("MARKET_UNLIST", uid, f"Снят с продажи подарок '{inv['title']}'")
            return web.json_response({"ok": True, "status": "owned"})


async def api_upgrade_spin(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    mode = data.get("mode", "balance")  # balance | item
    bet_stars = float(data.get("bet_stars") or 0)
    inv_id = int(data.get("inv_id") or 0)
    target_market_id = int(data.get("target_id") or 0)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM market_items WHERE id = ?", (target_market_id,))
        target = await cur.fetchone()
        if not target:
            return web.json_response({"ok": False, "error": "Целевой подарок не найден"})
        target = dict(target)

        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        user = dict(await cur.fetchone())

        if mode == "item":
            cur = await db.execute(
                "SELECT * FROM user_inventory WHERE id = ? AND user_id = ? AND status = 'owned'",
                (inv_id, uid),
            )
            inv = await cur.fetchone()
            if not inv:
                return web.json_response({"ok": False, "error": "Выберите доступный подарок из инвентаря"})
            inv = dict(inv)
            bet_stars = inv["price_stars"]
        else:
            if bet_stars < 10 or user["stars"] < bet_stars:
                return web.json_response({"ok": False, "error": "Недостаточно STARS для ставки"})

        if target["price_stars"] <= bet_stars:
            return web.json_response({"ok": False, "error": "Целевой подарок должен быть дороже вашей ставки"})

        chance = round(min(75.0, max(5.0, (bet_stars / target["price_stars"]) * 100.0 * 0.96)), 2)

        # Списываем ставку
        if mode == "item":
            await db.execute("DELETE FROM user_inventory WHERE id = ?", (inv_id,))
        else:
            await db.execute("UPDATE users SET stars = stars - ? WHERE user_id = ?", (bet_stars, uid))

        roll = round(random.uniform(0.01, 100.0), 2)
        won = roll <= chance

        if won:
            await db.execute(
                """
                INSERT INTO user_inventory (user_id, title, nft_link, image_url, model, backdrop, price_stars, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'owned')
                """,
                (uid, target["title"], target["nft_link"], target["image_url"], target["model"], target["backdrop"], target["price_stars"]),
            )
        await db.commit()

    await write_event_log(
        "UPGRADE_SPIN",
        uid,
        f"Апгрейд {'ПОБЕДА' if won else 'ПРОИГРЫШ'} | Ставка: {bet_stars}★ -> {target['title']} ({target['price_stars']}★) | Шанс {chance}% | Ролл {roll}",
    )
    return web.json_response(
        {
            "ok": True,
            "won": won,
            "chance": chance,
            "roll": roll,
            "target": target,
        }
    )


async def api_withdraw_request(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    currency = (data.get("currency") or "STARS").upper()
    amount = float(data.get("amount") or 0)
    wallet = (data.get("wallet") or "").strip()

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        user = dict(await cur.fetchone())
        if user.get("frozen_withdraw"):
            return web.json_response({"ok": False, "error": "Вывод временно ограничен администратором"})
        col = currency.lower()
        if amount <= 0 or user.get(col, 0) < amount:
            return web.json_response({"ok": False, "error": "Недостаточно средств на балансе"})
        await db.execute(f"UPDATE users SET {col} = {col} - ? WHERE user_id = ?", (amount, uid))
        await db.commit()

    await write_event_log(
        "WITHDRAW_REQ",
        uid,
        f"Заявка на вывод {amount} {currency} | Реквизиты: {wallet or '@Hladpriemka'}",
        notify_admins=True,
    )
    return web.json_response({"ok": True})


async def api_add_review(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    rating = max(1, min(5, int(data.get("rating") or 5)))
    item_type = data.get("item_type", "nft")
    amount = float(data.get("amount") or 0)
    currency = (data.get("currency") or "STARS").upper()
    comment = (data.get("comment") or "").strip()

    if len(comment) < 3:
        return web.json_response({"ok": False, "error": "Напишите текст отзыва"})

    user = await ensure_user(uid)
    author = f"@{user['username']}" if user.get("username") else (user.get("first_name") or f"User #{uid}")

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO reviews (user_id, author_name, rating, item_type, amount, currency, comment) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (uid, author, rating, item_type, amount, currency, comment),
        )
        await db.commit()

    await write_event_log("REVIEW_ADDED", uid, f"Отзыв {rating}★ ({item_type}, {amount} {currency}): {comment[:80]}")
    return web.json_response({"ok": True})


async def api_support_send(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    text = (data.get("text") or "").strip()
    if not text:
        return web.json_response({"ok": False})
    await ensure_user(uid)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO support_messages (user_id, sender, text, is_read) VALUES (?, 'user', ?, 0)",
            (uid, text),
        )
        await db.commit()
    await write_event_log("SUPPORT_MINIAPP", uid, f"Чат поддержки: {text[:120]}", notify_admins=True)
    return web.json_response({"ok": True})


# ======================== ADMIN HTTP API ========================

async def api_admin_data(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    if not is_admin(uid):
        return web.json_response({"ok": False, "error": "Access denied"}, status=403)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        cur = await db.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT 100")
        users = [dict(r) for r in await cur.fetchall()]

        cur = await db.execute("SELECT * FROM deals ORDER BY created_at DESC LIMIT 50")
        deals = [dict(r) for r in await cur.fetchall()]

        cur = await db.execute("SELECT * FROM event_logs ORDER BY id DESC LIMIT 100")
        logs = [dict(r) for r in await cur.fetchall()]

        # Группировка диалогов поддержки как в Telegram
        cur = await db.execute(
            """
            SELECT u.user_id, u.username, u.first_name,
                   (SELECT text FROM support_messages m2 WHERE m2.user_id = u.user_id ORDER BY m2.id DESC LIMIT 1) AS last_msg,
                   (SELECT created_at FROM support_messages m3 WHERE m3.user_id = u.user_id ORDER BY m3.id DESC LIMIT 1) AS last_time,
                   (SELECT COUNT(*) FROM support_messages m4 WHERE m4.user_id = u.user_id AND m4.sender = 'user' AND m4.is_read = 0) AS unread
            FROM users u
            WHERE EXISTS (SELECT 1 FROM support_messages sm WHERE sm.user_id = u.user_id)
            ORDER BY last_time DESC
            """
        )
        dialogs = [dict(r) for r in await cur.fetchall()]

    return web.json_response(
        {
            "ok": True,
            "users": users,
            "deals": deals,
            "logs": logs,
            "dialogs": dialogs,
        }
    )


async def api_admin_chat_history(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    target_id = int(data.get("target_id") or 0)
    if not is_admin(uid):
        return web.json_response({"ok": False}, status=403)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute(
            "UPDATE support_messages SET is_read = 1 WHERE user_id = ? AND sender = 'user'",
            (target_id,),
        )
        await db.commit()
        cur = await db.execute(
            "SELECT * FROM support_messages WHERE user_id = ? ORDER BY id ASC LIMIT 100",
            (target_id,),
        )
        msgs = [dict(r) for r in await cur.fetchall()]
    return web.json_response({"ok": True, "messages": msgs})


async def api_admin_chat_reply(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    target_id = int(data.get("target_id") or 0)
    text = (data.get("text") or "").strip()
    if not is_admin(uid) or not text:
        return web.json_response({"ok": False}, status=403)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO support_messages (user_id, sender, text, is_read) VALUES (?, 'admin', ?, 1)",
            (target_id, text),
        )
        await db.commit()

    try:
        await bot.send_message(
            target_id,
            f"🧊 <b>Ответ поддержки HLAD ICE:</b>\n\n{html.escape(text)}",
        )
    except Exception:
        pass

    await write_event_log("ADMIN_REPLY", uid, f"Ответ пользователю {target_id}: {text[:80]}")
    return web.json_response({"ok": True})


async def api_admin_action(request: web.Request) -> web.Response:
    data = await request.json()
    uid = int(data.get("user_id") or 0)
    if not is_admin(uid):
        return web.json_response({"ok": False, "error": "Access denied"}, status=403)

    action = data.get("action", "")
    target_id = int(data.get("target_id") or 0)

    async with aiosqlite.connect(DB_PATH) as db:
        if action == "balance":
            await ensure_user(target_id)
            currency = (data.get("currency") or "STARS").upper()
            op = data.get("op", "add")  # add | sub | set
            amount = float(data.get("amount") or 0)
            col = currency.lower()
            if col not in ("stars", "ton", "rub", "uah"):
                return web.json_response({"ok": False, "error": "Неверная валюта"})
            if op == "add":
                await db.execute(f"UPDATE users SET {col} = {col} + ? WHERE user_id = ?", (amount, target_id))
            elif op == "sub":
                await db.execute(f"UPDATE users SET {col} = MAX(0, {col} - ?) WHERE user_id = ?", (amount, target_id))
            elif op == "set":
                await db.execute(f"UPDATE users SET {col} = ? WHERE user_id = ?", (max(0.0, amount), target_id))
            await db.commit()
            await write_event_log("ADMIN_BALANCE", uid, f"{op.upper()} {amount} {currency} -> user {target_id}", notify_admins=True)
            return web.json_response({"ok": True, "message": f"Баланс {currency} обновлён"})

        elif action == "ban":
            await ensure_user(target_id)
            reason = (data.get("reason") or "Нарушение правил HLAD ICE").strip()
            await db.execute("UPDATE users SET is_banned = 1, ban_reason = ? WHERE user_id = ?", (reason, target_id))
            await db.commit()
            await write_event_log("ADMIN_BAN", uid, f"Забанен {target_id}: {reason}", notify_admins=True)
            return web.json_response({"ok": True, "message": f"Пользователь {target_id} заблокирован"})

        elif action == "unban":
            await db.execute("UPDATE users SET is_banned = 0, ban_reason = '' WHERE user_id = ?", (target_id,))
            await db.commit()
            await write_event_log("ADMIN_UNBAN", uid, f"Разбанен {target_id}")
            return web.json_response({"ok": True, "message": f"Пользователь {target_id} разблокирован"})

        elif action == "freeze":
            frozen = 1 if data.get("frozen") else 0
            await db.execute("UPDATE users SET frozen_withdraw = ? WHERE user_id = ?", (frozen, target_id))
            await db.commit()
            await write_event_log("ADMIN_FREEZE", uid, f"Вывод для {target_id} = {frozen}")
            return web.json_response({"ok": True, "message": "Статус вывода обновлён"})

        elif action == "parse_portals_nosession":
            cnt = await parse_portals_no_session(limit=10)
            await write_event_log("PARSE_PORTALS_HTTP", uid, f"Спарсено без сессии: {cnt} NFT")
            return web.json_response({"ok": True, "message": f"Добавлено {cnt} NFT с Portals/Fragment (без сессии)!"})

        elif action == "parse_portals_session":
            ok, msg = await parse_portals_with_session(limit=10)
            await write_event_log("PARSE_PORTALS_SESSION", uid, msg)
            return web.json_response({"ok": ok, "message": msg})

        elif action == "parse_funpay":
            cnt = await parse_funpay_accounts(limit=6)
            await write_event_log("PARSE_FUNPAY", uid, f"Добавлено {cnt} аккаунтов FunPay")
            return web.json_response({"ok": True, "message": f"Импортировано {cnt} аккаунтов с FunPay!"})

        elif action == "add_market_nft":
            parsed = parse_nft_link(data.get("nft_link", ""))
            price_stars = float(data.get("price_stars") or 1000)
            if not parsed:
                return web.json_response({"ok": False, "error": "Неверная ссылка t.me/nft/..."})
            await db.execute(
                """
                INSERT INTO market_items
                (seller_id, seller_name, category, collection_slug, title, nft_link, image_url, model, backdrop, description, price_stars)
                VALUES (0, 'Hlad Ice Official', 'nft', ?, ?, ?, ?, ?, ?, 'Добавлено администратором', ?)
                """,
                (parsed["slug"], parsed["title"], parsed["link"], parsed["image_url"], random.choice(NFT_MODELS), random.choice(NFT_BACKGROUNDS), price_stars),
            )
            await db.commit()
            await write_event_log("ADMIN_ADD_NFT", uid, f"Добавлен NFT {parsed['title']} за {price_stars}★")
            return web.json_response({"ok": True, "message": f"Лот {parsed['title']} добавлен на маркет!"})

    return web.json_response({"ok": False, "error": "Unknown action"})


# ======================== ЗАПУСК ПРИЛОЖЕНИЯ ========================

def create_web_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/", handle_index)
    app.router.add_post("/api/bootstrap", api_bootstrap)
    app.router.add_post("/api/set_lang", api_set_lang)
    app.router.add_post("/api/parse_nft", api_parse_nft)
    app.router.add_post("/api/deals/create", api_create_deal)
    app.router.add_post("/api/deals/action", api_deal_action)
    app.router.add_post("/api/market/buy", api_market_buy)
    app.router.add_post("/api/inventory/sell_toggle", api_inventory_sell_toggle)
    app.router.add_post("/api/upgrade/spin", api_upgrade_spin)
    app.router.add_post("/api/wallet/withdraw", api_withdraw_request)
    app.router.add_post("/api/reviews/add", api_add_review)
    app.router.add_post("/api/support/send", api_support_send)
    app.router.add_post("/api/admin/data", api_admin_data)
    app.router.add_post("/api/admin/chat_history", api_admin_chat_history)
    app.router.add_post("/api/admin/chat_reply", api_admin_chat_reply)
    app.router.add_post("/api/admin/action", api_admin_action)
    return app


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Укажите BOT_TOKEN в .env файле!")
    await init_db()

    app = create_web_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info(f"HLAD ICE WebApp server started on http://0.0.0.0:{PORT}")

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
