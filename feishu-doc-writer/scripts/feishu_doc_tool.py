#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request


def http_json(method, base_url, path, payload=None, access_token=None, timeout=30):
    url = base_url.rstrip("/") + path
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"

    request = urllib.request.Request(url=url, data=body, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} for {path}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Request failed for {path}: {exc}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Non-JSON response for {path}: {raw}") from exc

    code = data.get("code")
    if code is not None and code != 0:
        msg = data.get("msg", "unknown error")
        raise RuntimeError(f"Feishu API error code={code}, msg={msg}, response={json.dumps(data, ensure_ascii=False)}")

    return data


def get_app_access_token(base_url, app_id, app_secret):
    response = http_json(
        "POST",
        base_url,
        "/open-apis/auth/v3/app_access_token/internal",
        payload={"app_id": app_id, "app_secret": app_secret},
    )
    token = response.get("app_access_token")
    if not token:
        raise RuntimeError(f"Missing app_access_token in response: {json.dumps(response, ensure_ascii=False)}")
    return response


def get_tenant_access_token(base_url, app_id, app_secret):
    response = http_json(
        "POST",
        base_url,
        "/open-apis/auth/v3/tenant_access_token/internal",
        payload={"app_id": app_id, "app_secret": app_secret},
    )
    token = response.get("tenant_access_token")
    if not token:
        raise RuntimeError(f"Missing tenant_access_token in response: {json.dumps(response, ensure_ascii=False)}")
    return response


def get_user_access_token(base_url, app_access_token, code):
    payload = {"grant_type": "authorization_code", "code": code}
    return http_json(
        "POST",
        base_url,
        "/open-apis/authen/v1/access_token",
        payload=payload,
        access_token=app_access_token,
    )


def refresh_user_access_token(base_url, app_access_token, app_id, app_secret, refresh_token):
    payload = {
        "grant_type": "refresh_token",
        "client_id": app_id,
        "client_secret": app_secret,
        "refresh_token": refresh_token,
    }
    return http_json(
        "POST",
        base_url,
        "/open-apis/authen/v1/refresh_access_token",
        payload=payload,
        access_token=app_access_token,
    )


def create_document(base_url, access_token, title, folder_token=None):
    payload = {"title": title}
    if folder_token:
        payload["folder_token"] = folder_token

    return http_json(
        "POST",
        base_url,
        "/open-apis/docx/v1/documents",
        payload=payload,
        access_token=access_token,
    )


def load_paragraphs(text, text_file):
    if text and text_file:
        raise RuntimeError("Use either --text or --text-file, not both.")
    if not text and not text_file:
        raise RuntimeError("Provide --text or --text-file.")

    if text_file:
        content = Path(text_file).read_text(encoding="utf-8")
    else:
        content = text

    lines = [line.strip() for line in content.splitlines()]
    paragraphs = [line for line in lines if line]
    if not paragraphs:
        raise RuntimeError("No non-empty paragraphs found.")
    return paragraphs


def append_paragraphs(base_url, access_token, document_id, parent_block_id, paragraphs, index=None):
    children = []
    for paragraph in paragraphs:
        children.append(
            {
                "block_type": 2,
                "text": {
                    "elements": [
                        {
                            "text_run": {
                                "content": paragraph,
                            }
                        }
                    ],
                    "style": {},
                },
            }
        )

    payload = {"children": children}
    if index is not None:
        payload["index"] = index

    return http_json(
        "POST",
        base_url,
        f"/open-apis/docx/v1/documents/{document_id}/blocks/{parent_block_id}/children",
        payload=payload,
        access_token=access_token,
    )


def list_folder_files(base_url, access_token, folder_token=None, page_size=200):
    files = []
    page_token = None

    while True:
        params = {"page_size": page_size, "order_by": "EditedTime", "direction": "DESC"}
        if folder_token:
            params["folder_token"] = folder_token
        if page_token:
            params["page_token"] = page_token

        query = urllib.parse.urlencode(params)
        response = http_json(
            "GET",
            base_url,
            f"/open-apis/drive/v1/files?{query}",
            access_token=access_token,
        )
        data = response.get("data", {})
        files.extend(data.get("files", []))
        has_more = data.get("has_more", False)
        page_token = data.get("next_page_token")

        # Root folder listing does not paginate according to the official docs.
        if not has_more or not page_token:
            break

    return files


def find_docx_by_title(base_url, access_token, title, folder_token=None):
    candidates = list_folder_files(base_url, access_token, folder_token=folder_token)
    for item in candidates:
        if item.get("type") == "docx" and item.get("name") == title:
            return item
    return None


