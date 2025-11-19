# Telegram Audio Transcription Bot

A Telegram bot that transcribes voice messages and audio files using DeepInfra's Whisper API, with built-in channel subscription verification.

## Features

- Channel subscription verification before processing
- Voice message transcription
- Audio file transcription (MP3, OGG, M4A, WAV, WebM, etc.)
- Powered by DeepInfra Whisper API (OpenAI-compatible)
- Secure with environment variables
- SQLite database logging for usage tracking
- Memory-efficient audio processing (no disk writes)
- Automatic MIME type detection and format mapping
- Automatic message splitting for long transcriptions (>4096 chars)
- Safe for concurrent requests from multiple users

## Requirements

- Python 3.13+
- uv package manager
- Telegram Bot Token (from @BotFather)
- DeepInfra API access

## Setup

1. **Clone and navigate to the project:**
   ```bash
   cd py_bot_whisper
   ```

2. **Install dependencies:**
   ```bash
   uv sync
   ```

3. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```

4. **Edit `.env` file with your credentials:**
   - `TELEGRAM_BOT_TOKEN`: Get from [@BotFather](https://t.me/BotFather)
   - `CHANNEL_ID`: Your channel username (e.g., `@mychannel`) or ID (e.g., `-1001234567890`)
   - `DEEPINFRA_API_KEY`: Your DeepInfra API key from [deepinfra.com](https://deepinfra.com/)
   - `DEEPINFRA_MODEL`: Model to use (default: `whisper-large-v3`)

## Running the Bot

```bash
uv run bot.py
```

Or activate the virtual environment first:
```bash
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
python bot.py
```

## Usage

1. Start a chat with your bot on Telegram
2. Make sure you're subscribed to the required channel
3. Send `/start` to see the welcome message
4. Send a voice message or audio file
5. Receive the transcription!

## Commands

- `/start` - Welcome message and instructions
- `/help` - Show help information

## Project Structure

```
py_bot_whisper/
├── bot.py                  # Main bot application
├── pyproject.toml          # Project dependencies
├── .env                    # Environment variables (not in git)
├── .env.example            # Example environment variables
├── transcriptions.db       # Usage database (created automatically)
└── README.md              # This file
```

## How It Works

1. **Subscription Check**: When a user sends audio, the bot verifies they're subscribed to the specified channel
2. **Download to Memory**: Audio is downloaded directly to memory (io.BytesIO) - no disk writes
3. **MIME Detection**: Automatic detection of audio file type using python-magic
4. **Format Mapping**: MIME type is mapped to file extension (ogg, mp3, m4a, wav, webm)
5. **Transcribe**: Audio is sent to DeepInfra's Whisper API
   - Uses OpenAI-compatible client library
   - Default model: `whisper-large-v3`
   - Each request creates isolated BytesIO object - safe for concurrent users
6. **Response**: Transcribed text is sent back (split into multiple messages if >4096 chars)
7. **Logging**: Usage stats (hashed user ID, duration, transcription time) are logged to SQLite

## Database Logging

The bot tracks:
- Hashed user IDs (SHA256, for privacy)
- Audio duration
- Transcription processing time
- Timestamp

Error cases are logged with transcription_time = -1

## Error Handling

The bot includes comprehensive error handling for:
- Subscription verification failures
- API request failures
- File download/upload issues
- Unexpected response formats
- Long transcriptions (automatic splitting)

All errors are logged and users receive friendly error messages.

## Development

Built with:
- [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) - Telegram Bot API wrapper
- [openai](https://github.com/openai/openai-python) - OpenAI Python client (used with DeepInfra)
- [python-dotenv](https://github.com/theskumar/python-dotenv) - Environment variable management
- [aiosqlite](https://github.com/omnilib/aiosqlite) - Async SQLite database
- [python-magic](https://github.com/ahupp/python-magic) - MIME type detection

## License

MIT
