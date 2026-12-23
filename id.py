import os
import asyncio
import tempfile
import fitz  # pymupdf
from playwright.async_api import async_playwright
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

TOKEN = "9136680428:AAHsrmkKhMqeRu6K7u7zcdvwn6P8jT_x5fE"
PORTAL_URL = "https://id.gov.et"
MIN_SIZE = 200

# ለእያንዳንዱ ተጠቃሚ የሚቆይ መረጃ
sessions = {}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ሰላም! የፋይዳ ቁጥርህን (12 ዲጂት) ላክልኝ።"
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()
    session = sessions.get(user_id)

    # ደረጃ 2፡ ኦቲፒ እየጠበቅን ከሆነ
    if session and session["state"] == "waiting_otp":
        await update.message.reply_text("ኦቲፒውን እያስገባሁ ነው...")
        await finish_download(update, user_id, text)
        return

    # ደረጃ 1፡ የፋይዳ ቁጥር
    digits = text.replace(" ", "")
    if not (digits.isdigit() and len(digits) == 12):
        await update.message.reply_text("እባክህ ባለ 12 ዲጂት የፋይዳ ቁጥር ላክ።")
        return

    await update.message.reply_text("ድረ ገጹን እየከፈትኩ ነው፣ ትንሽ ጠብቅ...")
    await start_login(update, user_id, digits)


async def start_login(update: Update, user_id: int, fayda_number: str):
    try:
        pw = await async_playwright().start()
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(accept_downloads=True)
        page = await context.new_page()
        await page.goto(PORTAL_URL, timeout=60000)

        # ማስታወሻ፡ እነዚህ ስሞች ግምት ናቸው፣ በድረ ገጹ ላይ ባለው መሠረት ይስተካከላሉ
        await page.get_by_role("textbox").first.fill(fayda_number)
        await page.get_by_role("button", name="Send OTP").click()

        sessions[user_id] = {
            "state": "waiting_otp",
            "pw": pw,
            "browser": browser,
            "page": page,
        }
        await update.message.reply_text(
            "ኦቲፒ ወደ ስልክህ ተልኳል። እባክህ እዚህ ላክልኝ።"
        )
    except Exception as e:
        await update.message.reply_text(f"ስህተት ተፈጠረ: {e}")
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
    except Exception as e:
        await update.message.reply_text(f"ስህተት ተፈጠረ: {e}")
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
    if session:
        await session["browser"].close()
        await session["pw"].stop()


def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    print("ቦቱ እየሰራ ነው...")
    app.run_polling()


if __name__ == "__main__":
    main()
