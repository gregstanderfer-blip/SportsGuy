import subprocess
import os
import base64
from config import OPENAI_API_KEY, FOR_NICK, PHONE_NUMBERS, SYSTEM_PROMPTS
from openai import OpenAI
import time
from datetime import datetime, timedelta
from imessage_reader import fetch_data
import re
import requests
from bs4 import BeautifulSoup
import sqlite3
from datetime import timezone

client = OpenAI(api_key=OPENAI_API_KEY)

for_nick = FOR_NICK  # Set to True if you want to chat with Caitlyn, False for Nick

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".m4v", ".mkv", ".webm", ".wmv"}

# Path to the macOS Messages database. Parameterized on the query functions
# below so tests can point at a temporary database instead.
CHAT_DB_PATH = "/Users/gregorystanderfer/Library/Messages/chat.db"

def is_image_file(path):
    if not path:
        return False
    ext = os.path.splitext(path)[1].lower()
    return ext in IMAGE_EXTENSIONS

def is_video_file(path):
    if not path:
        return False
    ext = os.path.splitext(path)[1].lower()
    return ext in VIDEO_EXTENSIONS

def convert_heic_to_jpeg(image_path):
    """Convert a HEIC/HEIF file to a temp JPEG using macOS sips. Returns the temp path."""
    tmp_path = "/tmp/converted_image.jpg"
    subprocess.run(['sips', '-s', 'format', 'jpeg', image_path, '--out', tmp_path],
                   capture_output=True)
    return tmp_path if os.path.exists(tmp_path) else None

def describe_image_with_openai(image_path):
    image_path = os.path.expanduser(image_path)
    if not os.path.exists(image_path):
        return f"[Image file not found: {image_path}]"

    ext = os.path.splitext(image_path)[1].lower()
    tmp_converted = None

    # OpenAI doesn't support HEIC/HEIF — convert to JPEG first
    if ext in {".heic", ".heif"}:
        tmp_converted = convert_heic_to_jpeg(image_path)
        if not tmp_converted:
            return "[Could not convert HEIC image for processing]"
        image_path = tmp_converted
        ext = ".jpg"

    media_type_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }
    media_type = media_type_map.get(ext, "image/jpeg")

    try:
        with open(image_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{media_type};base64,{image_data}"
                            }
                        },
                        {
                            "type": "text",
                            "text": "Describe what is in this image briefly."
                        }
                    ]
                }
            ],
            max_tokens=300
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"[Could not describe image: {e}]"
    finally:
        if tmp_converted and os.path.exists(tmp_converted):
            os.remove(tmp_converted)

def extract_video_frames(video_path, num_frames=3):
    """Use ffprobe to get duration, then ffmpeg to extract frames at 10/50/90%."""
    video_path = os.path.expanduser(video_path)
    if not os.path.exists(video_path):
        return []

    result = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
         '-of', 'default=noprint_wrappers=1:nokey=1', video_path],
        capture_output=True, text=True
    )
    try:
        duration = float(result.stdout.strip())
    except ValueError:
        duration = 10.0  # fallback if ffprobe can't determine duration

    frame_paths = []
    for i, pct in enumerate([0.1, 0.5, 0.9]):
        ts = max(duration * pct, 0.1)
        out = f"/tmp/video_frame_{i}.jpg"
        subprocess.run(
            ['ffmpeg', '-ss', str(ts), '-i', video_path,
             '-vframes', '1', '-q:v', '2', out, '-y'],
            capture_output=True
        )
        if os.path.exists(out):
            frame_paths.append(out)

    return frame_paths

def describe_video_with_openai(video_path):
    frame_paths = extract_video_frames(video_path)
    if not frame_paths:
        return "[Could not extract frames from video]"

    content = [{"type": "text", "text": "These are 3 frames sampled from a video. Briefly describe what's happening in the video."}]
    for fp in frame_paths:
        try:
            with open(fp, "rb") as f:
                data = base64.b64encode(f.read()).decode("utf-8")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}})
        finally:
            os.remove(fp)

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": content}],
            max_tokens=300
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"[Could not describe video: {e}]"

