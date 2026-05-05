# Project Setup with uv

This project has been configured to use `uv` as the package installer and Python version manager.

## Quick Start

### Installation & Setup

```bash
# Install dependencies (creates virtual environment automatically)
uv sync

# Run CLI commands
uv run facebook-api-cli --help
```

### Virtual Environment

- Location: `.venv/` (created and managed by uv)
- Python Version: 3.12 (specified in `.python-version`)
- To activate manually: `source .venv/bin/activate`

## Key Files

- **`pyproject.toml`** - Project configuration, dependencies, and build settings
- **`.python-version`** - Python version specification for uv
- **`uv.lock`** - Locked dependency versions for reproducible installs
- **`.gitignore`** - Git ignore rules (includes `.venv/`, `uv.lock`, etc.)
- **`facebook_api_cli/`** - Main package source code

## Project Structure

```
.
├── pyproject.toml              # Project metadata & dependencies
├── .python-version             # Python version for uv
├── uv.lock                     # Locked dependencies
├── config.json                 # Project config (not committed)
├── config.example.json         # Config template
├── outputs/                    # Output directory
├── facebook_api_cli/           # Main package
│   ├── __init__.py
│   ├── cli.py                  # CLI entry point
│   ├── auth.py                 # Authentication logic
│   ├── base.py                 # Base classes and config
│   ├── parsers/               # Data parsers
│   └── requests/              # Request handlers
└── README.md
```

## Common Commands

```bash
# Sync dependencies
uv sync

# Run CLI with dev dependencies
uv run facebook-api-cli --help

# Run tests
uv run pytest

# Check code with ruff
uv run ruff check facebook_api_cli/

# Format code with ruff
uv run ruff format facebook_api_cli/

# Type check with mypy
uv run mypy facebook_api_cli/

# Run with specific Python version
uv run --python 3.11 facebook-api-cli --help

# Update dependencies
uv lock --upgrade
```

## Optional Dependencies

### Chrome Login Support

For Chrome-based authentication, install the optional `chrome` dependency:

```bash
uv sync --all-extras
```

This includes `seleniumbase` for browser automation.

## Dependencies

### Core
- `requests>=2.28.0` - HTTP library
- `fb-crawler>=0.1.0` - Internal Facebook crawler library

### Optional
- `seleniumbase>=4.25.0` - For Chrome-based authentication

### Development
- `pytest>=7.0` - Testing framework
- `pytest-cov>=4.0` - Coverage reporting
- `ruff>=0.1.0` - Linting and formatting
- `mypy>=1.0` - Static type checking

## Setting up fb_crawler Dependency

If `fb_crawler` is a local package in your workspace, update `pyproject.toml`:

```toml
dependencies = [
    "requests>=2.28.0",
    { path = "../fb_crawler", editable = true },  # Adjust path as needed
]
```

Then run `uv sync` again.

## Notes

- The project has been reorganized with a standard Python package structure
- Config files (`config.json`) are at the project root
- Output directory is at `outputs/`
- Virtual environment is managed by uv and should not be committed
