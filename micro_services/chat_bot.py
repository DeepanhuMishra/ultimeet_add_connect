from pymongo import MongoClient
import datetime
from opensearchpy import OpenSearch, RequestsHttpConnection
from requests_aws4auth import AWS4Auth
from openai import OpenAI
import os
import dotenv
from flask import request
import json

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]

def get_last_conversations(user_id, limit=3):
    history = list(
        db.chat_history.find(
            {"user_id": user_id},
            {"_id": 0, "role": 1, "message": 1}
        )
        .sort("created_at", -1)
        .limit(limit * 2)  # user + assistant
    )

    history.reverse()

    conversation_text = ""
    for item in history:
        role = "User" if item["role"] == "user" else "Assistant"
        conversation_text += f"{role}: {item['message']}\n"

    return conversation_text

def save_message(user_id, role, message):
    db.chat_history.insert_one({
        "user_id": user_id,
        "role": role,
        "message": message,
        "created_at": datetime.datetime.utcnow()
    })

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

def build_context(documents, max_chars=4000):
    context = ""
    for i, doc in enumerate(documents):
        chunk = f"\nDocument {i+1}:\n{doc}\n"
        if len(context) + len(chunk) > max_chars:
            break
        context += chunk
    return context

def call_llm(user_query, context, memory):
    prompt = f"""
You are a helpful assistant.

Previous conversation:
{memory}

Answer the user's question using ONLY the context below.
Answer should be informative.
Read the context carefully, it is possible that answer is not directly present but the information required for the answer is present.
Include the metadata (like sender_name, timestamp) in your answer wherever relevant.
Also include the source document metadata for each piece of information you use in your answer such as "media_type", "timestamp", "sender_name", "subject_or_channel" - whereever possible.
If the query can not be answered at all then, say "I don't know". But only when you are sure that question can not be answered with the provided context.

Context:
{context}

Question:
{user_query}
"""+"""
Answer:
{
"answer": "<your answer here>",
"sources": [
{
"media_type": "<media_type>",
"timestamp": "<timestamp>",
"sender_name": "<sender_name>",
"subject_or_channel": "<subject_or_channel>"},
...]
}
"""

    # Example (pseudo-code)
    llm_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = llm_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2
    )

    return (response.choices[0].message.content).replace("json","").replace("```","")

def update_query(memory, user_query):
    prompt = f"""
You are an expert at refining search queries based on conversation history. You are given the last three conversation of a user with the chatbot and the latest query of the bot. Your task is to enhance the user's query for the opensearch document retrieval system by incorporating relevant context from the conversation history.
Here is the conversation history:
{memory}

Here is the user's latest query:
{user_query}

Output must a single line without any explanations or extra text.
Output example:
`What are the key challenges in project management and how to overcome them?`
"""

    llm_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = llm_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2
    )

    return (response.choices[0].message.content).replace("json","").replace("```","")

def chatbot(user_query, user_id, logger):
    client = get_opensearch_client()
    index_name = os.getenv("OPENSEARCH_INDEX_NAME")

    memory = get_last_conversations(user_id=user_id)
    updated_user_query = update_query(memory, user_query)
    documents = retrieve_documents(client, index_name, updated_user_query)

    if not documents:
        return {
            "success": False,
            "message": "No relevant information found.",
            "answer": None
        }, 404

    context = build_context(documents)

    answer = call_llm(user_query, context, memory)

    save_message(user_id, "user", user_query)
    save_message(user_id, "assistant", answer)
    return {
            "success": True,
            "message": "Answer generated successfully",
            "answer": json.loads(answer)
        }, 200

