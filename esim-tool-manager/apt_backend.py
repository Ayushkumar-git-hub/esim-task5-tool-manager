"""Read Ubuntu package state and install the selected Ngspice package."""

import os
import platform
import subprocess
from pathlib import Path

PACKAGE = "ngspice"
APT_GET = "/usr/bin/apt-get"
APT_CACHE = "/usr/bin/apt-cache"
DPKG_QUERY = "/usr/bin/dpkg-query"
DPKG = "/usr/bin/dpkg"
SUDO = "/usr/bin/sudo"


def ubuntu_name():
    if platform.system() == "Linux":
        release = platform.freedesktop_os_release()
        if release.get("ID") == "ubuntu":
            return release.get("PRETTY_NAME", "Ubuntu")
    raise RuntimeError("This tool uses Ubuntu APT. On a Mac, use the Ubuntu VM steps in README.md.")


def query(arguments):
    """Queries never request administrator rights. Use a stable output language."""
    return subprocess.run(
        arguments, capture_output=True, text=True, errors="replace",
        env=dict(os.environ, LC_ALL="C"), timeout=60, check=False,
    )


def checked_output(arguments):
    result = query(arguments)
    if result.returncode:
        # APT prints the conflicting packages on stdout and its summary on stderr.
        detail = "\n".join(filter(None, [result.stdout.strip(), result.stderr.strip()]))
        if not detail:
            detail = "Command exited with status " + str(result.returncode)
        raise RuntimeError(detail)
    return result.stdout


def installed_package():
    """Report dpkg's state and version, including a partially installed package."""
    result = query([DPKG_QUERY, "-W", "-f=${Status}\\t${Version}\\n", PACKAGE])
    if result.returncode == 1 and "no packages found matching" in result.stderr:
        return "absent", None
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Could not read the dpkg database.")
    state, separator, version = result.stdout.strip().partition("\t")
    if not separator or not version:
        raise RuntimeError("Unexpected package record from dpkg-query.")
    return state, version


def apt_candidate():
    for line in checked_output([APT_CACHE, "policy", PACKAGE]).splitlines():
        label, _, value = line.strip().partition(":")
        if label == "Candidate" and value.strip() not in ("", "(none)"):
            return value.strip()
    return None


def installed_is_newer(installed, target):
    # Debian versions can include epochs and Ubuntu revisions, so use dpkg's ordering.
    result = query([DPKG, "--compare-versions", installed, "gt", target])
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr.strip() or "Could not compare package versions.")
    return result.returncode == 0


def install_arguments(target, reinstall, preview):
    # Run the same transaction in the resolver and in the actual installer.
    args = [APT_GET, "--no-remove", "--no-install-recommends"]
    args.append("--simulate" if preview else "--assume-yes")
    if reinstall:
        args.append("--reinstall")
    return args + ["install", PACKAGE + "=" + target]


def dependency_plan(target, reinstall):
    """APT resolves version constraints, alternatives and transitive dependencies."""
    output = checked_output(install_arguments(target, reinstall, preview=True))
    packages = []
    for line in output.splitlines():
        if line.startswith(("Inst ", "Conf ")):
            package = line.split()[1]
            if package not in packages:
                packages.append(package)
    return packages


def run_admin(arguments):
    # Only the system package command is elevated. Keep the terminal for sudo.
    if os.geteuid() != 0:
        if not Path(SUDO).is_file():
            raise RuntimeError("Installing requires sudo or an Ubuntu administrator.")
        arguments = [SUDO, "--"] + arguments
    print("Running " + " ".join(arguments), flush=True)
    result = subprocess.run(arguments, check=False)
    if result.returncode:
        raise RuntimeError("APT transaction did not finish (exit " + str(result.returncode)
                           + "). Read the message above, resolve it, and retry.")


def refresh_index():
    run_admin([APT_GET, "-o", "APT::Update::Error-Mode=any", "update"])


def install(target, reinstall):
    run_admin(install_arguments(target, reinstall, preview=False))
