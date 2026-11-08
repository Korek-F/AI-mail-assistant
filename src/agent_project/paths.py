from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKPOINTS_PATH = ROOT / ".cache" / "checkpoints.sqlite"
DRAFTS_DIR = ROOT / "output" / "drafts"
EMAILS_DIR = ROOT / "data" / "emails"
ORDERS_PATH = ROOT / "data" / "orders.json"
SENT_DIR = ROOT / "sent"
PROMPTS_DIR = ROOT / "prompts"
SKILLS_DIR = ROOT / "skills"
TRACES_DIR = ROOT / "traces"
