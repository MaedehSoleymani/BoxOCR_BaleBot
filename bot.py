import asyncio

from balethon import Client
from balethon.conditions import private, at_state
from balethon.objects import InlineKeyboard, InlineKeyboardButton

from config import (
    TOKEN,
    WEBSITE_URL,
    MAX_FILE_SIZE,
    MAX_PDF_PAGES
)

from database import (
    init_db,
    get_remaining_pages,
    consume_pages
)

from ocr import (
    get_pdf_page_count,
    download_bale_file,
    process_ocr,
    BoxOCRError
)


bot = Client(TOKEN)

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
        "حداکثر حجم فایل: ۱۰ مگابایت\n"
        f"حداکثر صفحات PDF: {MAX_PDF_PAGES}",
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

def get_photo(message):
    return getattr(message, "photo", None)


def get_document(message):
    return getattr(message, "document", None)


def get_best_photo(photo):
    if not photo:
        return None

    return max(
        photo,
        key=lambda item: (
            getattr(item, "file_size", None)
            or getattr(item, "size", 0)
            or 0
        )
    )


def get_media_size(media):
    return (
        getattr(media, "file_size", None)
        or getattr(media, "size", 0)
        or 0
    )


def get_file_id(media):
    return (
        getattr(media, "file_id", None)
        or getattr(media, "id", None)
    )


async def send_ocr_result(message, user, text, page_count):
    if not text or not text.strip():
        await message.reply(
            "⚠️ پردازش فایل انجام شد، اما متنی از آن استخراج نشد."
        )
        return

    # Deduct quota only after successful OCR
    consumed = await consume_pages(user.id, page_count)

    if not consumed:
        await message.reply(
            "⚠️ فایل پردازش شد، اما اعتبار رایگان شما در همین زمان "
            "توسط درخواست دیگری مصرف شده است.\n"
            "برای ادامه استفاده به وب‌سایت مراجعه کن."
        )
        return

    remaining = await get_remaining_pages(user.id)

    if len(text) <= 3500:
        await message.reply(
            "✅ متن با موفقیت استخراج شد:\n\n"
            f"{text}\n\n"
            f"🎁 اعتبار باقی‌مانده: {remaining} صفحه"
        )
    else:
        file_data = text.encode("utf-8")

        await bot.send_document(
            user.id,
            file_data,
            caption=(
                "✅ متن با موفقیت استخراج شد.\n"
                f"📄 تعداد صفحات پردازش‌شده: {page_count}\n"
                f"🎁 اعتبار باقی‌مانده: {remaining} صفحه"
            )
        )


async def handle_ocr_error(message, error):
    if error.status_code == 401:
        text = "❌ کلید اتصال OCR معتبر نیست. لطفاً با پشتیبانی تماس بگیر."

    elif error.status_code == 402:
        text = "❌ اعتبار پردازش سرویس BoxOCR کافی نیست. لطفاً با پشتیبانی تماس بگیر."

    elif error.status_code == 403:
        text = "❌ دسترسی سرویس OCR محدود شده است. لطفاً با پشتیبانی تماس بگیر."

    elif error.status_code == 429:
        text = "⏳ تعداد درخواست‌ها زیاد است. لطفاً کمی بعد دوباره تلاش کن."

    elif error.status_code and error.status_code >= 500:
        text = "❌ سرویس OCR موقتاً با مشکل مواجه شده است. بعداً دوباره تلاش کن."

    elif str(error) == "processing_timeout":
        text = "⏳ پردازش فایل بیش از حد طول کشید. لطفاً بعداً دوباره تلاش کن."

    elif str(error) == "network_error":
        text = "❌ ارتباط با سرویس OCR برقرار نشد. لطفاً دوباره تلاش کن."

    elif str(error) == "missing_api_key":
        text = "❌ تنظیمات اتصال OCR انجام نشده است. لطفاً با پشتیبانی تماس بگیر."

    else:
        text = "❌ در پردازش فایل مشکلی پیش آمد. لطفاً فایل دیگری امتحان کن."

    await message.reply(text)

    print(
        "OCR Error:",
        str(error),
        "Status:",
        error.status_code,
        "Code:",
        error.code
    )


# Image handler

