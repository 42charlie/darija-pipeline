import os
import re
import json
import time
import sqlite3
import requests
from tqdm import tqdm
from selectolax.parser import HTMLParser
from dotenv import load_dotenv

load_dotenv()

GENIUS_TOKEN = os.getenv("GENIUS_API_KEY")
DB_PATH = os.getenv("DATABASE_PATH")

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {GENIUS_TOKEN}",
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
    "Accept-Encoding": "gzip, deflate",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
})

# --- 1. LINGUISTIC DETECTORS ---

DARIJA_ANCHORS = re.compile(
    r'(?<!\w)(?:'
    # Verbs / Intentions
    r'bghit|bghiti|bghina|baghi|baghiya|bghaw|mabghitch|ma\s+bghitch|'
    r'kandir|katdir|kaydir|kanbghi|kanbghik|nsiti|nsit|'
    r'khelli|khellina|mcha|mchat|mchaw|chouf|choufi|chof|'
    r'fhem|fhemt|fhemtini|'
    # Possessives & Demonstratives
    r'dyal|dyali|dyalna|dyalkom|dyalk|'
    r'hadchi|hadak|hadik|hada|hadi|'
    # Quantifiers & Adverbs
    r'daba|bezzaf|bzaf|bzaaf|bzf|wakha|wa5a|kolchi|koulchi|ga3|g3|walou|walo|'
    r'safi|mzyan|mezian|labas|la\s+bas|ch7al|kifach|kifash|wa9ila|iwa|'
    r'ghir|ghi|ba9i|baqi|finach|mnin|menin|kan|ana|lik|'
    # People & Family
    r'khouya|khouti|khti|khoya|drari|wlad|s7ab|s7abi|'
    r'homa|houma|ntouma|ntoma|'
    # Distinct Darija prepositions & question markers
    r'b7al|3lach|3lash|9bel|qbel|9bl|ash|ach|chno|chnou|shno|chkoun|chkon|'
    r'wa3er|wa3ra|wa3rin|3andi|3ndy|3ndak|3tini|3tiniya|7aja|nari|'
    r'kayn|kayna|kaynin|makaynch|ma\s+kaynch|makanch|ma\s+kanch|'
    r'ma3reftch|ma\s+3reftch|3reft|3arf|3arfa|'
    r'3afak|afak|bess7a|bssa7a|'
    r'm3aya|m3ak|m3ah|m3aha|liya|lih|liha|'
    r'7itach|hitach|fo9|ta7t|9dam|'
    r'khass|khassni|khassk|wlah|wallah|hamdullah'
    r')(?!\w)',
    re.IGNORECASE
)

METADATA_HEADER_PATTERN = re.compile(r'\[.*?\]', re.DOTALL)

ARABIZI_NUM_PATTERN = re.compile(
    r'(?<!\w)(?:[a-zA-Z]+[3795][a-zA-Z0-9]*|[3795]+[a-zA-Z]+[a-zA-Z0-9]*)(?!\w)',
    re.IGNORECASE
)

CONTRACTION_PATTERN = re.compile(r"\b(l|f|d|b|m)['’][a-zA-Z0-9]{2,}", re.IGNORECASE)


def sanitize_text_for_eval(text: str) -> str:
    cleaned = METADATA_HEADER_PATTERN.sub(' ', text)
    cleaned = re.sub(r'\(?\s*[xX]\d+\s*\)?', ' ', cleaned)
    cleaned = re.sub(r'(?<!\w)\d+(?:\.\d+)?(?!\w)', ' ', cleaned)
    return cleaned


def evaluate_lyrics(text: str) -> tuple[bool, str]:
    if not text or len(text.strip()) < 40:
        return False, "too_short_or_empty"

    eval_text = sanitize_text_for_eval(text)
    
    # Sets enforce unique word counts
    unique_arabizi_words = {w.lower() for w in ARABIZI_NUM_PATTERN.findall(eval_text)}
    unique_anchors = {w.lower() for w in DARIJA_ANCHORS.findall(eval_text)}

    num_unique_digits = len(unique_arabizi_words)
    num_unique_anchors = len(unique_anchors)

    if num_unique_digits >= 3:
        return True, f"arabizi_digits({num_unique_digits})"
    if num_unique_anchors >= 10:
        return True, f"darija_anchors({num_unique_anchors})"
    if num_unique_digits >= 1 and num_unique_anchors >= 3:
        return True, f"hybrid(digits={num_unique_digits},anchors={num_unique_anchors})"

    return False, "no_arabizi_markers"


