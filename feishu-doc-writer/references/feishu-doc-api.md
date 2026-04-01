# Feishu Docx API Notes

Use this reference when writing content into Feishu documents.

## Typical Write Sequence

1. Obtain access token (`tenant_access_token` or `user_access_token`).
2. Create a document via Docx API.
3. Append paragraph blocks to the root block (default root block id can be the document id in this skill's helper script).
4. Continue appending with controlled block batches.

## Common Endpoints

Use base host `https://open.feishu.cn`.

1. Create document: `POST /open-apis/docx/v1/documents`
2. Append children blocks: `POST /open-apis/docx/v1/documents/{document_id}/blocks/{block_id}/children`

## Text Block Payload Pattern

Use block type `2` with `text.elements[].text_run.content`.

## Operational Advice

1. Append in small batches to simplify retries.
2. Keep local source content in plain text/markdown and transform incrementally.
3. Return `document_id` and API response to the caller after each mutation step.
4. On schema mismatch errors, compare payload format against the latest official Docx API docs in the Open Platform console.
