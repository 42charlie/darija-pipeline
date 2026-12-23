import os
import sqlite3
import re
from tqdm import tqdm
from dotenv import load_dotenv


load_dotenv()

DB_PATH = os.getenv("DATABASE_PATH")

# 1. Broad structural stem regex capturing common typos and variants
STRUCTURAL_STEM_RE = re.compile(
    r'\b('
    # Verse variants (including plural and direct Roman numerals like VerseII)
    r'couplets?|coulpet|couplat|coupet\d*|copl[eé]\d*|coupler|ouplet\d*|'
    r'verses?|vesre\d*|verste\d*|verset\d*|verso\d*|strofa\d*|passage|part\s*[0-9ivx]+|'
    # Chorus variants (including refraine, refraint, plurals)
    r'refrains?|refraine|refraint|refraind|rafrain|refrin|refarin|refein|refrein|'
    r'chorus(?:es)?|hook|coro|estribillo\d*|ritornello|'
    # Transition / Intro / Outro variants
    r'intro|ntro|outro|autro|outrou|utro|pont|bridge|skit|interlude|'
    r'pr[eé][- ]?refrain|post[- ]?refrain|pr[eé][- ]?chorus|post[- ]?chorus|'
    r'pr[eé][- ]?hook|post[- ]?hook|pr[eé][- ]?verse|post[- ]?verse|'
    r'tag|producer\s+tag|'
    # Arabic structural forms
    r'اللازمة|المقطع|مقطع|الدخلة|دخلة|الخرجة|خرجة|جسر|مقدمة|أوترو|اوترو|انترو'
    r')\b',
    re.IGNORECASE
)

# 2. Bracketed text that represents audio annotations or transcription noise (NOT headers, NOT lyrics)
METADATA_AND_SAMPLE_TAGS = re.compile(
    r'^\s*\[\s*('
    r'\?+|'                                      # [?], [???]
    r'sample.*|phase\s+sampl[eé]e.*|'             # [Sample], [Phase samplée]
    r'scratch.*|phases?\s+scratch[eé]es?.*|'      # [Scratch], [Phases scratchées]
    r'dialogue.*|paroles?.*|songtext.*|letra.*|'  # [Dialogue entre...], [Letra de...]
    r'laughs|rires|applause|music|speech|break.*|'# [Laughs], [Music], [Break]
    r'the\s+lyrics.*|avis\s+d.*'                  # [The lyrics of...], [Avis d'une personne]
    r')\s*\]\s*$',
    re.IGNORECASE
)

GENIUS_SCRAPE_ARTIFACTS = re.compile(
    r'(?:'
    r'^\d+\s+contributors?\b|'
    r'\blyrics\s*$|'
    r'^songtekst\s+van\b|'
    r'^paroles\s+de\b|'
    r'^letra\s+de\b|'
    r'^\[\s*(?:lyrics|paroles|songtekst|letra)\b|'
    r'^embed\b|'
    r'^\d*translate\b'
    r')',
    re.IGNORECASE
)

# Punctuation to clean when inspecting headers
PUNCT_STRIP = re.compile(r'^[\[\(\*#\s\-_]+|[\]\)\*#\s\-_:]+$')
# Matches (x2), x3, 2x, as well as glued variants like "Chorusx2", "refrainX4"
MULTIPLIER_RE = re.compile(r'(?:(?<=[a-zA-Z\s])\d*\s*[xX]\s*\d*|\b\d+\s*[xX]\b|[xX]\s*\d+\b)')
ORDINALS_RE = re.compile(r'\b\d+(?:[èe]me|er|ème|nd|rd|th|st)\b', re.IGNORECASE)


def normalize_segment_type(matched_stem: str) -> str:
    m = matched_stem.lower()
    if any(k in m for k in ['coupl', 'copl', 'oupl', 'vers', 'strof', 'passage', 'part', 'المقطع', 'مقطع']):
        return 'verse'
    if any(k in m for k in ['refrain', 'rafrain', 'refrin', 'chorus', 'hook', 'coro', 'estribillo', 'ritornello', 'اللازمة']):
        return 'chorus'
    if any(k in m for k in ['intro', 'ntro', 'انترو', 'الدخلة', 'دخلة', 'مقدمة']):
        return 'intro'
    if any(k in m for k in ['outro', 'autro', 'utro', 'أوترو', 'اوترو', 'الخرجة', 'خرجة']):
        return 'outro'
    if any(k in m for k in ['pont', 'bridge', 'جسر']):
        return 'bridge'
    return 'other'

