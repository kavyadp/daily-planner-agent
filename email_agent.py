import os
import json
import base64
import re
from datetime import datetime
from dotenv import load_dotenv
from groq import Groq
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

load_dotenv()

# ── Gmail API Setup ──────────────────────────────────────
SCOPES = [
    'https://www.googleapis.com/auth/gmail.readonly',
    'https://www.googleapis.com/auth/gmail.send'
]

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

# ── Schedule storage ─────────────────────────────────────
schedule = []

# ── Tool Functions ───────────────────────────────────────
def get_current_time():
    now = datetime.now()
    return {
        "current_time": now.strftime("%Y-%m-%d %H:%M"),
        "day": now.strftime("%A")
    }

def read_emails(max_results=5):
    """Fetch recent unread emails from Gmail."""
    try:
        service = get_gmail_service()
        results = service.users().messages().list(
            userId='me',
            labelIds=['INBOX', 'UNREAD'],
            maxResults=max_results
        ).execute()

        messages = results.get('messages', [])
        if not messages:
            return {"emails": [], "message": "No unread emails found!"}

        emails = []
        for msg in messages:
            txt = service.users().messages().get(
                userId='me',
                id=msg['id'],
                format='full'
            ).execute()

            payload = txt['payload']
            headers = payload.get('headers', [])

            subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'No Subject')
            sender  = next((h['value'] for h in headers if h['name'] == 'From'), 'Unknown')
            date    = next((h['value'] for h in headers if h['name'] == 'Date'), 'Unknown')

            # Get email body
            body = ""
            if 'parts' in payload:
                for part in payload['parts']:
                    if part['mimeType'] == 'text/plain':
                        data = part['body'].get('data', '')
                        body = base64.urlsafe_b64decode(data).decode('utf-8')
                        break
            elif 'body' in payload:
                data = payload['body'].get('data', '')
                if data:
                    body = base64.urlsafe_b64decode(data).decode('utf-8')

            emails.append({
                "id":      msg['id'],
                "subject": subject,
                "from":    sender,
                "date":    date,
                "body":    body[:500]  # first 500 chars
            })

        return {"emails": emails, "count": len(emails)}

    except Exception as e:
        return {"error": str(e)}

def add_to_schedule(task_name, start_time, end_time, priority):
    """Add a task to the schedule."""
    schedule.append({
        "task":     task_name,
        "start":    start_time,
        "end":      end_time,
        "priority": priority
    })
    return {"success": True, "message": f"Added '{task_name}' from {start_time} to {end_time}"}

def draft_reply(email_id, reply_text):
    """Draft a reply — shows it to user for confirmation before sending."""
    return {
        "email_id":   email_id,
        "draft":      reply_text,
        "status":     "draft_ready",
        "message":    "Draft ready. Waiting for your confirmation to send."
    }

def send_email(email_id, reply_text):
    """Send a reply email after user confirms."""
    try:
        service = get_gmail_service()

        # Get original email to extract reply-to info
        original = service.users().messages().get(
            userId='me',
            id=email_id,
            format='full'
        ).execute()

        headers = original['payload'].get('headers', [])
        to      = next((h['value'] for h in headers if h['name'] == 'From'), '')
        subject = next((h['value'] for h in headers if h['name'] == 'Subject'), '')
        if not subject.startswith('Re:'):
            subject = f"Re: {subject}"

        # Build the email
        from email.mime.text import MIMEText
        message     = MIMEText(reply_text)
        message['to']      = to
        message['subject'] = subject
        raw         = base64.urlsafe_b64encode(message.as_bytes()).decode()

        service.users().messages().send(
            userId='me',
            body={'raw': raw, 'threadId': original['threadId']}
        ).execute()

        return {"success": True, "message": f"Email sent to {to}"}

    except Exception as e:
        return {"error": str(e)}

def process_tool_call(tool_name, tool_input):
    if tool_name == "get_current_time":
        return get_current_time()
    elif tool_name == "read_emails":
        return read_emails(**tool_input)
    elif tool_name == "add_to_schedule":
        return add_to_schedule(**tool_input)
    elif tool_name == "draft_reply":
        return draft_reply(**tool_input)
    elif tool_name == "send_email":
        return send_email(**tool_input)

