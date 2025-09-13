import os
import logging
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, KeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler, 
    ConversationHandler, ContextTypes, filters
)
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
from dotenv import load_dotenv

# Загрузка переменных окружения из .env файла
load_dotenv()

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Настройки Google Sheets
SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]

# Получение ID таблиц из переменных окружения
SPREADSHEET_ID = os.getenv('SPREADSHEET_ID')
USERS_SPREADSHEET_ID = os.getenv('USERS_SPREADSHEET_ID')

class GoogleSheetsManager:
    def __init__(self):
        # Используем переменные окружения
        creds_info = {
            "type": "service_account",
            "project_id": os.getenv('GOOGLE_PROJECT_ID'),
            "private_key_id": os.getenv('GOOGLE_PRIVATE_KEY_ID'),
            "private_key": os.getenv('GOOGLE_PRIVATE_KEY').replace('\\n', '\n'),
            "client_email": os.getenv('GOOGLE_CLIENT_EMAIL'),
            "client_id": os.getenv('GOOGLE_CLIENT_ID'),
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token"
        }
        self.creds = Credentials.from_service_account_info(creds_info, scopes=SCOPES)
        self.client = gspread.authorize(self.creds)
    
    def get_presentation_links(self):
        """Получает ссылки на презентации из таблицы"""
        try:
            sheet = self.client.open_by_key(SPREADSHEET_ID).sheet1
            data = sheet.get_all_records()
            return data
        except Exception as e:
            logger.error(f"Error getting presentation links: {e}")
            return []
    
    def log_link_sent(self, user_info, presentation_name, presentation_link):
        """Логирует отправку ссылки пользователю с именем и фамилией"""
        try:
            # Открываем лист для логов
            spreadsheet = self.client.open_by_key(USERS_SPREADSHEET_ID)
            try:
                worksheet = spreadsheet.worksheet("Links Log")
            except:
                worksheet = spreadsheet.add_worksheet(title="Links Log", rows="1000", cols="6")
                worksheet.append_row(["user_id", "username", "first_name", "last_name", "presentation_name", "presentation_link", "timestamp"])
            
            row = [
                str(user_info['id']),
                user_info.get('username', ''),
                user_info.get('first_name', ''),
                user_info.get('last_name', ''),
                presentation_name,
                presentation_link,
                datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            ]
            worksheet.append_row(row)
            return True
            
        except Exception as e:
            logger.error(f"Error logging link sent: {e}")
            return False

# Инициализация менеджера Google Sheets
sheets_manager = GoogleSheetsManager()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    await show_presentations(update, context)

async def show_presentations(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает список презентаций с кнопкой возврата"""
    links = sheets_manager.get_presentation_links()
    
    if not links:
        await update.message.reply_text(
            "Извините, в настоящее время нет доступных презентаций.",
            reply_markup=get_main_keyboard()
        )
        return
    
    # Создаем кнопки для презентаций
    presentation_buttons = [[link['Название']] for link in links]
    
    reply_markup = ReplyKeyboardMarkup(presentation_buttons, resize_keyboard=True)
    
    await update.message.reply_text(
        "📚 Выберите нужную презентацию из списка ниже:",
        reply_markup=reply_markup
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик текстовых сообщений"""
    user = update.effective_user
    message_text = update.message.text
    
    if message_text == "Список презентаций":
        await show_presentations(update, context)
        return
    
    # Получаем все доступные презентации
    links = sheets_manager.get_presentation_links()
    
    # Ищем выбранную презентацию
    selected_presentation = None
    for link in links:
        if link['Название'] == message_text:
            selected_presentation = link
            break
    
    if selected_presentation:
        # Подготавливаем информацию о пользователе
        user_info = {
            'id': user.id,
            'username': user.username,
            'first_name': user.first_name,
            'last_name': user.last_name
        }
        
        # Логируем отправку ссылки
        sheets_manager.log_link_sent(
            user_info,
            selected_presentation['Название'],
            selected_presentation['Ссылка']
        )
        
        # Отправляем ссылку пользователю
        await update.message.reply_text(
            f"📁 {selected_presentation['Название']}\n\n"
            f"🔗 Ссылка: {selected_presentation['Ссылка']}\n\n"
            "Для выбора другой презентации нажмите «Список презентаций»",
            reply_markup=get_main_keyboard()
        )
    else:
        await update.message.reply_text(
            "Пожалуйста, выберите презентацию из списка:",
            reply_markup=get_main_keyboard()
        )

def get_main_keyboard():
    """Возвращает основную клавиатуру с кнопкой списка презентаций"""
    keyboard = [["Список презентаций"]]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает справку"""
    await update.message.reply_text(
        "🤖 Доступные команды:\n\n"
        "/start - Показать список презентаций\n"
        "/help - Показать эту справку\n\n"
        "Или просто нажмите кнопку «Список презентаций»",
        reply_markup=get_main_keyboard()
    )

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик ошибок"""
    logger.error(f"Update {update} caused error {context.error}")
    await update.message.reply_text(
        "Произошла ошибка. Пожалуйста, попробуйте еще раз.",
        reply_markup=get_main_keyboard()
    )

def main():
    """Запуск бота"""
    # Токен бота из переменных окружения
    TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
    
    if not TOKEN:
        raise ValueError("Токен бота не найден! Установите переменную окружения TELEGRAM_BOT_TOKEN")
    
    # Создаем приложение
    application = Application.builder().token(TOKEN).build()
    
    # Добавляем обработчики
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Добавляем обработчик ошибок
    application.add_error_handler(error_handler)
    
    # Запускаем бота
    print("Бот запущен...")
    application.run_polling()

if __name__ == '__main__':
    main()