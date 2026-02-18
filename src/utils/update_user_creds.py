import os
import asyncio
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient
import sys
from dotenv import load_dotenv

load_dotenv()

# Adjust path to include project root
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from src.utils.logger_utils import get_logger

logger = get_logger(__name__)

# Config
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.environ.get("MONGO_DB", "ULTIMEET")

async def update_creds():
    client = AsyncIOMotorClient(MONGO_URI)
    db = client[MONGO_DB_NAME]
    access_tokens_col = os.environ.get("ACCESS_TOKENS_COLLECTION", "access_tokens")

    # Provided JSON data converted to Python dict with datetime objects
    user_doc = {
        "user_id": "USER_000",
        "gmail": {
            "email": "deepspn18h@gmail.com",
            "access_token": "ya29.a0ATi6K2u3GsH2wRymacvd7xF7OCOdkOGYZUG9m9f_vDT3gV_WdP1fqyb6lkVoaR0QShd-xWWJJFj0A4pZ9dZelxgHl73xkMPodkTwsBiqslaLxE04RPl7sz4Eef4P2GxiuRSGi-rmfFUmZcI0DuuLXU2e6X6jeJkGiXo-GRMle22JUaWy7vHwqB_cap0YXRLFxD5aeuAaCgYKAfcSARISFQHGX2MiEE-zQJ4b1BSpTrTtMqf3yw0206",
            "refresh_token": "1//0gQHpDeIbfuvbCgYIARAAGBASNwF-L9IrgyhG-elp3VmyDu9uyX2y-5qhoVhX6gYTJTYiijM6CW1f0-M5QgLaOOewfgh4UThThPM",
            "expiry": datetime.fromisoformat("2025-02-01T10:00:00+00:00").isoformat()
        },
        "slack": {
            "access_token": "xoxp-9938430656870-9937028868389-9945689523893-938187556818326f9946c1e30814cb1b",
            "user_id": "U09TK0URJBF",
            "user_name": "deepspn18",
            "team_name": "IndiqAI"
        },
        "outlook": {
            "email": "deepanshu.mishra@indiqai.ai",
            "access_token": "eyJ0eXAiOiJKV1QiLCJub25jZSI6ImRSVHNlN1AwNlVpOUxhVmVDVTl5SVVPb2tRbXdXRXprcTNlcEZ6bzNfV2MiLCJhbGciOiJSUzI1NiIsIng1dCI6InJ0c0ZULWItN0x1WTdEVlllU05LY0lKN1ZuYyIsImtpZCI6InJ0c0ZULWItN0x1WTdEVlllU05LY0lKN1ZuYyJ9.eyJhdWQiOiIwMDAwMDAwMy0wMDAwLTAwMDAtYzAwMC0wMDAwMDAwMDAwMDAiLCJpc3MiOiJodHRwczovL3N0cy53aW5kb3dzLm5ldC81N2JmMWEzNy03MjY5LTQ5YjctYjNhYy02OWE4NmVjYjRmZDkvIiwiaWF0IjoxNzY0OTI3MzMwLCJuYmYiOjE3NjQ5MjczMzAsImV4cCI6MTc2NDkzMjcxOCwiYWNjdCI6MCwiYWNyIjoiMSIsImFpbyI6IkFYUUFpLzhhQUFBQVVDOVdNNFBhMFZrM2I0dzYwMGl1eHN5NlZicmVVbU1HUjcxc0MyNVZMMDhCY3E1citaVzlVUCtZSXcyaEZLWDljaVp1RHA1NWt3WWo2djExK1NZK1VvTzYwQ05DcjF2bTVmUTdpdUdOZmZzV3pxZ05Tak5JSjFmbGs4V0FxT3cycjNTOE5ZckNPR1VYdmhUUVI3ZWt5UT09IiwiYW1yIjpbInB3ZCJdLCJhcHBfZGlzcGxheW5hbWUiOiJVbHRpbWVldCBSZWFkIiwiYXBwaWQiOiJjYTJkODRmNi00YTU3LTQ1YTItYWNmNy0zNzk2NGJiODc2OTEiLCJhcHBpZGFjciI6IjEiLCJmYW1pbHlfbmFtZSI6Ik1pc2hyYSIsImdpdmVuX25hbWUiOiJEZWVwYW5zaHUiLCJpZHR5cCI6InVzZXIiLCJpcGFkZHIiOiIyNDA1OjIwMTo0MDQ5OmMwMzQ6MTg1Ojc0ZWM6YTU5YzoyZWJjIiwibmFtZSI6IkRlZXBhbnNodSBNaXNocmEiLCJvaWQiOiJlNWUyMzJmNC1hZTcyLTRkZmUtOGUxNS1iMDQ5MjRiYzljY2IiLCJwbGF0ZiI6IjMiLCJwdWlkIjoiMTAwMzIwMDRGQTQ4OTZGNyIsInJoIjoiMS5BY1lBTnhxX1YybHl0MG16ckdtb2JzdFAyUU1BQUFBQUFBQUF3QUFBQUFBQUFBREdBRHJHQUEuIiwic2NwIjoiTWFpbC5SZWFkIE1haWwuU2VuZCBVc2VyLlJlYWQgcHJvZmlsZSBvcGVuaWQgZW1haWwiLCJzaWQiOiIwMGI3NzEwOS01MGIxLWUxOTctODE1My01MmUwZGU1OWFmMTciLCJzdWIiOiJDeTQzUmJiY21VYXJiRDMyeGdRVmxMWncydnhEVkNGc0V1Q0tVYVBsbm84IiwidGVuYW50X3JlZ2lvbl9zY29wZSI6IkFTIiwidGlkIjoiNTdiZjFhMzctNzI2OS00OWI3LWIzYWMtNjlhODZlY2I0ZmQ5IiwidW5pcXVlX25hbWUiOiJkZWVwYW5zaHUubWlzaHJhQGluZGlxYWkuYWkiLCJ1cG4iOiJkZWVwYW5zaHUubWlzaHJhQGluZGlxYWkuYWkiLCJ1dGkiOiJWSVJ4bDY0Z3hFLTA5cVVlUkR3R0FBIiwidmVyIjoiMS4wIiwid2lkcyI6WyJiNzlmYmY0ZC0zZWY5LTQ2ODktODE0My03NmIxOTRlODU1MDkiXSwieG1zX2FjZCI6MTc2NDY1OTk3MSwieG1zX2FjdF9mY3QiOiIzIDkiLCJ4bXNfZnRkIjoiTjUxbXRkUlNHNmluM09VMWxnZmp3N0c0OEppUDBMN25scHFMRzRXVFEzZ0JhMjl5WldGemIzVjBhQzFrYzIxeiIsInhtc19pZHJlbCI6IjEgMiIsInhtc19zdCI6eyJzdWIiOiJLcnp6akVMR3FESVk2V01sU0VNSDR6SFJpUUlfa1I3blNEa25yeFNWNkx3In0sInhtc19zdWJfZmN0IjoiMyA0IiwieG1zX3RjZHQiOjE3MzY0MTc4NTMsInhtc190bnRfZmN0IjoiMyA2In0.d8aq5BLNujZJ4ITQs6BTl8OGlqdBbKpfkg39eGGxv7QINDREXtPzIH9gc5R3FhidI2W8mOGuDbsoNfe9t3CVrpIrqJR3wFY2Q-HjzX7C944xaTRFI6hnLwn65mo2ukdUrFqlJSc8ABZtnuQsVD4h9kOdRwMkYAt29ZzlEH8KGsGHosbary2NqJQbA-dwTdJVuKssjkMjLlVHYUMVQTAtP8PkuWgQFoVT3X_rJI1zEM_Sv5IKDxyUte0IrEY2Z2YeJWm0KY-cEZuYccQphQfD5mAoqEl_pnq77nLc2y6J_oXRuIdGXEolHtwVTbW0K-G7vLV6X0oBhh_UFQZoIjz8Ig",
            "refresh_token": "1.AcYANxq_V2lyt0mzrGmobstP2faELcpXSqJFrPc3lku4dpHGADrGAA.BQABAwEAAAADAOz_BQD0_43A9DESzC4mNnNhMi1IX5l0YjyuCrH5u87b4imAq7IEBCQ55bc59Qfck7jiRpZJe3lMuqPafLJb6gqWB2-7HqxGSoPRJr0Q6y3Gi-QAgfoC7TKF-VCR0MGcyfSQnFhcOLv6RNL0JRyPOn3dBoO4DsbTm5YZnh11_EEBqi4DHK_TcsQaj_A0wLO8l6BLwqTxv68-1DMKEexqG4MKCynZmhfAiUvSmsxIlR2ydmmK-rne-5rKSlb74BihuXuHwsKH8Qs92cRB0Aq-fHLXS8JQE8YWmyN_a3qQYWskU48rqXd0pg1rfzU_yzmeuDRIxYhqSHEgx-2QDvRMg-C4DEY0wjhZD2JTaXVjQZUkMSyae_JuyO4LuLIdacJtBJbStGm-IJq11R16uVXJrVnVLZJy5GWZesGf-wjIxXqNzWjfDJ_t9oncKXPv3iGcub5785BAbPI7hYrURWhe5DQ_z100SyEJPbbtgUuIgsspOUCGk6iqHwy5SwtjS6HHmbqOtV3MCMcyLD522cYRjWCL9r7M7pvxOvGFCCWLJP8st-f3nODwMfqkNlB4Iku9gjO5nN1nhaVZAVbfCR89cVmUiYt7PPBXaru-4tH0FZ4EbGXVKBJ-5iVaa5ha1nr0KMrOQn7w1ZlWTyIOVNIJgDtbO7IByna5lEPwmwKccKB6N1s6RPf9IuTxyGe5UZQJ9nE7IeJDDU0aMhTnllLnqdBu25wGxgJKTdyRlA1qds4-4Y1wPU4Lj5N3BKCp0KXn6AzBahvN3dXMRHNjCmavKwzs0rVqg8t1zTDfPZ3aH8qPopg5LtMuBmpxqaLxV8CXTrLufrjLuUilYrgOiaO4vWLpyAn3XkUMah_aBzovMGNtqPc-fHtgJ0SYmfRVsQEedyy06hmx951OCm9Vzhm8FVOUmx1r0QZAkJsRpi38yidSaatUbDwzmo8s1a30buFt8TqHQrudCcmpb6otOnMfqxHeluhBshZoMwgGVq-7EbPlA2UwOgGTnxg0_AH1p-WtL3uGISortPA2HdUb_2XoIOyC5B9CjbCwSKdhCxHuCanDrJK4SWEPmAxk6dTniALsh3KiSLIyuJ22g4orWja6xWlxzD3vbAO0H_Y1T5LAmCkcq1pr7vtZvoHItpmdOwFN7Sk5xokeuavh1nkcsQxwZ9D0fWSPZ4MYN0QBDftoS0_uyE4xBYNp1p2qFxiNZSOGrd5aERK2YloGsm1fRVieKknT1e4p5ECDdrslHkBqcmWcKhDq6CkxHY2c49lzxw29HpQDcfRQ3waVOElzJ3_q-sAsRJrMkYUvdX3S688NA_DSCW79z0QcwBw0gteA3OkfF_zpCKC9tTz0nlureu5YZIcUKuQ-AVVJIC3BeVN3M5_7du3wXqQB9xc",
            "expiry": datetime.fromisoformat("2025-02-05T12:00:00+00:00").isoformat()
        },
        "hubspot": {
            "access_token": "CNiP_uS5MxIRQlNQMl8kQEwrAgQACAkIBwcYus3XdCD2l4pNKLqTlw0yFOlecvfBdXv4lE1c0vagQJiOHNYzOhtCU1AyXyRATCsCDgAIGQYoAQEBATgNOwFCAWtCFFqTkjcfaOn-b4RHlJhVKbAyXMrCSgNuYTJSAFoAYABostmjKXABeAA",
            "refresh_token": "na2-c73c-c7d8-42bd-8512-61fcaa44d378",
            "expiry": "2026-01-08 08:00:59.497138"
        }
    }

    await db[access_tokens_col].update_one({"user_id": user_doc["user_id"]}, {"$set": user_doc}, upsert=True)
    print("\n✅ Access tokens for USER_000 have been updated in MongoDB!")

if __name__ == "__main__":
    asyncio.run(update_creds())
