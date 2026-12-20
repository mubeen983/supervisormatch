"""Central configuration. Override any path with environment variables."""
import os
from pathlib import Path

ROOT = Path(os.environ.get("SM_ROOT", Path(__file__).resolve().parents[2]))

# Raw OpenAlex data in snapshot layout: <RAW>/works/**/*.gz (JSON lines).
# Point this at the full S3 snapshot (s3a://openalex/data/jsonl) on a cluster.
RAW_DIR = os.environ.get("SM_RAW", str(ROOT / "data" / "raw"))
PROCESSED_DIR = os.environ.get("SM_PROCESSED", str(ROOT / "data" / "processed"))
INDEX_DIR = os.environ.get("SM_INDEX", str(ROOT / "data" / "index"))
OUTPUT_DIR = os.environ.get("SM_OUTPUT", str(ROOT / "outputs"))

# OpenAlex "field" ids to keep. 17 = Computer Science (AI is subfield 1702).
KEEP_FIELDS = ["https://openalex.org/fields/17"]
MIN_YEAR = 2000

# Co-authorship: skip "hyper-authored" papers, they explode the self-join.
MAX_AUTHORS_PER_WORK = 30

# Profiles: what counts as "recent" activity, relative to the newest year in the data.
RECENT_YEARS = 5
MIN_RECENT_WORKS = 2           # researchers with fewer recent works are not ranked
MAX_DOCS_PER_AUTHOR = 30       # newest N works form an author's text profile

# Embeddings: "tfidf" runs everywhere; "sbert" needs sentence-transformers.
EMBED_BACKEND = os.environ.get("SM_EMBED", "tfidf")
TFIDF_VOCAB = 50_000
TFIDF_MIN_DF = 3
SBERT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

# Mobility: a move only counts if the new country holds for this many active years.
HOME_COUNTRY = "PK"
MIN_PERSIST_YEARS = 2

SPARK_MASTER = os.environ.get("SM_SPARK_MASTER", "local[4]")  # 8 GB laptop: 4 concurrent tasks
SPARK_DRIVER_MEMORY = os.environ.get("SM_DRIVER_MEMORY", "5g")

# Lakehouse (bronze / silver / gold)
LAKE_DIR = os.environ.get("SM_LAKE", str(ROOT / "data" / "lake"))

SERVING_DIR = os.environ.get("SM_SERVING", str(ROOT / "data" / "serving"))

# Scope (report section 1.6): CS/AI works from 2015 with English abstracts are embedded
# and ranked; all CS works from 2000 are kept for career and mobility timelines.
SCOPE_MIN_YEAR = 2015
HISTORY_MIN_YEAR = 2000
EXCLUDED_TYPES = ["paratext", "erratum", "retraction", "editorial", "letter", "peer-review", "other"]

# Author-quality filter (over-merged profiles)
MAX_WORKS_PER_YEAR = 60          # CS: more first/any-author papers than this in one year is implausible
MAX_COUNTRIES_SAME_YEAR = 3      # affiliated with >3 countries in one year suggests merged identities

# Regions for the collaboration feature C
REGIONS = {
    "PK": ["PK"],
    "South Asia": ["PK", "IN", "BD", "LK", "NP", "AF", "BT", "MV"],
}
EARLY_CAREER_YEARS = 3           # a first author within 3 years of their first paper counts as early-career
RECENCY_HALF_LIFE = 2.0          # years; profile vector weights
