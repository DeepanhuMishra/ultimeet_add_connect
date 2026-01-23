import os
import json
import datetime
import urllib.parse
from urllib.parse import urlencode
from flask import Flask, request, redirect
import requests
from src.pipeline import IngestionPipeline
from src.services.mongodb_service import MongoDBService
from src.utils.logger_utils import get_logger
from db import user_integrations
import jsonify
from micro_services.user_signup import usersignup
from micro_services.user_login import userlogin
from micro_services.get_people import people
from micro_services.get_projects import projects
from micro_services.get_tasks import tasks
from micro_services.chat_bot import chatbot
import uuid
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
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "openid",
    "email",
    "profile"
]

logger = get_logger(__name__)
mongo_service = MongoDBService()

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

# Chatbot endpoints (code to be written here)
@app.route("/api/chat", methods=["POST"])
def chatbot():
    data = request.get_json()

    user_query = data.get("query")
    resp, status_code = chatbot(user_query, logger)

    return jsonify(resp), status_code

# Signup endpoint (code to be written here)
@app.route("/api/auth/signup", methods=["POST"])
def signup():
    try:
        data = request.get_json()

        email = data.get("email")
        password = data.get("password")
        access_key = data.get("access_key")
        user_name = data.get("user_name")

        if not email or not password:
            return {
                "success": False,
                "message": "Email and password are required"
            }, 400

        user_id = str(uuid.uuid4())
        created_at = datetime.datetime.utcnow()

        # Call login/signup handler
        resp, resp_code = usersignup(email, password, access_key, user_id, created_at, user_name, logger)

        return resp, resp_code

    except Exception as e:
        logger.error(f"Signup failed: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Signup failed"
        }, 500

# Login endpoint (code to be written here)
@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.json

    email = data.get("email")
    password = data.get("password")

    resp, status_code = userlogin(email, password, logger)
    return jsonify(resp), status_code

# Projects endpoint (code to be written here)
@app.route("/api/projects", methods=["POST"])
def get_projects():
    data = request.json
    user_id = data.get("user_id")

    resp, status_code = projects(user_id, logger)
    return jsonify(resp), status_code

# People endpoint (code to be written here)
@app.route("/api/people", methods=["POST"])
def get_people():
    data = request.json
    user_id = data.get("user_id")

    resp, status_code = people(user_id, logger)
    return jsonify(resp), status_code

# Tasks endpoint (code to be written here)
@app.route("/api/tasks", methods=["POST"])
def get_tasks():
    data = request.json
    user_id = data.get("user_id")

    resp, status_code = tasks(user_id, logger)
    return jsonify(resp), status_code

@app.route("/api/ingest_data", methods=["POST"])
def ingest_data():
    try:
        data = request.get_json()

        if not data or "user_id" not in data:
            return {
                "success": False,
                "message": "user_id is required",
                "results": {}
            }, 400

        user_id = data["user_id"]

        user_creds = mongo_service.fetch_user_credentials(user_id)
        if not user_creds:
            return {
                "success": False,
                "message": "User not found",
                "results": {}
            }, 404

        # Run pipeline synchronously
        pipeline = IngestionPipeline(user_id=user_id)
        results = pipeline.run(user_creds)

        # Check if all services failed
        all_failed = all(
            results.get(service) is None or
            (
                isinstance(results.get(service), dict)
                and results.get(service, {}).get("status") == "error"
            )
            for service in ["gmail", "slack", "outlook"]
            if service in user_creds
        )

        has_errors = "errors" in results and results["errors"]

        return {
            "success": not all_failed,
            "message": (
                "Ingestion completed with errors"
                if has_errors
                else "Ingestion completed successfully"
            ),
            "results": results
        }, 200

    except Exception as e:
        logger.error(
            f"Unexpected error in ingest_data: {str(e)}",
            exc_info=True
        )
        return {
            "success": False,
            "message": f"Pipeline initialization failed: {str(e)}",
            "results": {}
        }, 500