# ── Tool definitions ─────────────────────────────────────
tools = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "Get current date and time",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_emails",
            "description": "Read recent unread emails from Gmail inbox",
            "parameters": {
                "type": "object",
                "properties": {
                    "max_results": {"type": "integer", "description": "Number of emails to fetch, use 5"}
                },
                "required": ["max_results"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_schedule",
            "description": "Add a task or meeting found in emails to the daily schedule",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_name":  {"type": "string"},
                    "start_time": {"type": "string", "description": "HH:MM format"},
                    "end_time":   {"type": "string", "description": "HH:MM format"},
                    "priority":   {"type": "string", "enum": ["high", "medium", "low"]}
                },
                "required": ["task_name", "start_time", "end_time", "priority"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "draft_reply",
            "description": "Draft a reply to an email. Always draft first, never send directly.",
            "parameters": {
                "type": "object",
                "properties": {
                    "email_id":   {"type": "string"},
                    "reply_text": {"type": "string"}
                },
                "required": ["email_id", "reply_text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "send_email",
            "description": "Send a reply ONLY after user confirms. Never call this without confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "email_id":   {"type": "string"},
                    "reply_text": {"type": "string"}
                },
                "required": ["email_id", "reply_text"]
            }
        }
    }
]

# ── Agent loop ───────────────────────────────────────────
def run_email_agent():
    client = Groq(api_key=os.getenv("GROQ_API_KEY"))

    system_prompt = """You are a smart personal email assistant agent. Your job is to:
1. Call get_current_time to know the current time
2. Call read_emails to fetch unread emails
3. Summarize each email clearly (who sent it, what it's about)
4. Find any action items or deadlines → call add_to_schedule for each
5. For each email that needs a reply → call draft_reply with a professional response
6. Show the draft to the user and wait for confirmation
7. Only call send_email after user says YES

Important rules:
- NEVER send an email without showing the draft first
- Always be professional in replies
- Extract deadlines from emails and add them to schedule"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user",   "content": "Check my emails, summarize them, find action items, and draft replies for emails that need responses."}
    ]

    pending_drafts = {}  # store drafts waiting for confirmation

    while True:
        try:
            response = client.chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=messages,
                tools=tools,
                tool_choice="auto",
                max_tokens=4096
            )
        except Exception as e:
            # Llama sometimes emits bad tool syntax — retry once
            if "tool_use_failed" in str(e):
                print("  ⚠️  Model glitched on a tool call, retrying...")
                continue
            raise

        msg = response.choices[0].message

        # Agent finished
        if not msg.tool_calls:
            print("\n" + "="*50)
            print(msg.content)
            print("="*50)

            # Ask about pending drafts
            if pending_drafts:
                print("\n📧 PENDING EMAIL DRAFTS:")
                for email_id, draft in pending_drafts.items():
                    print(f"\n{'-'*40}")
                    print(f"Draft reply:\n{draft}")
                    confirm = input("\n➤ Send this reply? (yes/no): ").strip().lower()
                    if confirm == "yes":
                        result = send_email(email_id, draft)
                        if result.get("success"):
                            print("✅ Email sent!")
                        else:
                            print(f"❌ Error: {result.get('error')}")
                    else:
                        print("⏭️  Skipped.")
            break

        # Process tool calls
        messages.append({
            "role": "assistant",
            "content": msg.content,
            "tool_calls": msg.tool_calls
        })

        for tool_call in msg.tool_calls:
            tool_name  = tool_call.function.name
            tool_input = json.loads(tool_call.function.arguments)

            print(f"  🔧 {tool_name}")
            result = process_tool_call(tool_name, tool_input)

            # Store drafts for confirmation
            if tool_name == "draft_reply":
                pending_drafts[tool_input["email_id"]] = tool_input["reply_text"]
                print(f"     📝 Draft created for email {tool_input['email_id'][:10]}...")

            messages.append({
                "role":        "tool",
                "tool_call_id": tool_call.id,
                "content":     json.dumps(result)
            })

# ── Main ─────────────────────────────────────────────────
if __name__ == "__main__":
    print("="*50)
    print("     EMAIL PLANNER AGENT 📧")
    print("="*50)
    print("\n🔐 Connecting to Gmail...\n")
    run_email_agent()