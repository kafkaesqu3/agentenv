---
name: scraping
description: Extract structured rows from supplied HTML pages or files, including tables populated by JavaScript.
---

Identify the requested fields, the source URL or file, and the expected row identifier. Inspect a single page before following pagination. Read static HTML directly. For a JavaScript-populated table, use the installed Chromium browser to inspect the rendered DOM. For example, run `chromium --headless --disable-gpu --dump-dom URL` as the ordinary image user, using the supplied URL or a local file URI.

Match fields within each row so values from adjacent rows stay separate. Preserve identifiers, units and source URLs. Normalize numbers to the requested schema and mark missing values as null. Check the row count and duplicate identifiers before returning the result. Use only the requested pages and pagination scope.
