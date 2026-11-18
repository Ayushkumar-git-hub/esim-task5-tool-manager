# Ngspice Tool Manager for eSim

A working Ngspice installation should be able to solve a circuit. This Python tool checks the Ubuntu package record and the executable, installs the selected version with its dependencies, and runs a voltage divider whose output should be 5 V.

This submission covers **tool installation management** and **dependency checking** for FOSSEE’s eSim Winter Internship 2026, Screening Task 5. The managed tool is the Ubuntu package `ngspice`. The design report explains how the three Python modules work together. [Design report](docs/Design_Report.pdf)

## Run the demo on Ubuntu

Open a terminal in the folder containing `manager.py`. Use Ubuntu 24.04 LTS with Python 3.10 or newer. The manager uses the standard Python library plus Ubuntu’s APT and dpkg utilities. Installation needs access to a configured package repository and permission to run APT with sudo.

On a fresh Ubuntu system, refresh the package lists and check your Python version.

```bash
sudo apt-get update
python3 --version
```

If Python is missing, run `sudo apt-get install python3`. Ngspice is distributed in Ubuntu’s **universe** repository component.

Run these commands one at a time.

```bash
python3 manager.py check
python3 manager.py install ngspice
python3 manager.py check
python3 manager.py verify
python3 manager.py install ngspice
```

| Command | What it shows |
| --- | --- |
| First `check` | On a fresh machine, `ACTION NEEDED` and the packages APT plans to install or configure. A completed check that found work returns exit code 1. Continue to the install command. |
| First `install ngspice` | The manager asks APT to install its exact candidate and dependencies. It reads the package and executable again before reporting `READY`. |
| Second `check` | The installed package version, the executable version and an empty list of pending package changes. |
| `verify` | Ngspice solves the bundled circuit. A healthy installation prints `PASS   v(out) = 5.000 V   expected 5.000 V ± 0.001 V`. |
| Second `install ngspice` | If the installation still matches the candidate, the manager prints `Skipping installation`. |

On a machine that already has the selected version, the first check can also report `READY`. An ordinary user can run `check`, `verify` and the tests. During installation, sudo may prompt for your Ubuntu password. Type it and press Enter even though the terminal hides the characters.

## Run it from a Mac

Expand the supplied ZIP in **Downloads**. The commands below assume the extracted folder is named `esim-tool-manager`. If you downloaded the source from GitHub, you can rename its extracted folder to match.

Install Canonical Multipass using its macOS installer. On a supported Mac this gives you an Ubuntu VM to run the project. [Canonical’s installation instructions](https://canonical.com/multipass/docs/latest/how-to-guides/install-multipass/)

Open **Terminal on your Mac** and start the Ubuntu VM.

```bash
multipass launch 24.04 --name esim-task5 --cpus 2 --memory 2G --disk 8G
cd ~/Downloads
multipass transfer --recursive esim-tool-manager esim-task5:/home/ubuntu/
multipass shell esim-task5
```

Run the project commands in the **Ubuntu shell**.

```bash
cd ~/esim-tool-manager
sudo apt-get update
python3 manager.py check
python3 manager.py install ngspice
python3 manager.py verify
```

The last command should print the measured voltage. Type `exit` to return to the Mac. On your next visit, use `multipass shell esim-task5` and `cd ~/esim-tool-manager`. [Multipass file transfer](https://canonical.com/multipass/docs/latest/reference/command-line-interface/transfer/)

## Test results

Run the offline tests from the project folder.

```bash
python3 -m unittest discover -s tests -v
```

The 17 tests use controlled package-manager responses for cases such as an unavailable dependency, a version mismatch and an attempted downgrade. The voltage tests include the exact tolerance boundaries. The suite runs on macOS or Linux with Python 3.10+.

Both installation and repair were also tested on Ubuntu.

- **Fresh installation.** On an isolated Ubuntu 24.04 LTS amd64 system, APT installed 26 packages including Ngspice. The executable reported release 42 and the voltage divider measured 5.000 V. The second install skipped the package transaction. The dependency count depends on what a machine already has. [Fresh installation transcript](docs/ubuntu-run.txt)
- **Repair.** In a separate controlled exercise, the package record still said “installed” after the executable was moved aside. The manager detected the missing binary, requested a reinstall and completed the same circuit test. [Repair transcript](docs/ubuntu-repair.txt)

## How the checks work

APT supplies Ubuntu’s candidate version, such as `42+ds-3build1`. The executable reports the upstream version, `42`. The manager checks the full package revision and the executable’s version separately. Refreshing Ubuntu’s package lists can make a newer candidate available. Running `install ngspice` then selects that candidate. Repository choices and version preferences come from the host’s existing APT configuration.

The managed executable is `/usr/bin/ngspice`. If your shell finds another copy first, the manager prints that path so you can see which build is being checked. The live circuit test covers Ubuntu’s standalone simulator. eSim GUI integration and custom code models would need their own tests.

| Situation | What to do |
| --- | --- |
| No candidate | Check that the universe component is enabled. Refresh the index with `sudo apt-get update`. The install command attempts one refresh automatically if it has no candidate. |
| Network or APT lock error | Read the APT message. Restore the network or let the other package operation finish, then rerun the command. |
| Packages conflict | Read the package name and version constraints in the solver’s diagnostic. Review the configured package sources before retrying. |
| The package record and executable disagree | Run `python3 manager.py install ngspice`, then `python3 manager.py verify`. |

Exit codes are 0 for success, 1 for a check that found work, 2 for an error and 130 for a keyboard interruption.

## Files for review

| File | Purpose |
| --- | --- |
| `manager.py` | Handles the three commands and the final readiness decision |
| `apt_backend.py` | Queries APT and dpkg, calculates the dependency plan and runs the package operation |
| `ngspice_tools.py` | Reads the simulator’s banner and checks the measured voltage |
| `circuits/voltage_divider.cir` | The 10 V, two-resistor test circuit |
| `tests/test_manager.py` | Automated regression tests |
| [Design report](docs/Design_Report.pdf) | Architecture, version handling, execution and measured results |
| [Demo presentation](docs/Task5_Demo.pptx) | Optional six-minute presentation with speaker notes and live demo commands |
| [Installation transcript](docs/ubuntu-run.txt) and [repair transcript](docs/ubuntu-repair.txt) | Command output and exit codes from Ubuntu |
