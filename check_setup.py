import importlib
import os
import shutil
import subprocess
import sys
import urllib.request

PACKAGES = ["pandas", "pyarrow", "requests", "pandera", "matplotlib", "pytest"]
results = []


def report(ok, label, fix=""):
    results.append(ok)
    print(f"[{'OK' if ok else 'FAIL'}] {label}")
    if not ok and fix:
        print(f"       -> {fix}")


def command_output(*command):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=20)
        return done.stdout.strip() if done.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


version = sys.version_info
report(
    version >= (3, 11),
    f"Python {version.major}.{version.minor}.{version.micro} (3.11 or newer needed)",
    "uv: run 'uv python install 3.12' then 'uv sync'. conda: create it with python=3.12.",
)

in_venv = sys.prefix != sys.base_prefix
conda_env = os.environ.get("CONDA_DEFAULT_ENV", "")
if in_venv:
    report(True, f"Isolated environment: virtual environment at {sys.prefix}")
elif conda_env and conda_env != "base":
    report(True, f"Isolated environment: conda environment '{conda_env}'")
elif conda_env == "base":
    report(
        False,
        "You are in the conda 'base' environment",
        "Run 'conda create -n mlops python=3.12' then 'conda activate mlops'.",
    )
else:
    report(
        False,
        "No isolated environment detected",
        "uv: launch this script with 'uv run python check_setup.py'. "
        "conda: run 'conda activate mlops' first.",
    )

for name in PACKAGES:
    try:
        module = importlib.import_module(name)
        report(True, f"Package {name} {getattr(module, '__version__', '')}")
    except Exception as error:
        report(
            False,
            f"Package {name} cannot be imported ({type(error).__name__})",
            "uv: run 'uv sync'. conda: run 'pip install -e . --group dev'.",
        )

try:
    importlib.import_module("energy_pipeline")
    report(True, "Project package energy_pipeline is installed")
except Exception:
    report(
        False,
        "Project package energy_pipeline is not installed",
        "Run this script from the project folder. uv: 'uv sync'. "
        "conda: 'pip install -e . --group dev'.",
    )

if shutil.which("git"):
    report(True, command_output("git", "--version") or "git found")
    name = command_output("git", "config", "user.name")
    email = command_output("git", "config", "user.email")
    report(
        bool(name),
        f"Git user.name: {name or 'not set'}",
        'Run: git config --global user.name "Your Name"',
    )
    report(
        bool(email),
        f"Git user.email: {email or 'not set'}",
        'Run: git config --global user.email "you@example.com"',
    )
else:
    report(
        False,
        "git is not installed (or not on the PATH)",
        "Install Git (see TP0, step 3), then close and reopen the terminal.",
    )

for file_name in ["consumption_paca.csv", "weather_marseille.csv"]:
    path = os.path.join("data", "frozen", file_name)
    report(
        os.path.exists(path),
        f"Data file {path}",
        "Run this script from the project folder (where pyproject.toml is).",
    )

try:
    urllib.request.urlopen("https://github.com", timeout=10)
    report(True, "github.com is reachable")
except Exception as error:
    report(
        False,
        f"github.com is not reachable ({type(error).__name__})",
        "Check the wifi. On a restricted network, try a phone hotspot.",
    )

print()
if all(results):
    print("All good. You are ready for TP1.")
else:
    print(f"{results.count(False)} problem(s) to fix. Read the lines marked FAIL above.")
    sys.exit(1)
