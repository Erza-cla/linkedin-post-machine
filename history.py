import json
import os
import tempfile
from pathlib import Path

POSTS_FILE = Path(__file__).parent / "posts.json"


def load_posts() -> list:
    if not POSTS_FILE.exists():
        return []
    with open(POSTS_FILE, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return []


def _write_posts(posts: list) -> None:
    dir_ = POSTS_FILE.parent
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=dir_, delete=False, suffix=".tmp"
    ) as tmp:
        json.dump(posts, tmp, ensure_ascii=False, indent=2)
        tmp_path = tmp.name
    os.replace(tmp_path, POSTS_FILE)


def save_post(entry: dict) -> None:
    posts = load_posts()
    posts.insert(0, entry)  # plus récent en premier
    _write_posts(posts)


def mark_published(post_id: str) -> None:
    posts = load_posts()
    for post in posts:
        if post.get("id") == post_id:
            post["published"] = not post.get("published", False)
            break
    _write_posts(posts)


def add_as_example(post_id: str, accounts_file: Path) -> bool:
    """Ajoute le texte du post dans examples[] du compte correspondant.
    Retourne True si ajouté, False si déjà présent."""
    posts = load_posts()
    post = next((p for p in posts if p.get("id") == post_id), None)
    if not post:
        return False

    with open(accounts_file, "r", encoding="utf-8") as f:
        accounts = json.load(f)

    account_id = post.get("account_id")
    text = post.get("post", "")

    for account in accounts:
        if account.get("id") == account_id:
            examples = account.setdefault("examples", [])
            if text in examples:
                return False
            examples.append(text)
            break

    dir_ = accounts_file.parent
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=dir_, delete=False, suffix=".tmp"
    ) as tmp:
        json.dump(accounts, tmp, ensure_ascii=False, indent=2)
        tmp_path = tmp.name
    os.replace(tmp_path, accounts_file)
    return True
