import os
import tempfile
import fitz  # pymupdf
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

TOKEN = "9136680428:AAHsrmkKhMqeRu6K7u7zcdvwn6P8jT_x5fE"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ሰላም! ፒዲኤፍ ፋይል ላክልኝ፣ ወደ ምስል ተቀይሮ በፒዲኤፍ እመልስልሃለሁ።"
    )


async def handle_pdf(update: Update, context: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document

    if doc.mime_type != "application/pdf":
        await update.message.reply_text("እባክህ ፒዲኤፍ ፋይል ብቻ ላክ።")
        return

    await update.message.reply_text("እየቀየርኩ ነው፣ ትንሽ ጠብቅ...")

    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = os.path.join(tmp, "input.pdf")
        out_path = os.path.join(tmp, "converted.pdf")
        tg_file = await doc.get_file()
        await tg_file.download_to_drive(pdf_path)

        src = fitz.open(pdf_path)
        out = fitz.open()  # አዲስ ባዶ ፒዲኤፍ

        # ከ10 ገጽ በላይ እንዳይሆን ገደብ
        for i, page in enumerate(src):
            if i >= 10:
                await update.message.reply_text("የመጀመሪያዎቹን 10 ገጾች ብቻ ቀየርኩ።")
                break
            # ገጹን ወደ ምስል ቀይር
            pix = page.get_pixmap(dpi=150)
            # በዚያው መጠን አዲስ ገጽ ጨምር፣ ምስሉን ላይ አስቀምጥ
            new_page = out.new_page(width=page.rect.width, height=page.rect.height)
            new_page.insert_image(new_page.rect, pixmap=pix)

        out.save(out_path)
        out.close()
        src.close()

        with open(out_path, "rb") as f:
            await update.message.reply_document(f, filename="converted.pdf")


def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_pdf))
    print("ቦቱ እየሰራ ነው...")
    app.run_polling()


if __name__ == "__main__":
    main()