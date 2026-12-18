"""One-Time Meta App Token Exchange, Never-Expiring Page Token Extractor & API Permission Tester."""

from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

from config import PAGE_NAME
from publisher.env_loader import load_local_env, write_env_updates
from publisher.meta_client import DEFAULT_GRAPH_VERSION, HttpTransport, MetaApiError, MetaClient


def exchange_for_permanent_page_token(
    *,
    app_id: str,
    app_secret: str,
    short_user_token: str,
    target_page_name: str = PAGE_NAME,
    target_page_id: str | None = None,
    graph_version: str = DEFAULT_GRAPH_VERSION,
    transport: HttpTransport | None = None,
) -> dict[str, str]:
    """Exchange short Graph API Explorer token -> 60-day User Token -> Permanent Page Token + IG ID."""
    client = MetaClient(page_id="pending", page_token=short_user_token, graph_version=graph_version, transport=transport)
    ex_res = client._request_json(
        "GET",
        f"https://graph.facebook.com/{graph_version}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id.strip(),
            "client_secret": app_secret.strip(),
            "fb_exchange_token": short_user_token.strip(),
        },
        token="",
    )
    long_user_tok = str(ex_res["access_token"])

    acct_client = MetaClient(page_id="pending", page_token=long_user_tok, graph_version=graph_version, transport=transport)
    chosen = None
    if target_page_id:
        chosen = acct_client._request_json(
            "GET",
            f"https://graph.facebook.com/{graph_version}/{target_page_id.strip()}",
            params={"fields": "id,name,access_token,instagram_business_account{id,username}"},
        )
    else:
        accts = acct_client._request_json(
            "GET",
            f"https://graph.facebook.com/{graph_version}/me/accounts",
            params={"fields": "id,name,access_token,instagram_business_account{id,username}"},
        )
        pages = accts.get("data", [])
        if not pages:
            raise MetaApiError(
                "No managed Facebook Pages returned from /me/accounts. Pass --page-id <META_PAGE_ID> for New Pages Experience / Business Portfolios."
            )
        target_low = target_page_name.strip().lower()
        for p in pages:
            if str(p.get("name", "")).strip().lower() == target_low:
                chosen = p
                break
        if chosen is None:
            if len(pages) == 1:
                chosen = pages[0]
            else:
                names = [p.get("name") for p in pages]
                raise MetaApiError(f"Page '{target_page_name}' not found among {names}.")

    if not chosen or not chosen.get("access_token"):
        raise MetaApiError(
            "Facebook returned the Page node without an access_token. Confirm Full Control on the Page inside its Business Portfolio."
        )

    ig_info = chosen.get("instagram_business_account") or {}
    return {
        "META_PAGE_ID": str(chosen["id"]),
        "META_PAGE_NAME": str(chosen.get("name", "")),
        "META_PAGE_TOKEN": str(chosen["access_token"]),
        "IG_BUSINESS_ID": str(ig_info.get("id", "")),
        "IG_USERNAME": str(ig_info.get("username", "")),
    }


def _make_test_jpeg(path: Path) -> Path:
    """Create a minimal dark branded 640x640 JPEG for ephemeral IG API permission verification."""
    try:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (640, 640), (10, 17, 32))
        dr = ImageDraw.Draw(im)
        dr.rectangle([24, 24, 616, 616], outline=(56, 189, 248), width=4)
        dr.text((210, 300), "PUZZLE SIMULATOR", fill=(244, 248, 255))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=92)
        path.write_bytes(buf.getvalue())
    except Exception:
        path.write_bytes(b"\xff\xd8\xff\xe0" + b"test" + b"\xff\xd9")
    return path


