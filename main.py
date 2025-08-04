import asyncio
import os
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from dotenv import load_dotenv
from PIL import Image, ImageFilter, ImageOps
import pytesseract
import easyocr
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

from pdf_parser import load_all_pdfs
from vector_db import build_qa_chain_from_text
from errors_db import ERROR_RESPONSES 

# Функция нормализации текста (приведение к нижнему регистру и удаление лишних пробелов)
def normalize(text):
    return str(text).lower().strip()

# Путь к Tesseract OCR (для Windows)
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# Загрузка переменных среды
load_dotenv()
API_TOKEN = os.getenv("TELEGRAM_TOKEN")
if API_TOKEN is None:
    raise ValueError("❌ TELEGRAM_TOKEN не установлен в .env файле")

# Инициализация бота
bot = Bot(token=API_TOKEN)
dp = Dispatcher()

user_lang = {}  # user_id: lang

# Загрузка PDF при запуске
print("📚 Загрузка PDF...")
text = load_all_pdfs("pdfs")
qa_chain = build_qa_chain_from_text(text)
print("✅ PDF загружены и обработаны")

@dp.message(F.text == "/start")
async def start_cmd(message: Message):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_ru"),
                InlineKeyboardButton(text="🇺🇿 Узбекский (латиница)", callback_data="lang_uz"),
            ]
        ]
    )
    await message.answer(
        "Привет! 👋\nМожешь задать вопрос на русском или узбекском языке либо отправить скриншот с ошибкой 💬\n\nВыберите язык для распознавания:",
        reply_markup=keyboard
    )

@dp.callback_query(F.data.in_(["lang_ru", "lang_uz"]))
async def set_lang_callback(call):
    lang = "ru" if call.data == "lang_ru" else "uz"
    user_id = call.from_user.id
    user_lang[user_id] = lang
    await call.answer()
    await call.message.answer(f"Язык для распознавания установлен: {lang.upper()}")


@dp.message(F.photo)
async def handle_photo(message: Message):
    if not message.photo:
        await message.answer("❌ Не удалось получить изображение.")
        return

    photo = message.photo[-1]

    try:
        # Получаем путь к файлу изображения
        file_info = await bot.get_file(photo.file_id)
        file_path = getattr(file_info, "file_path", None)
        if not file_path:
            await message.answer("❌ Не удалось получить путь к изображению.")
            return

        
        downloaded_file = await bot.download_file(file_path)
        if not downloaded_file:
            await message.answer("❌ Не удалось скачать изображение.")
            return

       
        image_path = "temp_image.jpg"
        with open(image_path, "wb") as f:
            f.write(downloaded_file.read())

        # Определяем язык пользователя
        user_id = message.from_user.id if message.from_user is not None else None
        lang = user_lang.get(user_id, "ru")
        if lang == "ru":
            ocr_langs = ['ru', 'en']
        else:
            ocr_langs = ['uz', 'en']

        #EasyOCR
        reader = easyocr.Reader(ocr_langs, gpu=False)
        result = reader.readtext(image_path, detail=0)
        extracted_text = "\n".join(str(item) for item in result)
        await message.answer(f"🔎 Распознанный текст (EasyOCR):\n{extracted_text}")

        lowered_text = normalize(extracted_text)

        # Проверяем наличие обеих ключевых фраз
        phrase1 = normalize("не заполнено поле договор")
        phrase2 = normalize("выгрузка документы")

        if phrase1 in lowered_text and phrase2 in lowered_text:
            await message.answer("Обратитесь к Бухгалтерии за договором")
            return

        # Стандартная обработка ошибок
        found_error = None
        for error_phrase in ERROR_RESPONSES.keys():
            phrase = normalize(error_phrase)
            if phrase in lowered_text:
                found_error = error_phrase
                break

        if found_error:
            response = ERROR_RESPONSES.get(found_error)
            await message.answer(f"🧠 Обнаружена ошибка:\n\n{response}")
            return

        # Если ошибка не найдена — пробуем через ИИ
        answer = qa_chain(extracted_text)
        if isinstance(answer, dict):
            answer = answer.get("result", str(answer))
        await message.answer(str(answer))

    except Exception as e:
        await message.answer(f"⚠️ Ошибка при обработке изображения: {str(e)}")

@dp.message()
async def handle_question(message: Message):
    question = message.text or ""
    answer = qa_chain(question)
    if isinstance(answer, dict):
        answer = answer.get("result", str(answer))
    await message.answer(str(answer))

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
