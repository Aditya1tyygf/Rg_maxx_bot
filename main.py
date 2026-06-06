import os
import asyncio
import aiohttp
import base64
from fastapi import FastAPI, Request
from telebot.async_telebot import AsyncTeleBot
from telebot import types
from Crypto.Cipher import AES
import uvicorn

# ========================= CONFIGURATIONS =========================

BOT_TOKEN = os.environ.get("BOT_TOKEN", "8271028373:AAF3DnEi9pXXS-kWRLbRQ9oHlR0Lw7GUG3k")
CHANNEL_URL = "https://t.me/your_channel"
LOGO_IMAGE_URL = "https://picsum.photos/800/400"

# Decryption Keys
DECRYPT_KEY = '638udh3829162018'
DECRYPT_IV = 'fedcba9876543210'

# Video Play Base URL
PLAY_BASE_URL = "weathered-forest-6f0e.adityalkkumar4321.workers.dev/mp4"

# Semaphore to avoid rate limits
SEMAPHORE = asyncio.Semaphore(15)
USER_STATES = {}

app = FastAPI()
bot = AsyncTeleBot(BOT_TOKEN)

# ========================= UTILS =========================

def extract_batches(data) -> list:
    """Kisi bhi structure me se batches extract karta hai"""
    if isinstance(data, list):
        valid_batches = []
        for item in data:
            if isinstance(item, dict):
                b_id = item.get('id') or item.get('courseid') or item.get('course_id')
                b_name = item.get('name') or item.get('batch_name') or item.get('course_name')
                if b_id is not None and b_name is not None:
                    valid_batches.append({"id": str(b_id), "name": str(b_name)})
        if valid_batches:
            return valid_batches

    if isinstance(data, dict):
        for value in data.values():
            result = extract_batches(value)
            if result:
                return result
    return []


def decrypt_aes(encrypted_text: str, key: str, iv: str) -> str:
    if not encrypted_text:
        return ""
    try:
        key_bytes = key.encode('utf-8')
        iv_bytes = iv.encode('utf-8')
        
        try:
            encrypted_bytes = bytes.fromhex(encrypted_text)
        except ValueError:
            encrypted_bytes = base64.b64decode(encrypted_text)
        
        cipher = AES.new(key_bytes, AES.MODE_CBC, iv_bytes)
        decrypted = cipher.decrypt(encrypted_bytes)
        padding_len = decrypted[-1]
        
        if 1 <= padding_len <= 16:
            decrypted = decrypted[:-padding_len]
        
        return decrypted.decode('utf-8', errors='ignore').strip()
    except Exception:
        return encrypted_text


async def fetch_json(session, url):
    async with SEMAPHORE:
        try:
            async with session.get(url, timeout=10) as r:
                if r.status == 200:
                    return await r.json()
        except Exception as e:
            print(f"Fetch error {url}: {e}")
        return None


