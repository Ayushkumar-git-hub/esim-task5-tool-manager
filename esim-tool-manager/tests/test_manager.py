"""Offline tests. All APT operations in this file are test doubles."""

import contextlib
import io
import subprocess
import unittest
from unittest.mock import patch

import apt_backend as apt
import manager
import ngspice_tools as spice


def command_result(code=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], code, stdout, stderr)


class PackageQueries(unittest.TestCase):
    def test_missing_package_differs_from_unreadable_database(self):
        with patch.object(apt, "query", return_value=command_result(
                1, stderr="dpkg-query: no packages found matching ngspice")):
            self.assertEqual(apt.installed_package(), ("absent", None))
        with patch.object(apt, "query", return_value=command_result(2, stderr="database error")):
            with self.assertRaisesRegex(RuntimeError, "database error"):
                apt.installed_package()

    def test_unconfigured_package_keeps_its_state(self):
        with patch.object(apt, "query", return_value=command_result(
                stdout="install ok unpacked\t42+ds-3build1\n")):
            self.assertEqual(apt.installed_package(), ("install ok unpacked", "42+ds-3build1"))

    def test_candidate_preserves_epoch_and_packaging_revision(self):
        policy = "ngspice:\n  Installed: (none)\n  Candidate: 1:42+ds-3build1\n"
        with patch.object(apt, "checked_output", return_value=policy):
            self.assertEqual(apt.apt_candidate(), "1:42+ds-3build1")
        with patch.object(apt, "checked_output", return_value="  Candidate: (none)\n"):
            self.assertIsNone(apt.apt_candidate())

    def test_plan_lists_transitive_dependencies_and_pending_configuration(self):
        output = "Inst libx (1.0 Ubuntu)\nInst ngspice (42 Ubuntu)\nConf libx (1.0)\nConf extra (1.0)"
        with patch.object(apt, "checked_output", return_value=output) as run:
            self.assertEqual(apt.dependency_plan("42", False), ["libx", "ngspice", "extra"])
            self.assertIn("--simulate", run.call_args.args[0])
            self.assertIn("ngspice=42", run.call_args.args[0])

    def test_failed_resolver_keeps_apt_diagnostic(self):
        result = command_result(100, stdout="ngspice: Depends: libx but it is not installable",
                                stderr="E: unmet dependencies")
        with patch.object(apt, "query", return_value=result):
            with self.assertRaises(RuntimeError) as error:
                apt.dependency_plan("42", False)
            self.assertIn("Depends: libx", str(error.exception))
            self.assertIn("unmet dependencies", str(error.exception))


class CommandWorkflow(unittest.TestCase):
    version = "42+ds-3build1"

    def stand_in(self, module, name, value=None):
        change = patch.object(module, name, return_value=value)
        self.addCleanup(change.stop)
        return change.start()

    def setUp(self):
        self.stand_in(apt, "ubuntu_name", "Ubuntu 24.04 LTS")
        self.stand_in(manager.shutil, "which", None)
        self.record = self.stand_in(apt, "installed_package", ("absent", None))
        self.candidate = self.stand_in(apt, "apt_candidate", self.version)
        self.runtime = self.stand_in(spice, "runtime_version", (None, "missing"))
        self.plan = self.stand_in(apt, "dependency_plan", ["libx", "ngspice"])
        self.refresh = self.stand_in(apt, "refresh_index")
        self.install = self.stand_in(apt, "install")
        self.newer = self.stand_in(apt, "installed_is_newer", False)

    def invoke(self, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = manager.main(list(arguments))
        return code, output.getvalue()

    def mark_ready(self, *unused):
        self.record.return_value = ("install ok installed", self.version)
        self.runtime.return_value = ("42", None)
        self.plan.return_value = []

    def test_read_only_check_lists_missing_packages(self):
        code, message = self.invoke("check")
        self.assertEqual(code, 1)
        self.assertIn("libx, ngspice", message)
        self.install.assert_not_called()
        self.refresh.assert_not_called()

    def test_install_verifies_then_repeat_install_skips(self):
        self.install.side_effect = self.mark_ready
        self.assertEqual(self.invoke("install", "ngspice")[0], 0)
        code, output = self.invoke("install", "ngspice")
        self.assertEqual(code, 0)
        self.assertIn("Skipping installation", output)
        self.install.assert_called_once_with(self.version, False)

    def test_broken_binary_requests_reinstallation(self):
        self.mark_ready()
        self.runtime.return_value = ("40", None)
        self.install.side_effect = self.mark_ready
        self.assertEqual(self.invoke("install", "ngspice")[0], 0)
        self.install.assert_called_once_with(self.version, True)

    def test_missing_index_refreshed_once_only_on_install(self):
        self.candidate.return_value = None
        self.assertEqual(self.invoke("check")[0], 2)
        self.refresh.assert_not_called()
        self.candidate.side_effect = [None, self.version, self.version]
        self.install.side_effect = self.mark_ready
        self.assertEqual(self.invoke("install", "ngspice")[0], 0)
        self.refresh.assert_called_once()

    def test_apt_success_without_a_working_binary_reports_failure(self):
        self.assertEqual(self.invoke("install", "ngspice")[0], 2)
        self.install.assert_called_once()

    def test_solver_failure_stops_before_install(self):
        self.plan.side_effect = RuntimeError("unmet dependencies")
        code, output = self.invoke("install", "ngspice")
        self.assertEqual(code, 2)
        self.assertIn("unmet dependencies", output)
        self.install.assert_not_called()

    def test_downgrade_refused(self):
        self.record.return_value = ("install ok installed", "43+ds-1")
        self.newer.return_value = True
        self.assertEqual(self.invoke("install", "ngspice")[0], 2)
        self.install.assert_not_called()

    def test_pending_dependency_prevents_false_ready(self):
        self.mark_ready()
        self.plan.return_value = ["libx"]
        self.assertEqual(self.invoke("check")[0], 1)


class SimulatorChecks(unittest.TestCase):
    def test_packaged_versions(self):
        self.assertEqual(spice.package_release("1:44.2+ds-1ubuntu2"), "44.2")
        self.assertEqual(spice.package_release("42+ds-3build1"), "42")

    def test_correct_circuit_result(self):
        self.assertEqual(spice.voltage_from_output("v(out) = 5.000000e+00\n"), 5.0)

    def test_voltage_tolerance_includes_both_endpoints(self):
        for value in ("4.999", "5.001"):
            with self.subTest(value=value):
                self.assertEqual(spice.voltage_from_output("v(out) = " + value), float(value))
        for value in ("4.99899999999999999", "5.00100000000000001"):
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                spice.voltage_from_output("v(out) = " + value)

    def test_rejects_wrong_missing_and_nonfinite_results(self):
        for output in ("v(out) = 4.2", "v(out) = nan", "v(out) = inf", "no results"):
            with self.subTest(output=output), self.assertRaises(RuntimeError):
                spice.voltage_from_output(output)


if __name__ == "__main__":
    unittest.main()
