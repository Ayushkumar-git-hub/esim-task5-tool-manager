"""Command-line entry point for the eSim Ngspice tool manager."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import apt_backend as apt
import ngspice_tools as spice


def inspect_package(allow_refresh=False):
    """Print the evidence, then return the candidate, repair flag and readiness."""
    state, installed = apt.installed_package()
    configured = state.endswith(" ok installed")
    print("Package record    ", state, installed or "")
    runtime, problem = spice.runtime_version()
    print("Ngspice binary    ", runtime or problem)
    shell_binary = shutil.which(apt.PACKAGE)
    if shell_binary and Path(shell_binary).resolve() != spice.EXECUTABLE.resolve():
        print("Shell selects     ", shell_binary, "(this manager uses /usr/bin/ngspice)")

    target = apt.apt_candidate()
    if target is None and allow_refresh:
        print("No candidate in the local APT index. Refreshing the index once.")
        apt.refresh_index()
        target = apt.apt_candidate()
    if target is None:
        raise RuntimeError("No Ngspice candidate. Check that Ubuntu's universe repository "
                           "is enabled and run sudo apt-get update.")
    print("APT candidate     ", target)

    if configured and installed != target and apt.installed_is_newer(installed, target):
        raise RuntimeError("Installed version is newer than the APT candidate. "
                           "Review apt-cache policy ngspice before changing packages.")
    binary_ok = runtime is not None and runtime == spice.package_release(target)
    reinstall = configured and installed == target and not binary_ok
    if reinstall:
        print("Repair needed      Package record and executable disagree.")
    changes = apt.dependency_plan(target, reinstall)
    print("APT package changes", ", ".join(changes) if changes else "none")
    ready = configured and installed == target and binary_ok and not changes
    print("Status            ", "READY" if ready else "ACTION NEEDED")
    return target, reinstall, ready


def install_ngspice():
    target, reinstall, ready = inspect_package(allow_refresh=True)
    if ready:
        print("Ngspice is already ready. Skipping installation.")
        return 0
    apt.install(target, reinstall)
    print("\nChecking the installed package and its executable again.")
    new_target, _, ready = inspect_package()
    if new_target != target or not ready:
        raise RuntimeError("Post-install verification did not pass. Run check for details.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Manage the Ubuntu Ngspice package for eSim.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="read package state, binary version and dependency plan")
    install = sub.add_parser("install", help="install or repair the selected package")
    install.add_argument("tool", choices=[apt.PACKAGE])
    sub.add_parser("verify", help="simulate the bundled circuit and check for 5 V")
    args = parser.parse_args(argv)
    try:
        print("System            ", apt.ubuntu_name(), flush=True)
        if args.command == "install":
            return install_ngspice()
        if args.command == "verify":
            voltage = spice.verify_circuit()
            print("PASS   v(out) = {:.3f} V   expected 5.000 V ± 0.001 V".format(voltage))
            return 0
        _, _, ready = inspect_package()
        if not ready:
            print("Next step          python3 manager.py install ngspice")
        return 0 if ready else 1
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print("Error:", error, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted. Use check to inspect the current state.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