def chat_loop(phone_number, initial_history=""):
    name = "Nick" if for_nick else "Kelsey"

    # One-time at startup: seed context with the last 30 texts from this person
    # so the AI knows what they've recently been talking about.
    conversation_history = get_recent_messages(phone_number, name, limit=30)
    if conversation_history:
        print(f"[DEBUG] Seeded context with recent messages:\n{conversation_history}")

    # Send the initial_history as the first message
    if initial_history:
        send_message(phone_number, initial_history)
        conversation_history += f"AI: {initial_history}\n"

    print(f"Starting loop for phone number: {phone_number}")
    start_time = time.time()
    last_message_date = None
    while time.time() - start_time < 240 * 60 * 60:
        msg_id, user_input, attachment = get_latest_message(phone_number)
        if msg_id:
            # Parse msg_id as datetime
            # msg_id is in UTC, convert to local time before comparison
            msg_time_utc = datetime.strptime(str(msg_id), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            msg_time = msg_time_utc.astimezone()  # Converts to local time
            now = datetime.now().astimezone()
            if msg_time >= now - timedelta(minutes=20) and (last_message_date is None or last_message_date != msg_id) and (user_input or attachment):
                # Handle image attachments — send to OpenAI vision for a description
                if is_image_file(attachment):
                    print(f"[DEBUG] Image detected: {attachment}")
                    image_description = describe_image_with_openai(attachment)
                    print(f"[DEBUG] Image description: {image_description}")
                    image_note = f"\n[{name} sent an image. Description: {image_description}]"
                    user_input = (user_input or "") + image_note
                elif is_video_file(attachment):
                    print(f"[DEBUG] Video detected: {attachment}")
                    video_description = describe_video_with_openai(attachment)
                    print(f"[DEBUG] Video description: {video_description}")
                    user_input = (user_input or "") + f"\n[{name} sent a video. Description: {video_description}]"
                elif url := extract_url(user_input or ""):
                    summary = fetch_url_content(url)
                    user_input += f"\n[{name} sent a link. Here's a summary: {summary}]"

                if user_input:
                    conversation_history += f"{name}: {user_input}\n"
                    ai_response = generate_ai_response(conversation_history)
                    print(f"AI: {ai_response}")
                    send_message(phone_number, ai_response)
                    conversation_history += f"AI: {ai_response}\n"
                    last_message_date = msg_id
        time.sleep(60)  # Pauses the loop for 300 seconds before the next iteration


def format_phone_number(phone_number):
    # Assumes US 10-digit number, e.g., 3237398496 -> +13237398496
    if len(phone_number) == 10 and phone_number.isdigit():
        return f'+1{phone_number}'
    return phone_number

def get_latest_message(phone_number, db_path=CHAT_DB_PATH):
    formatted_number = format_phone_number(phone_number)
    print(f"[DEBUG] Formatted phone number: {formatted_number}")

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        query = """
        SELECT
            datetime(message.date / 1000000000 + strftime('%s','2001-01-01'), 'unixepoch') as msg_date,
            message.text,
            attachment.filename,
            message.is_from_me
        FROM
            message
        LEFT JOIN
            handle ON message.handle_id = handle.rowid
        LEFT JOIN
            message_attachment_join ON message.rowid = message_attachment_join.message_id
        LEFT JOIN
            attachment ON attachment.rowid = message_attachment_join.attachment_id
        WHERE
            handle.id = ? AND
            message.is_from_me = 0
        ORDER BY
            message.date DESC
        LIMIT 1;
        """
        cursor.execute(query, (formatted_number,))
        result = cursor.fetchone()
        conn.close()

        if result:
            msg_date, text, attachment, is_from_me = result
            print(f"[DEBUG] msg_date: {msg_date}, text: {text}, attachment: {attachment}, is_from_me: {is_from_me}")
            if not text or "<Message with no text" in text:
                # Possibly a YouTube/shared link
                if attachment and "youtube.com" in attachment:
                    text = attachment
                elif attachment and not is_image_file(attachment):
                    # Non-image, non-youtube attachment — embed path in text
                    text = f"<Message with no text, attachment: {attachment}>"
                # If it's an image, leave text empty and let chat_loop handle attachment
            return msg_date, text, attachment
        else:
            return None, None, None

    except Exception as e:
        print(f"[ERROR] Exception in get_latest_message: {e}")
        return None, None, None


def get_recent_messages(phone_number, name, limit=30, db_path=CHAT_DB_PATH):
    """Fetch the last `limit` TEXT messages from this person (chronological order)
    so the AI starts the conversation already knowing what they've been talking
    about. Run ONCE at startup. Only the other person's typed text is included
    (is_from_me = 0); image/video-only messages are skipped."""
    formatted_number = format_phone_number(phone_number)
    history = ""
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # No attachment join: we only want typed text, not images/videos.
        # char(65532) is the object-replacement char (￼) iMessage stores for
        # inline attachments; excluding marker-only/empty rows here means LIMIT
        # counts actual texts rather than being eaten by image/video rows.
        query = """
        SELECT
            message.text
        FROM
            message
        LEFT JOIN
            handle ON message.handle_id = handle.rowid
        WHERE
            handle.id = ? AND
            message.is_from_me = 0 AND
            message.text IS NOT NULL AND
            TRIM(REPLACE(message.text, char(65532), '')) <> ''
        ORDER BY
            message.date DESC
        LIMIT ?;
        """
        cursor.execute(query, (formatted_number, limit))
        rows = cursor.fetchall()
        conn.close()

        # Query returns newest-first; reverse so the history reads oldest -> newest.
        for (text,) in reversed(rows):
            # Strip the object-replacement char (￼) iMessage uses for inline
            # attachments, so image/video-only messages collapse to empty and drop.
            text = (text or "").replace("￼", "").strip()
            if not text or "<Message with no text" in text:
                continue
            history += f"{name}: {text}\n"

    except Exception as e:
        print(f"[ERROR] Exception in get_recent_messages: {e}")

    return history


def extract_url(text):
    url_pattern = re.compile(r'https?://\S+')
    match = url_pattern.search(text)
    return match.group() if match else None

def fetch_url_content(url):
    try:
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        text = soup.get_text(separator=' ', strip=True)
        return text[:200]  # Truncate to avoid hitting token limits
    except Exception as e:
        return f"Could not fetch the link: {e}"

def generate_ai_response(conversation_history):
    print("\n")
    print(conversation_history)
    print("\n")
    name = "Nick" if for_nick else "Kelsey"
    system_prompt = SYSTEM_PROMPTS.get("nick" if for_nick else "kelsey", "")

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Continue the conversation based on the following history:\n{conversation_history}\nAI:"}
    ]

    response = client.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=messages,
        max_tokens=200,
        temperature=0.7,
        stop=["{name}:", "AI:"]
    )
    return response.choices[0].message.content.strip()

def send_message(phone_number, message):
    # Escape quotes and backslashes for AppleScript
    escaped_message = message.replace('\\', '\\\\').replace('"', '\\"')
    script = f'''
    tell application "Messages"
        set targetBuddy to "{phone_number}"
        set targetService to 1st service whose service type = iMessage
        send "{escaped_message}" to buddy targetBuddy of targetService
    end tell
    '''
    subprocess.run(['osascript', '-e', script])


# Example use — only runs when executed directly, not when imported (e.g. by tests).
if __name__ == "__main__":
    if for_nick:
        chat_loop(PHONE_NUMBERS["nick"], "Are you excited for the finals?")
    else:
        chat_loop(PHONE_NUMBERS["greg"], "Hey Greg, whats up")
        #chat_loop(PHONE_NUMBERS["caitlyn"], "Hey Caitlyn, whats up")
        #chat_loop(PHONE_NUMBERS["kelsey"], "Hey Kelsey, whats up")
    #chat_loop(PHONE_NUMBERS["nick_2"], "Hey Nick, Thats so cool")
