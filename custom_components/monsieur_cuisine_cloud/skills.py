"""Loadable Markdown cooking skills for AI assistants.

Skills live as Markdown files under ``<config>/monsieur_cuisine_skills/`` — either
``<slug>.md`` or ``<slug>/SKILL.md`` — with optional YAML frontmatter for ``name``
and ``description``. The assistant sees only the short index in its prompt and calls
``load_skill`` to read the full instructions on demand.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from homeassistant.core import HomeAssistant

SKILLS_DIR = "monsieur_cuisine_skills"
MAX_SKILL_BYTES = 32 * 1024
MAX_SKILLS = 50
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,49}$")
_FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|\Z)", re.DOTALL)


def valid_slug(slug: str) -> str:
    """Validate and return a safe skill slug (no path separators or traversal)."""
    cleaned = str(slug or "").strip().lower()
    if not _SLUG_RE.fullmatch(cleaned):
        raise ValueError("Invalid skill name: use lowercase letters, digits, '-' or '_'")
    return cleaned


def _skills_root(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(SKILLS_DIR))


def _safe_resolve(root: Path, path: Path) -> Path:
    resolved_root = root.resolve()
    resolved = path.resolve()
    if not resolved.is_relative_to(resolved_root):
        raise ValueError("Skill path outside skills directory")
    return resolved


def _parse_markdown(slug: str, raw: str) -> tuple[str, str, str]:
    """Return ``(title, description, body)`` from a Markdown skill file."""
    meta: dict[str, str] = {}
    body = raw
    if match := _FRONTMATTER_RE.match(raw):
        body = raw[match.end():]
        for line in match.group(1).splitlines():
            if ":" not in line:
                continue
            key, _, val = line.partition(":")
            key = key.strip().lower()
            val = val.strip().strip('"').strip("'")
            if key in ("name", "title", "description") and val:
                meta[key] = val
    title = meta.get("name") or meta.get("title") or slug.replace("-", " ").replace("_", " ").title()
    description = meta.get("description") or ""
    if not description:
        for line in body.splitlines():
            text = line.strip()
            if text and not text.startswith("#"):
                description = text[:160]
                break
    return title, description, body.strip()


def _find_skill_file(root: Path, slug: str) -> Path | None:
    for candidate in (root / f"{slug}.md", root / slug / "SKILL.md"):
        if candidate.is_file():
            return _safe_resolve(root, candidate)
    return None


def _list_sync(root: Path) -> list[dict[str, str]]:
    if not root.is_dir():
        return []
    found: dict[str, Path] = {}
    for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if entry.is_file() and entry.suffix.lower() == ".md":
            slug = entry.stem.lower()
            if _SLUG_RE.fullmatch(slug):
                found[slug] = entry
        elif entry.is_dir():
            slug = entry.name.lower()
            skill_file = entry / "SKILL.md"
            if _SLUG_RE.fullmatch(slug) and skill_file.is_file() and slug not in found:
                found[slug] = skill_file
    items: list[dict[str, str]] = []
    for slug in sorted(found)[:MAX_SKILLS]:
        try:
            path = _safe_resolve(root, found[slug])
            if path.stat().st_size > MAX_SKILL_BYTES:
                continue
            raw = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError, ValueError):
            continue
        title, description, _ = _parse_markdown(slug, raw)
        items.append({"slug": slug, "name": title, "description": description})
    return items


def _read_sync(root: Path, slug: str) -> dict[str, str] | None:
    slug = valid_slug(slug)
    if not root.is_dir():
        return None
    path = _find_skill_file(root, slug)
    if path is None:
        return None
    if path.stat().st_size > MAX_SKILL_BYTES:
        raise ValueError("Skill file exceeds maximum size")
    raw = path.read_text(encoding="utf-8")
    title, description, body = _parse_markdown(slug, raw)
    return {"slug": slug, "name": title, "description": description, "content": raw, "body": body}


def _save_sync(root: Path, slug: str, content: str) -> dict[str, str]:
    slug = valid_slug(slug)
    encoded = content.encode("utf-8")
    if len(encoded) > MAX_SKILL_BYTES:
        raise ValueError("Skill content exceeds 32 KB limit")
    root.mkdir(parents=True, exist_ok=True)
    target = _find_skill_file(root, slug) or _safe_resolve(root, root / f"{slug}.md")
    target.write_text(content, encoding="utf-8")
    title, description, _ = _parse_markdown(slug, content)
    return {"slug": slug, "name": title, "description": description}


def _delete_sync(root: Path, slug: str) -> bool:
    slug = valid_slug(slug)
    if not root.is_dir():
        return False
    path = _find_skill_file(root, slug)
    if path is None:
        return False
    path.unlink()
    if path.name == "SKILL.md" and path.parent != root:
        try:
            path.parent.rmdir()
        except OSError:
            pass
    return True


async def list_skills(hass: HomeAssistant) -> list[dict[str, str]]:
    """Return metadata for all installed cooking skills, sorted by slug."""
    return await hass.async_add_executor_job(_list_sync, _skills_root(hass))


async def read_skill(hass: HomeAssistant, slug: str) -> dict[str, str] | None:
    """Read one skill by slug, or None if it does not exist."""
    return await hass.async_add_executor_job(_read_sync, _skills_root(hass), slug)


async def save_skill(hass: HomeAssistant, slug: str, content: str) -> dict[str, str]:
    """Create or update a skill file and return its metadata."""
    return await hass.async_add_executor_job(_save_sync, _skills_root(hass), slug, content)


async def delete_skill(hass: HomeAssistant, slug: str) -> bool:
    """Delete a skill file; return True if a file was removed."""
    return await hass.async_add_executor_job(_delete_sync, _skills_root(hass), slug)
