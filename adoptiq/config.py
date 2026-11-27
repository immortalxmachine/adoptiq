"""Loads the YAML config files and project paths in one place."""
from pathlib import Path

import yaml

# Repo root = folder above this package
ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
RAW_DIR = ROOT / "data" / "raw"
REPORTS_DIR = ROOT / "reports"
POWERBI_DIR = ROOT / "powerbi"
METRICS_PATH = ROOT / "metrics.json"


def load_yaml(name: str) -> dict:
    """Read config/<name>.yaml into a dict."""
    with open(CONFIG_DIR / f"{name}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def settings() -> dict:
    return load_yaml("settings")


def health_rules() -> dict:
    return load_yaml("health_rules")


def sla_rules() -> dict:
    return load_yaml("sla")
