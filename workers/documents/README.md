# TetraTrace Document Analysis worker

Office documents (macros, auto-exec, embedded objects, DDE) with oletools, and PDFs (JavaScript, OpenAction, Launch, embedded files).

Queue: `tetratrace-worker-documents`. Development:

```bash
uv sync --group test && uv run --group test pytest
```