def classify_line_as_header(line: str) -> tuple[bool, str, str]:
    raw = line.strip()
    if not raw or len(raw) > 80:
        return False, "", ""

    if METADATA_AND_SAMPLE_TAGS.match(raw):
        return False, "ignore_tag", ""

    # 1. Clean wrapper characters (brackets, parentheses, hashtags, asterisks)
    cleaned = PUNCT_STRIP.sub('', raw)

    # 2. Strip multipliers like (Chorusx2) -> Chorus, Refrain (x2) -> Refrain
    cleaned = MULTIPLIER_RE.sub('', cleaned).strip()
    cleaned = ORDINALS_RE.sub('', cleaned).strip()
    # Insert a space between letters and roman numerals/digits if glued: "VerseII" -> "Verse II"
    cleaned = re.sub(r'([a-zA-Z]+)([0-9]+|[IVXLCDM]+)$', r'\1 \2', cleaned)

    # 3. Handle attached roman numerals/digits: "VerseII" -> "Verse II", "Couplet1" -> "Couplet 1"
    cleaned = re.sub(r'(?i)\b([a-z]+)([0-9]+|[ivx]+)\b', r'\1 \2', cleaned)

    extracted_artist = ""
    target_text = cleaned
    if ':' in cleaned:
        parts = cleaned.split(':', 1)
        target_text = parts[0].strip()
        extracted_artist = parts[1].strip()

    match = STRUCTURAL_STEM_RE.search(target_text)
    if match:
        seg_type = normalize_segment_type(match.group(1))
        return True, seg_type, extracted_artist

    # Standalone artist names in brackets: [A.L.A], [Dizzy Dros]
    if raw.startswith('[') and raw.endswith(']') and len(cleaned.split()) <= 4:
        if not re.search(r'[?!.,;]', cleaned):
            return True, "verse", cleaned

    return False, "", ""


def split_lyrics(raw_text: str) -> list[dict]:
    if not raw_text or not raw_text.strip():
        return []

    # 1. Fix malformed closing brackets like [Verse 1: Dizzy DROS} Lyrics...
    fixed_text = re.sub(
        r'\[([^\]\n]+)[\}\]\)]\s*([a-zA-Z0-9].*)',
        r'[\1]\n\2',
        raw_text
    )

    # 2. Collapse multi-line bracketed tags
    fixed_text = re.sub(
        r'\[([^\]]+)\]',
        lambda m: '[' + re.sub(r'\s+', ' ', m.group(1)).strip() + ']',
        fixed_text
    )

    lines = fixed_text.splitlines()
    segments = []

    current_header = "[Start]"
    current_type = "raw_full"
    current_artist = ""
    current_lines = []
    has_headers = False

    for line in lines:
        line_clean = line.strip()
        if not line_clean:
            continue

        if GENIUS_SCRAPE_ARTIFACTS.search(line_clean):
            continue

        # Drop standalone annotation tags like [Sample], [Phase scratchée], [Laughs]
        if METADATA_AND_SAMPLE_TAGS.match(line_clean):
            continue

        is_header, seg_type, artist = classify_line_as_header(line_clean)

        if seg_type == "ignore_tag":
            continue

        if is_header:
            has_headers = True

            # Flush previous collected block
            if current_lines:
                seg_text = "\n".join(current_lines).strip()
                if seg_text:
                    segments.append({
                        "type": current_type,
                        "header": current_header,
                        "artist": current_artist,
                        "text": seg_text,
                        "lines": len(current_lines),
                        "chars": len(seg_text)
                    })
                current_lines = []

            current_header = line_clean
            current_type = seg_type
            current_artist = artist
        else:
            current_lines.append(line_clean)

    # Flush final block
    if current_lines:
        seg_text = "\n".join(current_lines).strip()
        if seg_text:
            segments.append({
                "type": current_type if has_headers else "raw_full",
                "header": current_header if has_headers else "[Full Track]",
                "artist": current_artist,
                "text": seg_text,
                "lines": len(current_lines),
                "chars": len(seg_text)
            })

    return segments


def run_segmentation():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS song_segments (
            segment_id INTEGER PRIMARY KEY AUTOINCREMENT,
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
            FOREIGN KEY(song_id) REFERENCES accepted_songs(song_id)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_segments_song_id ON song_segments(song_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_segments_type ON song_segments(segment_type);")

    cur.execute("DELETE FROM song_segments")
    conn.commit()

    cur.execute("SELECT song_id, artist_name, title, raw_lyrics FROM accepted_songs")
    songs = cur.fetchall()
    print(f"[*] Parsing {len(songs):,} songs into structured segments...")

    segment_rows = []

    for s_id, artist, title, lyrics in tqdm(songs, desc="Processing"):
        segs = split_lyrics(lyrics)
        for idx, seg in enumerate(segs):
            segment_rows.append((
                s_id,
                artist,
                title,
                idx + 1,
                seg["type"],
                seg["header"],
                seg["artist"],
                seg["text"],
                seg["lines"],
                seg["chars"]
            ))

    print(f"[*] Writing {len(segment_rows):,} parsed segments to database...")
    cur.executemany("""
        INSERT INTO song_segments (
            song_id, artist_name, title, segment_index, segment_type,
            raw_header, tagged_artist, segment_text, line_count, char_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, segment_rows)
    conn.commit()

    print("\n[✓] Segment Breakdown:")
    cur.execute("SELECT segment_type, COUNT(*) FROM song_segments GROUP BY segment_type ORDER BY COUNT(*) DESC")
    for stype, cnt in cur.fetchall():
        print(f"    - {stype:<12}: {cnt:,} segments")

    conn.close()


if __name__ == "__main__":
    run_segmentation()
