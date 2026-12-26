# TetraTrace Metadata (ExifTool) worker

File metadata with ExifTool: authors, software, created and modified dates, GPS, camera and device details, and anomalies such as a file type that does not match its extension.

Queue: `tetratrace-worker-metadata`. Development:

```bash
uv sync --group test && uv run --group test pytest
```
