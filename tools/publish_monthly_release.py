"""Sync ophub W152D images and add native eMMC installation."""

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
UBUNTU_RELEASES = "https://changelogs.ubuntu.com/meta-release"
DEBIAN_STABLE = "https://deb.debian.org/debian/dists/stable/Release"
IMAGE_NAME = re.compile(
    r"Armbian_[\w.-]+_amlogic_w152d_([a-z]+)_(6\.12\.\d+)_server_[\d.]+\.img\.gz"
)
KERNEL_NAME = re.compile(r"(?:deb-)?(6\.12\.(\d+))\.tar\.gz")
EMMC_FILES = (
    "tools/enable_monthly_emmc.sh",
    "tools/install_w152d_cpufreq_policy.sh",
    "contrib/ophub/armbian-front-panel",
    "contrib/ophub/w152d-emmc-install.patch",
    "contrib/ophub/w152d-boot-emmc.cmd",
)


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


def build_assets(inputs, directory):
    paths = []
    provenance = []
    for item in inputs:
        original = download(item, directory)
        path = original
        if item["repo"] == IMAGE_REPO:
            path = directory / original.name.replace(".img.gz", "_usb-emmc.img.gz")
            subprocess.run(
                ["sudo", "bash", EMMC_FILES[0], str(original), str(path)], check=True
            )
            original.unlink()
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        paths.append(path)
        provenance.append({
            **item,
            "published_asset": path.name,
            "published_sha256": digest,
            "published_size": path.stat().st_size,
        })
    return paths, provenance


def release_notes(inputs, repo, tag):
    base = f"https://github.com/{repo}"
    downloads = f"{base}/releases/download/{tag}"
    rows = []
    for item in inputs:
        if item["repo"] == IMAGE_REPO:
            label = f"下载 {item['component']} 镜像"
            use = "**USB 启动 / eMMC 安装**"
        else:
            label = f"下载 {item['asset']}"
            use = "独立内核包"
        rows.append(f"| [{label}]({downloads}/{item['published_asset']}) | {use} | {item['version']} |")
    return (
        "**Ubuntu 和 Debian 镜像均可从 USB 启动并安装到内置 eMMC。** "
        "先将所选镜像刷到 U 盘。写入内置存储前备份原厂系统，"
        "按 eMMC 教程配置 U-Boot，再运行安装器选择 ZTE-W152D 和 ext4。\n\n"
        "| 本仓库附件 | 用途 | 内核版本 |\n| --- | --- | --- |\n"
        + "\n".join(rows) + "\n\n"
        f"[USB 启动教程]({base}/blob/main/README.md#3-从原厂-u-boot-启动) · "
        f"[eMMC 写入教程]({base}/blob/main/docs/EMMC_INSTALL.md) · "
        f"[下载 SHA256SUMS]({downloads}/SHA256SUMS)\n\n"
        "此批次通过镜像离线校验。独立内核包用于维护和测试，升级前核对 DTB、外置模块和回退入口。"
        f"上游版本来源记录在 [sources.json]({downloads}/sources.json)。\n"
    )


def publish(inputs, verify_only):
    repo = os.environ["GITHUB_REPOSITORY"]
    commit = os.environ["GITHUB_SHA"]
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    recipe = {path: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in EMMC_FILES}
    source_set = {"upstream": inputs, "emmc_recipe": recipe}
    snapshot = hashlib.sha256(json.dumps(source_set, sort_keys=True).encode()).hexdigest()[:12]
    tag = f"monthly-{month}-{snapshot}"

    # An identical snapshot in the same month can be retried without replacing a public release.
    existing = None
    if not verify_only:
        releases = gh("release", "list", "--repo", repo, "--limit", "50", "--json", "tagName,isDraft")
        existing = next((entry for entry in json.loads(releases) if entry["tagName"] == tag), None)
        if existing and not existing["isDraft"]:
            print(f"Already published: https://github.com/{repo}/releases/tag/{tag}")
            return
    with TemporaryDirectory(prefix="w152d-monthly-") as temp:
        directory = Path(temp)
        paths, provenance = build_assets(inputs, directory)
        if verify_only:
            return
        checksums = directory / "SHA256SUMS"
        checksums.write_text(
            "".join(
                f"{item['published_sha256']}  {item['published_asset']}\n" for item in provenance
            ),
            encoding="utf-8",
        )
        sources = directory / "sources.json"
        sources.write_text(
            json.dumps({"assets": provenance, "emmc_recipe": recipe}, ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
        notes_path = directory / "notes.md"
        notes_path.write_text(release_notes(provenance, repo, tag), encoding="utf-8")
        if not existing:
            gh(
                "release", "create", tag, "--repo", repo, "--draft", "--target", commit,
                "--title", f"W152D Armbian 月度发布 {month}", "--notes-file", str(notes_path),
                capture=False,
            )
        gh(
            "release", "upload", tag, "--repo", repo, "--clobber",
            *(str(path) for path in [*paths, checksums, sources]), capture=False,
        )
        gh("release", "edit", tag, "--repo", repo, "--draft=false", "--latest", capture=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", action="store_true", help="Publish to GITHUB_REPOSITORY")
    mode.add_argument("--verify-only", action="store_true", help="Build and check images without publishing")
    args = parser.parse_args()
    inputs = [*images(), *kernel()]
    if args.publish or args.verify_only:
        publish(inputs, verify_only=args.verify_only)
    else:
        print(json.dumps(inputs, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
