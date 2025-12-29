import os
import json
import datetime
from urllib.parse import urlencode
from flask import Flask, request, redirect
import requests
import urllib.parse
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
ACCESS_TOKEN = None
server_should_stop = False
SLACK_SCOPES = [
    "channels:read", 
    "channels:history",
    "groups:read", 
    "groups:history",
    "im:read", 
    "im:history",
    "mpim:read", 
    "mpim:history",
    "users:read"
]
GMAIL_SCOPES = [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/gmail.readonly"
]

def load_users():
    if not os.path.exists(os.getenv("OUTLOOK_DATA_FILE")):
        return {}
    return json.load(open(os.getenv("OUTLOOK_DATA_FILE")))

def save_users(data):
    json.dump(data, open(os.getenv("OUTLOOK_DATA_FILE"), "w"), indent=4)

def save_token(token_data):
    """Save token to file"""
    with open(os.getenv("SLACK_TOKEN_FILE"), 'w') as f:
        json.dump(token_data, f, indent=2)
    print(f"✅ Token saved to {os.getenv('SLACK_TOKEN_FILE')}")

def save_tokens(email, token_data):
    if os.path.exists(os.getenv("GMAIL_TOKENS_FILE")):
        all_tokens = json.load(open(os.getenv("GMAIL_TOKENS_FILE")))
    else:
        all_tokens = {}

    all_tokens[email] = token_data

    with open(os.getenv("GMAIL_TOKENS_FILE"), "w") as f:
        json.dump(all_tokens, f, indent=4)


@app.route("/gmail_connect")
def gmail_connect():
    params = {
        "response_type": "code",
        "client_id": os.getenv("GMAIL_CLIENT_ID"),
        "redirect_uri": os.getenv("GMAIL_REDIRECT_URI"),
        "scope": " ".join(GMAIL_SCOPES),
        "access_type": "offline",
        "prompt": "consent"
    }
    return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))


@app.route("/oauth2callback")
def oauth2callback():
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

@app.route("/outlook_connect")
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

@app.route("/outlook/callback")
def callback():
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

@app.route('/slack_connect')
def slack_connect():
    """Start OAuth flow"""
    scope_string = ",".join(SLACK_SCOPES)
    auth_url = (
        f"{os.getenv('SLACK_OAUTH_URL')}"
        f"?client_id={os.getenv('SLACK_CLIENT_ID')}"
        f"&user_scope={scope_string}"
        f"&redirect_uri={os.getenv('SLACK_REDIRECT_URI')}"
    )
    return redirect(auth_url)


@app.route('/callback')
def slack_callback():
    """Handle OAuth callback"""
    global ACCESS_TOKEN, server_should_stop
    
    code = request.args.get('code')
    error = request.args.get('error')
    
    if error:
        return f"<h1>Error: {error}</h1><p>Authorization failed!</p>"
    
    # Exchange code for token
    response = requests.post(
        os.getenv("SLACK_TOKEN_URL"),
        data={
            'client_id': os.getenv("SLACK_CLIENT_ID"),
            'client_secret': os.getenv("SLACK_CLIENT_SECRET"),
            'code': code,
            'redirect_uri': os.getenv("SLACK_REDIRECT_URI")
        }
    )
    
    data = response.json()
    
    if not data.get('ok'):
        return f"<h1>Error</h1><p>{data.get('error', 'Unknown error')}</p>"
    
    # Extract info
    access_token = data['authed_user']['access_token']
    team_name = data['team']['name']
    slack_user_id = data['authed_user']['id']
    
    # Get username
    user_info_response = requests.get(
        f"{os.getenv('SLACK_API_BASE')}users.info",
        params={"user": slack_user_id},
        headers={"Authorization": f"Bearer {access_token}"}
    )
    user_info = user_info_response.json()
    slack_username = user_info.get('user', {}).get('name', slack_user_id)
    
    # Save token permanently
    token_data = {
        'access_token': access_token,
        'team_name': team_name,
        'slack_username': slack_username,
        'slack_user_id': slack_user_id,
        'authorized_at': datetime.datetime.now().isoformat()
    }
    save_token(token_data)
    
    ACCESS_TOKEN = access_token
    server_should_stop = True
    
    return f"""
    <h1>✅ Successfully Connected!</h1>
    <p>Workspace: <strong>{team_name}</strong></p>
    <p>User: <strong>{slack_username}</strong></p>
    <p>You can close this window now.</p>
    <p><strong>Token saved! You won't need to authorize again.</strong></p>
    """

if __name__ == "__main__":
    app.run(port=8000, debug=True)