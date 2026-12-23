import os
import sqlite3
import re
from tqdm import tqdm
from dotenv import load_dotenv


load_dotenv()

DB_PATH = os.getenv("DATABASE_PATH")

# --- 1. SCRIPT & MULTI-LINGUAL PATTERNS ---

ARABIC_SCRIPT_PATTERN = re.compile(r'[\u0600-\u06FF]')
LATIN_SCRIPT_PATTERN = re.compile(r'[a-zA-Z]')

DUTCH_MARKERS = re.compile(
    r'\b(niet|maar|geen|voor|naar|mijn|zijn|deze|weer|alles|goed|misschien|'
    r'altijd|nooit|worden|jullie|hebben|wordt|waar|kijken|leven|vragen|'
    r'toen|eigenlijk|omdat|gewoon|zitten|zeggen|maken|alleen|denk)\b',
    re.IGNORECASE
)

FRENCH_MARKERS = re.compile(
    r'\b(avec|dans|pour|mais|faire|cette|aussi|monde|maintenant|'
    r'temps|toujours|jamais|encore|tous|toutes|notre|votre|quelque|'
    r'depuis|pendant|quand|parce|chose|comme|rien|leurs|alors)\b',
    re.IGNORECASE
)

ENGLISH_MARKERS = re.compile(
    r'\b(the|and|that|with|this|they|have|from|what|when|make|about|'
    r'know|will|time|there|think|would|them|people|some|could|like)\b',
    re.IGNORECASE
)

GERMAN_MARKERS = re.compile(
    r'\b(nicht|aber|kein|keine|keinen|für|nach|mein|meine|meinen|dein|deine|'
    r'sein|seine|dieser|diese|dieses|wieder|alles|immer|nie|niemals|werden|'
    r'wird|haben|hatte|waren|woher|wohin|leben|fragen|eigentlich|weil|einfach|'
    r'sitzen|sagen|machen|allein|denke|glauben|heute|nacht|stadt|bruder|'
    r'junge|schon|durch|gegen|ohne|unter|zwischen)\b',
    re.IGNORECASE
)

SPANISH_MARKERS = re.compile(
    r'\b(pero|como|hacer|cuando|donde|ahora|tiempo|siempre|nunca|'
    r'todos|todas|sobre|desde|hasta|entonces|porque|estos|estas|'
    r'nosotros|ustedes|gente|decir|tener|tenemos|quiere|estamos|'
    r'dinero|hermano|calle|barrio|familia)\b',
    re.IGNORECASE
)

ITALIAN_MARKERS = re.compile(
    r'\b(questo|questa|questi|queste|anche|sempre|ancora|tutto|tutti|'
    r'tutte|perche|quando|dove|fare|fatto|hanno|siamo|stiamo|'
    r'nostro|vostro|loro|proprio|allora|niente|adesso|tempo|parlare|'
    r'soldi|fratello|strada|gente)\b',
    re.IGNORECASE
)

DARIJA_ANCHORS = re.compile(
    r'\b(bghit|bghiti|bghina|baghi|baghiya|bghaw|mabghitch|'
    r'kandir|katdir|kaydir|kanbghi|kanbghik|nsiti|nsit|'
    r'khelli|khellina|mcha|mchat|mchaw|chouf|choufi|chof|'
    r'fhem|fhemt|fhemtini|dyal|dyali|dyalna|dyalkom|dyalk|'
    r'hadchi|hadak|hadik|hada|hadi|daba|bezzaf|bzaf|bzaaf|bzf|'
    r'wakha|wa5a|kolchi|koulchi|ga3|g3|walou|walo|safi|mzyan|mezian|'
    r'khouya|khouti|khti|khoya|drari|wlad|s7ab|s7abi|homa|ntouma|'
    r'b7al|3lach|3lash|9bel|chkoun|wa3er|wa3ra|kayn|kayna|makaynch|'
    r'ma3reftch|3reft|3arf|m3aya|m3ak|m3ah|7itach|khass|khassni)\b',
    re.IGNORECASE
)

ARABIZI_NUM_PATTERN = re.compile(
    r'(?<!\w)(?:[a-zA-Z]+[3795][a-zA-Z0-9]*|[3795]+[a-zA-Z]+[a-zA-Z0-9]*)(?!\w)',
    re.IGNORECASE
)


def extract_unique_arabizi_digit_count(match_reason: str) -> int:
    """Robust extraction of the digit count from the harvest reason."""
    if not match_reason:
        return 0
    m = re.search(r'\((\d+)\)', match_reason)
    return int(m.group(1)) if m else 0


# --- 2. AUDIT EVALUATION ---

