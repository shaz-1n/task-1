import os
import time
import uuid
from flask import Flask, render_template, request, jsonify, send_from_directory
from openai import OpenAI
from dotenv import load_dotenv
import database

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

load_dotenv()

base_dir = os.path.abspath(os.path.dirname(__file__))
app = Flask(__name__, 
            template_folder=os.path.join(base_dir, 'templates'),
            static_folder=os.path.join(base_dir, 'static'))
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB upload limit

# Force Jinja to look in the absolute templates path
from jinja2 import FileSystemLoader
app.jinja_loader = FileSystemLoader(os.path.join(base_dir, 'templates'))

client = OpenAI(
    api_key=os.environ.get("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1"
)

# Set up upload folder under static directory
UPLOAD_FOLDER = os.path.join(base_dir, 'static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# In-memory session tracker dict { 'username': timestamp }
active_sessions = {}

def update_session(username):
    active_sessions[username] = time.time()

def cleanup_sessions():
    now = time.time()
    # Remove sessions inactive for more than 30 seconds
    stale_users = [u for u, last_seen in active_sessions.items() if now - last_seen > 30]
    for u in stale_users:
        del active_sessions[u]

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/chat')
def chat():
    room = request.args.get('room', 'bot')
    username = request.args.get('username', 'Anonymous')
    # Let JS fetch initial messages
    return render_template('chat.html', room=room, username=username)

@app.route('/sync')
def sync():
    room = request.args.get('room', 'bot')
    username = request.args.get('username')
    last_id = int(request.args.get('last_id', 0))
    
    if username:
        update_session(username)
    cleanup_sessions()
    
    new_messages = database.get_messages_since(room, last_id)
    return jsonify({
        'messages': new_messages,
        'active_count': len(active_sessions)
    })

@app.route('/send', methods=['POST'])
def send_message():
    data = request.json
    user_message = data.get('message')
    room = data.get('room', 'bot')
    username = data.get('username', 'Anonymous')
    
    if not user_message:
        return jsonify({'error': 'Message required'}), 400

    update_session(username)

    # Save user message
    database.save_message(room, 'user', username, user_message)

    # Only process LLM if they are in the bot room
    if room == 'bot':
        history = database.get_messages(room, limit=20)
        bot_messages = [
            {"role": "system", "content": "You are a helpful assistant in a multi-user chatroom trying to reply to questions nicely and concisely."}
        ]
        for msg in history:
            role = "assistant" if msg['role'] == "bot" else "user"
            # Append their name so the Bot knows who is saying what when multiple people prompt at once
            content = f"[{msg['username']}]: {msg['content']}" if role == "user" else msg['content']
            bot_messages.append({"role": role, "content": content})

        try:
            completion = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=bot_messages
            )
            bot_reply = completion.choices[0].message.content
            database.save_message(room, 'bot', 'Bot', bot_reply)
        except Exception as e:
            print(f"Error calling Groq API: {e}")
            database.save_message(room, 'bot', 'System', f"Error contacting AI: {e}")

    return jsonify({'success': True})

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file element'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400

    username = request.form.get('username', 'Anonymous')
    room = request.form.get('room', 'bot')

    # Allow uploads only in normal room as per user requirements
    if room == 'bot':
        return jsonify({'error': 'File uploads are only allowed in the Normal Chat Room'}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    
    comp_info = ""
    try:
        file.seek(0, os.SEEK_END)
        file_size_bytes = file.tell()
        file.seek(0)

        if HAS_PIL and ext in ['.jpg', '.jpeg', '.png', '.webp']:
            orig_size = file_size_bytes
            img = Image.open(file)
            
            try:
                resample_filter = Image.Resampling.LANCZOS
            except AttributeError:
                resample_filter = Image.ANTIALIAS
                
            img.thumbnail((1920, 1920), resample_filter)
            if ext in ['.jpg', '.jpeg'] and img.mode in ('RGBA', 'P'):
                img = img.convert('RGB')
                
            # Use high quality to retain more detail features
            img.save(filepath, optimize=True, quality=85)
            
            comp_size = os.path.getsize(filepath)
            file_size_bytes = comp_size
            
            if orig_size > comp_size:
                saved_kb = (orig_size - comp_size) / 1024
                perc = (orig_size - comp_size) / orig_size * 100
                comp_info = f"Saved {perc:.0f}% ({saved_kb:.1f} KB)"
        else:
            file.save(filepath)
            file_size_bytes = os.path.getsize(filepath)
    except Exception as e:
        print(f"Compression error: {e}")
        file.seek(0)
        file.save(filepath)
        file_size_bytes = os.path.getsize(filepath)

    if file_size_bytes >= 1024 * 1024:
        size_str = f"{file_size_bytes / (1024 * 1024):.1f} MB"
    else:
        size_str = f"{file_size_bytes / 1024:.1f} KB"

    file_url = f"/static/uploads/{filename}"
    content = f"FILE_SHARE|{file_url}|{file.filename}|{size_str}|{comp_info}"

    # Log special message file to database
    database.save_message(room, 'user', username, content)
        
    update_session(username)

    return jsonify({'success': True, 'url': file_url})

@app.route('/delete', methods=['POST'])
def delete_message_route():
    data = request.json
    msg_id = data.get('id')
    if msg_id:
        database.delete_message(msg_id)
        return jsonify({'success': True})
    return jsonify({'error': 'ID required'}), 400

@app.route('/clear', methods=['POST'])
def clear_room_route():
    data = request.json
    room = data.get('room')
    if room:
        database.clear_room(room)
        return jsonify({'success': True})
    return jsonify({'error': 'Room required'}), 400
