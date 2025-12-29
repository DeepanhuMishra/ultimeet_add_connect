from flask import Flask, request, redirect
import requests
import json
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# ============================================
# DO NOT EDIT BELOW THIS LINE
# ============================================

app = Flask(__name__)
ACCESS_TOKEN = None
server_should_stop = False


# ============================================
# TOKEN STORAGE FUNCTIONS
# ============================================

def save_token(token_data):
    """Save token to file"""
    with open(os.getenv("SLACK_TOKEN_FILE"), 'w') as f:
        json.dump(token_data, f, indent=2)
    print(f"✅ Token saved to {os.getenv('SLACK_TOKEN_FILE')}")


# ============================================
# OAUTH FLOW
# ============================================

@app.route('/connect')
def connect():
    """Start OAuth flow"""
    scope_string = ",".join(os.getenv("SCOPES").strip("[]").replace("\"", "").split(","))
    auth_url = (
        f"{os.getenv('SLACK_OAUTH_URL')}"
        f"?client_id={os.getenv('SLACK_CLIENT_ID')}"
        f"&user_scope={scope_string}"
        f"&redirect_uri={os.getenv('SLACK_REDIRECT_URI')}"
    )
    return redirect(auth_url)


@app.route('/callback')
def callback():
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
        'authorized_at': datetime.now().isoformat()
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
    print("Server running on http://localhost:3001")
    app.run(port=3001, debug=True)