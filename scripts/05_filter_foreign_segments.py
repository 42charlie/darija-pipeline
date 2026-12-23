import os
import sqlite3
import re
from tqdm import tqdm
from dotenv import load_dotenv


load_dotenv()
DB_PATH = os.getenv("DATABASE_PATH")

# --- 1. SCRIPT PATTERNS ---
ARABIC_SCRIPT_PATTERN = re.compile(r'[\u0600-\u06FF]')
LATIN_SCRIPT_PATTERN = re.compile(r'[a-zA-Z]')

# --- 2. EXPANDED DARIJA & ARABIZI ANCHORS ---
DARIJA_ANCHORS = re.compile(
    r'\b(bghit|bghiti|bghina|baghi|baghiya|bghaw|mabghitch|'
    r'kandir|katdir|kaydir|kanbghi|kanbghik|nsiti|nsit|'
    r'khelli|khellina|mcha|mchat|mchaw|chouf|choufi|chof|'
    r'fhem|fhemt|fhemtini|dyal|dyali|dyalna|dyalkom|dyalk|'
    r'hadchi|hadak|hadik|hada|hadi|daba|bezzaf|bzaf|bzaaf|bzf|'
    r'wakha|wa5a|kolchi|koulchi|ga3|g3|walou|walo|safi|mzyan|mezian|'
    r'khouya|khouti|khti|khoya|drari|wlad|s7ab|s7abi|homa|ntouma|'
    r'b7al|3lach|3lash|9bel|chkoun|wa3er|wa3ra|kayn|kayna|makaynch|'
    r'ma3reftch|3reft|3arf|m3aya|m3ak|m3ah|7itach|khass|khassni|'
    r'ghadi|ghada|fayn|fin|hder|hdr|hedro|hdra)\b',
    re.IGNORECASE
)

ARABIZI_NUM_PATTERN = re.compile(
    r'(?<!\w)(?:[a-zA-Z]+[3795][a-zA-Z0-9]*|[3795]+[a-zA-Z]+[a-zA-Z0-9]*)(?!\w)',
    re.IGNORECASE
)

# --- 3. EXPANDED FOREIGN MARKERS (With ici, c'est, tout, monde, etc.) ---
FOREIGN_MARKERS = {
    "french": re.compile(
        r'\b(ici|c\'est|sont|cette|monde|tout|tous|toutes|nous|vous|leur|leurs|'
        r'avec|dans|pour|mais|faire|aussi|maintenant|temps|toujours|jamais|'
        r'encore|notre|votre|quelque|depuis|pendant|quand|parce|chose|comme|'
        r'rien|alors|malgr[eé]|seul|réponse|peuple|tête|têtes|mort|vie|dieu)\b',
        re.IGNORECASE
    ),
    "english": re.compile(
        r'\b(the|and|that|with|this|they|have|from|what|when|make|about|'
        r'know|will|time|there|think|would|them|people|some|could|'
        r'like|just|your|down|never|always)\b',
        re.IGNORECASE
    ),
    "dutch": re.compile(
        r'\b(niet|maar|geen|voor|naar|mijn|zijn|deze|weer|alles|goed|'
        r'misschien|altijd|nooit|worden|jullie|hebben|wordt|waar|kijken|'
        r'leven|vragen|toen|omdat|gewoon|zitten|zeggen|maken|alleen|denk)\b',
        re.IGNORECASE
    ),
    "german": re.compile(
        r'\b(nicht|aber|kein|keine|keinen|für|nach|mein|meine|meinen|dein|'
        r'deine|sein|seine|dieser|diese|dieses|wieder|alles|immer|nie|'
        r'niemals|werden|wird|haben|hatte|waren|woher|wohin|leben|fragen|'
        r'weil|einfach|sitzen|sagen|machen|allein|denke|glauben|heute|nacht)\b',
        re.IGNORECASE
    ),
    "spanish": re.compile(
        r'\b(pero|como|hacer|cuando|donde|ahora|tiempo|siempre|nunca|'
        r'todos|todas|sobre|desde|hasta|entonces|porque|estos|estas|'
        r'nosotros|ustedes|gente|decir|tener|tenemos|quiere|estamos|'
        r'dinero|hermano|calle|barrio|familia)\b',
        re.IGNORECASE
    ),
    "italian": re.compile(
        r'\b(questo|questa|questi|queste|anche|sempre|ancora|tutto|tutti|'
        r'tutte|perche|quando|dove|fare|fatto|hanno|siamo|stiamo|'
        r'nostro|vostro|loro|proprio|allora|niente|adesso|tempo|parlare)\b',
        re.IGNORECASE
    )
}


