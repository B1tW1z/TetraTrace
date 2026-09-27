# TetraTrace

TetraTrace is an Automated Digital Forensics Investigation Platform built on top of the OpenRelik orchestration engine. It provides a unified interface for submitting forensic evidence, running appropriate analyses, tracking execution, and viewing resulting findings.

## Architecture

TetraTrace is composed of the following core components:
- **Server**: A FastAPI backend that handles user requests, evidence ingestion, and task dispatching.
- **UI**: A Vue 3 frontend that provides the user interface for TetraTrace.
- **Mediator**: A service that monitors Celery tasks and updates the backend datastore.
- **Forensic Workers**: Four independent analysis workers that process evidence using specialized forensic tools.

### Forensic Workers

TetraTrace includes four custom forensic workers:
1. **Memory Analysis Worker (`openrelik-worker-memory`)**: Uses Volatility 3 to analyze memory dumps.
2. **Disk Analysis Worker (`openrelik-worker-disk`)**: Uses Sleuth Kit (`fsstat`, `fls`) to analyze disk images.
3. **Network Analysis Worker (`openrelik-worker-network`)**: Uses `tshark` (PyShark/Scapy) to parse network captures.
4. **Malware Analysis Worker (`openrelik-worker-malware`)**: Uses YARA and `pefile` to scan and extract metadata from potentially malicious files.

## Prerequisites

- Docker and Docker Compose
- Python 3.11+ (for local development)

## Setup and Installation

1. **Clone the Repository Structure**
   TetraTrace is structured with the following submodules/folders:
   - `deployment/`: Contains the Docker Compose files and configuration.
   - `server/`: The backend API server.
   - `ui/`: The frontend Vue SPA.
   - `workers/`: Contains the four custom forensic workers (`memory`, `disk`, `network`, `malware`).

2. **Run the Deployment**
   Navigate to the deployment directory and start the platform using Docker Compose:
   ```bash
   cd deployment/docker
   docker compose --env-file config_latest.env -f docker-compose_latest.yml up -d --build
   ```
   *Note: This command will automatically build the UI from the local source to apply the TetraTrace rebranding, and will build the four custom workers.*

3. **Access the Platform**
   - **Frontend UI**: http://localhost:8711
   - **Backend API**: http://localhost:8710

   The default login is managed via the local authentication method (if enabled) or Google OAuth depending on your `settings.toml` configuration.

## Development

To modify the workers, navigate to their respective directories in `workers/`.
Each worker is a Celery worker that communicates with the main server via Redis.
To test a worker locally, you can use the `uv` package manager:
```bash
cd workers/memory
uv run celery --app=src.app worker --task-events --concurrency=1 --loglevel=INFO -Q openrelik-worker-memory
```