def get_docx_url(base_url, access_token, document_id):
    payload = {
        "request_docs": [{"doc_token": document_id, "doc_type": "docx"}],
        "with_url": True,
    }
    response = http_json(
        "POST",
        base_url,
        "/open-apis/drive/v1/metas/batch_query",
        payload=payload,
        access_token=access_token,
    )
    metas = response.get("data", {}).get("metas", [])
    if not metas:
        return None
    return metas[0].get("url")


def upsert_doc_by_title(base_url, access_token, title, paragraphs, folder_token=None, tenant_domain=None):
    existing = find_docx_by_title(base_url, access_token, title, folder_token=folder_token)
    action = "append_existing"
    if existing:
        document_id = existing["token"]
        url = existing.get("url")
    else:
        created = create_document(base_url, access_token, title, folder_token)
        document_id = created["data"]["document"]["document_id"]
        action = "create_and_append"
        url = get_docx_url(base_url, access_token, document_id)

    append_result = append_paragraphs(
        base_url,
        access_token,
        document_id,
        document_id,
        paragraphs,
        index=None,
    )

    if not url:
        url = get_docx_url(base_url, access_token, document_id)

    if tenant_domain:
        tenant_domain = tenant_domain.strip().replace("https://", "").replace("http://", "").rstrip("/")
        if tenant_domain:
            url = f"https://{tenant_domain}/docx/{document_id}"

    return {
        "action": action,
        "title": title,
        "document_id": document_id,
        "url": url,
        "append_result": append_result.get("data", {}),
    }


