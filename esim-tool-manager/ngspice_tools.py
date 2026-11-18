"""Identify the packaged simulator and test it against a known circuit."""

import os
import re
import subprocess
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXECUTABLE = Path("/usr/bin/ngspice")
CIRCUIT = Path(__file__).resolve().parent / "circuits" / "voltage_divider.cir"
EXPECTED_VOLTS = Decimal("5.000")
TOLERANCE_VOLTS = Decimal("0.001")


def run_ngspice(arguments, directory=None):
    result = subprocess.run(
        [str(EXECUTABLE), "-n"] + arguments,
        cwd=directory, capture_output=True, text=True, errors="replace",
        env=dict(os.environ, LC_ALL="C"), timeout=20, check=False,
    )
    message = result.stdout + "\n" + result.stderr
    if result.returncode:
        raise RuntimeError(message.strip() or "Ngspice exited with status " + str(result.returncode))
    return message


def runtime_version():
    if not EXECUTABLE.is_file():
        return None, "packaged executable is missing"
    try:
        banner = run_ngspice(["--version"])
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        return None, str(error)
    match = re.search(r"\bngspice-(\d+(?:\.\d+)*)\b", banner, re.IGNORECASE)
    if not match:
        return None, "could not identify the Ngspice version banner"
    return match.group(1), None


def package_release(version):
    # For example, 1:42+ds-3build1 contains upstream release 42.
    upstream = version.split(":")[-1]
    match = re.match(r"\d+(?:\.\d+)*", upstream)
    return match.group() if match else None


def voltage_from_output(output):
    match = re.search(r"^\s*v\(out\)\s*=\s*(\S+)\s*$", output, re.MULTILINE | re.IGNORECASE)
    if not match:
        raise RuntimeError("Ngspice did not print the output-node voltage.")
    try:
        # Ngspice prints decimal readings. Compare them at that same precision.
        voltage = Decimal(match.group(1))
    except InvalidOperation as error:
        raise RuntimeError("Ngspice printed an unreadable voltage.") from error
    minimum = EXPECTED_VOLTS - TOLERANCE_VOLTS
    maximum = EXPECTED_VOLTS + TOLERANCE_VOLTS
    if not voltage.is_finite() or not minimum <= voltage <= maximum:
        raise RuntimeError("Circuit failed. Expected 5.000 V ± 0.001 V, measured "
                           + str(voltage) + " V.")
    return float(voltage)


def verify_circuit():
    if not EXECUTABLE.is_file():
        raise RuntimeError("Ngspice is missing. Run python3 manager.py install ngspice.")
    with tempfile.TemporaryDirectory() as directory:
        output = run_ngspice(["-b", str(CIRCUIT)], directory)
    return voltage_from_output(output)
