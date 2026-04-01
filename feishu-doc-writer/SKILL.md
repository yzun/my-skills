---
name: feishu-doc-writer
description: Write and update Feishu documents via OpenAPI with production-ready auth workflows. Use when users need automated upsert by title (append if document exists, create then append if missing), bulk writing to Feishu docs, or Feishu app authentication setup (app_id/app_secret, scopes, redirect URI, token refresh, login-state management).
---

# Feishu Doc Writer

## Overview

Use this skill to create and update Feishu documents through OpenAPI, and to guide users through the required app/auth configuration before any API call.

Read [references/feishu-auth.md](references/feishu-auth.md) first when the request mentions login state, authorization, token renewal, or callback URLs.
Read [references/feishu-doc-api.md](references/feishu-doc-api.md) first when the request focuses on writing document content.

## Workflow Decision

1. Choose auth mode before writing any document.
2. Use tenant token flow for backend automation that does not require end-user identity.
3. Use login-state flow for operations that must run as a user, or when a user explicitly asks for OAuth login.

## Required Configuration Checklist

Collect and confirm all items below with the user before execution:

1. `app_id` and `app_secret` from a Feishu self-built app.
2. Required permission scopes for Docx write operations (confirm exact scope names in Feishu console).
3. App publish/availability status in the target tenant.
4. For login-state flow: redirect URI, callback handler, and secure token storage strategy.
5. Runtime secret input method (local config file or secret manager), never committed to git.

## Command Workflow

Use `scripts/feishu_doc_tool.py` for deterministic API operations.

Create a local config file first (`key=value`, one key per line). Start from `references/feishu.config.example`.

```ini
TENANT_DOMAIN=your-tenant.feishu.cn
APP_ID=cli_xxx
APP_SECRET=xxx
BASE_URL=https://open.feishu.cn
```

Use `--config ./feishu.config`. If `./feishu.config` exists, `--config` can be omitted.

### Fully Automated Write (Recommended)

Single command behavior:

1. Auto-generate tenant token from `APP_ID` + `APP_SECRET`.
2. Find `docx` by title in root folder (or `FOLDER_TOKEN` if provided).
3. If missing, create the document.
4. Append new content to that document.
5. Return `document_id` and URL.

```bash
python3 scripts/feishu_doc_tool.py --config ./feishu.config upsert-doc \
  --title "Weekly Project Update" \
  --text "This week we completed API integration."
```

Append from file:

```bash
python3 scripts/feishu_doc_tool.py --config ./feishu.config upsert-doc \
  --title "Weekly Project Update" \
  --text-file ./draft.txt
```

Optional config fields:

```ini
FOLDER_TOKEN=fldcnxxx
TITLE=Weekly Project Update
TEXT=This week we completed API integration.
```

Use config values directly (no CLI title/text):

```ini
TITLE=Weekly Project Update
TEXT=This week we completed API integration.
```

```bash
python3 scripts/feishu_doc_tool.py --config ./feishu.config upsert-doc
```

### Advanced Commands (Optional)

Manual token retrieval:

```bash
python3 scripts/feishu_doc_tool.py --config ./feishu.config get-tenant-token
```

Explicit create:

```bash
python3 scripts/feishu_doc_tool.py --config ./feishu.config create-doc --title "New Doc"
```

Explicit append by document id:

```bash
python3 scripts/feishu_doc_tool.py --config ./feishu.config append-paragraph \
  --document-id "doxcxxx" \
  --text "Append this line"
```

## Execution Rules

1. Ask for missing required config instead of guessing secrets, scopes, or redirect URIs.
2. Keep tokens out of code, logs, and committed files.
3. If Feishu returns auth errors, recheck app type, scope approval, tenant availability, and token expiry before retrying.
4. Return API response essentials clearly: `document_id`, token mode used, and next command to continue writing.

## Share This Skill

1. Share the entire `feishu-doc-writer/` directory.
2. Install it at `${CODEX_HOME:-~/.codex}/skills/feishu-doc-writer` on each teammate machine.
3. Restart Codex and invoke with `$feishu-doc-writer`.
4. Instruct teammates to provide their own `app_id`, `app_secret`, and OAuth callback config.
5. Do not share any real token or secret in examples, issue trackers, or commit history.

## Official References

1. Authentication and login-state management: https://open.feishu.cn/document/server-docs/authentication-management/login-state-management/usum
2. Tenant token API docs: https://open.feishu.cn/document/server-docs/authentication-management/access-token/tenant_access_token_internal
3. App token API docs: https://open.feishu.cn/document/server-docs/authentication-management/access-token/app_access_token_internal