def run_permission_test_calls(
    page_id: str,
    page_token: str,
    ig_business_id: str = "",
    *,
    imgbb_api_key: str = "",
    cleanup_draft: bool = True,
    run_ig_publish_test: bool = True,
    transport: HttpTransport | None = None,
) -> dict[str, Any]:
    """Execute 1 safe Graph API call per permission (FB unpublished draft + IG test-publish/comment/delete)."""
    client = MetaClient(
        page_id=page_id,
        page_token=page_token,
        ig_business_id=ig_business_id,
        imgbb_api_key=imgbb_api_key or None,
        publish_enabled=True,
        transport=transport,
    )
    report: dict[str, Any] = {}

    report["me"] = client.get_token_health()
    report["feed_count"] = len(client.list_recent_posts(limit=3))

    draft = client._request_json(
        "POST",
        client._base(f"{page_id}/feed"),
        form_data={"message": "[Puzzle Simulator API Draft Check - Safe to Delete]", "published": "false"},
    )
    draft_id = str(draft["id"])
    report["draft_post_id"] = draft_id

    cmt = client.post_comment(draft_id, "Automated API permission verification check.")
    report["draft_comment_id"] = cmt.get("id")
    report["read_comments_count"] = len(client.list_post_comments(draft_id, limit=5))

    if cleanup_draft:
        client.delete_post(draft_id)
        report["draft_deleted"] = True

    if ig_business_id:
        ig_res = client._request_json("GET", client._base(ig_business_id), params={"fields": "id,username"})
        report["instagram_account"] = ig_res
        report["instagram_media_count"] = len(client.list_recent_ig_media(limit=2))

        if run_ig_publish_test:
            with tempfile.TemporaryDirectory() as td:
                tmp_jpg = _make_test_jpeg(Path(td) / "api_test.jpg")
                ig_pub = client.publish_ig_photo(
                    tmp_jpg,
                    "Puzzle Simulator automated API verification.\nDeterministic physics & logic simulation.",
                    publish_now=True,
                )
                ig_media_id = str(ig_pub.get("id", ""))
                report["ig_test_media_id"] = ig_media_id
                if ig_media_id:
                    ig_cmt = client.post_ig_comment(ig_media_id, "Automated IG API permission check.")
                    ig_cid = str(ig_cmt.get("id", ""))
                    report["ig_test_comment_id"] = ig_cid
                    report["ig_read_comments_count"] = len(client.list_ig_comments(ig_media_id, limit=5))
                    if ig_cid:
                        client.hide_ig_comment(ig_cid, hide=True)
                        report["ig_comment_hidden"] = True
                    if cleanup_draft:
                        if transport is None:
                            time.sleep(2.0)
                        try:
                            client.delete_ig_media(ig_media_id)
                            report["ig_test_deleted"] = True
                        except MetaApiError as exc:
                            report["ig_test_deleted"] = False
                            report["ig_delete_note"] = str(exc)

    return report


def main(argv: list[str] | None = None) -> int:
    load_local_env()
    parser = argparse.ArgumentParser(description="Exchange Graph API Explorer token for Never-Expiring Page Token & verify permissions.")
    parser.add_argument("--app-id", type=str, default=None)
    parser.add_argument("--app-secret", type=str, default=None)
    parser.add_argument("--user-token", type=str, default=None)
    parser.add_argument("--page-name", type=str, default=PAGE_NAME)
    parser.add_argument("--page-id", type=str, default=None, help="Numeric Facebook Page ID (recommended for New Pages Experience).")
    parser.add_argument("--run-test-calls", action="store_true", help="Run safe FB draft + IG test API calls.")
    parser.add_argument("--skip-ig-publish", action="store_true", help="Skip live IG test post+delete call.")
    parser.add_argument("--write-env", action="store_true", help="Save META_PAGE_ID / META_PAGE_TOKEN / IG_BUSINESS_ID to .env.")
    args = parser.parse_args(argv)

    need_exchange = bool(
        args.app_id
        or args.user_token
        or args.write_env
        or not args.run_test_calls
        or not (os.getenv("META_PAGE_ID", "").strip() and os.getenv("META_PAGE_TOKEN", "").strip())
    )

    if need_exchange:
        app_id = args.app_id or input("Meta App ID: ").strip()
        app_secret = args.app_secret or input("Meta App Secret: ").strip()
        user_token = args.user_token or input("Short-Lived User Access Token: ").strip()
        page_id_hint = args.page_id or os.getenv("META_PAGE_ID", "").strip() or None
        info = exchange_for_permanent_page_token(
            app_id=app_id,
            app_secret=app_secret,
            short_user_token=user_token,
            target_page_name=args.page_name,
            target_page_id=page_id_hint,
        )
        print(f"Resolved Page: {info['META_PAGE_NAME']} (ID: {info['META_PAGE_ID']})")
        if info["IG_BUSINESS_ID"]:
            print(f"Linked Instagram: @{info['IG_USERNAME']} (ID: {info['IG_BUSINESS_ID']})")
        else:
            print("WARNING: No linked instagram_business_account found on this Page yet.")
        if args.write_env:
            write_env_updates({
                "META_PAGE_ID": info["META_PAGE_ID"],
                "META_PAGE_TOKEN": info["META_PAGE_TOKEN"],
                "IG_BUSINESS_ID": info["IG_BUSINESS_ID"],
            })
            print("Saved credentials cleanly to local .env")
        page_id, page_tok, ig_id = info["META_PAGE_ID"], info["META_PAGE_TOKEN"], info["IG_BUSINESS_ID"]
    else:
        page_id = os.getenv("META_PAGE_ID", "")
        page_tok = os.getenv("META_PAGE_TOKEN", "")
        ig_id = os.getenv("IG_BUSINESS_ID", "")

    if args.run_test_calls:
        res = run_permission_test_calls(
            page_id,
            page_tok,
            ig_id,
            run_ig_publish_test=not args.skip_ig_publish,
        )
        print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
