<div align="center">

<img src="static/img/sza-logo.png" alt="SZA logo" width="180"/>

# SZA
Local AI-assisted DevOps operations over SSH.
</div>

SZA is a Python project that helps manage infrastructure tasks from one place.
It provides a Streamlit UI, a CLI, and an SSH execution layer for running actions on remote servers.

## Project status

SZA is under active development.

Core areas are usable today:
- SSH execution and server management
- Tool discovery and scanning
- Secrets scanning and SRE workflows

Advanced modules are beta and should be tested in non-production first:
- Terraform Drift Detection
- Auto-SOC2
- DB Auto-Migrator
- AI Red-Teaming

## How it works

1. SZA runs locally on your machine.
2. You connect servers over SSH (password or key).
3. SZA executes remote commands through Python `paramiko`.
4. Results are shown in the UI or CLI.
5. Local workspace data is stored in SQLite.

## Requirements

- Python 3.12+
- An `OPENAI_API_KEY`
- At least one reachable SSH server (for infrastructure actions)

## Quick start

```bash
# 1) Clone and enter project
git clone https://github.com/Sarrvessh/SZA
cd sza

# 2) Create and activate virtual environment
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# 3) Install dependencies
pip install -r requirements.txt

# 4) Create environment file
copy .env.example .env

# 5) Run first-time setup
python cli.py setup

# 6) Launch desktop app
python desktop_launcher.py
```

## Common commands

```bash
# Run Streamlit web UI
streamlit run app.py

# Terminal AI chat
python cli.py chat

# Show current infrastructure status
python cli.py status

# Add/list servers
python cli.py server add
python cli.py server list

# Scan one server for supported tools
python cli.py scan <server-name>
```

## Optional Telegram worker

Set `TELEGRAM_BOT_TOKEN` in `.env`, then run:

```bash
python channels/telegram_worker.py
```

## Safety notes

- Use least-privilege SSH credentials where possible.
- Review generated commands before running in production.
- Test beta workflows in staging environments first.
- Keep backups or snapshots for destructive operations.

## Security

See [SECURITY.md](SECURITY.md) for security and disclosure guidance.

## License

MIT License.
