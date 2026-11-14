import asyncio

from balethon import Client
from balethon.conditions import private, at_state
from balethon.objects import InlineKeyboard, InlineKeyboardButton

from config import TOKEN, WEBSITE_URL
from database import init_db, get_remaining_pages


bot = Client(TOKEN)

MAX_FILE_SIZE = 10 * 1024 * 1024

WAITING_FOR_IMAGE = "WAITING_FOR_IMAGE"
WAITING_FOR_PDF = "WAITING_FOR_PDF"


# Keyboards

def main_menu():
    return InlineKeyboard(
        [("🖼️ تبدیل عکس به متن", "upload_image")],
        [("📄 تبدیل PDF به متن", "upload_pdf")],
        [
            ("ℹ️ راهنما", "help"),
            InlineKeyboardButton(
                text="🌐 وب‌سایت",
                url=WEBSITE_URL
            )
        ]
    )


def back_button():
    return InlineKeyboard(
        [("🔙 بازگشت به منوی اصلی", "main_menu")]
    )


def website_menu():
    return InlineKeyboard(
        [
            InlineKeyboardButton(
                text="🌐 ورود به وب‌سایت BoxOCR",
                url=WEBSITE_URL
            )
        ]
    )


# Shared functions

def clear_user_state(user):
    try:
        user.del_state()
    except KeyError:
        pass

async def show_main_menu(message, user):
    clear_user_state(user)

    remaining = await get_remaining_pages(user.id)

    await message.reply(
        "سلام! 👋\n"
        "به ربات BoxOCR خوش اومدی.\n\n"
        "با این ربات می‌تونی متن موجود در تصاویر و فایل‌های PDF رو استخراج کنی.\n\n"
        "✨ بدون نیاز به ثبت‌نام\n"
        "🖼️ پشتیبانی از تصاویر\n"
        "📄 پشتیبانی از PDF\n"
        f"🎁 اعتبار رایگان باقی‌مانده: {remaining} صفحه\n\n"
        "برای شروع یکی از گزینه‌های زیر رو انتخاب کن.",
        reply_markup=main_menu()
    )


async def show_image_menu(message, user):
    remaining = await get_remaining_pages(user.id)

    if remaining <= 0:
        clear_user_state(user)

        await message.reply(
            "🎁 فرصت‌های رایگان شما به پایان رسیده!\n\n"
            "برای ادامه استفاده از خدمات به وب‌سایت ما مراجعه کن:",
            reply_markup=website_menu()
        )
        return

    user.set_state(WAITING_FOR_IMAGE)

    await message.reply(
        "🖼️ لطفاً تصویر موردنظرت رو ارسال کن.\n\n"
        "فرمت‌های مجاز: JPG و PNG\n"
        "حجم مجاز: حداکثر ۱۰ مگابایت\n"
        f"اعتبار باقی‌مانده: {remaining} صفحه",
        reply_markup=back_button()
    )


async def show_pdf_menu(message, user):
    remaining = await get_remaining_pages(user.id)

    if remaining <= 0:
        clear_user_state(user)

        await message.reply(
            "🎁 فرصت‌های رایگان شما به پایان رسیده!\n\n"
            "برای ادامه استفاده از خدمات به وب‌سایت ما مراجعه کن:",
            reply_markup=website_menu()
        )
        return

    user.set_state(WAITING_FOR_PDF)

    await message.reply(
        "📄 لطفاً فایل PDF موردنظرت رو ارسال کن.\n\n"
        "حجم مجاز: حداکثر ۱۰ مگابایت\n"
        f"اعتبار باقی‌مانده: {remaining} صفحه",
        reply_markup=back_button()
    )


async def show_help(message):
    await message.reply(
        "ℹ️ راهنمای استفاده از BoxOCR\n\n"
        "۱. نوع فایل موردنظرت رو انتخاب کن.\n"
        "۲. تصویر یا فایل PDF رو ارسال کن.\n"
        "۳. متن استخراج‌شده رو در بله دریافت کن.\n\n"
        "🎁 هر کاربر ۵ صفحه اعتبار رایگان داره.\n"
        "هر تصویر یک صفحه و هر صفحه PDF یک صفحه محاسبه می‌شه.\n\n"
        "حداکثر حجم فایل: ۱۰ مگابایت",
        reply_markup=back_button()
    )


# Commands

@bot.on_command(private, name="start")
async def start_handler(*, message):
    await show_main_menu(message, message.author)


