import os
import tempfile
import fitz  # pymupdf
from playwright.async_api import async_playwright
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

TOKEN = "9136680428:AAGJv48pqmQ8xuvm-5nV3a3dn8vOrRDCdvA"
# የራስህ የቴሌግራም ቁጥር (userinfobot ላይ ታገኛለህ)
ALLOWED_USER_ID = 589532245
PORTAL_URL = "https://resident.fayda.et"
MIN_SIZE = 200
NUMBER_LENGTH = 16

# ለእያንዳንዱ ተጠቃሚ የሚቆይ መረጃ
sessions = {}


def is_allowed(update: Update) -> bool:
    user = update.effective_user
    return user is not None and user.id == ALLOWED_USER_ID


def main_menu():
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📥 በፋይዳ ቁጥር አውርድ", callback_data="download")],
            [InlineKeyboardButton("ℹ እገዛ", callback_data="help")],
        ]
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        return
    await update.message.reply_text(
        "ሰላም! ምን ማድረግ ትፈልጋለህ?", reply_markup=main_menu()
    )


async def menu_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        return
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if query.data == "download":
        await cleanup(user_id)
        sessions[user_id] = {"state": "waiting_number"}
        await query.message.reply_text(
            f"የፋይዳ ቁጥርህን ({NUMBER_LENGTH} ዲጂት) ላክልኝ።"
        )
    elif query.data == "help":
        await query.message.reply_text(
            "1. «በፋይዳ ቁጥር አውርድ» ን ተጫን\n"
            "2. የፋይዳ ቁጥርህን ላክ\n"
            "3. ወደ ስልክህ የመጣውን ኦቲፒ ላክ\n"
            "4. መታወቂያህን በምስል እልክልሃለሁ",
            reply_markup=main_menu(),
        )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        return
    user_id = update.effective_user.id
    text = update.message.text.strip()
    session = sessions.get(user_id)

    # ተጠቃሚው ሜኑ ሳይመርጥ ጽሑፍ ከላከ ሜኑውን አሳይ
    if not session:
        await update.message.reply_text(
            "መጀመሪያ ከሜኑው ምረጥ።", reply_markup=main_menu()
        )
        return

    # ደረጃ 2፡ ኦቲፒ እየጠበቅን ከሆነ
    if session["state"] == "waiting_otp":
        await update.message.reply_text("ኦቲፒውን እያስገባሁ ነው...")
        await finish_download(update, user_id, text)
        return

    # ደረጃ 1፡ የፋይዳ ቁጥር
    if session["state"] == "waiting_number":
        digits = text.replace(" ", "")
        if not (digits.isdigit() and len(digits) == NUMBER_LENGTH):
            await update.message.reply_text(
                f"እባክህ ባለ {NUMBER_LENGTH} ዲጂት የፋይዳ ቁጥር ላክ።"
            )
            return
        await update.message.reply_text("ድረ ገጹን እየከፈትኩ ነው፣ ትንሽ ጠብቅ...")
        await start_login(update, user_id, digits)


async def start_login(update: Update, user_id: int, fayda_number: str):
    try:
        pw = await async_playwright().start()
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(accept_downloads=True)
        page = await context.new_page()
        # ክፍት ለማድረግ እንዲቻል ወዲያውኑ ሴሽን ውስጥ እናስቀምጣለን
        sessions[user_id] = {
            "state": "starting",
            "pw": pw,
            "browser": browser,
            "page": page,
        }
        await page.goto(PORTAL_URL, timeout=60000)

        # ማስታወሻ፡ እነዚህ ስሞች ግምት ናቸው፣ በድረ ገጹ ላይ ባለው መሠረት ይስተካከላሉ
        await page.get_by_role("textbox").first.fill(fayda_number)
        await page.get_by_role("button", name="Send OTP").click()

        sessions[user_id]["state"] = "waiting_otp"
        await update.message.reply_text(
            "ኦቲፒ ወደ ስልክህ ተልኳል። እባክህ እዚህ ላክልኝ።"
        )
    except Exception as e:
        await update.message.reply_text(
            f"ስህተት ተፈጠረ: {e}", reply_markup=main_menu()
        )
        await cleanup(user_id)


async def finish_download(update: Update, user_id: int, otp: str):
    session = sessions[user_id]
    page = session["page"]
    try:
        await page.get_by_role("textbox").first.fill(otp)
        await page.get_by_role("button", name="Verify").click()

        async with page.expect_download(timeout=60000) as dl_info:
            await page.get_by_role("button", name="Download").click()
        download = await dl_info.value

        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = os.path.join(tmp, "id.pdf")
            await download.save_as(pdf_path)
            await send_images(update, pdf_path, tmp)
        await update.message.reply_text("ተጠናቀቀ!", reply_markup=main_menu())
    except Exception as e:
        await update.message.reply_text(
            f"ስህተት ተፈጠረ: {e}", reply_markup=main_menu()
        )
    finally:
        await cleanup(user_id)


async def send_images(update: Update, pdf_path: str, tmp: str):
    pdf = fitz.open(pdf_path)
    count = 0
    for page in pdf:
        for img in page.get_images(full=True):
            try:
                pix = fitz.Pixmap(pdf, img[0])
                if pix.n - pix.alpha >= 4:
                    pix = fitz.Pixmap(fitz.csRGB, pix)
                if pix.width < MIN_SIZE or pix.height < MIN_SIZE:
                    continue
                count += 1
                path = os.path.join(tmp, f"id_{count}.png")
                pix.save(path)
                with open(path, "rb") as f:
                    await update.message.reply_document(f)
            except Exception:
                continue
    if count == 0:
        pix = pdf[0].get_pixmap(dpi=150)
        path = os.path.join(tmp, "page_1.png")
        pix.save(path)
        with open(path, "rb") as f:
            await update.message.reply_document(f)
    pdf.close()


async def cleanup(user_id: int):
    session = sessions.pop(user_id, None)
    if session and "browser" in session:
        try:
            await session["browser"].close()
            await session["pw"].stop()
        except Exception:
            pass


def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(menu_click))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    print("ቦቱ እየሰራ ነው...")
    app.run_polling()


if __name__ == "__main__":
    main()