@bot.on_message(at_state(WAITING_FOR_IMAGE))
async def receive_image_handler(message):
    user = message.author
    photo = get_photo(message)
    document = get_document(message)

    media = None
    filename = None
    mime_type = None

    if photo:
        media = get_best_photo(photo)
        filename = "image.jpg"
        mime_type = "image/jpeg"

    elif document:
        mime_type = getattr(document, "mime_type", None)

        if mime_type not in ("image/jpeg", "image/png"):
            await message.reply(
                "❌ لطفاً فقط تصویر JPG یا PNG ارسال کن."
            )
            return

        media = document
        filename = (
            getattr(document, "name", None)
            or "image"
        )

    else:
        await message.reply(
            "❌ لطفاً یک تصویر JPG یا PNG ارسال کن."
        )
        return

    file_size = get_media_size(media)

    if file_size > MAX_FILE_SIZE:
        await message.reply(
            "❌ حجم تصویر نباید بیشتر از ۱۰ مگابایت باشد."
        )
        return

    remaining = await get_remaining_pages(user.id)

    if remaining < 1:
        await message.reply(
            f"🎁 اعتبار رایگان شما تمام شده است.\n{WEBSITE_URL}",
            reply_markup=website_menu()
        )
        clear_user_state(user)
        return

    file_id = get_file_id(media)

    if not file_id:
        await message.reply(
            "❌ دریافت شناسه فایل با مشکل مواجه شد."
        )
        return

    await message.reply("⏳ تصویر دریافت شد؛ در حال استخراج متن...")

    try:
        file_data = await download_bale_file(bot, file_id)

        text = await process_ocr(
            file_data=file_data,
            filename=filename,
            mime_type=mime_type,
            idempotency_key=f"bale-{user.id}-{message.id}"
        )

        await send_ocr_result(message, user, text, 1)

    except BoxOCRError as error:
        await handle_ocr_error(message, error)

    except Exception as error:
        print("Unexpected image error:", repr(error))
        await message.reply(
            "❌ هنگام پردازش تصویر خطای غیرمنتظره‌ای رخ داد."
        )

    finally:
        clear_user_state(user)


# PDF handler

@bot.on_message(at_state(WAITING_FOR_PDF))
async def receive_pdf_handler(message):
    user = message.author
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

    file_id = get_file_id(document)

    if not file_id:
        await message.reply(
            "❌ دریافت شناسه فایل با مشکل مواجه شد."
        )
        return

    remaining = await get_remaining_pages(user.id)

    if remaining <= 0:
        await message.reply(
            f"🎁 اعتبار رایگان شما تمام شده است.\n{WEBSITE_URL}",
            reply_markup=website_menu()
        )
        clear_user_state(user)
        return

    await message.reply("⏳ فایل دریافت شد؛ در حال بررسی و استخراج متن...")

    try:
        file_data = await download_bale_file(bot, file_id)

        try:
            page_count = get_pdf_page_count(file_data)
        except Exception as error:
            print("PDF validation error:", repr(error))
            await message.reply(
                "❌ فایل PDF خراب، رمزگذاری‌شده یا غیرقابل‌خواندن است."
            )
            return

        if page_count < 1:
            await message.reply(
                "❌ فایل PDF هیچ صفحه‌ای ندارد."
            )
            return

        if page_count > MAX_PDF_PAGES:
            await message.reply(
                f"❌ حداکثر تعداد صفحات مجاز PDF برابر "
                f"{MAX_PDF_PAGES} صفحه است."
            )
            return

        if page_count > remaining:
            await message.reply(
                f"❌ تعداد صفحات فایل {page_count} صفحه است، "
                f"اما فقط {remaining} صفحه اعتبار داری."
            )
            return

        filename = (
            getattr(document, "name", None)
            or "document.pdf"
        )

        text = await process_ocr(
            file_data=file_data,
            filename=filename,
            mime_type="application/pdf",
            idempotency_key=f"bale-{user.id}-{message.id}"
        )

        await send_ocr_result(
            message,
            user,
            text,
            page_count
        )

    except BoxOCRError as error:
        await handle_ocr_error(message, error)

    except Exception as error:
        print("Unexpected PDF error:", repr(error))
        await message.reply(
            "❌ هنگام پردازش PDF خطای غیرمنتظره‌ای رخ داد."
        )

    finally:
        clear_user_state(user)


# Main

async def main():
    if not TOKEN or TOKEN == "YOUR_TOKEN":
        raise ValueError("توکن ربات را در config.py وارد کن.")

    from config import BALE_OCR_API_KEY

    if not BALE_OCR_API_KEY:
        raise ValueError(
            "متغیر محیطی BALE_OCR_API_KEY تنظیم نشده است."
        )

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