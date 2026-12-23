import os
import json
import sqlite3
import re
from pathlib import Path
from collections import Counter
from dotenv import load_dotenv


load_dotenv()
DB_PATH = os.getenv("DATABASE_PATH")
ARTISTS_JSON_PATH = os.getenv("ARTISTS_FILE_PATH")
print(f"[*] Using database: {DB_PATH}")

def run_stats():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    stats = {}

    # 1. Seed Artists Metrics
    if os.path.exists(ARTISTS_JSON_PATH):
        with open(ARTISTS_JSON_PATH, "r", encoding="utf-8") as f:
            raw_artists = json.load(f)
            stats["seed_artists"] = len(raw_artists)
    else:
        stats["seed_artists"] = "N/A"

    # Completed Artists in DB
    cur.execute("SELECT COUNT(*), SUM(accepted_count), SUM(rejected_count) FROM completed_artists")
    comp_row = cur.fetchone()
    stats["completed_artists"] = comp_row[0] or 0
    stats["harvest_accepted_raw"] = comp_row[1] or 0
    stats["harvest_rejected_raw"] = comp_row[2] or 0

    # 2. Track-Level Status
    cur.execute("SELECT COUNT(*) FROM accepted_songs")
    stats["accepted_songs_current"] = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM rejected_songs")
    stats["rejected_songs_harvest"] = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM leaked_foreign_songs")
    stats["purged_songs_track_level"] = cur.fetchone()[0]

    # Top Track Purge Reasons
    cur.execute("""
        SELECT SUBSTR(leak_reason, 1, INSTR(leak_reason || '(', '(') - 1) AS flag, COUNT(*) 
        FROM leaked_foreign_songs 
        GROUP BY flag 
        ORDER BY COUNT(*) DESC 
        LIMIT 5
    """)
    stats["track_purge_reasons"] = cur.fetchall()

    # 3. Segment-Level Metrics
    cur.execute("SELECT COUNT(*), COUNT(DISTINCT song_id) FROM song_segments")
    seg_row = cur.fetchone()
    stats["clean_segments_total"] = seg_row[0]
    stats["segmented_parent_songs"] = seg_row[1]

    cur.execute("SELECT COUNT(*) FROM quarantined_segments")
    stats["quarantined_segments_total"] = cur.fetchone()[0]

    # Segment Type Breakdown
    cur.execute("""
        SELECT segment_type, COUNT(*), ROUND(AVG(char_count), 0), ROUND(AVG(line_count), 1)
        FROM song_segments
        GROUP BY segment_type
        ORDER BY COUNT(*) DESC
    """)
    stats["segment_type_dist"] = cur.fetchall()

    # Quarantined Segment Reasons Breakdown
    cur.execute("""
        SELECT quarantine_label, COUNT(*) 
        FROM quarantined_segments 
        GROUP BY quarantine_label 
        ORDER BY COUNT(*) DESC
    """)
    stats["quarantine_label_dist"] = cur.fetchall()

    # Performer Attributions Harvested
    cur.execute("SELECT COUNT(*) FROM song_segments WHERE tagged_artist != ''")
    stats["tagged_performer_segments"] = cur.fetchone()[0]

    # 4. Vocabulary & Token Estimation
    cur.execute("SELECT segment_text FROM song_segments")
    all_texts = cur.fetchall()
    
    total_chars = sum(len(t[0]) for t in all_texts)
    total_words = sum(len(t[0].split()) for t in all_texts)
    stats["total_chars"] = total_chars
    stats["total_words"] = total_words

    # Sample top 10 artists by volume of clean segments
    cur.execute("""
        SELECT artist_name, COUNT(*) as cnt 
        FROM song_segments 
        GROUP BY artist_name 
        ORDER BY cnt DESC 
        LIMIT 10
    """)
    stats["top_artists"] = cur.fetchall()

    conn.close()

    # Output formatted report ready to paste into README
    print("=" * 70)
    print("           DARIJA CORPUS STATISTICAL AUDIT REPORT")
    print("=" * 70)
    print(f"Seed Catalog:")
    print(f"  • Seed Target Artists Listed   : {stats['seed_artists']}")
    print(f"  • Artists Completed/Scraped    : {stats['completed_artists']}")
    print(f"\nTrack-Level Filtering:")
    print(f"  • Harvest Rejected Songs       : {stats['rejected_songs_harvest']:,}")
    print(f"  • Post-Harvest Purged Songs    : {stats['purged_songs_track_level']:,}")
    print(f"  • Final Retained Songs         : {stats['accepted_songs_current']:,}")
    print(f"\nSegment-Level Parsing & Clean Set:")
    print(f"  • Parent Songs Segmented       : {stats['segmented_parent_songs']:,}")
    print(f"  • Active Clean Segments        : {stats['clean_segments_total']:,}")
    print(f"  • Quarantined Segments (Leaks) : {stats['quarantined_segments_total']:,}")
    print(f"  • Featured Artists Attributed  : {stats['tagged_performer_segments']:,}")
    print(f"  • Total Word Count (approx)    : {stats['total_words']:,} words")
    print(f"  • Total Character Count        : {stats['total_chars']:,} chars (~{stats['total_chars'] / (1024*1024):.2f} MB)")

    print(f"\nClean Segment Structural Breakdown:")
    for stype, cnt, avg_c, avg_l in stats["segment_type_dist"]:
        pct = (cnt / stats['clean_segments_total']) * 100
        print(f"  • {stype:<12}: {cnt:6,d} ({pct:5.1f}%) | Avg: {int(avg_c):4d} chars, {avg_l:4.1f} lines")

    print(f"\nQuarantine Category Breakdown:")
    for qlabel, cnt in stats["quarantine_label_dist"]:
        pct = (cnt / (stats['quarantined_segments_total'] or 1)) * 100
        print(f"  • {qlabel:<15}: {cnt:6,d} ({pct:5.1f}%)")

    print(f"\nTop 10 Represented Artists (Clean Segments):")
    for art, cnt in stats["top_artists"]:
        print(f"  • {art:<25}: {cnt:4,d} segments")
    print("=" * 70)

if __name__ == "__main__":
    run_stats()