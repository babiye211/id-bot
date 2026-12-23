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

# ከዚህ ያነሱ ምስሎች (በፒክሰል) መታወቂያ አይደሉም ተብለው ይዘለላሉ
MIN_SIZE = 200


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ሰላም! መታወቂያ ያለበት ፒዲኤፍ ላክልኝ፣ መታወቂያውን ብቻ ቆርጬ በምስል እመልስልሃለሁ።"
    )


async def handle_pdf(update: Update, context: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document

    if doc.mime_type != "application/pdf":
        await update.message.reply_text("እባክህ ፒዲኤፍ ፋይል ብቻ ላክ።")
        return

    await update.message.reply_text("መታወቂያውን እየፈለግኩ ነው፣ ትንሽ ጠብቅ...")

    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = os.path.join(tmp, "input.pdf")
        tg_file = await doc.get_file()
        await tg_file.download_to_drive(pdf_path)

        pdf = fitz.open(pdf_path)
        count = 0

        for page_number, page in enumerate(pdf):
            for img in page.get_images(full=True):
                xref = img[0]
                try:
                    pix = fitz.Pixmap(pdf, xref)
                    # ግልጽነት ያለው ምስል ወደ መደበኛ ቀለም ቀይር
                    if pix.n - pix.alpha >= 4:
                        pix = fitz.Pixmap(fitz.csRGB, pix)
                    if pix.width < MIN_SIZE or pix.height < MIN_SIZE:
                        continue
                    count += 1
                    img_path = os.path.join(tmp, f"id_{count}.png")
                    pix.save(img_path)
                    with open(img_path, "rb") as f:
                        await update.message.reply_document(f)
                except Exception:
                    continue

        # ምስል ካልተገኘ ሙሉውን የመጀመሪያ ገጽ ወደ ምስል ቀይር
        if count == 0:
            pix = pdf[0].get_pixmap(dpi=150)
            img_path = os.path.join(tmp, "page_1.png")
            pix.save(img_path)
            with open(img_path, "rb") as f:
                await update.message.reply_document(f)
            await update.message.reply_text(
                "ምስል አላገኘሁም፣ የመጀመሪያውን ገጽ ወደ ምስል ቀየርኩ።"
            )

        pdf.close()


def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_pdf))
    print("ቦቱ እየሰራ ነው...")
    app.run_polling()


if __name__ == "__main__":
    main()
