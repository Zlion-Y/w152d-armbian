"""Select, verify and mirror the latest compatible ophub W152D releases."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen


IMAGE_REPO = "ophub/amlogic-s9xxx-armbian"
KERNEL_REPO = "ophub/kernel"
EMMC_REPO = "Zlion-Y/w152d-armbian"
EMMC_TAG = "v0.4.2"
EMMC_ASSET = "Armbian_W152D_Bookworm_6.12.119_v0.4.2.img.gz"
EMMC_SHA256 = "0f5595806890e959aabb22f27a582fea92cac6f475b9f9f93f86ebbe32b28412"
UBUNTU_RELEASES = "https://changelogs.ubuntu.com/meta-release"
DEBIAN_STABLE = "https://deb.debian.org/debian/dists/stable/Release"
IMAGE_NAME = re.compile(
    r"Armbian_[\w.-]+_amlogic_w152d_([a-z]+)_(6\.12\.\d+)_server_[\d.]+\.img\.gz"
)
KERNEL_NAME = re.compile(r"(?:deb-)?(6\.12\.(\d+))\.tar\.gz")


def gh(*args, capture=True):
    result = subprocess.run(
        ["gh", *args], text=True, encoding="utf-8", capture_output=capture
    )
    if result.returncode:
        raise RuntimeError(f"gh {' '.join(args[:2])} failed: {result.stderr or result.returncode}")
    return result.stdout


def api(endpoint, *args):
    return json.loads(gh("api", endpoint, *args))


def release_fields(url):
    with urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8")


def fields(text):
    return dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)


def distributions():
    ubuntu = [fields(entry) for entry in release_fields(UBUNTU_RELEASES).split("\n\n")]
    supported = [
        entry for entry in ubuntu
        if entry.get("Supported") == "1"
        and re.fullmatch(r"[a-z]+", entry.get("Dist", ""))
        and re.match(r"\d+\.\d+", entry.get("Version", ""))
    ]
    latest = max(
        supported,
        key=lambda entry: tuple(map(int, re.match(r"(\d+)\.(\d+)", entry["Version"]).groups())),
    )
    debian = fields(release_fields(DEBIAN_STABLE))
    return {"Ubuntu": latest["Dist"], "Debian": debian["Codename"]}


def source(asset, release, repo, component, version):
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ValueError(f"Missing upstream SHA-256 digest for {asset['name']}")
    return {
        "component": component,
        "version": version,
        "repo": repo,
        "tag": release["tag_name"],
        "release": release["html_url"],
        "asset": asset["name"],
        "url": asset["browser_download_url"],
        "sha256": digest.removeprefix("sha256:"),
        "size": asset["size"],
    }


def images():
    selected = {}
    wanted = distributions()
    # The monthly tags for several other architectures and distributions share this feed.
    for page in range(1, 11):
        releases = api(f"repos/{IMAGE_REPO}/releases?per_page=20&page={page}")
        for release in releases:
            if release["draft"] or release["prerelease"]:
                continue
            for distro, codename in wanted.items():
                if distro in selected or not re.fullmatch(
                    rf"Armbian_{codename}_arm64_server_\d{{4}}\.\d{{2}}",
                    release["tag_name"],
                ):
                    continue
                for asset in release["assets"]:
                    match = IMAGE_NAME.fullmatch(asset["name"])
                    if match and match[1] == codename and asset["state"] == "uploaded":
                        selected[distro] = source(
                            asset, release, IMAGE_REPO, f"{distro} {codename}", match[2]
                        )
                        break
            if len(selected) == len(wanted):
                return [selected[distro] for distro in wanted]
        if len(releases) < 20:
            break
    missing = ", ".join(f"{distro} {wanted[distro]}" for distro in wanted.keys() - selected.keys())
    raise ValueError(f"No published W152D image found for {missing}")


def kernel():
    release = api(f"repos/{KERNEL_REPO}/releases/tags/kernel_stable")
    assets = {
        asset["name"]: asset for asset in release["assets"]
        if asset["state"] == "uploaded" and KERNEL_NAME.fullmatch(asset["name"])
    }
    complete = {
        match[1]: int(match[2])
        for name in assets
        if (match := KERNEL_NAME.fullmatch(name)) and name == f"{match[1]}.tar.gz"
        and f"deb-{match[1]}.tar.gz" in assets
    }
    if not complete:
        raise ValueError("No complete ophub stable 6.12.y kernel package found")
    version = max(complete, key=complete.get)
    return [
        source(assets[name], release, KERNEL_REPO, "Linux 6.12.y", version)
        for name in (f"{version}.tar.gz", f"deb-{version}.tar.gz")
    ]


def emmc_image():
    release = api(f"repos/{EMMC_REPO}/releases/tags/{EMMC_TAG}")
    for asset in release["assets"]:
        if asset["name"] == EMMC_ASSET and asset["state"] == "uploaded":
            item = source(asset, release, EMMC_REPO, f"eMMC Bookworm {EMMC_TAG}", "6.12.119")
            if item["sha256"] == EMMC_SHA256:
                return item
    raise ValueError(f"Tested eMMC image {EMMC_TAG} is missing or its SHA-256 changed")


def download(item, directory):
    gh(
        "release", "download", item["tag"], "--repo", item["repo"],
        "--pattern", item["asset"], "--dir", str(directory), capture=False,
    )
    path = directory / item["asset"]
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if path.stat().st_size != item["size"] or digest != item["sha256"]:
        raise ValueError(f"Upstream size or SHA-256 changed for {path.name}")
    print(f"Verified {path.name} ({digest})", flush=True)
    return path


def publish(inputs):
    repo = os.environ["GITHUB_REPOSITORY"]
    commit = os.environ["GITHUB_SHA"]
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    manifest = json.dumps(inputs, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    snapshot = hashlib.sha256(manifest.encode()).hexdigest()[:12]
    tag = f"monthly-{month}-{snapshot}"

    # An identical snapshot in the same month can be retried without replacing a public release.
    existing = gh(
        "release", "list", "--repo", repo, "--limit", "50", "--json", "tagName,isDraft"
    )
    existing = next((entry for entry in json.loads(existing) if entry["tagName"] == tag), None)
    if existing and not existing["isDraft"]:
        print(f"Already published: https://github.com/{repo}/releases/tag/{tag}")
        return

    rows = "\n".join(
        f"| {item['component']} | {item['version']} | "
        f"[{item['asset']}]({item['release']}) |" for item in inputs
    )
    notes = (
        "W152D USB Server 镜像和独立内核包由 ophub 提供，同批附有已实测的 eMMC 安装镜像。\n\n"
        "| 组件 | 内核版本 | 上游发布 |\n| --- | --- | --- |\n" + rows + "\n\n"
        "镜像内置内核版本见上表。独立内核包供维护与测试，升级前保留可启动介质，"
        "并核对 DTB 和外置模块。自动发布验证文件完整性，实机验收以版本记录为准。\n\n"
        f"[USB 启动教程](https://github.com/{repo}/blob/{commit}/README.md) · "
        f"[eMMC 写入教程](https://github.com/{repo}/blob/{commit}/docs/EMMC_INSTALL.md) · "
        f"[发布说明](https://github.com/{repo}/blob/{commit}/releases/README.md)\n\n"
        "同批下载 `SHA256SUMS` 用于校验，`sources.json` 记录附件来源及 SHA-256。\n"
    )
    with TemporaryDirectory(prefix="w152d-monthly-") as temp:
        directory = Path(temp)
        paths = [download(item, directory) for item in inputs]
        checksums = directory / "SHA256SUMS"
        checksums.write_text(
            "".join(f"{item['sha256']}  {item['asset']}\n" for item in inputs), encoding="utf-8"
        )
        provenance = directory / "sources.json"
        provenance.write_text(manifest, encoding="utf-8")
        notes_path = directory / "notes.md"
        notes_path.write_text(notes, encoding="utf-8")
        if not existing:
            gh(
                "release", "create", tag, "--repo", repo, "--draft", "--target", commit,
                "--title", f"W152D Armbian 月度发布 {month}", "--notes-file", str(notes_path),
                capture=False,
            )
        gh(
            "release", "upload", tag, "--repo", repo, "--clobber",
            *(str(path) for path in [*paths, checksums, provenance]), capture=False,
        )
        gh("release", "edit", tag, "--repo", repo, "--draft=false", "--latest", capture=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Publish to GITHUB_REPOSITORY")
    args = parser.parse_args()
    inputs = [*images(), *kernel(), emmc_image()]
    if args.publish:
        publish(inputs)
    else:
        print(json.dumps(inputs, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