def audit_song(text: str, match_reason: str) -> tuple[bool, str]:
    if not text or len(text.strip()) < 40:
        return True, "empty_or_too_short"

    # 1. Global Traditional Arabic Script Check
    arabic_chars = len(ARABIC_SCRIPT_PATTERN.findall(text))
    latin_chars = len(LATIN_SCRIPT_PATTERN.findall(text))
    total_alpha = arabic_chars + latin_chars
    if total_alpha > 0 and (arabic_chars / total_alpha) > 0.35:
        return True, f"traditional_arabic_script({arabic_chars / total_alpha:.1%})"

    lines = [line.strip() for line in text.split("\n") if line.strip() and not line.startswith("[")]
    total_lines = len(lines)
    if total_lines == 0:
        return True, "no_valid_lines"

    # 2. Extract Vocabulary Sets
    unique_darija_anchors = {w.lower() for w in DARIJA_ANCHORS.findall(text)}
    unique_arabizi_nums = {w.lower() for w in ARABIZI_NUM_PATTERN.findall(text)}
    unique_darija = unique_darija_anchors | unique_arabizi_nums
    unique_darija_count = len(unique_darija)

    unique_dutch = {w.lower() for w in DUTCH_MARKERS.findall(text)}
    unique_french = {w.lower() for w in FRENCH_MARKERS.findall(text)}
    unique_english = {w.lower() for w in ENGLISH_MARKERS.findall(text)}
    unique_german = {w.lower() for w in GERMAN_MARKERS.findall(text)}
    unique_spanish = {w.lower() for w in SPANISH_MARKERS.findall(text)}
    unique_italian = {w.lower() for w in ITALIAN_MARKERS.findall(text)}

    all_foreign_unique = (
        unique_dutch | unique_french | unique_english | 
        unique_german | unique_spanish | unique_italian
    )
    unique_foreign_count = len(all_foreign_unique)

    # 3. Line Coverage
    arabizi_lines = sum(
        1 for line in lines 
        if DARIJA_ANCHORS.search(line) or ARABIZI_NUM_PATTERN.search(line)
    )
    line_coverage = arabizi_lines / total_lines

    total_signals = unique_darija_count + unique_foreign_count
    if total_signals == 0:
        return True, "zero_identifiable_markers"

    unique_darija_ratio = unique_darija_count / total_signals
    unique_digits_recorded = extract_unique_arabizi_digit_count(match_reason)

    # --- 4. TARGETED RESIDUAL DIASPORA TRAPS (Merged from Script 2) ---
    # Catches tracks where Dutch/German rappers dominate but a few Arabizi digits exist,
    # while explicitly protecting tracks with high digit counts (digits >= 20, e.g. Muslim).
    if unique_digits_recorded < 20:
        if len(unique_dutch) >= 15 and unique_digits_recorded <= 12:
            return True, f"residual_dutch_leak(nl_hits={len(unique_dutch)}, digits={unique_digits_recorded})"
        if len(unique_german) >= 12 and unique_digits_recorded <= 12:
            return True, f"residual_german_leak(de_hits={len(unique_german)}, digits={unique_digits_recorded})"

    # --- 5. TIERED EVALUATION BY UNIQUE DIGIT COUNT (From Script 1) ---
    if unique_digits_recorded <= 10:
        # Minimum distinct Darija vocabulary required
        if unique_darija_count < 4:
            return True, f"strict_low_vocabulary(unique_darija={unique_darija_count}, recorded_digits={unique_digits_recorded})"

        # Strict relative vocabulary boundary (at least 35% must be Darija)
        if unique_foreign_count >= 8 and unique_darija_ratio < 0.35:
            return True, f"strict_foreign_dominant(ratio={unique_darija_ratio:.2f}, darija={unique_darija_count}, foreign={unique_foreign_count})"

        # Strict line coverage
        if line_coverage < 0.20 and unique_foreign_count >= 6:
            return True, f"strict_low_line_coverage(coverage={line_coverage:.1%}, foreign={unique_foreign_count})"

        # Single-language dominance traps
        for lang_name, lang_set in [
            ("dutch", unique_dutch), ("french", unique_french), 
            ("german", unique_german), ("spanish", unique_spanish), 
            ("italian", unique_italian), ("english", unique_english)
        ]:
            if len(lang_set) >= 8 and unique_darija_count <= 4:
                return True, f"strict_{lang_name}_dominant({lang_name}={len(lang_set)}, darija={unique_darija_count})"

    else:
        # BASELINE FILTERING (> 10 unique Arabizi words)
        # Keeps authentic heavily code-switched tracks
        if unique_foreign_count >= 15 and unique_darija_ratio < 0.20:
            return True, f"base_foreign_dominant(ratio={unique_darija_ratio:.2f}, foreign={unique_foreign_count})"
        if line_coverage < 0.12 and unique_foreign_count >= 12:
            return True, f"base_low_coverage(coverage={line_coverage:.1%}, foreign={unique_foreign_count})"

    return False, "valid_darija"


# --- 3. EXECUTE PURGE ---

def purge_foreign_songs():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS leaked_foreign_songs (
            song_id INTEGER PRIMARY KEY,
            artist_id INTEGER,
            artist_name TEXT,
            title TEXT,
            url TEXT,
            raw_lyrics TEXT,
            leak_reason TEXT,
            purged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        SELECT song_id, artist_id, artist_name, title, url, raw_lyrics, match_reason 
        FROM accepted_songs
    """)
    rows = cur.fetchall()
    print(f"[*] Auditing {len(rows):,} accepted tracks...")

    leaked_records = []
    leaked_ids = []

    for s_id, a_id, a_name, title, url, raw_text, reason in tqdm(rows, desc="Purging"):
        is_leak, leak_reason = audit_song(raw_text, reason)

        if is_leak:
            leaked_records.append((s_id, a_id, a_name, title, url, raw_text, leak_reason))
            leaked_ids.append((s_id,))

    if leaked_ids:
        cur.executemany("""
            INSERT OR REPLACE INTO leaked_foreign_songs (song_id, artist_id, artist_name, title, url, raw_lyrics, leak_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, leaked_records)

        cur.executemany("DELETE FROM accepted_songs WHERE song_id = ?", leaked_ids)
        conn.commit()
        print(f"\n[✓] Successfully purged {len(leaked_ids):,} tracks into 'leaked_foreign_songs'.")
    else:
        print("\n[✓] No tracks violated the filtering rules.")

    conn.close()


if __name__ == "__main__":
    purge_foreign_songs()