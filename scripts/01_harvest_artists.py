import json
import os
import time
import requests
from tqdm import tqdm
from dotenv import load_dotenv


load_dotenv()

GENIUS_TOKEN = os.getenv("GENIUS_API_KEY")
HEADERS = {
    "Authorization": f"Bearer {GENIUS_TOKEN}",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
OUTPUT_FILE = os.getenv("ARTISTS_FILE_PATH")  # Path to save the harvested artists

SEED_WORDS = [
    "3lach", "kifach", "chkon", "chno", "wach", "imta",
    "m3aya", "dyal", "b7al", "fougach", "ana", "nta",
    "nti", "7na", "ntoma", "houwa", "drari", "bnat",
    "dar", "zen9a", "7ouma", "blad", "denya", "wa9t",
    "flous", "9alb", "3a9l", "7ob", "mout", "7ayat",
    "bghit", "mchit", "jit", "chft", "golt", "sme3t",
    "nsit", "fhemt", "khdit", "kan3ich", "kanfker",
    "kan7lem", "bla", "3la", "men", "7it", "ila", "walakin",
    "bach", "daba", "lyoum", "ghdda", "dima", "bezzaf",
    "chwiya", "ga3", "ghir", "mazal", "bessa7", "far7an",
    "m9elle9", "m3eyye", "wa3er", "khayeb", "s3ib", "s7ab"
    "sahl", "zwin", "safi", "yallah", "sber", "7chouma",
    "khouya", "sahbi", "hanya", "baraka", "z3ma",
]

MAX_PAGES = 3

# 1. Ensure directory exists
os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

# 2. Load existing artists
if os.path.exists(OUTPUT_FILE):
    with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
        try:
            artists_found = json.load(f)
            print(f"[*] Loaded {len(artists_found)} existing artists from {OUTPUT_FILE}.\n")
        except json.JSONDecodeError:
            artists_found = {}
else:
    artists_found = {}

def save_checkpoint(data, filepath):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def fetch_page_with_backoff(url, headers):
    """Handles 429 rate limits by checking Retry-After and using exponential backoff."""
    backoff = 30  # Start with 30s backoff if no header is provided
    
    while True:
        try:
            response = requests.get(url, headers=headers, timeout=12)
        except requests.RequestException as e:
            tqdm.write(f"[!] Network error: {e}. Retrying in 10s...")
            time.sleep(10)
            continue

        if response.status_code == 429:
            # Check if Genius/Cloudflare told us how long to wait
            retry_after = response.headers.get("Retry-After")
            if retry_after and retry_after.isdigit():
                wait_time = int(retry_after) + 2
                tqdm.write(f"[!] 429 Rate Limit. Server specified Retry-After: {wait_time}s.")
            else:
                wait_time = backoff
                backoff = min(backoff * 2, 300)  # Double backoff up to 5 minutes
                tqdm.write(f"[!] 429 Rate Limit. Backing off for {wait_time}s...")
                
            time.sleep(wait_time)
            continue
            
        return response

new_artists_added = 0
word_bar = tqdm(SEED_WORDS, desc="Overall Progress", unit="word", position=0)

for word_idx, word in enumerate(word_bar, start=1):
    # Determine the starting page for this specific word
    start_page = 1
    
    word_bar.set_description(f"Word {word_idx}/{len(SEED_WORDS)} [{word}]")
    page_bar = tqdm(range(start_page, MAX_PAGES + 1), desc=f"Pages for '{word}'", unit="page", position=1, leave=False)
    
    for page in page_bar:
        page_bar.set_postfix({
            "total_artists": len(artists_found),
            "session_new": new_artists_added
        })

        url = f"https://api.genius.com/search?page={page}&q={word}"
        response = fetch_page_with_backoff(url, HEADERS)
        
        if response.status_code != 200:
            tqdm.write(f"[!] Query failed (HTTP {response.status_code}) for '{word}' at page {page}. Skipping word.")
            break
            
        data = response.json()
        sections = data.get("response", {}).get("sections", [])
        hits = data.get("response", {}).get("hits", [])
        if not hits and sections:
            hits = sections[0].get("hits", [])
            
        if not hits:
            tqdm.write(f"[-] No more hits for '{word}' at page {page}.")
            break
            
        batch_new_count = 0
        for hit in hits:
            result = hit.get("result", {})
            primary_artist = result.get("primary_artist")
            
            if primary_artist:
                artist_id = str(primary_artist.get("id"))
                if artist_id not in artists_found:
                    artists_found[artist_id] = {
                        "id": primary_artist.get("id"),
                        "name": primary_artist.get("name"),
                        "url": primary_artist.get("url"),
                        "api_path": primary_artist.get("api_path")
                    }
                    batch_new_count += 1
                    new_artists_added += 1
                    tqdm.write(f"  [+] Found: {primary_artist.get('name')} (ID: {artist_id})")
        
        if batch_new_count > 0:
            save_checkpoint(artists_found, OUTPUT_FILE)
            
        time.sleep(1.8)  # Slightly longer delay to keep requests/second low

save_checkpoint(artists_found, OUTPUT_FILE)
print(f"\n[✓] Finished. Added {new_artists_added} new artists. Total saved: {len(artists_found)}")
