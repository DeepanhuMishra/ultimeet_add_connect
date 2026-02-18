from openai import OpenAI

# Initialize client (API key via OPENAI_API_KEY env variable)
client = OpenAI(api_key = " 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")

def ask_openai(query):
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "user", "content": query}
        ]
    )

    return response.choices[0].message.content

if __name__ == "__main__":
    query = "Who is Virat Kohli?"
    answer = ask_openai(query)
    print("\nResponse:\n", answer)
