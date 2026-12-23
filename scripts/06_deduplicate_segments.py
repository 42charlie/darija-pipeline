import os
import sqlite3
import re
from tqdm import tqdm
from dotenv import load_dotenv


load_dotenv()
DB_PATH = os.getenv("DATABASE_PATH")

def normalize_text_for_dedup(text: str) -> str:
    """Normalizes text by removing non-alphanumeric punctuation and collapsing whitespace."""
    cleaned = text.lower()
    cleaned = re.sub(r'[^\w\s]', '', cleaned)
    return re.sub(r'\s+', ' ', cleaned).strip()

def deduplicate_segments(mode: str = "intra_song"):
    """
    mode='intra_song': Deduplicates repeated choruses/verses inside each individual track.
    mode='global': Deduplicates across the entire corpus.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS quarantined_segments (
            segment_id INTEGER PRIMARY KEY,
            song_id INTEGER,
            artist_name TEXT,
            title TEXT,
            segment_index INTEGER,
            segment_type TEXT,
            raw_header TEXT,
            tagged_artist TEXT,
            segment_text TEXT,
            line_count INTEGER,
            char_count INTEGER,
            quarantine_label TEXT,
            quarantine_reason TEXT,
            purged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        SELECT segment_id, song_id, artist_name, title, segment_index,
               segment_type, raw_header, tagged_artist, segment_text,
               line_count, char_count
        FROM song_segments
        ORDER BY song_id ASC, segment_index ASC
    """)
    rows = cur.fetchall()
    print(f"[*] Auditing {len(rows):,} segments for duplicates (mode='{mode}')...")

    seen = set()
    to_quarantine = []
    to_delete_ids = []

    for r in tqdm(rows, desc="Finding duplicates"):
        seg_id, song_id, artist, title, s_idx, stype, raw_hdr, tag_art, text, lines, chars = r
        norm = normalize_text_for_dedup(text)

        # Ignore micro-texts to avoid false collisions
        if len(norm) < 15:
            continue

        dedup_key = (song_id, norm) if mode == "intra_song" else norm

        if dedup_key in seen:
            reason = f"intra_song_repeated_{stype}" if mode == "intra_song" else "cross_song_duplicate"
            to_quarantine.append((
                seg_id, song_id, artist, title, s_idx, stype, raw_hdr,
                tag_art, text, lines, chars, "duplicate", reason
            ))
            to_delete_ids.append((seg_id,))
        else:
            seen.add(dedup_key)

    print(f"\n[*] Identified {len(to_delete_ids):,} redundant duplicate segments.")

    if to_delete_ids:
        cur.executemany("""
            INSERT OR REPLACE INTO quarantined_segments (
                segment_id, song_id, artist_name, title, segment_index,
                segment_type, raw_header, tagged_artist, segment_text,
                line_count, char_count, quarantine_label, quarantine_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, to_quarantine)

        cur.executemany("DELETE FROM song_segments WHERE segment_id = ?", to_delete_ids)
        conn.commit()

    cur.execute("SELECT COUNT(*) FROM song_segments")
    remaining_clean = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM quarantined_segments WHERE quarantine_label = 'duplicate'")
    total_duplicates_quarantined = cur.fetchone()[0]

    print("=" * 65)
    print(f"[✓] Clean unique segments remaining in 'song_segments' : {remaining_clean:,}")
    print(f"[✓] Duplicate segments quarantined                      : {total_duplicates_quarantined:,}")
    print("=" * 65)

    conn.close()

if __name__ == "__main__":
    # Use mode="intra_song" to drop repeated choruses per track
    # Use mode="global" if you want 100% unique segments across the whole DB
    deduplicate_segments(mode="global")