# --- 2. DATABASE INITIALIZATION WITH WAL ---

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS completed_artists (
            artist_id INTEGER PRIMARY KEY,
            artist_name TEXT,
            accepted_count INTEGER,
            rejected_count INTEGER,
            completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS accepted_songs (
            song_id INTEGER PRIMARY KEY,
            artist_id INTEGER,
            artist_name TEXT,
            title TEXT,
            url TEXT,
            raw_lyrics TEXT,
            match_reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS rejected_songs (
            song_id INTEGER PRIMARY KEY,
            artist_id INTEGER,
            artist_name TEXT,
            title TEXT,
            url TEXT,
            reject_reason TEXT,
            snippet TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    return conn


# --- 3. HIGH-SPEED SCRAPING HELPERS ---

def scrape_lyrics(url: str) -> str:
    try:
        r = session.get(url, timeout=8)
        if r.status_code == 200:
            tree = HTMLParser(r.content)
            containers = tree.css('div[data-lyrics-container="true"]')
            if containers:
                return "\n".join([c.text(separator="\n") for c in containers])
    except Exception:
        pass
    return ""


def get_all_artist_songs(artist_id: int, artist_name: str) -> list:
    songs = []
    page = 1
    
    while True:
        url = f"https://api.genius.com/artists/{artist_id}/songs?sort=popularity&per_page=50&page={page}"
        try:
            r = session.get(url, timeout=10)
            if r.status_code == 429:
                tqdm.write(f"  [!] Rate limit (429) for {artist_name}. Waiting 15s...")
                time.sleep(15)
                continue
            if r.status_code != 200:
                break
            page_songs = r.json().get("response", {}).get("songs", [])
            if not page_songs:
                break
            songs.extend(page_songs)
            page += 1
            time.sleep(0.4)
        except Exception:
            break
    return songs


# --- 4. EXECUTION PIPELINE ---

def run_harvest_and_filter(artists_dict: dict):
    conn = init_db()
    cur = conn.cursor()

    cur.execute("SELECT artist_id FROM completed_artists")
    completed_ids = {row[0] for row in cur.fetchall()}

    cur.execute("SELECT song_id FROM accepted_songs UNION SELECT song_id FROM rejected_songs")
    seen_song_ids = {row[0] for row in cur.fetchall()}
    print(f"[*] Pre-loaded {len(seen_song_ids)} processed song IDs into memory for instant O(1) checks.")
    
    pending_artists = [a for a in artists_dict.values() if a["id"] not in completed_ids]
    print(f"[*] Resuming: {len(completed_ids)} completed, {len(pending_artists)} remaining.\n")

    artist_bar = tqdm(pending_artists, desc="Overall Progress", unit="artist", position=0)

    try:
        for artist in artist_bar:
            a_id = artist["id"]
            a_name = artist["name"]
            
            artist_bar.set_description(f"Artist: {a_name[:20]:<20}")

            catalog = get_all_artist_songs(a_id, a_name)
            accepted_count = 0
            rejected_count = 0

            if not catalog:
                cur.execute("""
                    INSERT INTO completed_artists (artist_id, artist_name, accepted_count, rejected_count)
                    VALUES (?, ?, 0, 0)
                """, (a_id, a_name))
                conn.commit()
                continue

            song_bar = tqdm(
                catalog, 
                desc="  -> Songs", 
                unit="song", 
                position=1, 
                leave=False
            )

            consecutive_rejections = 0

            for idx, song in enumerate(song_bar):
                s_id = song.get("id")
                s_title = song.get("title", "Unknown")
                s_url = song.get("url")

                song_bar.set_postfix({
                    "song": s_title[:12],
                    "kept": accepted_count,
                    "dropped": rejected_count,
                    "consec_drop": consecutive_rejections
                })

                if s_id in seen_song_ids:
                    continue

                raw_text = scrape_lyrics(s_url)
                time.sleep(0.3)

                is_valid, reason = evaluate_lyrics(raw_text)

                if is_valid:
                    cur.execute("""
                        INSERT INTO accepted_songs (song_id, artist_id, artist_name, title, url, raw_lyrics, match_reason)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (s_id, a_id, a_name, s_title, s_url, raw_text, reason))
                    accepted_count += 1
                    consecutive_rejections = 0
                    tqdm.write(f"  [+] KEEP: {a_name} - {s_title} ({reason})")
                else:
                    snippet = raw_text[:300].strip() if raw_text else ""
                    cur.execute("""
                        INSERT INTO rejected_songs (song_id, artist_id, artist_name, title, url, reject_reason, snippet)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (s_id, a_id, a_name, s_title, s_url, reason, snippet))
                    rejected_count += 1
                    consecutive_rejections += 1

                seen_song_ids.add(s_id)

                if consecutive_rejections >= 6:
                    status = "Zero initial Arabizi matches" if accepted_count == 0 else f"Catalog went cold ({accepted_count} kept)"
                    tqdm.write(f"  [⚡ Circuit Breaker] {a_name}: 6 consecutive non-Arabizi tracks. {status}. Skipping remainder.")
                    break

            cur.execute("""
                INSERT INTO completed_artists (artist_id, artist_name, accepted_count, rejected_count)
                VALUES (?, ?, ?, ?)
            """, (a_id, a_name, accepted_count, rejected_count))
            conn.commit()

    except KeyboardInterrupt:
        conn.commit()
        conn.close()
        print("\n\n[!] Script safely paused via Ctrl+C. All completed data was committed. Resume anytime!")
        return

    conn.close()
    print("\n[✓] Pipeline execution finished.")


if __name__ == "__main__":
    artists_file = os.getenv("ARTISTS_FILE_PATH")
    
    if not os.path.exists(artists_file):
        print(f"Error: Could not find {artists_file}")
    else:
        with open(artists_file, "r", encoding="utf-8") as f:
            artists_data = json.load(f)
            
        print(f"Loaded {len(artists_data)} artists. Starting harvest and filtering...")
        run_harvest_and_filter(artists_data)