def evaluate_segment(text: str) -> tuple[bool, str, str]:
    cleaned = text.strip()
    if len(cleaned) < 25:
        return True, "too_short", f"len={len(cleaned)}"

    # 1. Traditional Arabic Script Check
    ar_chars = len(ARABIC_SCRIPT_PATTERN.findall(cleaned))
    lat_chars = len(LATIN_SCRIPT_PATTERN.findall(cleaned))
    total_alpha = ar_chars + lat_chars

    if total_alpha > 0 and (ar_chars / total_alpha) > 0.40:
        return True, "ar_script", f"arabic_ratio={ar_chars/total_alpha:.1%}"

    # 2. Extract Darija / Arabizi anchors
    unique_darija = (
        {w.lower() for w in DARIJA_ANCHORS.findall(cleaned)} | 
        {w.lower() for w in ARABIZI_NUM_PATTERN.findall(cleaned)}
    )
    d_count = len(unique_darija)

    # 3. Extract Foreign Markers
    f_counts = {}
    all_foreign_tokens = set()
    for lang, pat in FOREIGN_MARKERS.items():
        matched = {w.lower() for w in pat.findall(cleaned)}
        f_counts[lang] = len(matched)
        all_foreign_tokens |= matched

    total_foreign_count = len(all_foreign_tokens)
    total_signals = d_count + total_foreign_count

    # --- 4. ZERO DARIJA SIGNAL AUDIT (Solves both reported examples) ---
    if d_count == 0:
        # If a segment has 0 Arabizi digits and 0 Darija grammar words:
        if total_foreign_count >= 2:
            return True, "foreign", f"zero_darija_with_foreign(f_hits={total_foreign_count})"
        if len(cleaned) >= 80 and total_signals == 0:
            return True, "foreign", "zero_identifiable_darija_signals"

    # --- 5. FOREIGN DOMINANCE CHECKS ---
    if f_counts["french"] >= 5 and d_count <= 1:
        return True, "foreign", f"french_dominant(fr={f_counts['french']}, d={d_count})"

    if f_counts["english"] >= 5 and d_count <= 1:
        return True, "foreign", f"english_dominant(en={f_counts['english']}, d={d_count})"

    if f_counts["dutch"] >= 5 and d_count <= 2:
        return True, "foreign", f"dutch_guest(nl={f_counts['dutch']}, d={d_count})"

    if f_counts["german"] >= 5 and d_count <= 2:
        return True, "foreign", f"german_guest(de={f_counts['german']}, d={d_count})"

    if f_counts["spanish"] >= 6 and d_count <= 2:
        return True, "foreign", f"spanish_guest(es={f_counts['spanish']}, d={d_count})"

    if f_counts["italian"] >= 6 and d_count <= 2:
        return True, "foreign", f"italian_guest(it={f_counts['italian']}, d={d_count})"

    if total_signals >= 6 and (d_count / total_signals) < 0.25:
        return True, "foreign", f"foreign_ratio_dominant(ratio={d_count/total_signals:.2f})"

    return False, "darija", "valid_darija"


def append_foreign_purge():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM quarantined_segments")
    prev_quarantined = cur.fetchone()[0]
    print(f"[*] Previously quarantined segments preserved: {prev_quarantined:,}")

    cur.execute("""
        SELECT segment_id, song_id, artist_name, title, segment_index,
               segment_type, raw_header, tagged_artist, segment_text,
               line_count, char_count
        FROM song_segments
    """)
    rows = cur.fetchall()
    print(f"[*] Scanning remaining {len(rows):,} active segments in 'song_segments'...")

    new_quarantine_batch = []
    new_quarantine_ids = []

    for r in tqdm(rows, desc="Purging leaks"):
        seg_id, song_id, artist, title, s_idx, stype, raw_hdr, tag_art, text, lines, chars = r
        is_quarantine, label, reason = evaluate_segment(text)

        if is_quarantine:
            new_quarantine_batch.append((
                seg_id, song_id, artist, title, s_idx, stype, raw_hdr,
                tag_art, text, lines, chars, label, reason
            ))
            new_quarantine_ids.append((seg_id,))

    print(f"\n[*] Newly detected foreign segments to append: {len(new_quarantine_ids):,}")

    if new_quarantine_ids:
        cur.executemany("""
            INSERT OR REPLACE INTO quarantined_segments (
                segment_id, song_id, artist_name, title, segment_index,
                segment_type, raw_header, tagged_artist, segment_text,
                line_count, char_count, quarantine_label, quarantine_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, new_quarantine_batch)

        cur.executemany("DELETE FROM song_segments WHERE segment_id = ?", new_quarantine_ids)
        conn.commit()

    cur.execute("SELECT COUNT(*) FROM song_segments")
    clean_remaining = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM quarantined_segments")
    total_quarantined = cur.fetchone()[0]

    print("=" * 65)
    print(f"[✓] Active clean segments in 'song_segments' : {clean_remaining:,}")
    print(f"[✓] Total segments in 'quarantined_segments'  : {total_quarantined:,}")
    print(f"[✓] Net new segments quarantined in this run : {len(new_quarantine_ids):,}")
    print("=" * 65)

    conn.close()


if __name__ == "__main__":
    append_foreign_purge()
