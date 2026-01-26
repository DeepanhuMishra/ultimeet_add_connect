from pymongo import MongoClient
from opensearchpy import OpenSearch, RequestsHttpConnection
from requests_aws4auth import AWS4Auth
from openai import OpenAI
import os
import dotenv
from flask import request

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]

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
        documents.append(hit["_source"]["content"])

    return documents

def build_context(documents, max_chars=4000):
    context = ""
    for i, doc in enumerate(documents):
        chunk = f"\nDocument {i+1}:\n{doc}\n"
        if len(context) + len(chunk) > max_chars:
            break
        context += chunk
    return context

def call_llm(user_query, context):
    prompt = f"""
You are a helpful assistant.
Answer the user's question using ONLY the context below.
If the answer is not present, say "I don't know".

Context:
{context}

Question:
{user_query}

Answer:
"""

    # Example (pseudo-code)
    llm_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = llm_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2
    )

    return response.choices[0].message.content


def chatbot(user_query, logger):
    client = get_opensearch_client()
    index_name = os.getenv("OPENSEARCH_INDEX_NAME")

    documents = retrieve_documents(client, index_name, user_query)

    if not documents:
        return "No relevant information found."

    context = build_context(documents)

    answer = call_llm(user_query, context)

    return {
            "success": True,
            "message": "Answer generated successfully",
            "answer": answer
        }, 200
