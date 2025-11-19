#!/usr/bin/env python3
"""
Telegram bot for audio transcription with channel subscription check.
"""

import hashlib
import io
import logging
import os
import time
from functools import wraps

import aiosqlite
import magic
from dotenv import load_dotenv
from openai import AsyncOpenAI
from telegram import ChatMember, Update
from telegram.constants import ChatMemberStatus
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# Load environment variables
load_dotenv()

# Constants
MAX_MESSAGE_LENGTH = 4096

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Configuration from environment
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID")
DEEPINFRA_API_KEY = os.getenv("DEEPINFRA_API_KEY")
DEEPINFRA_MODEL = os.getenv("DEEPINFRA_MODEL", "whisper-large-v3")
DATABASE_PATH = os.getenv("DATABASE_PATH", "transcriptions.db")

# Validate configuration
if not all([BOT_TOKEN, CHANNEL_ID, DEEPINFRA_API_KEY]):
    raise ValueError("Missing required environment variables. Check .env.example")

# Initialize OpenAI client with DeepInfra
client = AsyncOpenAI(
    base_url="https://api.deepinfra.com/v1/openai",
    api_key=DEEPINFRA_API_KEY,
)


def require_channel_subscription(func):
    """
    Decorator to check if user is subscribed to the required channel.
    """

    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user

        try:
            # Get user's membership status in the channel
            member = await context.bot.get_chat_member(
                chat_id=CHANNEL_ID, user_id=user.id
            )

            # Check if user is a member (member, administrator, or creator)
            if member.status in [
                ChatMemberStatus.MEMBER,
                ChatMemberStatus.ADMINISTRATOR,
                ChatMemberStatus.OWNER,
            ]:
                # User is subscribed, proceed with the handler
                return await func(update, context)
            else:
                # User is not subscribed
                await update.message.reply_text(
                    f"❌ You need to subscribe to {CHANNEL_ID} to use this bot.\n\n"
                    f"Please join the channel and try again!"
                )
                return

        except Exception as e:
            logger.error(f"Error checking subscription: {e}")
            await update.message.reply_text(
                "❌ Error checking subscription. Please try again later."
            )
            return

    return wrapper


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command."""
    user = update.effective_user
    await update.message.reply_text(
        f"👋 Hi {user.first_name}!\n\n"
        f"I'm a voice transcription bot powered by AI.\n\n"
        f"📝 How to use:\n"
        f"1. Make sure you're subscribed to {CHANNEL_ID}\n"
        f"2. Send me a voice message or audio file\n"
        f"3. I'll transcribe it to text for you!\n\n"
        f"Type /help for more information."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command."""
    await update.message.reply_text(
        "🤖 Bot Commands:\n\n"
        "/start - Welcome message\n"
        "/help - Show this help message\n\n"
        "📌 Requirements:\n"
        f"• Subscribe to {CHANNEL_ID}\n\n"
        "🎙 Supported formats:\n"
        "• Voice messages\n"
        "• Audio files (MP3, OGG, M4A, etc.)\n\n"
        "Just send me an audio file and I'll transcribe it!"
    )


async def init_database() -> None:
    """Initialize the SQLite database for usage logging."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS transcriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hashed_user_id TEXT,
                audio_duration INTEGER,
                transcription_time REAL,
                created_at TEXT
            )
        """)
        await db.commit()


async def log_transcription(
    user_id: int,
    audio_duration: int,
    transcription_time: float,
) -> None:
    """
    Log transcription usage to database.

    Args:
        user_id: Telegram user ID
        audio_duration: Duration of audio in seconds
        transcription_time: Time taken to transcribe in seconds
    """
    hashed_user_id = hashlib.sha256(str(user_id).encode()).hexdigest()
    current_time = time.strftime("%Y-%m-%d %H:%M:%S")

    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """INSERT INTO transcriptions
               (hashed_user_id, audio_duration, transcription_time, created_at)
               VALUES (?, ?, ?, ?)""",
            (hashed_user_id, audio_duration, transcription_time, current_time),
        )
        await db.commit()

    logger.info(
        f"Logged: user={hashed_user_id[:8]}..., "
        f"duration={audio_duration}s, time={transcription_time:.2f}s"
    )


async def send_split_message(
    update: Update,
    text: str,
    reply_to_message_id: int = None,
) -> None:
    """
    Send a message, splitting it into multiple messages if it exceeds Telegram's limit.

    Args:
        update: Telegram update object
        text: Text to send
        reply_to_message_id: Optional message ID to reply to
    """
    for i in range(0, len(text), MAX_MESSAGE_LENGTH):
        chunk = text[i : i + MAX_MESSAGE_LENGTH]
        await update.message.reply_text(
            chunk,
            reply_to_message_id=reply_to_message_id,
        )


