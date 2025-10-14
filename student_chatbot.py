import os
from openai import OpenAI
import psycopg2 
from dotenv import load_dotenv
from rag_utils import get_relevant_schema, engine
from sqlalchemy import text
from tabulate import tabulate

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

if not OPENAI_API_KEY:
    raise SystemExit("Please set OPENAI_API_KEY in .env")

OpenAI.api_key = OPENAI_API_KEY

def is_safe_sql(sql: str) -> bool:
    """
    Very conservative: allow only single SELECT queries (no semicolons) and disallow destructive keywords.
    """
    forbidden = ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE", "CREATE", "GRANT", "REVOKE", ";"]
    up = sql.upper()
    if any(token in up for token in forbidden):
        return False
    if not up.strip().startswith("SELECT"):
        return False
    return True

client = OpenAI()

def generate_sql_from_llm(user_query, schema_text, conversation_context=""):
    """
    Generate a single SELECT SQL query from a natural language question.

    conversation_context: string of previous user/assistant messages
    """
    
    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert SQL generator for a student management system. "
                "Only return SQL SELECT statements. Do not provide explanations. "
                "Use table and column names exactly as provided."
            )
        },
        {
            "role": "user",
            "content": f"""
Conversation so far:
{conversation_context}

User question:
{user_query}

Database Schema:
{schema_text}

Rules:
- Only output a single SELECT statement.
- If the user's question cannot be answered with SQL, return: -- NO_SQL_POSSIBLE
- Use joins correctly based on relationships and foreign keys.
"""
        }
    ]

    # Call OpenAI
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=messages,
        temperature=0
    )

    sql = response.choices[0].message.content.strip()

    # Cleaning
    sql = sql.replace("```sql", "").replace("```", "").strip()
    return sql


import pandas as pd

def execute_sql_and_print(sql: str, limit=200):
    """
    Execute a SELECT SQL query safely using the SQLAlchemy engine and return a DataFrame.
    """
    with engine.connect() as conn:
        try:
            # Add limit if missing
            if "LIMIT" not in sql.upper():
                sql = sql.rstrip().rstrip(";") + f" LIMIT {limit}"
            res = conn.execute(text(sql))
            rows = res.fetchall()
            cols = res.keys()

            if not rows:
                return pd.DataFrame()

            df = pd.DataFrame(rows, columns=cols)
            return df

        except Exception as e:
            print("SQL execution error:", e)
            return pd.DataFrame()

def main():
    print("Student Chatbot (type 'exit' to quit')")
    while True:
        q = input("\nYou: ").strip()
        if q.lower() in ["exit", "quit"]:
            break

        schema_text = get_relevant_schema(q)
        sql = generate_sql_from_llm(q, schema_text)

        print("\n--- Generated SQL ---")
        print(sql)

        # --- Clean LLM output ---
        sql = sql.strip()
        sql = sql.replace("```sql", "").replace("```", "").strip()
        if sql.lower().startswith("sql\n"):
            sql = sql[4:].strip()
        elif sql.lower().startswith("sql "):
            sql = sql[3:].strip()

        if sql.strip().startswith("-- NO_SQL_POSSIBLE"):
            print("LLM determined that a SQL query can't answer the question.")
            continue

        # Execute only SELECT statements
        if not sql.lower().startswith("select "):
            print("Rejected generated SQL for safety. Only SELECT statements are allowed.")
            continue

        print("\n--- Executing SQL ---")
        print(sql)
        execute_sql_and_print(sql)

if __name__ == "__main__":
    main()