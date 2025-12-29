import os
import json
import datetime
from urllib.parse import urlencode
from flask import Flask, request, redirect
import requests
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)


def save_tokens(email, token_data):
    if os.path.exists(os.getenv("GMAIL_TOKENS_FILE")):
        all_tokens = json.load(open(os.getenv("GMAIL_TOKENS_FILE")))
    else:
        all_tokens = {}

    all_tokens[email] = token_data

    with open(os.getenv("GMAIL_TOKENS_FILE"), "w") as f:
        json.dump(all_tokens, f, indent=4)


@app.route("/connect")
def connect():
    params = {
        "response_type": "code",
        "client_id": os.getenv("GMAIL_CLIENT_ID"),
        "redirect_uri": os.getenv("GMAIL_REDIRECT_URI"),
        "scope": " ".join(os.getenv("GMAIL_SCOPES")),
        "access_type": "offline",
        "prompt": "consent"
    }
    return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))


@app.route("/oauth2callback")
def oauth_callback():
    code = request.args.get("code")

    token_res = requests.post(
        os.getenv("GMAIL_TOKEN_ENDPOINT"),
        data={
            "code": code,
            "client_id": os.getenv("GMAIL_CLIENT_ID"),
            "client_secret": os.getenv("GMAIL_CLIENT_SECRET"),
            "redirect_uri": os.getenv("GMAIL_REDIRECT_URI"),
            "grant_type": "authorization_code"
        }
    ).json()

    access_token = token_res["access_token"]
    refresh_token = token_res["refresh_token"]
    expires_in = token_res["expires_in"]

    # fetch user email
    userinfo = requests.get(
        "https://openidconnect.googleapis.com/v1/userinfo",
        headers={"Authorization": f"Bearer {access_token}"}
    ).json()

    email = userinfo["email"]

    # save tokens to file
    save_tokens(email, {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expiry": str(datetime.datetime.utcnow() + datetime.timedelta(seconds=expires_in))
    })

    return f"Connected Gmail for {email}! Tokens saved."


if __name__ == "__main__":
    app.run(port=8000, debug=True)