@bot.on_command(private, name="image")
async def image_command_handler(*, message):
    await show_image_menu(message, message.author)


@bot.on_command(private, name="pdf")
async def pdf_command_handler(*, message):
    await show_pdf_menu(message, message.author)


@bot.on_command(private, name="help")
async def help_command_handler(*, message):
    clear_user_state(message.author)
    await show_help(message)


# Inline keyboard handlers

@bot.on_callback_query()
async def callback_handler(callback_query):
    data = callback_query.data

    try:
        await callback_query.answer(" ")
    except Exception:
        pass

    message = callback_query.message
    user = callback_query.author

    if data == "main_menu":
        await show_main_menu(message, user)

    elif data == "upload_image":
        await show_image_menu(message, user)

    elif data == "upload_pdf":
        await show_pdf_menu(message, user)

    elif data == "help":
        clear_user_state(user)
        await show_help(message)


# File helpers

def get_media_size(media):
    if isinstance(media, (list, tuple)):
        media = max(
            media,
            key=lambda item: getattr(item, "file_size", 0) or 0
        )

    return getattr(media, "file_size", 0) or 0


def get_photo(message):
    return getattr(message, "photo", None)


def get_document(message):
    return getattr(message, "document", None)


# Image handlers

@bot.on_message(at_state(WAITING_FOR_IMAGE))
async def receive_image_handler(message):
    photo = get_photo(message)
    document = get_document(message)

    # Image sent as a photo

    if photo:
        file_size = get_media_size(photo)

    # Image sent as a document

    elif document:
        if getattr(document, "mime_type", None) not in (
            "image/jpeg",
            "image/png"
        ):
            await message.reply(
                "❌ لطفاً فقط تصویر JPG یا PNG ارسال کن."
            )
            return

        file_size = get_media_size(document)

    else:
        await message.reply(
            "❌ لطفاً یک تصویر JPG یا PNG ارسال کن."
        )
        return

    if file_size > MAX_FILE_SIZE:
        await message.reply(
            "❌ حجم تصویر نباید بیشتر از ۱۰ مگابایت باشد."
        )
        return

    remaining = await get_remaining_pages(message.author.id)

    if remaining <= 0:
        await message.reply(
            f"🎁 اعتبار رایگان شما تمام شده است.\n{WEBSITE_URL}",
            reply_markup=website_menu()
        )
        message.author.del_state()
        return

    await message.reply(
        "✅ تصویر دریافت شد و بررسی اولیه آن موفق بود.\n\n"
        "⚠️ سرویس OCR هنوز به ربات متصل نشده است؛ "
        "بنابراین فعلاً متنی استخراج نمی‌شود و از سهمیه شما چیزی کم نشده است."
    )

    message.author.del_state()


# PDF handlers

@bot.on_message(at_state(WAITING_FOR_PDF))
async def receive_pdf_handler(message):
    document = get_document(message)

    if not document:
        await message.reply(
            "❌ لطفاً یک فایل PDF ارسال کن."
        )
        return

    if getattr(document, "mime_type", None) != "application/pdf":
        await message.reply(
            "❌ لطفاً فقط یک فایل PDF ارسال کن."
        )
        return

    file_size = get_media_size(document)

    if file_size > MAX_FILE_SIZE:
        await message.reply(
            "❌ حجم فایل نباید بیشتر از ۱۰ مگابایت باشد."
        )
        return

    remaining = await get_remaining_pages(message.author.id)

    if remaining <= 0:
        await message.reply(
            f"🎁 اعتبار رایگان شما تمام شده است.\n{WEBSITE_URL}",
            reply_markup=website_menu()
        )
        message.author.del_state()
        return

    await message.reply(
        "✅ فایل PDF دریافت شد و بررسی اولیه آن موفق بود.\n\n"
        "⚠️ سرویس OCR هنوز به ربات متصل نشده است؛ "
        "بنابراین فعلاً متنی استخراج نمی‌شود و از سهمیه شما چیزی کم نشده است."
    )

    message.author.del_state()


# Main

async def main():
    if not TOKEN or TOKEN == "YOUR_TOKEN":
        raise ValueError("توکن ربات را در config.py وارد کن.")

    await init_db()

    # Fix Balethon 1.1.0 Event Loop issue
    loop = asyncio.get_running_loop()

    bot.dispatcher.event_loop = loop
    bot.dispatcher.events_queue = asyncio.Queue()

    try:
        await bot.connect()

        print("BoxOCR Bale Bot is running...")

        await bot.start_polling()

    finally:
        await bot.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
