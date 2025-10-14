# search_cli.py
import os, sys, json, traceback, uuid
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), ".")))

# Import your POC functions - adapt names if needed
from student_chatbot import get_relevant_schema, generate_sql_from_llm, execute_sql_and_print as run_sql


def clean_sql(raw_sql: str) -> str:
    s = (raw_sql or "").strip()
    s = s.replace("```sql", "").replace("```", "").strip()
    if s.lower().startswith("sql\n"):
        s = s[4:].strip()
    elif s.lower().startswith("sql "):
        s = s[3:].strip()
    return s

def process_query(query: str):
    try:
        schema_text = get_relevant_schema(query)
        raw_sql = generate_sql_from_llm(query, schema_text)
        sql = clean_sql(raw_sql)

        if not sql.lower().startswith("select"):
            return {"status": "rejected", "reason": "Only SELECT queries allowed", "sql": sql}

        df = run_sql(sql)
        try:
            rows = df.to_dict(orient="records") if df is not None else []
        except Exception:
            rows = df or []

        # Instead of generate_answer_from_results, just format a short text summary
        answer = f"I found {len(rows)} record(s) for your question." if rows else "No matching records found."

        return {"status": "ok", "query": query, "sql": sql, "rows": rows, "answer": answer}

    except Exception as e:
        return {"status": "error", "error": str(e), "trace": traceback.format_exc()}


def run_server():
    """
    Read one JSON object per line from stdin:
      {"id":"<uuid>","query":"...","include_answer":true}
    Write one JSON object per line to stdout, containing same "id":
      {"id":"<uuid>", "status":"ok", ...}
    """
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            rid = req.get("id", str(uuid.uuid4()))
            q = req.get("query", "")
            include_answer = req.get("include_answer", True)
            out = process_query(q)
            out["id"] = rid
            print(json.dumps(out, ensure_ascii=False), flush=True)
            sys.stdout.flush()
        except Exception as e:
            err = {"status":"error","error":str(e), "trace": traceback.format_exc(), "id": req.get("id", None)}
            print(json.dumps(err, ensure_ascii=False), flush=True)
            sys.stdout.flush()
def main():
    for line in sys.stdin:
        try:
            req = json.loads(line)
            query = req.get("query", "")
            include_answer = req.get("include_answer", True)
            req_id = req.get("id", "")

            # ---- Run your logic (from student_chatbot.py) ----
            schema_text = get_relevant_schema(query)
            sql = generate_sql_from_llm(query, schema_text)
            result_df = run_sql(sql)

            # ---- Build the response JSON ----
            resp = {
                "id": req_id,
                "query": query,
                "sql": sql,
                "data": result_df.to_dict(orient="records"),
            }

            # Optional LLM answer
            if include_answer:
                answer = generate_sql_from_llm(query, result_df)
                resp["answer"] = answer

            # ✅ Print JSON only, no logs or formatting
            print(json.dumps(resp, ensure_ascii=False), flush=True)

        except Exception as e:
            error_json = {"id": req.get("id", ""), "error": str(e)}
            print(json.dumps(error_json), flush=True)


if __name__ == "__main__":
    run_server()
