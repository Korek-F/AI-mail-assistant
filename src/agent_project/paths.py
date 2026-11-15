from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / ".cache"
CHECKPOINTS_PATH = CACHE_DIR / "checkpoints.sqlite"
EMBEDDING_CACHE_DIR = CACHE_DIR / "fastembed"
INDEX_PATH = CACHE_DIR / "knowledge_index.npz"
DRAFTS_DIR = ROOT / "output" / "drafts"
EMAILS_DIR = ROOT / "data" / "emails"
KNOWLEDGE_DIR = ROOT / "knowledge"
ORDERS_PATH = ROOT / "data" / "orders.json"
SENT_DIR = ROOT / "sent"
PROMPTS_DIR = ROOT / "prompts"
SKILLS_DIR = ROOT / "skills"
TRACES_DIR = ROOT / "traces"