@app.route("/gmail_connect")
def gmail_connect():
    try:
       user_id = request.args.get("user_id")
    except:
       user_id = "USER_000"
    if not user_id:
       user_id = "USER_000"


    state_payload = {
        "user_id": user_id,
        "platform": "gmail"
    }

    state = urllib.parse.quote(json.dumps(state_payload))

    params = {
        "response_type": "code",
        "client_id": os.getenv("GMAIL_CLIENT_ID"),
        "redirect_uri": os.getenv("GMAIL_REDIRECT_URI"),
        "scope": " ".join(GMAIL_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state
    }
    return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))


@app.route("/oauth2callback")
def oauth2callback():
    code = request.args.get("code")
    state = request.args.get("state")

    # Decode state
    state_data = json.loads(urllib.parse.unquote(state))
    user_id = state_data["user_id"]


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

    to_save_gmail = {
        "email": email,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expiry": str(datetime.datetime.utcnow() + datetime.timedelta(seconds=expires_in))
    }

    user_integrations.update_one(
        {"user_id": user_id},
        {
            "$set": {
                "gmail": to_save_gmail,
                "updated_at": datetime.datetime.utcnow()
            },
            "$setOnInsert": {
                "user_id": user_id,
                "created_at": datetime.datetime.utcnow()
            }
        },
        upsert=True
    )

    if (access_token and refresh_token):
        return {"message": "Gmail Connected Successfully"},200
    else:
        return {"message": "An issue occured. Try again later."},400

@app.route("/outlook_connect")
def outlook_connect():
    try:
       user_id = request.args.get("user_id")  # or from session / JWT
    except:
       user_id = "USER_000"
    if not user_id:
       user_id = "USER_000"

    state_payload = {
        "user_id": user_id,
        "platform": "outlook"
    }

    state = urllib.parse.quote(json.dumps(state_payload))

    params = {
        "client_id": os.getenv("OUTLOOK_CLIENT_ID"),
        "response_type": "code",
        "redirect_uri": os.getenv("OUTLOOK_REDIRECT_URI"),
        "scope": "offline_access Mail.Read User.Read Mail.Send",
        "response_mode": "query",
        "state": state
    }
    url = os.getenv("OUTLOOK_AUTH_URL") + "?" + urllib.parse.urlencode(params)
    return redirect(url)

@app.route("/outlook/callback")
def callback():
    code = request.args.get("code")
    state = request.args.get("state")

    # Decode state
    state_data = json.loads(urllib.parse.unquote(state))
    user_id = state_data["user_id"]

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
        return {"message": "Email is not found. Try again later."}, 400

    access = token_res["access_token"]
    refresh = token_res.get("refresh_token")

    # Get user's email (identity)
    headers = {"Authorization": f"Bearer {access}"}
    profile = requests.get(f"{os.getenv('OUTLOOK_GRAPH_URL')}/me", headers=headers).json()

    email = profile.get("mail") or profile.get("userPrincipalName")
    if not email:
        return {"message": "Email is not found. Try again later."}, 400

    to_save_outlook = {
        "email": email,
        "access_token": access,
        "refresh_token": refresh,
        "expiry": str(datetime.datetime.utcnow() + datetime.timedelta(seconds=token_res.get("expires_in", 3600)))
    }

    user_integrations.update_one(
        {"user_id": user_id},
        {
            "$set": {
                "outlook": to_save_outlook,
                "updated_at": datetime.datetime.utcnow()
            },
            "$setOnInsert": {
                "user_id": user_id,
                "created_at": datetime.datetime.utcnow()
            }
        },
        upsert=True
    )

    if (access and refresh):
        return {"message": "Outlook Connected Successfully"},200
    else:
        return {"message": "An issue occured. Try again later."},400


