import os
from dotenv import load_dotenv
import database
from server import app

if __name__ == '__main__':
    load_dotenv()
    database.init_db()
    app.run(host='0.0.0.0', port=5001, debug=True)
