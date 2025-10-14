import streamlit as st
from student_chatbot import generate_sql_from_llm, get_relevant_schema
import pandas as pd
import psycopg2
import os
import sys
from dotenv import load_dotenv
from openai import OpenAI

# importing modules from directory
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Loading .env from project root
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
load_dotenv(dotenv_path=os.path.join(project_root, ".env"))

# Initialize OpenAI client
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

st.set_page_config(page_title="Student Chatbot", layout="centered")
st.title("Student Chatbot")

# ---- Database Connection ----
def get_connection():
    return psycopg2.connect(
        dbname=os.getenv("POSTGRES_DB"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        host=os.getenv("POSTGRES_HOST"),
        port=os.getenv("POSTGRES_PORT", "5432")
    )

# ---- Run SQL safely ----
def run_sql(sql):
    try:
        conn = get_connection()
        df = pd.read_sql_query(sql, conn)
        conn.close()
        return df
    except Exception as e:
        st.error(f"SQL execution error: {e}")
        return None

def generate_answer_from_results(user_query, df, conversation_context=""):
    """
    Generates a human-friendly answer using the query results,
    taking into account previous conversation context.
    """
    if df is None or df.empty:
        return "I couldn’t find any relevant records for that question."

    # Convert dataframe to a readable string
    data_preview = df.head(15).to_markdown(index=False)

    prompt = f"""
You are a helpful assistant answering questions for a student management system.

Conversation so far:
{conversation_context}

Current user question:
{user_query}

Here are the query results from the database (first 15 rows only):
{data_preview}

Explain the results clearly and naturally, as if you're talking to the user.
Be concise and friendly.
"""

    response = client.responses.create(
        model="gpt-4.1-mini",
        input=prompt
    )
    return response.output_text.strip()


# ---- UI Chat Interface ----
if "history" not in st.session_state:
    st.session_state.history = []
# ---- Display previous chat history ----
for role, message in st.session_state.history:
    st.chat_message(role).write(message)

user_query = st.chat_input("Ask about students, fees, or courses...")

if user_query:
    # Display user message
    st.chat_message("user").write(user_query)

    # Generate SQL
    schema_text = get_relevant_schema(user_query)
    # Combine past context (optional for continuity)
    conversation_context = "\n".join([
        f"User: {u}\nAssistant: {a}" 
        for u, a in st.session_state.history if u != "system"
    ])

    sql = generate_sql_from_llm(user_query, schema_text, conversation_context)


    # --- Clean LLM output ---
    sql_clean = sql.strip()
    sql_clean = sql_clean.replace("```sql", "").replace("```", "").strip()
    if sql_clean.lower().startswith("sql\n"):
        sql_clean = sql_clean[4:].strip()
    elif sql_clean.lower().startswith("sql "):
        sql_clean = sql_clean[3:].strip()

    if sql_clean.strip().startswith("-- NO_SQL_POSSIBLE"):
        st.chat_message("assistant").write("LLM determined that a SQL query can't answer the question.")
    else:
        # --- Execute only SELECT statements ---
        if sql_clean.lower().startswith("select "):
            df = run_sql(sql_clean)
            # Generate human-style answer
            if df is not None:
                answer = generate_answer_from_results(user_query, df)
                st.chat_message("assistant").write(answer)
                # Optional: view raw data
                with st.expander("📊 View Raw Data"):
                    st.dataframe(df)
        else:
            st.chat_message("assistant").write("Only SELECT queries are allowed for safety.")

    # Save to session history
    st.session_state.history.append(("user", user_query))
    st.session_state.history.append(("assistant", answer))