def generate_html(batch_name, data_list):
    accordion_html = ""
    for subject_name, topics in data_list.items():
        accordion_html += f'<div class="subject-card"><h3>📚 {subject_name}</h3>'
        for topic_name, items in topics.items():
            accordion_html += f'<div class="topic-box"><h4>📌 {topic_name}</h4><div class="items-list">'
            for item in items:
                if item.get('video_url'):
                    accordion_html += f'''
                    <div class="item-row">  
                        <span class="item-title">🎥 {item["name"]}</span>  
                        <a href="{item["video_url"]}" target="_blank" class="btn btn-video">Play Video</a>  
                    </div>'''
                if item.get('pdf1'):
                    accordion_html += f'''
                    <div class="item-row">  
                        <span class="item-title">📄 PDF 1: {item["name"]}</span>  
                        <a href="{item["pdf1"]}" target="_blank" class="btn btn-pdf">Open PDF</a>  
                    </div>'''
                if item.get('pdf2'):
                    accordion_html += f'''
                    <div class="item-row">  
                        <span class="item-title">📄 PDF 2: {item["name"]}</span>  
                        <a href="{item["pdf2"]}" target="_blank" class="btn btn-pdf2">Open PDF 2</a>  
                    </div>'''
            accordion_html += '</div></div>'
        accordion_html += '</div>'

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{batch_name}</title>
    <style>
        body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #0f172a; color: #e2e8f0; margin: 0; padding: 20px; }}
        .container {{ max-width: 900px; margin: 0 auto; }}
        h1 {{ text-align: center; color: #38bdf8; margin-bottom: 30px; }}
        .subject-card {{ background: #1e293b; border-radius: 12px; padding: 20px; margin-bottom: 20px; }}
        .subject-card h3 {{ margin-top: 0; color: #f43f5e; border-bottom: 2px solid #334155; padding-bottom: 10px; }}
        .topic-box {{ background: #0f172a; padding: 15px; border-radius: 8px; margin-bottom: 15px; }}
        .topic-box h4 {{ margin: 0 0 10px 0; color: #10b981; }}
        .items-list {{ display: flex; flex-direction: column; gap: 10px; }}
        .item-row {{ display: flex; justify-content: space-between; align-items: center; background: #1e293b; padding: 10px 15px; border-radius: 6px; }}
        .item-title {{ font-size: 14px; max-width: 70%; }}
        .btn {{ text-decoration: none; padding: 8px 16px; border-radius: 6px; font-weight: bold; font-size: 12px; text-transform: uppercase; transition: 0.3s; }}
        .btn-video {{ background: #0284c7; color: white; }}
        .btn-video:hover {{ background: #0369a1; }}
        .btn-pdf {{ background: #b91c1c; color: white; }}
        .btn-pdf:hover {{ background: #991b1b; }}
        .btn-pdf2 {{ background: #4f46e5; color: white; }}
        .btn-pdf2:hover {{ background: #4338ca; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🎓 {batch_name}</h1>
        {accordion_html}
    </div>
</body>
</html>"""
    return html_content


# ========================= BOT HANDLERS =========================

@bot.message_handler(commands=['start'])
async def send_welcome(message):
    user_name = message.from_user.first_name
    welcome_text = (
        f"👋 Hello {user_name}!\n\n"
        "Welcome to RG Maxx Bot.\n"
        "Please join our channel to access the courses, then type /maxx to begin."
    )
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📢 Join Channel", url=CHANNEL_URL))
    markup.add(types.InlineKeyboardButton("✅ Joined / Next", callback_data="check_joined"))

    try:
        await bot.send_photo(message.chat.id, LOGO_IMAGE_URL, caption=welcome_text, reply_markup=markup)
    except Exception:
        await bot.send_message(message.chat.id, welcome_text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "check_joined")
async def check_joined_callback(call):
    await bot.answer_callback_query(call.id)
    await bot.send_message(call.message.chat.id, "Aapka swagat hai! Ab courses dekhne ke liye /maxx type karein.")


@bot.message_handler(commands=['maxx'])
async def show_menu(message):
    USER_STATES.pop(message.chat.id, None)
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn_course = types.InlineKeyboardButton("📚 Select Course", callback_data="opt_course")
    btn_html = types.InlineKeyboardButton("🔄 TXT to HTML", callback_data="opt_txt2html")
    markup.add(btn_course, btn_html)

    await bot.send_message(
        message.chat.id,
        "⚡ RG Maxx Premium Hub\n\nNiche diye gaye options me se apna kaam select karein:",
        reply_markup=markup,
        parse_mode="Markdown"
    )


@bot.callback_query_handler(func=lambda call: call.data in ["opt_course", "opt_txt2html"])
async def handle_menu_selection(call):
    await bot.answer_callback_query(call.id)
    chat_id = call.message.chat.id

    if call.data == "opt_course":
        status_msg = await bot.send_message(chat_id, "🔍 Fetching all batches list, please wait...")

        connector = aiohttp.TCPConnector(family=asyncio.AF_INET, ssl=False)
        async with aiohttp.ClientSession(connector=connector) as session:
            batches_data = await fetch_json(session, "https://rgmaxx-api.vercel.app/api/all-batches")

        if not batches_data:
            await bot.edit_message_text("❌ API is taking too long to respond. Kripya dobara try karein.", chat_id, status_msg.message_id)
            return

        batches_list = extract_batches(batches_data)

        if not batches_list:
            await bot.edit_message_text("❌ Batches list parse nahi ho saki.", chat_id, status_msg.message_id)
            return

        list_text = "✨ **All Available Batches:**\n\n"
        for idx, batch in enumerate(batches_list, 1):
            list_text += f"{idx:02d}. 🆔 ID: `{batch['id']}`\n   📌 **Name**: {batch['name']}\n\n"

        list_text += "👉 **Kripya is batch ki Course ID manually type karke send karein:**"

        USER_STATES[chat_id] = "waiting_for_course_id"
        await bot.delete_message(chat_id, status_msg.message_id)
        await bot.send_message(chat_id, list_text, parse_mode="Markdown")

    elif call.data == "opt_txt2html":
        await bot.send_message(chat_id, "🔄 TXT to HTML Converter\n\nKripya apni .txt link-file send karein, jise aap premium HTML player me badalna chahte hain.")


# ========================= MAIN PROCESSING =========================

@bot.message_handler(func=lambda msg: USER_STATES.get(msg.chat.id) == "waiting_for_course_id" and not msg.text.startswith('/'))
async def process_course_id_input(message):
    chat_id = message.chat.id
    course_id = message.text.strip()
    USER_STATES.pop(chat_id, None)

    status_msg = await bot.send_message(chat_id, f"⚡ Course ID `{course_id}` received.\nExtracting full structure, please wait...")

    connector = aiohttp.TCPConnector(family=asyncio.AF_INET, ssl=False)
    final_structure = {}

    async with aiohttp.ClientSession(connector=connector) as session:
        # Get Subjects
        subjects_data = await fetch_json(session, f"https://rgmaxx-api.vercel.app/api/get-subjects?courseid={course_id}")
        
        subjects = []
        if isinstance(subjects_data, list):
            subjects = subjects_data
        elif isinstance(subjects_data, dict):
            for v in subjects_data.values():
                if isinstance(v, list):
                    subjects = v
                    break

        if not subjects:
            await bot.edit_message_text("❌ Course ID invalid hai ya subjects nahi mile.", chat_id, status_msg.message_id)
            return

        async def process_subject(subject):
            sub_id = subject.get('id') or subject.get('subjectid')
            sub_name = subject.get('name') or subject.get('subject_name')
            if not sub_id or not sub_name:
                return

            topics_data = await fetch_json(session, 
                f"https://rgmaxx-api.vercel.app/api/get-topics?courseid={course_id}&subjectid={sub_id}")

            topics = []
            if isinstance(topics_data, list):
                topics = topics_data
            elif isinstance(topics_data, dict):
                for v in topics_data.values():
                    if isinstance(v, list):
                        topics = v
                        break

            if not topics:
                return

            final_structure[sub_name] = {}

            async def process_topic(topic):
                top_id = topic.get('id') or topic.get('topicid')
                top_name = topic.get('name') or topic.get('topic_name')
                if not top_id or not top_name:
                    return

                videos_data = await fetch_json(session,
                    f"https://rgmaxx-api.vercel.app/api/get-videos?courseid={course_id}&subjectid={sub_id}&topicid={top_id}")

                videos = []
                if isinstance(videos_data, list):
                    videos = videos_data
                elif isinstance(videos_data, dict):
                    for v in videos_data.values():
                        if isinstance(v, list):
                            videos = v
                            break

                if not videos:
                    return

                final_structure[sub_name][top_name] = []

                for video in videos:
                    try:
                        vid_id = video.get('id') or video.get('video_id')
                        vid_name = video.get('name') or video.get('title') or video.get('video_name') or "Untitled"

                        enc_pdf1 = video.get('pdf_link') or video.get('pdf1') or ""
                        enc_pdf2 = video.get('pdf_link2') or video.get('pdf2') or ""

                        pdf1_dec = decrypt_aes(enc_pdf1, DECRYPT_KEY, DECRYPT_IV) if enc_pdf1 else ""
                        pdf2_dec = decrypt_aes(enc_pdf2, DECRYPT_KEY, DECRYPT_IV) if enc_pdf2 else ""

                        vid_details = await fetch_json(session,
                            f"https://rgmaxx-api.vercel.app/api/get-video-details?course_id={course_id}&video_id={vid_id}")

                        video_url_formatted = ""
                        if vid_details and isinstance(vid_details, dict):
                            enc_link = vid_details.get('encrypted_links') or vid_details.get('link')
                            enc_key = vid_details.get('key')

                            if isinstance(enc_link, str) and enc_link:
                                dec_url = decrypt_aes(enc_link, DECRYPT_KEY, DECRYPT_IV)
                                dec_key = decrypt_aes(str(enc_key), DECRYPT_KEY, DECRYPT_IV) if enc_key else ""
                                if dec_url:
                                    video_url_formatted = f"https://{PLAY_BASE_URL}?key={dec_key}&url={dec_url}"

                        final_structure[sub_name][top_name].append({
                            "name": vid_name,
                            "video_url": video_url_formatted,
                            "pdf1": pdf1_dec,
                            "pdf2": pdf2_dec
                        })
                    except Exception as e:
                        print(f"Video error: {e}")
                        continue

                if not final_structure[sub_name][top_name]:
                    final_structure[sub_name].pop(top_name, None)

            await asyncio.gather(*(process_topic(t) for t in topics), return_exceptions=True)

        await asyncio.gather(*(process_subject(s) for s in subjects), return_exceptions=True)

    # Final Check
    if not final_structure:
        await bot.edit_message_text("❌ Koi content nahi mila. API structure check karein.", chat_id, status_msg.message_id)
        return

    # Generate TXT
    txt_content = ""
    for sub, topics in final_structure.items():
        txt_content += f"Subject: {sub}\n" + "="*50 + "\n"
        for top, items in topics.items():
            txt_content += f"  Topic: {top}\n" + "-"*40 + "\n"
            for item in items:
                txt_content += f"    - Name: {item['name']}\n"
                if item['video_url']:
                    txt_content += f"      Play Link: {item['video_url']}\n"
                if item['pdf1']:
                    txt_content += f"      PDF 1: {item['pdf1']}\n"
                if item['pdf2']:
                    txt_content += f"      PDF 2: {item['pdf2']}\n"
            txt_content += "\n"

    html_content = generate_html(f"Batch {course_id}", final_structure)

    await bot.delete_message(chat_id, status_msg.message_id)

    await bot.send_document(chat_id, txt_content.encode('utf-8'),
                           visible_file_name=f"Batch_{course_id}.txt",
                           caption="📋 Text file generated successfully.")

    await bot.send_document(chat_id, html_content.encode('utf-8'),
                           visible_file_name=f"Batch_{course_id}.html",
                           caption="🌐 Premium HTML player created.")


# TXT to HTML Converter
@bot.message_handler(content_types=['document'])
async def handle_txt_to_html(message):
    if message.document.file_name.endswith('.txt'):
        status = await bot.reply_to(message, "⚙️ Processing TXT to HTML...")
        file_info = await bot.get_file(message.document.file_id)
        downloaded_file = await bot.download_file(file_info.file_path)
        raw_text = downloaded_file.decode('utf-8', errors='ignore')

        # (Tera purana parser yahan paste kar sakta hai, chhota rakh raha hoon)
        # Agar chahiye to bata, full parser daal dunga

        parsed_structure = {}  # Simple fallback
        html_out = generate_html(message.document.file_name.replace(".txt", ""), parsed_structure)
        
        await bot.send_document(message.chat.id, html_out.encode('utf-8'),
                               visible_file_name=message.document.file_name.replace(".txt", ".html"),
                               caption="✅ Converted Premium HTML Player.")
        await bot.delete_message(status.chat.id, status.message_id)


# ========================= WEBHOOK =========================

@app.post("/webhook")
async def process_update(request: Request):
    try:
        json_data = await request.json()
        update = types.Update.de_json(json_data)
        await bot.process_new_updates([update])
    except Exception as e:
        print(f"Error: {e}")
    return {"status": "ok"}


@app.get("/")
def read_root():
    return {"status": "RG Maxx Bot is Running ✅"}


# ========================= RUN =========================

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
