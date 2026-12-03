import pickle
from googleapiclient.discovery import build

# Load credentials
with open('token.pkl', 'rb') as token_file:
    creds = pickle.load(token_file)

# Build the service
service = build('calendar', 'v3', credentials=creds)

# List next 10 events
events_result = service.events().list(calendarId='primary', maxResults=10).execute()
events = events_result.get('items', [])

if not events:
    print('No upcoming events found.')
for event in events:
    print(event['summary'], event['start'])
