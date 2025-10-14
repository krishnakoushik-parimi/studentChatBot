from sqlalchemy import create_engine, text
import os
from dotenv import load_dotenv
load_dotenv()

PG_HOST = os.getenv("POSTGRES_HOST", "localhost")
PG_PORT = os.getenv("POSTGRES_PORT", "5432")
PG_DB = os.getenv("POSTGRES_DB", "studentdb")
PG_USER = os.getenv("POSTGRES_USER", "postgres")
PG_PASS = os.getenv("POSTGRES_PASSWORD", "postgres_password")

engine_url = f"postgresql://{PG_USER}:{PG_PASS}@{PG_HOST}:{PG_PORT}/{PG_DB}"
engine = create_engine(engine_url)

def load_schema():
    """
    Returns: dict {table_name: [col1, col2, ...]}
    """
    q = """
    SELECT table_name, column_name
    FROM information_schema.columns
    WHERE table_schema = 'public'
    ORDER BY table_name, ordinal_position;
    """
    schema = {}
    with engine.connect() as conn:
        rows = conn.execute(text(q)).fetchall()
    for table, col in rows:
        schema.setdefault(table, []).append(col)
    return schema

def get_relevant_schema(user_question, top_n=6):
    import re
    tokens = re.findall(r"\w+", user_question.lower())
    schema = load_schema()
    scores = []
    for table, cols in schema.items():
        score = 0
        name_tokens = re.findall(r"\w+", table.lower())
        for t in tokens:
            if t in name_tokens:
                score += 2
            for c in cols:
                if t in c.lower():
                    score += 1
        scores.append((score, table))
    scores.sort(reverse=True)
    top_tables = [t for s, t in scores[:top_n] if s > 0]
    if not top_tables:
        top_tables = list(schema.keys())[:top_n]
    
    pieces = []
    for t in top_tables:
        pieces.append(f"{t}({', '.join(schema[t])})")

    # common relationships and synonyms
    relationships = """
    Relationships:
    - attendance.student_id -> students.student_id
    - Students’ full name = CONCAT(first_name, ' ', last_name)
    - enrollments.student_id -> students.student_id
    - enrollments.course_id -> courses.course_id
    - courses.program_id -> programs.program_id
    - attendance.student_id -> students.student_id

    Synonyms:
    - "student name" means CONCAT(first_name, ' ', last_name)
    - "absent" means attendance.status = 'Absent'
    - "present" means attendance.status = 'Present'
    - "courses taken by student" means JOIN students → enrollments → courses

    """
    
    return "\n".join(pieces) + "\n" + relationships
