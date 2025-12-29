from flask import Flask, redirect, request
import requests
import json
import os
import urllib.parse
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)


# Load token store
def load_users():
    if not os.path.exists(os.getenv("OUTLOOK_DATA_FILE")):
        return {}
    return json.load(open(os.getenv("OUTLOOK_DATA_FILE")))


def save_users(data):
    json.dump(data, open(os.getenv("OUTLOOK_DATA_FILE"), "w"), indent=4)
# ---------------------------------------
# 1. UNIVERSAL OUTLOOK CONNECT LINK
# ---------------------------------------
@app.route("/outlook/connect")
def outlook_connect():
    params = {
        "client_id": os.getenv("OUTLOOK_CLIENT_ID"),
        "response_type": "code",
        "redirect_uri": os.getenv("OUTLOOK_REDIRECT_URI"),
        "scope": "offline_access Mail.Read User.Read Mail.Send",
        "response_mode": "query"
    }
    url = os.getenv("OUTLOOK_AUTH_URL") + "?" + urllib.parse.urlencode(params)
    return redirect(url)


# ---------------------------------------
# 2. CALLBACK — AUTOMATIC USER CREATION
# ---------------------------------------
@app.route("/outlook/callback")
def outlook_callback():
    code = request.args.get("code")
    if not code:
        return "Missing code."

    # Exchange code for tokens
    token_data = {
        "client_id": os.getenv("OUTLOOK_CLIENT_ID"),
        "client_secret": os.getenv("OUTLOOK_CLIENT_SECRET"),
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": os.getenv("OUTLOOK_REDIRECT_URI")
    }

    token_res = requests.post(os.getenv("OUTLOOK_TOKEN_URL"), data=token_data).json()

    if "access_token" not in token_res:
        return f"Token exchange failed: {token_res}"

    access = token_res["access_token"]
    refresh = token_res.get("refresh_token")

    # Get user's email (identity)
    headers = {"Authorization": f"Bearer {access}"}
    profile = requests.get(f"{os.getenv('OUTLOOK_GRAPH_URL')}/me", headers=headers).json()

    email = profile.get("mail") or profile.get("userPrincipalName")
    if not email:
        return "Unable to fetch user email."

    # Auto-generate user_id (email-based)
    user_id = email.replace("@", "_").replace(".", "_")

    users = load_users()
    users[user_id] = {
        "email": email,
        "access_token": access,
        "refresh_token": refresh
    }
    save_users(users)

    return f"Outlook connected automatically for {email}!"


if __name__ == "__main__":
    print("Server running on http://localhost:3000")
    app.run(port=3000, debug=True)
