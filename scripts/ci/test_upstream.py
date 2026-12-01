import contextlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

# Desktop launchers may inject an empty Git config value that Windows drops.
# These fixtures do not use launcher Git configuration or credentials.
for key in list(os.environ):
    if key == "GIT_CONFIG_COUNT" or key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
        os.environ.pop(key)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import upstream

WORKSPACE = Path(__file__).resolve().parents[3]


def git_at(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], stderr=subprocess.PIPE, stdout=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    return result.stdout.decode().strip()


@contextlib.contextmanager
def fixture():
    temporary = tempfile.TemporaryDirectory(prefix="lmi-ci-test-", dir=WORKSPACE)
    root = Path(temporary.name).resolve()
    assert root.is_relative_to(WORKSPACE.resolve())
    try:
        yield root
    finally:
        temporary.cleanup()


@contextlib.contextmanager
def cwd(path):
    before = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(before)


def state_file(root, checkpoint):
    state = {"kernel_upstream": {"repository": "Fixture/Kernel", "checkpoint": checkpoint},
             "template": {}, "toolchain": {}, "last_success": {"fingerprint": "tested"}, "checked_month": "2000-01"}
    (root / ".github").mkdir(exist_ok=True)
    (root / upstream.STATE).write_text(json.dumps(state))
    return state


