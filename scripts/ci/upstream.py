#!/usr/bin/env python3
"""Check upstream, port its new changes, and publish only successful builds."""
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from zipfile import ZipFile

from asset_tools import certificate, download
from lmi_device_tree import verify_lmi_device_trees
from lmi_compatibility import verify_lmi_compatibility

STATE = Path(".github/lmi-upstream.json")
FINASU = "LyraVoid/FinaSU"
OWNED = [".github", "build_kernel.sh", "README.md", "ROM401-README.md",
         "ROM401-CHANGELOG.md", "AUTOMATION.md", "LMI-COMPAT-AUDIT.md", "rom401-kernel-manifest.json", "latest-upstream-manifest.json",
         "scripts/ci", "scripts/audit", "scripts/dtc", "scripts/fix-lmi-installer.py", "arch/arm64/configs/lmi_defconfig"]


def api(path, *, method="GET", data=None, missing=False):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "lmi-upstream-ci"}
    token = os.environ.get("AUTOMATION_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    body = None if data is None else json.dumps(data).encode()
    if body:
        headers["Content-Type"] = "application/json"
    for attempt in range(3):
        try:
            request = urllib.request.Request("https://api.github.com" + path, data=body, headers=headers, method=method)
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if missing and error.code == 404:
                return None
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f"GitHub {method} {path}: HTTP {error.code}") from None
        time.sleep(2 ** attempt)


def git(*args, data=None):
    return subprocess.check_output(["git", *args], input=data)


def revision(value):
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("Invalid upstream commit")
    return value


