import os
import sqlite3
import json
from pathlib import Path
from tqdm import tqdm
from dotenv import load_dotenv


load_dotenv()
DB_PATH = os.getenv("DATABASE_PATH")
OUTPUT_DIR = Path(os.getenv("EXPORT_DIR"))
OUTPUT_DIR.mkdir(exist_ok=True)

def export_corpus():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        SELECT segment_id, song_id, artist_name, title, segment_index,
               segment_type, tagged_artist, segment_text, line_count, char_count
        FROM song_segments
        ORDER BY song_id ASC, segment_index ASC
    """)
    rows = cur.fetchall()

    jsonl_path = os.getenv("JSONL_FILENAME")
    txt_path = os.getenv("TXT_FILENAME")

    print(f"[*] Exporting {len(rows):,} active clean segments...")

    with open(jsonl_path, "w", encoding="utf-8") as f_jsonl, \
         open(txt_path, "w", encoding="utf-8") as f_txt:

        for r in tqdm(rows, desc="Writing files"):
            seg_id, song_id, artist, title, s_idx, stype, tag_art, text, lines, chars = r

            # 1. JSONL Export with metadata
            record = {
                "segment_id": seg_id,
                "song_id": song_id,
                "artist": artist,
                "title": title,
                "segment_index": s_idx,
                "segment_type": stype,
                "performer": tag_art if tag_art else artist,
                "char_count": chars,
                "line_count": lines,
                "text": text
            }
            f_jsonl.write(json.dumps(record, ensure_ascii=False) + "\n")

            # 2. Raw Plaintext Export (separated by double newlines for LM pretraining)
            f_txt.write(text.strip() + "\n\n")

    conn.close()
    print("\n" + "=" * 60)
    print("[✓] EXPORT SUCCESSFUL:")
    print(f"    - Structured JSONL : {jsonl_path.resolve()} ({jsonl_path.stat().st_size / (1024*1024):.2f} MB)")
    print(f"    - Plaintext Corpus : {txt_path.resolve()} ({txt_path.stat().st_size / (1024*1024):.2f} MB)")
    print("=" * 60)

if __name__ == "__main__":
    export_corpus()