class AutomationTests(unittest.TestCase):
    def test_unchanged_inputs_skip_build_and_request_monthly_heartbeat(self):
        with fixture() as root, cwd(root):
            state_file(root, "1" * 40)
            with patch.object(upstream, "resolve", return_value={"kernel_sha": "1" * 40, "finasu": {"tag": "v1.8.1", "commit": "2" * 40}, "fingerprint": "tested"}), patch.object(upstream, "output") as output, patch.object(upstream, "note"), patch.dict(os.environ, {"GITHUB_SHA": "3" * 40, "REBUILD": "false"}):
                upstream.discover()
                self.assertEqual(output.call_args.kwargs["build"], "false")
                self.assertEqual(output.call_args.kwargs["heartbeat"], "true")

    def test_explicit_rebuild_compiles_unchanged_inputs(self):
        with fixture() as root, cwd(root):
            state_file(root, "1" * 40)
            with patch.object(upstream, "resolve", return_value={"kernel_sha": "1" * 40, "finasu": {"tag": "v1.8.1", "commit": "2" * 40}, "fingerprint": "tested"}), patch.object(upstream, "output") as output, patch.object(upstream, "note"), patch.dict(os.environ, {"GITHUB_SHA": "3" * 40, "REBUILD": "true"}):
                upstream.discover()
                self.assertEqual(output.call_args.kwargs["build"], "true")
                self.assertEqual(output.call_args.kwargs["heartbeat"], "false")

    def test_integration_change_invalidates_checkpoint_but_state_metadata_does_not(self):
        with fixture() as root, cwd(root):
            state = state_file(root, "1" * 40)
            (root / "build_kernel.sh").write_text("tested recipe\n")
            first = upstream.fingerprint(state, "1" * 40, {})
            state["checked_month"] = "2099-01"
            (root / upstream.STATE).write_text(json.dumps(state))
            self.assertEqual(first, upstream.fingerprint(state, "1" * 40, {}))
            (root / "build_kernel.sh").write_text("new recipe\n")
            self.assertNotEqual(first, upstream.fingerprint(state, "1" * 40, {}))

    def test_rewritten_upstream_history_is_rejected(self):
        answers = [{"default_branch": "main"}, {"sha": "2" * 40}, {"status": "diverged"}]
        with patch.object(upstream, "api", side_effect=answers):
            with self.assertRaisesRegex(RuntimeError, "rewritten"):
                upstream.resolve({"kernel_upstream": {"repository": "Fixture/Kernel", "checkpoint": "1" * 40}})

    def test_promotion_rejects_concurrent_branch_change_before_fetch_or_push(self):
        with fixture() as root, cwd(root):
            (root / "result.json").write_text(json.dumps({"base": "1" * 40, "candidate": "2" * 40}))
            with patch.dict(os.environ, {"PROMOTION_DIR": str(root), "GITHUB_REPOSITORY": "Fixture/Kernel", "GITHUB_REF_NAME": "main"}), patch.object(upstream, "api", return_value={"object": {"sha": "3" * 40}}), patch.object(upstream, "git") as git:
                with self.assertRaisesRegex(RuntimeError, "changed while building"):
                    upstream.promote()
                git.assert_not_called()

    def test_three_way_port_preserves_rom_changes_and_excludes_workflows(self):
        with fixture() as root:
            source, candidate, receiver = root / "upstream", root / "candidate", root / "receiver"
            source.mkdir()
            git_at(source, "init", "-q")
            for name, value in [("user.name", "Fixture"), ("user.email", "fixture@example.invalid"), ("core.autocrlf", "false")]:
                git_at(source, "config", name, value)
            for path, content in {"kernel/test.c": "upstream=old\n" + "unchanged\n" * 20 + "rom=base\n", "build_kernel.sh": "upstream recipe\n", "arch/arm64/configs/lmi_defconfig": "CONFIG_LMI=y\n", "include/linux/susfs.h": "SUSFS\n", "kernel/seccomp.c": "SECCOMP\n"}.items():
                file = source / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(content)
            git_at(source, "add", ".")
            git_at(source, "commit", "-qm", "baseline")
            old = git_at(source, "rev-parse", "HEAD")
            (source / "kernel/test.c").write_text((source / "kernel/test.c").read_text().replace("upstream=old", "upstream=new"))
            (source / "build_kernel.sh").write_text("unwanted upstream recipe\n")
            (source / ".github/workflows").mkdir(parents=True)
            (source / ".github/workflows/unwanted.yml").write_text("unwanted workflow\n")
            git_at(source, "add", ".")
            git_at(source, "commit", "-qm", "upstream change")
            new = git_at(source, "rev-parse", "HEAD")
            git_at(root, "clone", "-q", str(source), str(candidate))
            git_at(candidate, "checkout", "-q", "-b", "rom", old)
            for name, value in [("user.name", "Fixture"), ("user.email", "fixture@example.invalid"), ("core.autocrlf", "false")]:
                git_at(candidate, "config", name, value)
            state_file(candidate, old)
            (candidate / ".gitignore").write_text(".github/\n")
            (candidate / "kernel/test.c").write_text((candidate / "kernel/test.c").read_text().replace("rom=base", "rom=custom"))
            (candidate / "build_kernel.sh").write_text("tested ROM recipe\n")
            git_at(candidate, "add", ".")
            git_at(candidate, "add", "-f", str(upstream.STATE))
            git_at(candidate, "commit", "-qm", "ROM adaptation")
            base = git_at(candidate, "rev-parse", "HEAD")
            original_git = upstream.git
            def local_git(*args, **kwargs):
                args = tuple(str(source) if arg == "https://github.com/Fixture/Kernel.git" else arg for arg in args)
                return original_git(*args, **kwargs)
            with cwd(candidate), patch.object(upstream, "git", side_effect=local_git):
                upstream.port_kernel({"kernel_previous": old, "kernel_sha": new})
            content = (candidate / "kernel/test.c").read_text()
            self.assertIn("upstream=new", content)
            self.assertIn("rom=custom", content)
            self.assertEqual((candidate / "build_kernel.sh").read_text(), "tested ROM recipe\n")
            self.assertFalse((candidate / ".github/workflows/unwanted.yml").exists())
            with cwd(candidate):
                sha = upstream.commit_candidate({"kernel_previous": old, "kernel_sha": new})
            self.assertEqual(git_at(candidate, "rev-parse", "HEAD^1"), base)
            self.assertEqual(git_at(candidate, "rev-parse", "HEAD^2"), new)
            self.assertEqual(git_at(candidate, "merge-base", "--is-ancestor", new, sha), "")
            bundle = root / "candidate.bundle"
            with cwd(candidate):
                upstream.bundle_candidate({"base": base, "kernel_previous": old, "kernel_sha": new}, bundle)
            receiver.mkdir()
            git_at(receiver, "init", "-q")
            git_at(receiver, "fetch", "--depth=1", candidate.as_uri(), base)
            with cwd(receiver), patch.object(upstream, "git", side_effect=local_git):
                upstream.receive_candidate({"candidate": sha, "upstream_prerequisite": new,
                    "state": {"kernel_upstream": {"repository": "Fixture/Kernel"}}}, bundle)
            self.assertEqual(git_at(receiver, "rev-parse", "FETCH_HEAD"), sha)
            # A conflicting future port must leave the branch and checkpoint unadvanced.
            git_at(candidate, "reset", "--hard", base)
            file = candidate / "kernel/test.c"
            file.write_text(file.read_text().replace("upstream=old", "upstream=rom_override"))
            git_at(candidate, "add", "kernel/test.c")
            git_at(candidate, "commit", "-qm", "conflicting ROM customization")
            previous = git_at(candidate, "rev-parse", "HEAD")
            with cwd(candidate), patch.object(upstream, "git", side_effect=local_git):
                with self.assertRaises(subprocess.CalledProcessError):
                    upstream.port_kernel({"kernel_previous": old, "kernel_sha": new})
            self.assertEqual(git_at(candidate, "rev-parse", "HEAD"), previous)
            self.assertEqual(json.loads((candidate / upstream.STATE).read_text())["kernel_upstream"]["checkpoint"], old)


if __name__ == "__main__":
    unittest.main()
