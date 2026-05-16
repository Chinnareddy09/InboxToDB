import os
import base64
import json
import sqlite3
import pandas as pd
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from google import genai
from google.genai import types
from pydantic import BaseModel

# --- CONFIGURATION ---
SCOPES = ['https://www.googleapis.com/auth/gmail.modify']

# Safeguard: Pulls the DB name from your system environment, defaults to 'receipts_vault.db'
DB_NAME = os.environ.get('RECEIPTS_DB_NAME', 'receipts_vault.db')

# Safeguard: Initializing without an explicit api_key forces the Google GenAI SDK 
# to automatically search your computer's environment variables for 'GEMINI_API_KEY'.
# This keeps your key completely hidden from GitHub.
client = genai.Client() 

# --- 1. GMAIL AUTHENTICATION ---
def get_gmail_service():
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return build('gmail', 'v1', credentials=creds)

# --- 2. DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS receipts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vendor TEXT,
            date TEXT,
            total REAL,
            email_id TEXT UNIQUE
        )
    ''')
    conn.commit()
    conn.close()

# --- 3. HELPER: RECURSIVE ATTACHMENT FINDER ---
def extract_attachments_recursive(parts_list):
    """Deep searches the email structure to find attachments nested in multi-part layers."""
    found_attachments = []
    for part in parts_list:
        filename = part.get('filename')
        mime_type = part.get('mimeType')
        
        if 'parts' in part:
            found_attachments.extend(extract_attachments_recursive(part['parts']))
        elif filename and (mime_type in ['application/pdf', 'image/jpeg', 'image/png']):
            found_attachments.append({
                'id': part['body'].get('attachmentId'),
                'filename': filename,
                'mime_type': mime_type
            })
    return found_attachments

# --- 4. AI EXTRACTION ENGINE ---
def extract_receipt_data(file_bytes, mime_type):
    """Uses Gemini to extract structured JSON directly from receipt bytes."""
    try:
        class ReceiptSchema(BaseModel):
            vendor: str
            date: str
            total: str

        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=[
                types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                "Extract the vendor name, date of purchase, and total amount spent from this receipt."
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ReceiptSchema,
            ),
        )
        
        result = json.loads(response.text)
        
        # Data Sanitization
        raw_total = result.get('total', '0')
        clean_total = ''.join(c for c in raw_total if c.isdigit() or c == '.')
        result['total'] = float(clean_total) if clean_total else 0.0
        return result

    except Exception as e:
        print(f"Error extracting data via Gemini: {e}")
        return None

# --- 5. CORE PIPELINE ---
def process_pipeline():
    service = get_gmail_service()
    init_db()
    
    query = "is:unread has:attachment (receipt OR invoice)"
    results = service.users().messages().list(userId='me', q=query).execute()
    messages = results.get('messages', [])
    
    if not messages:
        print("No new receipts found.")
        return

    print(f"Found {len(messages)} potential receipt emails to inspect...")
    conn = sqlite3.connect(DB_NAME)
    
    for msg in messages:
        msg_id = msg['id']
        message = service.users().messages().get(userId='me', id=msg_id).execute()
        
        payload = message.get('payload', {})
        parts = payload.get('parts', [])
        
        if not parts and 'body' in payload:
            parts = [payload]
            
        attachments = extract_attachments_recursive(parts)
        processed_any = False

        for att in attachments:
            print(f"Processing attachment '{att['filename']}' via Gemini...")
            
            attachment_data = service.users().messages().attachments().get(
                userId='me', messageId=msg_id, id=att['id']).execute()
            
            file_data = base64.urlsafe_b64decode(attachment_data['data'].encode('UTF-8'))
            extracted_data = extract_receipt_data(file_data, att['mime_type'])
            
            if extracted_data:
                df = pd.DataFrame([{
                    'vendor': extracted_data.get('vendor'),
                    'date': extracted_data.get('date'),
                    'total': extracted_data.get('total'),
                    'email_id': msg_id
                }])
                
                try:
                    df.to_sql('receipts', conn, if_exists='append', index=False)
                    print(f" Successfully logged: {extracted_data['vendor']} | ${extracted_data['total']}")
                    processed_any = True
                except sqlite3.IntegrityError:
                    print(f"Skipped: Attachment in Email ID {msg_id} already exists in database.")
                    processed_any = True 
                    
        if processed_any or not attachments:
            service.users().messages().batchModify(
                userId='me',
                body={'ids': [msg_id], 'removeLabelIds': ['UNREAD']}
            ).execute()
                        
    conn.close()
    print("Pipeline run completed.")

if __name__ == '__main__':
    process_pipeline()