from google_auth_oauthlib.flow import InstalledAppFlow
import pickle

# Step 1: Define the scopes (permissions you want)
SCOPES = ['https://www.googleapis.com/auth/calendar']

# Step 2: Path to your client_secret.json file
CLIENT_SECRET_FILE = 'client_secret.json'  # place your OAuth client JSON here  # <-- save your JSON here

# Step 3: Run the OAuth flow
def get_token():
    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET_FILE, SCOPES)
    
    # This opens a browser window for Google sign-in
    creds = flow.run_local_server(port=8000)

    # Save the credentials for future use
    with open('token.pkl', 'wb') as token_file:
        pickle.dump(creds, token_file)

    print("Access token and refresh token saved to token.pkl")
    print("Access Token:", creds.token)
    print("Refresh Token:", creds.refresh_token)
    print("Token Expiry:", creds.expiry)

if __name__ == '__main__':
    get_token()
