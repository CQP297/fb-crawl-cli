from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from facebook_api_cli.auth import auth_summary, extract_curl_auth, parse_curl_to_config
from facebook_api_cli.base import (
    DEFAULT_CONFIG_PATH,
    FacebookApiConfig,
    load_config,
)
from facebook_api_cli.requests.comments import fetch_comments, fetch_replies
from facebook_api_cli.requests.fanpage import fetch_fanpage_posts, resolve_fanpage_id
from facebook_api_cli.requests.media import fetch_media
from facebook_api_cli.requests.post import fetch_post_metadata


def _config_path(args: argparse.Namespace) -> Path:
    return Path(args.config or DEFAULT_CONFIG_PATH)


def _load_or_init_config(args: argparse.Namespace) -> FacebookApiConfig:
    path = _config_path(args)
    if not path.exists():
        raise SystemExit(
            f"Config not found: {path}\n\n"
            f"To create config with Facebook credentials from curl:\n"
            f"  1. Open Browser DevTools (F12) → Network tab\n"
            f"  2. Make a request to a Facebook page\n"
            f"  3. Find the GraphQL request and copy as cURL\n"
            f"  4. Save the curl to a file (e.g., request.curl)\n"
            f"  5. Run: facebook-api-cli auth extract-curl --curl-file request.curl\n"
            f"  6. Then: facebook-api-cli auth parse-curl --curl-file request.curl\n\n"
            f"Required fields: cookie_string, fb_dtsg, lsd, doc_id"
        )
    return load_config(path)


