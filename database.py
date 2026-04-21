import sqlite3
import os

DB_PATH = "chat.db"

def get_connection():
    return sqlite3.connect(DB_PATH)

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room TEXT DEFAULT 'general',
            role TEXT,
            content TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    # Add username column if it doesn't exist
    try:
        cursor.execute("ALTER TABLE messages ADD COLUMN username TEXT DEFAULT 'Anonymous'")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()

def save_message(room, role, username, content):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO messages (room, role, username, content)
        VALUES (?, ?, ?, ?)
    ''', (room, role, username, content))
    conn.commit()
    last_id = cursor.lastrowid
    conn.close()
    return last_id

def get_messages(room, limit=50):
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, room, role, username, content, timestamp
        FROM messages
        WHERE room = ?
        ORDER BY id DESC
        LIMIT ?
    ''', (room, limit))
    rows = cursor.fetchall()
    conn.close()
    
    messages = [dict(row) for row in rows]
    messages.reverse()
    return messages

def get_messages_since(room, last_id):
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, room, role, username, content, timestamp
        FROM messages
        WHERE room = ? AND id > ?
        ORDER BY id ASC
    ''', (room, last_id))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def delete_message(msg_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM messages WHERE id = ?', (msg_id,))
    conn.commit()
    conn.close()

def clear_room(room):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM messages WHERE room = ?', (room,))
    conn.commit()
    conn.close()