def print_json(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def parse_kv_config(path):
    config = {}
    for lineno, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            raise RuntimeError(f"Invalid config line {lineno} in {path}: expected KEY=VALUE")

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise RuntimeError(f"Invalid config line {lineno} in {path}: empty key")

        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        config[key] = value
    return config


def load_config(config_path):
    if config_path:
        path = Path(config_path).expanduser().resolve()
        if not path.exists():
            raise RuntimeError(f"Config file not found: {path}")
        if not path.is_file():
            raise RuntimeError(f"Config path is not a file: {path}")
        return parse_kv_config(path)

    default_path = Path("feishu.config")
    if default_path.exists():
        return parse_kv_config(default_path.resolve())
    return {}


def get_value(args, config, arg_name, config_keys, required=False):
    value = getattr(args, arg_name, None)
    if value is not None and value != "":
        return value
    for key in config_keys:
        from_config = config.get(key)
        if from_config is not None and from_config != "":
            return from_config
    if required:
        keys = ", ".join(config_keys)
        raise RuntimeError(f"Missing {arg_name}. Provide --{arg_name.replace('_', '-')} or set one of [{keys}] in config.")
    return None


def resolve_access_token(args, config, base_url):
    token = get_value(
        args,
        config,
        "access_token",
        ("ACCESS_TOKEN", "TENANT_ACCESS_TOKEN", "USER_ACCESS_TOKEN"),
        required=False,
    )
    if token:
        return token, "provided"

    app_id = get_value(args, config, "app_id", ("APP_ID",), required=False)
    app_secret = get_value(args, config, "app_secret", ("APP_SECRET",), required=False)
    if app_id and app_secret:
        token_result = get_tenant_access_token(base_url, app_id, app_secret)
        return token_result["tenant_access_token"], "generated_from_app_credentials"

    raise RuntimeError(
        "Missing access token. Provide ACCESS_TOKEN (or --access-token), or provide APP_ID and APP_SECRET for auto token generation."
    )


def build_parser():
    parser = argparse.ArgumentParser(description="Feishu OpenAPI helper for doc writing workflows.")
    parser.add_argument("--base-url", help="Feishu OpenAPI base URL")
    parser.add_argument("--config", help="Path to KEY=VALUE config file. Defaults to ./feishu.config if present.")

    subparsers = parser.add_subparsers(dest="command", required=True)

    app_token_parser = subparsers.add_parser("get-app-token", help="Get app_access_token")
    app_token_parser.add_argument("--app-id")
    app_token_parser.add_argument("--app-secret")

    tenant_token_parser = subparsers.add_parser("get-tenant-token", help="Get tenant_access_token")
    tenant_token_parser.add_argument("--app-id")
    tenant_token_parser.add_argument("--app-secret")

    user_token_parser = subparsers.add_parser("get-user-token", help="Get user_access_token by OAuth code")
    user_token_parser.add_argument("--app-access-token")
    user_token_parser.add_argument("--code", help="OAuth authorization code")

    refresh_parser = subparsers.add_parser("refresh-user-token", help="Refresh user_access_token")
    refresh_parser.add_argument("--app-access-token")
    refresh_parser.add_argument("--app-id")
    refresh_parser.add_argument("--app-secret")
    refresh_parser.add_argument("--refresh-token")

    create_doc_parser = subparsers.add_parser("create-doc", help="Create a Feishu document")
    create_doc_parser.add_argument("--access-token")
    create_doc_parser.add_argument("--title")
    create_doc_parser.add_argument("--folder-token")

    append_parser = subparsers.add_parser("append-paragraph", help="Append paragraph blocks")
    append_parser.add_argument("--access-token")
    append_parser.add_argument("--document-id")
    append_parser.add_argument("--parent-block-id", help="Defaults to document id")
    append_parser.add_argument("--index", type=int, help="Insert index under parent block")
    append_parser.add_argument("--text", help="Single or multi-line text")
    append_parser.add_argument("--text-file", help="UTF-8 text file; one non-empty line per paragraph")

    upsert_parser = subparsers.add_parser(
        "upsert-doc",
        help="Create a docx by title if missing, else append to the existing one",
    )
    upsert_parser.add_argument("--title", help="Document title")
    upsert_parser.add_argument("--folder-token", help="Optional folder token for lookup and creation")
    upsert_parser.add_argument("--tenant-domain", help="Optional tenant domain, e.g. qw1yg7o07s0.feishu.cn")
    upsert_parser.add_argument("--text", help="Single or multi-line text")
    upsert_parser.add_argument("--text-file", help="UTF-8 text file; one non-empty line per paragraph")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    try:
        config = load_config(args.config)
        base_url = get_value(args, config, "base_url", ("BASE_URL",), required=False) or "https://open.feishu.cn"

        if args.command == "get-app-token":
            app_id = get_value(args, config, "app_id", ("APP_ID",), required=True)
            app_secret = get_value(args, config, "app_secret", ("APP_SECRET",), required=True)
            result = get_app_access_token(base_url, app_id, app_secret)
        elif args.command == "get-tenant-token":
            app_id = get_value(args, config, "app_id", ("APP_ID",), required=True)
            app_secret = get_value(args, config, "app_secret", ("APP_SECRET",), required=True)
            result = get_tenant_access_token(base_url, app_id, app_secret)
        elif args.command == "get-user-token":
            app_access_token = get_value(
                args,
                config,
                "app_access_token",
                ("APP_ACCESS_TOKEN",),
                required=True,
            )
            code = get_value(args, config, "code", ("OAUTH_CODE",), required=True)
            result = get_user_access_token(base_url, app_access_token, code)
        elif args.command == "refresh-user-token":
            app_access_token = get_value(
                args,
                config,
                "app_access_token",
                ("APP_ACCESS_TOKEN",),
                required=True,
            )
            app_id = get_value(args, config, "app_id", ("APP_ID",), required=True)
            app_secret = get_value(args, config, "app_secret", ("APP_SECRET",), required=True)
            refresh_token = get_value(args, config, "refresh_token", ("REFRESH_TOKEN",), required=True)
            result = refresh_user_access_token(
                base_url,
                app_access_token,
                app_id,
                app_secret,
                refresh_token,
            )
        elif args.command == "create-doc":
            access_token, token_source = resolve_access_token(args, config, base_url)
            title = get_value(args, config, "title", ("TITLE",), required=True)
            folder_token = get_value(args, config, "folder_token", ("FOLDER_TOKEN",), required=False)
            result = create_document(base_url, access_token, title, folder_token)
            result["token_source"] = token_source
        elif args.command == "append-paragraph":
            access_token, token_source = resolve_access_token(args, config, base_url)
            document_id = get_value(args, config, "document_id", ("DOCUMENT_ID",), required=True)
            parent_block_id = get_value(
                args,
                config,
                "parent_block_id",
                ("PARENT_BLOCK_ID",),
                required=False,
            ) or document_id
            text = get_value(args, config, "text", ("TEXT",), required=False)
            text_file = get_value(args, config, "text_file", ("TEXT_FILE",), required=False)
            paragraphs = load_paragraphs(text, text_file)
            result = append_paragraphs(
                base_url,
                access_token,
                document_id,
                parent_block_id,
                paragraphs,
                args.index,
            )
            result["token_source"] = token_source
        elif args.command == "upsert-doc":
            access_token, token_source = resolve_access_token(args, config, base_url)
            title = get_value(args, config, "title", ("TITLE",), required=True)
            folder_token = get_value(args, config, "folder_token", ("FOLDER_TOKEN",), required=False)
            tenant_domain = get_value(args, config, "tenant_domain", ("TENANT_DOMAIN",), required=False)
            text = get_value(args, config, "text", ("TEXT",), required=False)
            text_file = get_value(args, config, "text_file", ("TEXT_FILE",), required=False)
            paragraphs = load_paragraphs(text, text_file)
            result = upsert_doc_by_title(
                base_url,
                access_token,
                title,
                paragraphs,
                folder_token=folder_token,
                tenant_domain=tenant_domain,
            )
            result["token_source"] = token_source
        else:
            parser.error(f"Unsupported command: {args.command}")
            return 2
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print_json(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