def _print_result(envelope: dict[str, Any]) -> None:
    result = {
        "response": envelope.get("response"),
        "parsed_count": _count(envelope),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _count(envelope: dict[str, Any]) -> int | None:
    parsed = envelope.get("parsed") or {}
    if "count" in parsed:
        return parsed["count"]
    item = parsed.get("item")
    return 1 if item else None


def cmd_init_config(args: argparse.Namespace) -> None:
    raise SystemExit(
        "Cannot init empty config. All credentials are required.\n\n"
        "To create config from your Facebook curl request:\n"
        "  facebook-api-cli auth extract-curl --curl-file request.curl\n"
        "  facebook-api-cli auth parse-curl --curl-file request.curl\n\n"
        "Required fields: cookie_string, fb_dtsg, lsd, doc_id"
    )


def cmd_auth_parse_curl(args: argparse.Namespace) -> None:
    curl_text = args.curl or ""
    if args.curl_file:
        curl_text = Path(args.curl_file).read_text(encoding="utf-8")
    if not curl_text.strip():
        raise SystemExit("Provide --curl or --curl-file.")
    config = parse_curl_to_config(_config_path(args), curl_text)
    print(f"Saved auth to {_config_path(args)}")
    print(auth_summary(config))


def cmd_auth_show(args: argparse.Namespace) -> None:
    config = _load_or_init_config(args)
    print(auth_summary(config))


def cmd_auth_extract_curl(args: argparse.Namespace) -> None:
    curl_text = args.curl or ""
    if args.curl_file:
        curl_text = Path(args.curl_file).read_text(encoding="utf-8")
    if not curl_text.strip():
        raise SystemExit("Provide --curl or --curl-file.")

    data = extract_curl_auth(curl_text)
    result = {
        "doc_id": data.get("doc_id", ""),
        "fb_dtsg": data.get("fb_dtsg", ""),
        "lsd": data.get("lsd", ""),
        "cookies": data.get("cookies", ""),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_fanpage_posts(args: argparse.Namespace) -> None:
    config = _load_or_init_config(args)
    envelope = fetch_fanpage_posts(
        config,
        fanpage_id=args.fanpage_id,
        username=args.username,
        url=args.url,
        limit=args.limit,
        cursor=args.cursor,
        output=args.output,
        doc_id=args.doc_id or None,
    )
    _print_result(envelope)


def cmd_fanpage_id(args: argparse.Namespace) -> None:
    config = _load_or_init_config(args)
    fanpage_id = resolve_fanpage_id(config, username=args.username, url=args.url)
    if not fanpage_id:
        raise SystemExit(
            "Cannot resolve fanpage_id from the provided --username/--url."
        )
    print(json.dumps({"fanpage_id": fanpage_id}, ensure_ascii=False, indent=2))


def cmd_post(args: argparse.Namespace) -> None:
    config = _load_or_init_config(args)
    envelope = fetch_post_metadata(
        config,
        url=args.url,
        post_id=args.post_id,
        story_id=args.story_id,
        as_reel=False,
        output=args.output,
    )
    _print_result(envelope)


def cmd_reel(args: argparse.Namespace) -> None:
    config = _load_or_init_config(args)
    envelope = fetch_post_metadata(
        config,
        url=args.url,
        post_id=args.reel_id,
        story_id=args.story_id,
        as_reel=True,
        output=args.output,
    )
    _print_result(envelope)


def cmd_comments(args: argparse.Namespace) -> None:
    config = _load_or_init_config(args)
    envelope = fetch_comments(
        config,
        post_id=args.post_id,
        feedback_id=args.feedback_id,
        max_comments=args.max_comments,
        cursor=args.cursor,
        feed_location=args.feed_location,
        output=args.output,
    )
    _print_result(envelope)


def cmd_replies(args: argparse.Namespace) -> None:
    config = _load_or_init_config(args)
    envelope = fetch_replies(
        config,
        post_id=args.post_id,
        parent_comment_id=args.parent_comment_id,
        comment_feedback_id=args.comment_feedback_id,
        expansion_token=args.expansion_token,
        output=args.output,
    )
    _print_result(envelope)


def cmd_media(args: argparse.Namespace) -> None:
    config = _load_or_init_config(args)
    envelope = fetch_media(
        config,
        post_id=args.post_id,
        node_id=args.node_id,
        max_items=args.max,
        output=args.output,
    )
    _print_result(envelope)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Test Facebook GraphQL requests from CLI."
    )
    parser.add_argument(
        "--config", default=str(DEFAULT_CONFIG_PATH), help="Path to CLI config JSON."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    init_cmd = sub.add_parser("init-config", help="Create a config file.")
    init_cmd.add_argument("--force", action="store_true")
    init_cmd.set_defaults(func=cmd_init_config)

    auth = sub.add_parser("auth", help="Manage cookie/fb_dtsg auth config.")
    auth_sub = auth.add_subparsers(dest="auth_command", required=True)
    parse_curl = auth_sub.add_parser(
        "parse-curl", help="Parse copied Facebook cURL into config."
    )
    parse_curl.add_argument("--curl")
    parse_curl.add_argument("--curl-file")
    parse_curl.set_defaults(func=cmd_auth_parse_curl)
    extract_curl = auth_sub.add_parser(
        "extract-curl", help="Extract doc_id, fb_dtsg, cookies from cURL (JSON output)."
    )
    extract_curl.add_argument("--curl")
    extract_curl.add_argument("--curl-file")
    extract_curl.set_defaults(func=cmd_auth_extract_curl)

    show = auth_sub.add_parser("show", help="Show masked auth summary.")
    show.set_defaults(func=cmd_auth_show)

    fanpage = sub.add_parser("fanpage-posts", help="Fetch fanpage timeline posts.")
    fanpage.add_argument("--fanpage-id")
    fanpage.add_argument("--username")
    fanpage.add_argument("--url")
    fanpage.add_argument("--limit", type=int, default=10)
    fanpage.add_argument("--cursor")
    fanpage.add_argument(
        "--doc-id",
        default=None,
        help="Override ProfileCometTimelineFeedRefetchQuery doc_id from browser.",
    )
    fanpage.add_argument("--output")
    fanpage.set_defaults(func=cmd_fanpage_posts)

    fanpage_id = sub.add_parser(
        "fanpage-id", help="Resolve numeric fanpage id from username or URL."
    )
    fanpage_id.add_argument("--username")
    fanpage_id.add_argument("--url")
    fanpage_id.set_defaults(func=cmd_fanpage_id)

    post = sub.add_parser("post", help="Fetch regular post/permalink metadata.")
    post.add_argument("--url", required=True)
    post.add_argument("--post-id")
    post.add_argument("--story-id")
    post.add_argument("--output")
    post.set_defaults(func=cmd_post)

    reel = sub.add_parser("reel", help="Fetch reel metadata using permalink flow.")
    reel.add_argument("--url", required=True)
    reel.add_argument("--reel-id")
    reel.add_argument("--story-id")
    reel.add_argument("--output")
    reel.set_defaults(func=cmd_reel)

    comments = sub.add_parser("comments", help="Fetch comments for a post.")
    comments.add_argument("--post-id", required=True)
    comments.add_argument("--feedback-id")
    comments.add_argument("--max-comments", type=int, default=100)
    comments.add_argument("--cursor")
    comments.add_argument("--feed-location", default="DEDICATED_COMMENTING_SURFACE")
    comments.add_argument("--output")
    comments.set_defaults(func=cmd_comments)

    replies = sub.add_parser("replies", help="Fetch replies for one comment.")
    replies.add_argument("--post-id", required=True)
    replies.add_argument("--parent-comment-id", required=True)
    replies.add_argument("--comment-feedback-id", required=True)
    replies.add_argument("--expansion-token", required=True)
    replies.add_argument("--output")
    replies.set_defaults(func=cmd_replies)

    media = sub.add_parser("media", help="Fetch media/photo pagination.")
    media.add_argument("--post-id", required=True)
    media.add_argument("--node-id", required=True)
    media.add_argument("--max", type=int, default=20)
    media.add_argument("--output")
    media.set_defaults(func=cmd_media)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
