import base64
from pymongo import MongoClient
from opensearchpy import OpenSearch, RequestsHttpConnection
from requests_aws4auth import AWS4Auth
from openai import OpenAI
import os
import json
import requests

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
access_tokens_col = db["access_tokens"]
projects_col = db["projects"]

def get_opensearch_client():
    credentials = os.getenv("AWS_OPENSEARCH_HOST")
    region = os.getenv("AWS_OPENSEARCH_REGION")

    awsauth = AWS4Auth(
        os.getenv("AWS_OPENSEARCH_ACCESS_KEY"),
        os.getenv("AWS_OPENSEARCH_SECRET_KEY"),
        region,
        "es",
        session_token=None
    )

    client = OpenSearch(
        hosts=[{"host": credentials, "port": 443}],
        http_auth=awsauth,
        use_ssl=True,
        verify_certs=True,
        connection_class=RequestsHttpConnection,
        timeout=30
    )

    return client

def retrieve_documents(client, index_name, user_query, top_k=5):
    query = {
        "size": top_k,
        "query": {
            "multi_match": {
                "query": user_query,
                "fields": ["conversation_body^3", "subject_or_channel^2", "sender_name"],
                "type": "best_fields"
            }
        }
    }

    response = client.search(index=index_name, body=query)

    documents = []
    for hit in response["hits"]["hits"]:
        src = hit["_source"]
        documents.append({
            "score": hit["_score"],
            "media_type": src.get("media_type"),
            "timestamp": src.get("timestamp"),
            "sender_name": src.get("sender_name"),
            "subject_or_channel": src.get("subject_or_channel"),
            "conversation_body": src.get("conversation_body")
        })

    return documents

def build_draft_mail_prompt(task_detail, project, context, mail_update=None):
    prompt = f"""
You are an assistant helping draft professional work emails.

You will be given:
- Task details
- Project details
- Relevant past conversations
- An optional update from the user

Your goal is to:
1. Draft a clear email subject
2. Draft a professional, polite, and action-oriented email body

Rules:
- The email must sound natural and human.
- If an update is provided, incorporate it clearly.
- If no update is provided, write a generic but useful status mail.
- Do not invent dates, deadlines, or facts.
- Use urgency where appropriate.
- Do NOT mention internal systems or tools.

Task details:
{task_detail}

Project details:
{project}

Relevant conversations:
{context}

Optional update:
{mail_update}

Return ONLY valid JSON in the following format:

{{
  "subject": "<email subject>",
  "body": "<email body>"
}}

"""
    return prompt
    
def call_llm_for_mail(prompt):
    # Example (pseudo-code)
    llm_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = llm_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2
    )

    return (response.choices[0].message.content).replace("json","").replace("```","")

def build_context(documents, max_chars=4000):
    context = ""
    for i, doc in enumerate(documents):
        chunk = f"\nDocument {i+1}:\n{doc}\n"
        if len(context) + len(chunk) > max_chars:
            break
        context += chunk
    return context

def create_gmail_draft(gmail_token, to_email, subject, body):
    access_token = gmail_token["access_token"]

    message = f"""To: {to_email}
Subject: {subject}

{body}
"""

    encoded_message = base64.urlsafe_b64encode(
        message.encode("utf-8")
    ).decode("utf-8")

    payload = {
        "message": {
            "raw": encoded_message
        }
    }

    response = requests.post(
        "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        },
        json=payload
    )

    if response.status_code not in [200, 201]:
        raise Exception("Failed to create Gmail draft")

    return response.json()["id"]


def draft_task_mail(
    user_id,
    to_email,
    task_detail,
    mail_update=None,
    logger=None
):
    try:
        # 1. Fetch gmail token
        token_doc = access_tokens_col.find_one({"user_id": user_id})
        if not token_doc or "gmail" not in token_doc:
            return {
                "success": False,
                "message": "Gmail is not connected for this user"
            }, 400

        gmail_token = token_doc["gmail"]

        # 2. Fetch OpenSearch context (global)
        os_client = get_opensearch_client()
        documents = retrieve_documents(
            os_client,
            os.getenv("OPENSEARCH_INDEX_NAME"),
            task_detail["task_description"],
            top_k=3
        )
        context = build_context(documents)

        # 3. Fetch project details
        project = projects_col.find_one(
            {"project_id": task_detail["project_id"]},
            {"_id": 0}
        )

        # 4. Build LLM prompt
        prompt = build_draft_mail_prompt(
            task_detail,
            project,
            context,
            mail_update
        )

        llm_response = call_llm_for_mail(prompt)
        mail_data = json.loads(llm_response)

        # 5. Create Gmail draft
        draft_id = create_gmail_draft(
            gmail_token,
            to_email,
            mail_data["subject"],
            mail_data["body"]
        )

        return {
            "success": True,
            "message": "Mail drafted successfully",
            "draft_id": draft_id,
            "preview": mail_data
        }, 200

    except Exception as e:
        logger.error(f"Error drafting mail: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to draft mail"
        }, 500