async def transcribe_audio(audio_data: bytes, mime_type: str) -> str:
    """
    Transcribe audio file using DeepInfra Whisper API.

    Safe for concurrent requests - each call creates its own isolated BytesIO object.

    Args:
        audio_data: Audio file bytes
        mime_type: MIME type of the audio file

    Returns:
        Transcribed text
    """
    try:
        # Map MIME type to file extension for format detection
        format_map = {
            "audio/ogg": "ogg",
            "audio/mpeg": "mp3",
            "audio/mp3": "mp3",
            "audio/mp4": "m4a",
            "audio/x-m4a": "m4a",
            "audio/wav": "wav",
            "audio/x-wav": "wav",
            "audio/webm": "webm",
        }
        extension = format_map.get(mime_type, "ogg")

        # Create in-memory file object with proper extension
        # Each request gets its own BytesIO instance - completely safe for concurrent use
        audio_file = io.BytesIO(audio_data)
        audio_file.name = f"audio.{extension}"

        # Call DeepInfra Whisper API
        transcript = await client.audio.transcriptions.create(
            model=DEEPINFRA_MODEL, file=audio_file
        )

        return transcript.text

    except Exception as e:
        logger.error(f"Error during transcription: {e}")
        raise Exception(f"Transcription failed: {str(e)}")


@require_channel_subscription
async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle voice messages."""
    user = update.effective_user
    voice = update.message.voice
    audio_duration = voice.duration

    try:
        # Get voice file
        file = await context.bot.get_file(voice.file_id)

        # Download to memory
        file_data = io.BytesIO()
        await file.download_to_memory(file_data)
        file_data.seek(0)

        # Detect MIME type
        mime_type = magic.from_buffer(file_data.read(2048), mime=True)
        file_data.seek(0)

        logger.info(
            f"Processing voice message: MIME={mime_type}, duration={audio_duration}s"
        )

        # Transcribe
        start_time = time.time()
        transcription = await transcribe_audio(file_data.getvalue(), mime_type)
        transcription_time = time.time() - start_time

        # Send result (split if needed)
        await send_split_message(
            update,
            f"{transcription}",
            reply_to_message_id=update.message.message_id,
        )

        # Log to database
        await log_transcription(user.id, audio_duration, transcription_time)

    except Exception as e:
        logger.error(f"Error processing voice message: {e}")
        await update.message.reply_text(
            "❌ Sorry, I couldn't process your voice message. Please try again.",
            reply_to_message_id=update.message.message_id,
        )

        # Log error to database
        await log_transcription(user.id, audio_duration, -1)


@require_channel_subscription
async def handle_audio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle audio file uploads."""
    user = update.effective_user
    audio = update.message.audio
    audio_duration = audio.duration

    try:
        # Get audio file
        file = await context.bot.get_file(audio.file_id)

        # Download to memory
        file_data = io.BytesIO()
        await file.download_to_memory(file_data)
        file_data.seek(0)

        # Detect MIME type
        mime_type = magic.from_buffer(file_data.read(2048), mime=True)
        file_data.seek(0)

        logger.info(
            f"Processing audio file: MIME={mime_type}, duration={audio_duration}s"
        )

        # Transcribe
        start_time = time.time()
        transcription = await transcribe_audio(file_data.getvalue(), mime_type)
        transcription_time = time.time() - start_time

        # Send result (split if needed)
        await send_split_message(
            update,
            f"📝 Transcription:\n\n{transcription}",
            reply_to_message_id=update.message.message_id,
        )

        # Log to database
        await log_transcription(user.id, audio_duration, transcription_time)

    except Exception as e:
        logger.error(f"Error processing audio file: {e}")
        await update.message.reply_text(
            "❌ Sorry, I couldn't process your audio file. Please try again.",
            reply_to_message_id=update.message.message_id,
        )

        # Log error to database
        await log_transcription(user.id, audio_duration, -1)


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle errors."""
    logger.error(f"Update {update} caused error {context.error}")


async def post_init(application: Application) -> None:
    """Initialize database after application startup."""
    await init_database()
    logger.info("Database initialized")


def main() -> None:
    """Start the bot."""
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()

    # Add handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(MessageHandler(filters.VOICE, handle_voice))
    application.add_handler(MessageHandler(filters.AUDIO, handle_audio))

    # Add error handler
    application.add_error_handler(error_handler)

    # Initialize database on startup
    application.post_init = post_init

    # Start bot
    logger.info("Starting bot...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
