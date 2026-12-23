# Maghrebi Arabizi Corpus (MAC): Contemporary & Urban Music

An audited, linguistically filtered, and structurally segmented text corpus of Maghrebi Arabizi song lyrics (Moroccan Darija, Algerian, and Tunisian dialects) harvested from Genius. While centered predominantly on Moroccan Hip-Hop and Trap, the dataset encompasses the broader North African contemporary urban music ecosystem (Rap, Drill, Raï, and R&B).

Designed specifically for downstream dialectal NLP tasks, subword tokenizer training (BPE/WordPiece), North African language modeling, and multilingual code-switching research.

## 1. Overview & Motivation

Maghrebi dialects written in Latin script (known as **Arabizi**, **Araby**, or **Chat Arabic**) represent some of the most morphologically complex and under-resourced varieties of Afroasiatic language processing:

* **Phonetic numeral substitutions:** Numbers are repurposed as Arabic consonantal phonemes without official standards (e.g., `3` for ع / \*`ayn*, `7`for ح / *ḥāʾ*,`9`for ق / *qāf*,`5\` for خ / *khāʾ*).

* **Cross-Maghrebi Dialect Continuum:** Western Arabic dialects (Moroccan Darija, Algerian Derja, and Tunisian Derja) share foundational syntax, shared verbal markers, and similar orthographic adaptations, frequently co-occurring in modern North African urban tracks.

* **Complex Multi-Genre Code-Switching:** Fluid, high-speed transitions across Darija, French, English, Spanish, and European diaspora varieties (Dutch, German) spanning Rap, Raï, Drill, and Chaabi-fusion.

* **Transcription & Web Noise:** Non-standard orthography, scraping chrome, malformed lyric containers, and uncredited European guest verses.

This project implements an end-to-end data engineering pipeline that harvests, linguistically screens, structurally segments into verse/hook units, purges foreign diaspora leaks, and deduplicates contemporary Maghrebi song lyrics.

## 2. Corpus Statistics & Audit

The following metrics reflect the dataset state after end-to-end ingestion, segmentation, and deduplication:

### Overall Volume

| Metric | Count | 
| ----- | ----- | 
| **Target Seed Artists** | 1,377 | 
| **Artists Harvested / Evaluated** | 1,379 | 
| **Raw Tracks Evaluated** | 23,364 | 
| **Tracks Rejected at Ingestion** | 12,122 | 
| **Post-Harvest Purged Tracks (Foreign Diaspora)** | 965 | 
| **Final Retained Parent Songs** | 10,277 | 
| **Segmented Parent Songs** | 10,238 | 
| **Active Clean Segments** | **34,509** | 
| **Quarantined Non-Darija Segments** | 10,815 | 
| **Segments with Performer Attribution** | 8,984 | 
| **Total Clean Word Count** | **\~3,041,864 words** | 
| **Total Character Count** | **17,267,403 chars (\~16.47 MB)** | 

### Segment Distribution by Structural Type

Each track is parsed into distinct functional sections using semantic keyword heuristics, multi-line bracket normalization, and length constraints:

| Segment Type | Count | Share (%) | Avg. Characters | Avg. Lines | Description | 
| ----- | ----- | ----- | ----- | ----- | ----- | 
| `verse` | 17,016 | 49.3% | 668 | 17.6 | Main lyrical verses (typically 16-bar units) | 
| `chorus` | 9,434 | 27.3% | 245 | 7.4 | Primary hooks (deduplicated per track) | 
| `raw_full` | 2,314 | 6.7% | 1,117 | 33.1 | Monolithic songs / cyphers without explicit section headers | 
| `intro` | 1,951 | 5.7% | 152 | 5.3 | Spoken or sung song introductions | 
| `bridge` | 1,912 | 5.5% | 174 | 5.2 | Transitional sections / pre-chorus lines | 
| `outro` | 1,690 | 4.9% | 176 | 5.6 | Closing vocal phrases and track conclusions | 
| `other` | 192 | 0.6% | 398 | 11.6 | Skits, interludes, and non-standard dialogue | 

### Quarantine Classification Breakdown

Rather than destructive hard deletions, non-target content is isolated into a dedicated `quarantined_segments` table for auditability:

| Quarantine Label | Segments | Share (%) | Reason / Trigger | 
| ----- | ----- | ----- | ----- | 
| `duplicate` | 6,486 | 60.0% | Intra-song chorus repetitions (retaining only the first occurrence) | 
| `foreign` | 2,925 | 27.0% | Foreign guest verses (French, Dutch, German, Spanish, English) | 
| `too_short` | 1,291 | 11.9% | Minor audio ad-libs, instrumental cues, or beat drops (< 25 characters) | 
| `ar_script` | 113 | 1.0% | Segments transcribed in traditional Arabic script (> 40% Arabic characters) | 

### Top 10 Represented Artists

The dataset captures major cultural voices across the contemporary North African music scene:

| Artist | Clean Segments | Scene / Primary Sub-genre | 
| ----- | ----- | ----- | 
| **ElGrandeToto** | 825 | Morocco (Casablanca) / Trap & Darija-French-English hybrid | 
| **Moro** | 724 | Morocco (Casablanca / Switzerland) / Boom Bap & Street Rap | 
| **L’Morphine** | 712 | Morocco (Salé) / Complex Arabizi & Multi-syllabic rhyme | 
| **DAK** | 649 | Morocco (Tangier) / Northern Darija Rap & Drill | 
| **Don Bigg** | 593 | Morocco (Casablanca) / Classic & Hardcore Rap | 
| **Draganov** | 500 | Morocco (Oujda) / Eastern Darija Melodic Trap & Production | 
| **Kira7** | 477 | Morocco / Modern Melodic Trap | 
| **Cheb Bilal** | 470 | Algeria (Oran) / Raï & Contemporary Urban Raï | 
| **Nessyou** | 430 | Morocco (Marrakech) / High-density lyrical Boom Bap | 
| **Lferda** | 419 | Morocco (Casablanca) / Street Trap & Melodic Rap | 

## 3. Pipeline Architecture

```
[01_harvest_artists.py] ─── Genius API Seed-Based Artist Discovery
   ├── Query Genius Search API using Maghrebi/Arabizi anchor terms
   ├── Paginate search results (Max 3 pages per seed)
   ├── Extract primary artist metadata (ID, Name, URL, API Path)
   ├── Deduplicate artists using unique Genius IDs
   ├── Resume from existing JSON & save incremental checkpoints
   └── Handle rate limits & HTTP 429 backoff
               │
               ▼
   [Artist Catalog: 1,379 Artists]
               │
               ▼
[02_harvest_lyrics.py] ─── Fast In-Memory Set Check & SQLite WAL
   ├── Scrape Genius Web HTML Containers
   ├── Sanitize text (Strip web metadata & multipliers)
   └── Evaluate Unique Lexical Anchors
         ├── Pass: ≥3 Unique Arabizi Numeral Words (e.g., 7aja, 3lach, 9bel)
         ├── Pass: ≥10 Unique Maghrebi Grammatical Particles (dyal, daba, bghit)
         └── Reject: -> `rejected_songs` (12,122 tracks)
               │
               ▼
   [10,277 Songs Accepted]
               │
               ▼
[03_purge_foreign_songs.py] ─── Whole-Track Diaspora Purge
   ├── Strict stopword density evaluation (NL, DE, FR, ES, IT, EN)
   ├── Tiered Arabizi density rules (Strict on tracks with ≤10 unique digit words)
   └── Route Non-Darija Tracks -> `leaked_foreign_songs` (965 tracks)
               │
               ▼
[04_split_segments.py] ─── Line-Length & Semantic Parser
   ├── Multi-line bracket healing: [Couplet 1 : \n Artist] -> [Couplet 1 : Artist]
   ├── Scrape artifact elimination: Contributors, "Songtekst van", "Paroles de", "Embed"
   ├── Structural keyword & typo normalization (Verse, Couplet, Refrain, Estribillo, اللازمة)
   └── Extract tagged performer attribution (`tagged_artist`)
               │
               ▼
   [45,324 Total Segments in `song_segments`]
               │
               ▼
[05_purge_foreign_segments.py] ─── Segment-Level Guest Verse Quarantine
   ├── Isolate non-Darija guest features (e.g., pure Dutch/French guest verses)
   ├── Zero-Darija signal guard (Drops segments with 0 digits & 0 grammar markers)
   └── Move to `quarantined_segments` (foreign, ar_script, too_short)
               │
               ▼
[06_deduplicate.py] ─── Intra-Song Chorus Pruning
   ├── Identify repeated hooks within the same song
   └── Retain 1st occurrence, move redundant duplicates to `quarantined_segments`
               │
               ▼
[07_export_corpus.py]
   ├── `exports/darija_segments.jsonl` (Fine-tuning & classification)
   └── `exports/darija_lm_corpus.txt`   (Pre-training & Tokenizer BPE training)

```

## 4. Key Engineering Details

### A. Set-Based Lexical Validation

To prevent repetitive hooks (such as repeating a single word with an Arabizi digit multiple times) from inflating quality metrics, the harvest and filter engines use lowercase set comprehensions:

```
unique_arabizi_words = {w.lower() for w in ARABIZI_NUM_PATTERN.findall(text)}
unique_darija_anchors = {w.lower() for w in DARIJA_ANCHORS.findall(text)}

```

A track qualifies only if it exhibits lexical variety across distinct Arabizi vocabulary items.

### B. Diaspora Guest Verse Quarantine

In collaborative international releases (e.g., North African artists collaborating with French, Spanish, or Dutch rappers), full-track rejection would discard authentic Arabizi verses. By shifting language evaluation to the segment level, foreign guest appearances are quarantined independently, preserving the North African artists' contributions.

### C. Repairing Transcriber Bracket Inconsistencies

Raw Genius submissions often contain malformed multi-line tags:

```
[Couplet 3 : L'Morphine &
Keyshia Cole
]

```

The parser runs a regex pre-pass before line-splitting:

```
text = re.sub(
    r'\[([^\]]+)\]',
    lambda m: '[' + re.sub(r'\s+', ' ', m.group(1)).strip() + ']',
    text
)

```

This repairs split tags into a single line, allowing performer attribution extraction to capture both artists cleanly.

## 5. Repository Structure

```
├── data/
│   ├── raw/
│   │   └── arabizi_artists.json      # Seed list of Maghrebi artists
│   └── darija_corpus.db              # SQLite storage (WAL mode)
├── scripts/
│   ├── 01_harvest_artists.py         # Artist discovery & seed list builder
│   ├── 02_harvest_lyrics.py          # Genius scraper with circuit breaker
│   ├── 03_purge_foreign_songs.py     # Whole-song diaspora purge
│   ├── 04_segment_songs.py           # Structural segmenter & header parser
│   ├── 05_filter_foreign_segments.py # Segment-level language classifier & quarantine
│   ├── 06_deduplicate_segments.py    # Intra-song chorus deduplication
│   ├── 07_export_corpus.py           # Exports to JSONL and TXT formats
│   └── generate_readme_stats.py      # Generates corpus statistics for README
├── exports/
│   ├── darija_segments.jsonl         # Segment-level JSONL with metadata
│   └── darija_lm_corpus.txt          # Plaintext corpus for LM training
├── pyproject.toml
├── .env.example
├── uv.lock
└── README.md

```

## 6. Database Schema

The pipeline operates on a single SQLite database (`darija_corpus.db`):

* **`accepted_songs`**: Retained full tracks that passed both initial ingestion and post-harvest diaspora audits.

* **`rejected_songs`**: Raw tracks rejected during initial scraping with documented rejection rationale.

* **`leaked_foreign_songs`**: Songs that entered during harvest but were later identified as foreign releases.

* **`song_segments`**: Primary table containing the **34,509 clean, active segments**.

* **`quarantined_segments`**: Archived guest features, repetitive duplicates, script mismatches, and noise.

* **`completed_artists`**: State-tracking table enabling resumption across process interruptions.

## 7. Setup & Reproduction

### Prerequisites

* Python 3.12+

* Genius API Client Token

### Installation

```
git clone https://github.com/42charlie/darija-pipeline.git
cd darija-pipeline
uv sync

```

### Environment Configuration

Create a `.env` file in the root directory:

```
# API KEYS
GENIUS_API_KEY="your_genius_api_token_here"

# PATHS
ARTISTS_FILE_PATH="data/raw/arabizi_artists.json"
DATABASE_PATH="data/darija_corpus.db"
EXPORT_DIR="exports"
JSONL_FILENAME="exports/darija_segments.jsonl"
TXT_FILENAME="exports/darija_lm_corpus.txt"

```

### Running the Pipeline

Execute the pipeline stages sequentially:

```
# 1. Scrape catalog and apply initial lexical filters
uv run python scripts/02_harvest_lyrics.py

# 2. Run post-harvest foreign diaspora purge
uv run python scripts/03_purge_foreign_songs.py

# 3. Structurally parse songs into verse/chorus segments
uv run python scripts/04_segment_songs.py

# 4. Quarantine foreign guest verses and non-Latin segments
uv run python scripts/05_filter_foreign_segments.py

# 5. Remove redundant repeated choruses per song
uv run python scripts/06_deduplicate_segments.py

# 6. Export production artifacts for NLP training
uv run python scripts/07_export_corpus.py

```

## 8. Export Data Formats

### Segment JSONL (`exports/darija_segments.jsonl`)

```
{
  "segment_id": 412,
  "song_id": 3274553,
  "artist": "Quatrehuit",
  "title": "Moro",
  "segment_index": 1,
  "segment_type": "verse",
  "performer": "Quatrehuit",
  "line_count": 36,
  "char_count": 1973,
  "text": "..."
}

```

### Plaintext Corpus (`exports/darija_lm_corpus.txt`)

Each segment is exported with preserved linebreaks, separated by double newlines (`\n\n`), structured for Byte-Pair Encoding (BPE) training or autoregressive causal language modeling.

## 9. Ethical Considerations & Usage

* **Academic & Research Purpose:** This dataset is compiled strictly for computational linguistics, dialectal NLP evaluation, and machine learning research.

* **Copyright Notice:** Intellectual property rights for individual song lyrics belong to the respective songwriters and artists. Use of this dataset should adhere to fair use principles for non-commercial research.