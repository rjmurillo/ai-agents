#!/usr/bin/env python3
"""
Count tokens in Serena memory files using OpenAI's tiktoken.

Uses cl100k_base encoding (GPT-4). Approximate for Claude. Caches results for performance.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

# ADR-047 keeps this bootstrap inline because imports need sys.path first.
#
# Another plugin can export its own plugin root (context-mode does inside
# ctx_execute, issue #7277), so an env root counts only when it holds this
# plugin's hook_utilities.path_safety module. Otherwise the lib beside this script wins.
_PLUGIN_ROOT = os.environ.get("COPILOT_PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")
_ROOT_MARKER = os.path.join("lib", "hook_utilities", "path_safety.py")
if _PLUGIN_ROOT and os.path.isfile(os.path.join(_PLUGIN_ROOT, _ROOT_MARKER)):
    _LIB_DIR = Path(_PLUGIN_ROOT) / "lib"
else:
    _LIB_DIR = Path(__file__).resolve().parents[3] / "lib"

if not os.path.isdir(_LIB_DIR):
    raise RuntimeError(
        "Expected portability helper lib directory not found: "
        f"{_LIB_DIR}. Set COPILOT_PLUGIN_ROOT or CLAUDE_PLUGIN_ROOT to the "
        "plugin root, or run from an ai-agents checkout."
    )
if str(_LIB_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_DIR))

from hook_utilities.path_safety import validate_path_no_traversal  # noqa: E402

_HAS_TIKTOKEN = False
try:
    import tiktoken

    _HAS_TIKTOKEN = True
except ImportError:
    pass


TokenCache = dict[str, Any]
# The newest parsed cache, by path, modification time, and size.
_PARSED_CACHES: dict[tuple[Path, int, int], TokenCache] = {}


def get_file_hash(file_path: Path) -> str:
    """Compute SHA-256 hash of file for cache invalidation."""
    return hashlib.sha256(file_path.read_bytes()).hexdigest()


def load_cache(cache_path: Path) -> TokenCache:
    """Load token count cache from JSON."""
    if not cache_path.exists():
        return {}
    try:
        cache_data: TokenCache = json.loads(cache_path.read_text(encoding="utf-8"))
        return cache_data
    except (json.JSONDecodeError, OSError):
        return {}


def _current_cache(cache_path: Path) -> TokenCache:
    """Load the cache, and parse it again only after the file changed.

    An index check asks for the count of hundreds of files, and each answer
    read and parsed the whole cache again. A count is used only when its file
    hash matches, so a shared dictionary cannot return a wrong count.

    Returns:
        The cache entries, or an empty dictionary when there is no cache file.
    """
    try:
        status = cache_path.stat()
    except OSError:
        return {}
    version = (cache_path, status.st_mtime_ns, status.st_size)
    if version not in _PARSED_CACHES:
        _PARSED_CACHES.clear()
        _PARSED_CACHES[version] = load_cache(cache_path)
    return _PARSED_CACHES[version]


def save_cache(cache_path: Path, cache: TokenCache) -> None:
    """Save token count cache to JSON."""
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=2))


def count_tokens(text: str, encoding_name: str = "cl100k_base") -> int:
    """Count tokens using tiktoken encoding."""
    if not _HAS_TIKTOKEN:
        raise ImportError("tiktoken not installed. Run: uv pip install tiktoken")
    encoding = tiktoken.get_encoding(encoding_name)
    return len(encoding.encode(text))


def get_memory_token_count(
    memory_path: Path, cache_path: Path | None = None, force: bool = False
) -> int:
    """
    Count tokens in memory file with caching.

    Args:
        memory_path: Path to memory markdown file
        cache_path: Path to cache JSON file (default: .serena/.token-cache.json)
        force: Force recount even if cached

    Returns:
        Token count for the file
    """
    memory_path = validate_path_no_traversal(memory_path)
    if not memory_path.exists():
        raise FileNotFoundError(f"Memory file not found: {memory_path}")

    # Default cache location
    if cache_path is None:
        cache_path = memory_path.parent.parent / ".token-cache.json"

    # Load cache
    cache = _current_cache(cache_path)

    # Check cache
    file_key = str(memory_path)
    file_hash = get_file_hash(memory_path)

    if not force and file_key in cache:
        cached_entry = cache[file_key]
        if isinstance(cached_entry, dict) and cached_entry.get("hash") == file_hash:
            # Cache hit
            token_count_value: int = cached_entry["token_count"]
            return token_count_value

    # Cache miss or force recount
    content = memory_path.read_text(encoding="utf-8")
    token_count = count_tokens(content)

    # Update cache (write failure should not discard valid count)
    cache[file_key] = {
        "hash": file_hash,
        "token_count": token_count,
        "file_size": memory_path.stat().st_size,
    }
    try:
        save_cache(cache_path, cache)
    except OSError as e:
        print(f"Warning: Could not save token cache: {e}", file=sys.stderr)

    return token_count


def count_directory(
    directory: Path, pattern: str = "*.md", cache_path: Path | None = None, force: bool = False
) -> dict[str, int]:
    """
    Count tokens for all memory files in directory.

    Args:
        directory: Directory containing memory files
        pattern: Glob pattern for files (default: *.md)
        cache_path: Path to cache JSON file
        force: Force recount even if cached

    Returns:
        Dictionary mapping file paths to token counts
    """
    if not directory.exists():
        raise FileNotFoundError(f"Directory not found: {directory}")

    results: dict[str, int] = {}
    failed = 0
    for file_path in sorted(directory.glob(pattern)):
        if file_path.is_file():
            try:
                results[str(file_path)] = get_memory_token_count(file_path, cache_path, force)
            except (
                FileNotFoundError,
                PermissionError,
                UnicodeDecodeError,
                ImportError,
                OSError,
            ) as e:
                print(f"Warning: Failed to count {file_path}: {e}", file=sys.stderr)
                failed += 1

    if failed:
        print(f"Warning: {failed} of {failed + len(results)} files failed", file=sys.stderr)

    return results


DEFAULT_LIST_LIMIT = 200


def _print_results(results: dict[Path, int], limit: int, total_flag: bool) -> None:
    """Print per-file counts, the largest ``limit`` files when there are more, then the total.

    The total always covers every file. ``limit`` 0 prints every file.
    """
    shown = list(results.items())
    if limit and len(shown) > limit:
        shown = sorted(shown, key=lambda item: item[1], reverse=True)[:limit]
        print(
            f"Showing the {limit} largest of {len(results)} files; "
            "raise --limit or pass --limit 0 to list all.",
            file=sys.stderr,
        )
    for file_path, count in shown:
        print(f"{file_path}: {count:,} tokens")
    if total_flag or len(results) > 1:
        print(f"\nTotal: {sum(results.values()):,} tokens across {len(results)} files")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Count tokens in Serena memory files using tiktoken"
    )
    parser.add_argument("path", type=Path, help="Memory file or directory to analyze")
    parser.add_argument(
        "-r", "--recurse", action="store_true", help="Recursively process directory"
    )
    parser.add_argument(
        "-c",
        "--cache",
        type=Path,
        default=None,
        help="Cache file path (default: .serena/.token-cache.json)",
    )
    parser.add_argument("-f", "--force", action="store_true", help="Force recount, ignore cache")
    parser.add_argument(
        "--pattern",
        type=str,
        default="*.md",
        help="File pattern for directory mode (default: *.md)",
    )
    parser.add_argument("--total", action="store_true", help="Show total token count for directory")
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIST_LIMIT,
        help=(
            f"Directory mode: list at most this many files, largest first "
            f"(default {DEFAULT_LIST_LIMIT}; 0 lists all). The total always counts every file."
        ),
    )

    args = parser.parse_args(argv)

    if args.limit < 0:
        parser.error(f"--limit must be 0 or greater, got {args.limit}")

    if not _HAS_TIKTOKEN:
        print(
            "Error: tiktoken is not installed, so tokens cannot be counted. "
            "Expected: pip install tiktoken (or uv pip install tiktoken), then rerun.",
            file=sys.stderr,
        )
        return 1

    try:
        args.path = validate_path_no_traversal(args.path)
        if args.path.is_file():
            # Single file mode
            count = get_memory_token_count(args.path, args.cache, args.force)
            print(f"{args.path}: {count:,} tokens")
        elif args.path.is_dir():
            # Directory mode
            pattern = f"**/{args.pattern}" if args.recurse else args.pattern
            results = count_directory(args.path, pattern, args.cache, args.force)

            if not results:
                print(f"No files matching '{pattern}' in {args.path}", file=sys.stderr)
                return 1

            _print_results(results, args.limit, args.total)
        else:
            print(f"Error: Path not found: {args.path}", file=sys.stderr)
            return 1

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
