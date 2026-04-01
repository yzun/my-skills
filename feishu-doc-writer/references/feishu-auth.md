# Feishu Auth Setup For Doc Writing

Use this reference when implementing or troubleshooting authentication for writing Feishu docs.

## Auth Mode Selection

1. Use `tenant_access_token` for server-to-server automation without end-user identity.
2. Use login-state OAuth (`authen/v1`) when writing as a specific user or when the product requires user authorization.

## Configuration Requirements

1. Create a self-built app in Feishu Open Platform.
2. Record `app_id` and `app_secret`.
3. Enable and approve document-related scopes required by your target APIs.
4. For OAuth flow, configure redirect URI and callback service.
5. Store long-term secrets in a local config file excluded from git, or in a secret store.
6. Store access token + refresh token securely (database/secret store), with expiry metadata.

## Core Token Endpoints

Use base host `https://open.feishu.cn`.

1. `POST /open-apis/auth/v3/tenant_access_token/internal`
2. `POST /open-apis/auth/v3/app_access_token/internal`
3. `POST /open-apis/authen/v1/access_token`
4. `POST /open-apis/authen/v1/refresh_access_token`

## Login-State Management Notes

1. Exchange authorization `code` for `user_access_token` using `app_access_token` in Authorization header.
2. Persist `refresh_token` and rotate before expiry.
3. Handle token refresh proactively and on 401/permission failures.
4. Bind local session/user record to Feishu identifiers (`open_id`, `union_id`, `user_id`) as needed.

## Security Rules

1. Never commit secrets or tokens to repository.
2. Never print full token values in logs.
3. Rotate compromised secrets immediately.

## Official Links

1. Login-state management overview: https://open.feishu.cn/document/server-docs/authentication-management/login-state-management/usum
2. Tenant token: https://open.feishu.cn/document/server-docs/authentication-management/access-token/tenant_access_token_internal
3. App token: https://open.feishu.cn/document/server-docs/authentication-management/access-token/app_access_token_internal