@app.route('/slack_connect')
def slack_connect():
    """Start OAuth flow"""
    scope_string = ",".join(SLACK_SCOPES)
    try:
       user_id = request.args.get("user_id")
    except:
       user_id = "USER_000"
    if not user_id:
       user_id = "USER_000"

    state_payload = {
        "user_id": user_id,
        "platform": "slack"
    }

    state = urllib.parse.quote(json.dumps(state_payload))
    auth_url = (
        f"{os.getenv('SLACK_OAUTH_URL')}"
        f"?client_id={os.getenv('SLACK_CLIENT_ID')}"
        f"&user_scope={scope_string}"
        f"&redirect_uri={os.getenv('SLACK_REDIRECT_URI')}"
        f"&state={state}"
    )
    return redirect(auth_url)


@app.route('/callback')
def slack_callback():
    """Handle OAuth callback"""
    global ACCESS_TOKEN, server_should_stop

    code = request.args.get('code')
    error = request.args.get('error')
    try:
        state = request.args.get("state")

        # Decode state
        state_data = json.loads(urllib.parse.unquote(state))
        user_id = state_data["user_id"]
    except:
        user_id = "USER_000"

    # Decode state
    state_data = json.loads(urllib.parse.unquote(state))
    user_id = state_data["user_id"]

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

    #if not data.get('ok'):
    #   return {"message": "Some error occured. Try again later."},400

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

    to_save_slack = {
        "user_id": slack_user_id,
        "user_name": slack_username,
        "access_token": access_token,
        "team_name": team_name,
    }
    user_integrations.update_one(
        {"user_id": user_id},
        {
            "$set": {
                "slack": to_save_slack,
                "updated_at": datetime.datetime.utcnow()
            },
            "$setOnInsert": {
                "user_id": user_id,
                "created_at": datetime.datetime.utcnow()
            }
        },
        upsert=True
    )

    ACCESS_TOKEN = access_token
    server_should_stop = True
    if (access_token):
        return {"message": "Slack Connected Successfully"},200
    else:
        return {"message": "An issue occured. Try again later."},400


@app.route('/oauth-callback')
def oauth_callback():
    # 1. Get the temporary code from the URL
    code = request.args.get('code')
    try:
        state = request.args.get("state")

        # Decode state
        state_data = json.loads(urllib.parse.unquote(state))
        user_id = state_data["user_id"]
    except:
        user_id = "USER_000"

    if not code:
        return "Error: No code provided", 400

    # 2. Prepare the payload for HubSpot
    payload = {
        'grant_type': 'authorization_code',
        'client_id': os.getenv("HUBSPOT_CLIENT_ID"),
        'client_secret': os.getenv("HUBSPOT_CLIENT_SECRET"),
        'redirect_uri': os.getenv("HUBSPOT_REDIRECT_URI"),
        'code': code
    }

    # 3. Exchange code for Access and Refresh tokens
    response = requests.post(
        'https://api.hubapi.com/oauth/v1/token',
        data=payload,
        headers={'Content-Type': 'application/x-www-form-urlencoded'}
    )

    if response.status_code == 200:
        tokens = response.json()

        if(user_id):
            to_save_hubspot = {
                "access_token": tokens["access_token"],
                "refresh_token": tokens["refresh_token"],
                "expiry": str(datetime.datetime.utcnow() + datetime.timedelta(seconds=tokens.get("expires_in", 3600)))
            }
            user_integrations.update_one(
                {"user_id": user_id},
                {
                    "$set": {
                        "hubspot": to_save_hubspot,
                        "updated_at": datetime.datetime.utcnow()
                    },
                    "$setOnInsert": {
                        "user_id": user_id,
                        "created_at": datetime.datetime.utcnow()
                    }
                },
                upsert=True
            )
        # 4. Save tokens to a JSON file
        else:
            with open(os.getenv("HUBSPOT_TOKEN_FILE"), 'w') as f:
                json.dump(tokens, f, indent=4)

        return {"message": "HubSpot Connected Successfully"},200
    else:
        return {"message": "An issue occured. Try again later."},response.status_code

if __name__ == "__main__":
    app.run(port=8000, debug=True)