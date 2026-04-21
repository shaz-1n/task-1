import requests
import sys

BASE_URL = "http://localhost:5001"

def main():
    print("Welcome to the Chatroom CLI!")
    username = input("Enter your name [CLI_User]: ").strip() or "CLI_User"
    room = input("Choose room (normal or bot) [bot]: ").strip().lower() or "bot"

    print(f"\nJoined {room} room as {username}")
    print("Type 'exit' or 'quit' to stop.")
    
    last_id = 0
    while True:
        try:
            # First fetch any new messages waiting for us
            sync_res = requests.get(f"{BASE_URL}/sync", params={'room': room, 'username': username, 'last_id': last_id})
            if sync_res.status_code == 200:
                data = sync_res.json()
                for msg in data.get('messages', []):
                    if msg['id'] > last_id:
                        last_id = msg['id']
                        if msg['username'] != username:
                            print(f"[{msg['username']}]: {msg['content']}")
            
            msg = input("\nYou: ")
            if msg.lower() in ['exit', 'quit']:
                break
            if not msg.strip():
                continue

            response = requests.post(f"{BASE_URL}/send", json={'message': msg, 'room': room, 'username': username})
            if response.status_code != 200:
                print(f"Error: {response.text}")
        except KeyboardInterrupt:
            print("\nExiting...")
            break
        except requests.exceptions.ConnectionError:
            print("Failed to connect to the server. Is web_server.py running?")
            sys.exit(1)

if __name__ == '__main__':
    main()
