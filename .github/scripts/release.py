"""检查 Starter 正式标签，并在四个预设均通过验收后发布同一批构件。"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def check_tag(tag):
    number = r"(?:0|[1-9][0-9]*)"
    if not re.fullmatch(rf"v{number}\.{number}\.{number}", tag):
        raise SystemExit("正式标签必须为 vX.Y.Z，数字不能有多余的前导零")
    version = json.loads(Path("package.json").read_text(encoding="utf-8"))["version"]
    if tag != f"v{version}":
        raise SystemExit("标签与 package.json 版本不一致")
    head = run("git", "rev-parse", "HEAD")
    for ref in (f"refs/tags/{tag}", os.environ["GITHUB_SHA"]):
        if head != run("git", "rev-parse", f"{ref}^{{commit}}"):
            raise SystemExit("标签或检出提交与本次推送不符")
    if subprocess.run(["git", "merge-base", "--is-ancestor", head, "refs/remotes/origin/main"]).returncode:
        raise SystemExit("标签提交不在 main 的历史中")
    return head


def find_release(repo, tag):
    # 按标签查询的公开接口看不到草稿。列出所有页，避免中断重跑时重复创建。
    pages = json.loads(run("gh", "api", f"repos/{repo}/releases?per_page=100", "--paginate", "--slurp"))
    matches = [entry for page in pages for entry in page if entry["tag_name"] == tag]
    if len(matches) > 1:
        raise SystemExit("同一标签存在多个发布记录，拒绝修改")
    return matches[0] if matches else None


def missing_assets(release, title, notes, files):
    if not release or release["prerelease"]:
        raise SystemExit("找不到对应的正式发布记录")
    if release["draft"] and (release["name"] != title or release["body"] != notes):
        raise SystemExit("草稿提交或标题与本次发布不符，拒绝修改")
    missing = set(files)
    for asset in release["assets"]:
        name = asset["name"]
        if name not in missing or asset["state"] != "uploaded" or asset.get("digest") != files[name]:
            raise SystemExit("已有附件与本次构件不一致或无法验证，拒绝覆盖")
        missing.remove(name)
    return missing


def read_after_write(repo, tag, title, notes, files, *, uploaded=False):
    # GitHub 刚接受写入时，列表接口可能暂时看不到草稿或刚上传的附件。
    # 仅重试读取。内容冲突、身份不符和请求错误仍直接终止。
    for delay in (0, 1, 2, 4, 8, 16, 30):
        if delay:
            time.sleep(delay)
        release = find_release(repo, tag)
        if release is None:
            continue
        missing = missing_assets(release, title, notes, files)
        if not uploaded or not missing:
            return release, missing
    raise SystemExit("等待 GitHub 发布记录或附件同步超时，请核对后重跑失败作业")


def check_remote_tag(repo, tag):
    # 比较原始标签对象，兼容轻量标签和附注标签。
    remote = run("gh", "api", f"repos/{repo}/git/ref/tags/{tag}", "--jq", ".object.sha")
    if remote != run("git", "rev-parse", f"refs/tags/{tag}"):
        raise SystemExit("远端标签已变化，终止发布")


def publish(repo, tag, head):
    title = f"TabooLib Starter {tag}"
    notes = f"下载 ZIP 获取可独立构建的插件工程，下载 TGZ 获取工程生成器。构建提交 `{head}`。"
    names = [f"wcpe-taboolib-starter-{tag[1:]}.tgz", "embedded.zip", "embedded-ioc.zip",
             "shared.zip", "shared-ioc.zip"]
    files = {name: "sha256:" + hashlib.sha256((Path("dist") / name).read_bytes()).hexdigest() for name in names}
    check_remote_tag(repo, tag)
    release = find_release(repo, tag)
    if release is None:
        run("gh", "release", "create", tag, "--repo", repo, "--draft", "--verify-tag", "--target", head,
            "--title", title, "--notes", notes)
        release, missing = read_after_write(repo, tag, title, notes, files)
    else:
        missing = missing_assets(release, title, notes, files)
    if release["draft"] and missing:
        run("gh", "release", "upload", tag, "--repo", repo, *(f"dist/{name}" for name in sorted(missing)))
        release, missing = read_after_write(repo, tag, title, notes, files, uploaded=True)
    if missing:
        raise SystemExit("发布附件不完整，拒绝继续")

    if release["draft"]:
        check_remote_tag(repo, tag)
        run("gh", "api", "--method", "PATCH", f"repos/{repo}/releases/{release['id']}", "-F", "draft=false")
        print(f"已发布 {title}")
    else:
        print(f"{title} 已发布，五份附件校验一致")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "publish"])
    args = parser.parse_args()
    tag = os.environ["GITHUB_REF_NAME"]
    head = check_tag(tag)
    if args.action == "publish":
        publish(os.environ["GITHUB_REPOSITORY"], tag, head)