def compact(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def note(text):
    print(text, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as output:
            output.write(text + "\n")


def output(**values):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        for key, value in values.items():
            if "\n" in str(value) or "\r" in str(value):
                raise ValueError("Unsafe workflow output")
            file.write(f"{key}={value}\n")


def files_owned():
    return [*OWNED, *[p.as_posix() for p in Path("scripts").glob("*.patch")]]


def build_revision(state):
    label = state.get("build_revision", "upstream-r3")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", label):
        raise ValueError("Invalid lmi build revision")
    return label


def fingerprint(state, kernel_sha, finasu):
    code = {}
    for item in files_owned():
        path = Path(item)
        paths = [path] if path.is_file() else sorted(path.rglob("*"))
        for file in paths:
            if file.is_file() and file != STATE and "__pycache__" not in file.parts and file.suffix != ".pyc":
                code[file.as_posix()] = hashlib.sha256(file.read_bytes()).hexdigest()
    return hashlib.sha256(compact({"kernel": kernel_sha, "finasu": finasu,
        "template": state["template"], "toolchain": state["toolchain"],
        "build_revision": build_revision(state), "integration": code}).encode()).hexdigest()


def resolve(state):
    upstream = state["kernel_upstream"]
    repo = upstream["repository"]
    info = api(f"/repos/{repo}")
    branch = info["default_branch"]
    tip = revision(api(f"/repos/{repo}/commits/{urllib.parse.quote(branch, safe='')}")["sha"])
    checkpoint = upstream["checkpoint"]
    if tip != checkpoint:
        comparison = api(f"/repos/{repo}/compare/{checkpoint}...{tip}")
        if comparison["status"] != "ahead":
            raise RuntimeError("Kernel upstream was rewritten or switched source lines; retain the last successful source")
    release = api(f"/repos/{FINASU}/releases/latest")
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("Expected a stable FinaSU release")
    sha = revision(api(f"/repos/{FINASU}/commits/{urllib.parse.quote(tag, safe='')}")["sha"])
    apks = [a for a in release["assets"] if a["name"].endswith("-release.apk")]
    if len(apks) != 1 or not re.fullmatch(r"sha256:[0-9a-f]{64}", apks[0].get("digest") or ""):
        raise ValueError("FinaSU release needs exactly one SHA256-pinned manager APK")
    name = urllib.parse.quote(apks[0]["name"], safe="")
    finasu = {"tag": tag, "commit": sha, "apk": {
        "url": f"https://github.com/{FINASU}/releases/download/{tag}/{name}",
        "sha256": apks[0]["digest"][7:]}}
    return {"kernel_sha": tip, "kernel_branch": branch, "finasu": finasu,
            "build_revision": build_revision(state), "fingerprint": fingerprint(state, tip, finasu)}


def discover():
    state = json.loads(STATE.read_text())
    plan = resolve(state)
    plan["base"] = revision(os.environ["GITHUB_SHA"])
    plan["kernel_previous"] = state["kernel_upstream"]["checkpoint"]
    plan["build"] = os.environ.get("REBUILD") == "true" or plan["fingerprint"] != state.get("last_success", {}).get("fingerprint")
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    plan["heartbeat"] = not plan["build"] and state.get("checked_month") != month
    output(build=str(plan["build"]).lower(), heartbeat=str(plan["heartbeat"]).lower(), plan=compact(plan))
    note(f"Kernel upstream: `{plan['kernel_sha']}`\n\nFinaSU: `{plan['finasu']['tag']}` / `{plan['finasu']['commit']}`\n\n" +
         ("Build requested; source promotion requires a successful build." if plan["build"] else "Inputs unchanged; compilation skipped."))


def plan_from_env():
    return json.loads(os.environ["BUILD_PLAN"])


def port_kernel(plan):
    if plan["kernel_sha"] == plan["kernel_previous"]:
        return
    state = json.loads(STATE.read_text())
    url = "https://github.com/" + state["kernel_upstream"]["repository"] + ".git"
    for sha in (plan["kernel_previous"], plan["kernel_sha"]):
        git("fetch", "--no-tags", "--depth=1", url, revision(sha))
    previous, tip = plan["kernel_previous"], plan["kernel_sha"]
    if (previous, tip) == ("cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc",
                           "4e1230f38b8379ca08cc70d2ac04b56d1dd50970"):
        # This hardware import overlaps the ROM port. Keep the validated boot
        # trees and resolve overlapping vendor changes in favor of lmi.
        result = subprocess.run(["git", "merge-tree", "--write-tree", "--name-only",
                                 "--merge-base=" + previous, "-Xours", "HEAD", tip],
                                capture_output=True, text=True)
        if result.returncode not in (0, 1):
            raise RuntimeError(result.stderr)
        tree, *conflicts = result.stdout.split("\n\n", 1)[0].strip().splitlines()
        if result.returncode and not conflicts:
            raise RuntimeError("Could not identify conflicting vendor files")
        for path in conflicts:
            if not path.startswith(("techpack/", "arch/arm64/", "drivers/", "include/linux/platform_data/")):
                raise RuntimeError("Unexpected import conflict: " + path)
            print("Retaining lmi version of", path)
        git("read-tree", "--reset", "-u", revision(tree))
        protected = [*files_owned(), "arch/arm64/boot/dts/vendor/qcom", "arch/arm64/boot/Makefile",
                     "arch/arm64/Makefile",
                     # Both lines already carry the idle callback and different
                     # DRM master filters. Combining their hunks duplicates code.
                     "techpack/display/msm/sde/sde_crtc.c",
                     "drivers/gpu/drm/drm_ioctl.c", *conflicts]
        for path in protected:
            if git("ls-tree", "HEAD", "--", path) or git("ls-files", "--", path):
                git("restore", "--staged", "--worktree", "--source=HEAD", "--", path)
    else:
        exclusions = [":(exclude)" + path for path in files_owned()]
        patch = git("diff", "--binary", "--full-index", previous, tip, "--", ".", *exclusions)
        if patch:
            subprocess.run(["git", "apply", "--3way", "--index", "--whitespace=nowarn", "-"], input=patch, check=True)
    for path in ("arch/arm64/configs/lmi_defconfig", "include/linux/susfs.h", "kernel/seccomp.c"):
        if not Path(path).is_file():
            raise RuntimeError("Upstream removed a required lmi integration file: " + path)


def configure_git():
    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")


def commit_candidate(plan):
    if plan["kernel_sha"] != plan["kernel_previous"]:
        # The tested tree preserves our integrations; both parents preserve the
        # actual upstream ancestry for GitHub comparisons and subsequent ports.
        parent = git("rev-parse", "HEAD").decode().strip()
        tree = git("write-tree").decode().strip()
        candidate = git("commit-tree", tree, "-p", parent, "-p", revision(plan["kernel_sha"]),
                        data=b"Merge kernel upstream with lmi integration [skip ci]\n").decode().strip()
        git("update-ref", "HEAD", candidate, parent)
    elif subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode:
        git("commit", "-m", "ci: Prepare pinned upstream inputs [skip ci]")
    return git("rev-parse", "HEAD").decode().strip()


def bundle_candidate(plan, destination):
    revisions = [plan["base"] + "..HEAD"]
    if plan["kernel_sha"] != plan["kernel_previous"]:
        # The upstream tip is fetched separately by the receiver. Do not copy
        # a shallow upstream history into the bundle without its boundaries.
        revisions.append("^" + revision(plan["kernel_sha"]))
    git("bundle", "create", str(destination), *revisions)


def receive_candidate(result, bundle):
    prerequisite = result.get("upstream_prerequisite")
    if prerequisite:
        repository = result["state"]["kernel_upstream"]["repository"]
        git("fetch", "--no-tags", "--depth=1", "https://github.com/" + repository + ".git", revision(prerequisite))
    git("bundle", "verify", str(bundle))
    git("fetch", str(bundle), revision(result["candidate"]))


def prepare():
    plan = plan_from_env()
    configure_git()
    port_kernel(plan)
    state = json.loads(STATE.read_text())
    state["kernel_upstream"]["checkpoint"] = plan["kernel_sha"]
    state["kernel_upstream"]["branch"] = plan["kernel_branch"]
    state["finasu"] = plan["finasu"]
    save(STATE, state)
    git("add", "-f", str(STATE))
    compiled_source = commit_candidate(plan)
    destination = Path(os.environ["RUNNER_TEMP"])
    apk, template = destination / "finasu-manager.apk", destination / "lmi-miui-template.zip"
    download(plan["finasu"]["apk"], apk)
    download(state["template"], template)
    signer = certificate(apk.read_bytes())
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as file:
        for key, value in {"FINASU_TAG": plan["finasu"]["tag"], "FINASU_COMMIT": plan["finasu"]["commit"],
            "FINASU_CERT_SIZE": f"0x{len(signer):04x}", "FINASU_CERT_SHA256": hashlib.sha256(signer).hexdigest(),
            "FINASU_BUILD_REVISION": plan["build_revision"],
            "FINASU_ANYKERNEL_ARCHIVE": str(template), "COMPILED_SOURCE": compiled_source}.items():
            file.write(f"{key}={value}\n")


def finalize():
    plan = plan_from_env()
    release = Path("out_miui/include/config/kernel.release").read_text().strip()
    expected = f"-APT-lmi-FinaSU-{plan['finasu']['tag']}-SUSFS-v2.4.0-{plan['build_revision']}"
    if not re.fullmatch(r"4\.19\.\d+-cip\d+" + re.escape(expected), release) or len(release) > 64:
        raise ValueError("Unexpected kernel release: " + release)
    config = Path("out_miui/.config").read_text()
    for option in ("KSU", "KSU_LEGACY_419", "KSU_HOOK_TRACEPOINT", "KSU_SUSFS", "MACH_XIAOMI_LMI",
                   "TECHPACK_CAMERA_XIAOMI", "TOUCHSCREEN_FTS", "FINGERPRINT_GOODIX_FOD", "MIHW",
                   "MILLET_CORE", "MILLET_SIG", "MILLET_BINDER_GKI", "MI_RECLAIM", "RTMM", "BOOT_INFO", "HWCONF_MANAGER"):
        if not re.search(r"^CONFIG_" + option + "=y$", config, re.M):
            raise ValueError("Missing required config: " + option)
    if 'CONFIG_STATIC_USERMODEHELPER_PATH="/system/bin/micd"' not in config:
        raise ValueError("Missing HyperOS usermode helper path")
    if "# CONFIG_KSU_SUSFS_PRIORITY_UID_FILTER is not set" not in config:
        raise ValueError("Unexpected priority UID filter setting")
    symbols = Path("out_miui/System.map").read_text()
    for symbol in ("kernelsu_init", "susfs_init", "susfs_security_context_to_sid", "susfs_security_compute_av_user",
                   "ksu_selinux_hide_init", "ksu_seccomp_allow_driver_install", "mi_reclaim_global", "reclaim_global", "ramoops_memreserve", "msm_register_ramoops_device"):
        if not re.search(r" [tT] " + symbol + r"$", symbols, re.M):
            raise ValueError("Missing linked function: " + symbol)
    if not re.search(r" [a-zA-Z] __tracepoint_android_vh_do_send_sig_info$", symbols, re.M):
        raise ValueError("Missing HyperOS signal tracepoint")
    packages = list(Path.cwd().glob("APTKernel_MIUI_lmi_FinaSU-*-SUSFS-*.zip"))
    if len(packages) != 1:
        raise ValueError("Expected exactly one MIUI AnyKernel package")
    package = packages[0]
    with ZipFile(package) as archive:
        verify_lmi_device_trees(archive.read("kernels/miui/dtb"), archive.read("kernels/miui/dtbo.img"))
        if archive.testzip() is not None or b"Linux version " + release.encode() not in archive.read("kernels/miui/Image"):
            raise ValueError("ZIP integrity or kernel identity mismatch")
        hook_sizes = verify_lmi_compatibility(config, symbols, archive.read("kernels/miui/Image"), Path("out_miui/vmlinux"))
        note("lmi hardware ABI checks passed; performance hook sizes: " + compact(hook_sizes))
        helper = archive.read("tools/getprop.sh")
        installer = archive.read("META-INF/com/google/android/update-binary")
        if b'"$AKHOME/tools/busybox" awk' not in helper or b"\n    mount_apex;\n" in installer:
            raise ValueError("TWRP compatibility fix missing")
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    Path(str(package) + ".sha256").write_text(f"{digest}  {package.name}\n")
    state = json.loads(STATE.read_text())
    state["last_success"] = {"fingerprint": plan["fingerprint"], "compiled_source": os.environ["COMPILED_SOURCE"],
        "run_url": os.environ["GITHUB_SERVER_URL"] + "/" + os.environ["GITHUB_REPOSITORY"] + "/actions/runs/" + os.environ["GITHUB_RUN_ID"],
        "kernel_release": release, "package": package.name, "sha256": digest,
        "device_tested": False, "completed_at": datetime.now(timezone.utc).isoformat()}
    state["checked_month"] = datetime.now(timezone.utc).strftime("%Y-%m")
    save(STATE, state)
    git("add", "-f", str(STATE))
    git("commit", "-m", "ci: Record successful lmi upstream build [skip ci]")
    artifact = Path(os.environ["RUNNER_TEMP"]) / "lmi-promotion"
    artifact.mkdir()
    save(artifact / "result.json", {"base": plan["base"], "candidate": git("rev-parse", "HEAD").decode().strip(), "state": state,
        "upstream_prerequisite": plan["kernel_sha"] if plan["kernel_sha"] != plan["kernel_previous"] else None})
    bundle_candidate(plan, artifact / "candidate.bundle")
    note(f"Verified `{release}`\n\nZIP SHA256: `{digest}`\n\nAutomatic builds are compile-checked; the existing device-tested Release is retained.")


def promote():
    result = json.loads(Path(os.environ["PROMOTION_DIR"], "result.json").read_text())
    repo, branch = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_REF_NAME"]
    current = api(f"/repos/{repo}/git/ref/heads/{urllib.parse.quote(branch, safe='/')}")["object"]["sha"]
    if current != result["base"]:
        raise RuntimeError("The source branch changed while building; no overwrite was attempted")
    receive_candidate(result, Path(os.environ["PROMOTION_DIR"], "candidate.bundle"))
    branch_ref = "refs/heads/" + branch
    # Authentication stays in the environment-backed askpass helper, never in command arguments.
    askpass = Path(os.environ["RUNNER_TEMP"]) / "lmi-git-askpass.sh"
    askpass.write_text('#!/bin/sh\ncase "$1" in *Username*) echo x-access-token;; *) printf "%s\\n" "$AUTOMATION_TOKEN";; esac\n')
    askpass.chmod(0o700)
    env = {**os.environ, "GIT_ASKPASS": str(askpass), "GIT_TERMINAL_PROMPT": "0"}
    subprocess.run(["git", "push", "origin", result["candidate"] + ":" + branch_ref], env=env, check=True)
    note("Source and last-success checkpoint promoted after all build checks passed.")


def heartbeat():
    repo, branch = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_REF_NAME"]
    item = api(f"/repos/{repo}/contents/{STATE.as_posix()}?ref={urllib.parse.quote(branch, safe='')}")
    state = json.loads(base64.b64decode(item["content"]))
    state["checked_month"] = datetime.now(timezone.utc).strftime("%Y-%m")
    api(f"/repos/{repo}/contents/{STATE.as_posix()}", method="PUT", data={"branch": branch,
        "sha": item["sha"], "message": "ci: Keep upstream checks active [skip ci]",
        "content": base64.b64encode((json.dumps(state, indent=2) + "\n").encode()).decode()})


if __name__ == "__main__":
    {"discover": discover, "prepare": prepare, "finalize": finalize, "promote": promote, "heartbeat": heartbeat}[sys.argv[1]]()
