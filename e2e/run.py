"""在一次性 Paper 目录中分别验收两份内嵌包和两份共享包。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PAPER = "paper-1.20.1-196.jar"
MODES = ("embedded", "shared")
JAVA = Path(os.environ["JAVA_HOME"]) / "bin" if os.getenv("JAVA_HOME") else Path()

# 仅复制该版本启动用到的 Maven 构件和资源，不带入其他插件、用户数据、旧世界或服务器配置。
RUNTIME = {
    "org/ow2/asm": ("9.8", "asm asm-analysis asm-commons asm-tree asm-util"),
    "org/tabooproject/reflex": ("1.2.6", "reflex analyser"),
    "me/lucko": ("1.7", "jar-relocator"),
    "org/jetbrains/kotlin": ("2.3.21", "kotlin-stdlib kotlin-stdlib-jdk8"),
    "org/jetbrains/kotlinx": ("1.8.1", "kotlinx-coroutines-core-jvm"),
    "com/electronwill/night-config": ("3.6.7", "core hocon json toml"),
    "org/yaml": ("2.6", "snakeyaml"),
    "org/apache/commons": ("3.2.1", "commons-jexl3"),
}
ASSETS = (
    "96e3ddb7a5d6378a0f7dede3f678d15994db8fc9", "dc9d85b9aff4158fe86b105e93998a1bde83996f",
    "c9c30ddfab9c9dac84c399bf12dc76d6de3d5fd2", "d221ad05a27267e331f9e3e1dadd5bc5c6d9b065",
    "6d295a40d6aae885788f881d0dce3a692a20e3e6",
)


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def paper_libs(seed):
    with zipfile.ZipFile(seed / PAPER) as jar:
        for line in jar.read("META-INF/libraries.list").decode().splitlines():
            item = Path(line.split("\t")[-1])
            if item.is_absolute() or ".." in item.parts or item.suffix != ".jar":
                raise ValueError("Paper 库清单中存在非法路径")
            yield seed / "libraries" / item


def compile_probe(seed, work):
    classes = work / "classes"
    classes.mkdir()
    classpath = os.pathsep.join(map(str, paper_libs(seed)))
    subprocess.run([JAVA / "javac", f"-J-Djava.io.tmpdir={work}", "-proc:none", "-encoding", "UTF-8",
                    "--release", "21", "-cp", classpath, "-d", classes, HERE / "GreetingProbe.java"],
                   cwd=work, check=True)
    probe = work / "GreetingProbe.jar"
    with zipfile.ZipFile(probe, "w", compression=zipfile.ZIP_DEFLATED) as jar:
        jar.write(HERE / "plugin.yml", "plugin.yml")
        for path in classes.rglob("*.class"):
            jar.write(path, path.relative_to(classes))
    return probe


def prepare_server(seed, root, shared):
    for relative in (PAPER, "versions/1.20.1/paper-1.20.1.jar", "cache/mojang_1.20.1.jar", "eula.txt"):
        copy(seed / relative, root / relative)
    for lib in paper_libs(seed):
        copy(lib, root / lib.relative_to(seed))
    modules = [(group, version, names) for group, (version, names) in RUNTIME.items()]
    modules.extend(("com/typesafe", v, "config") for v in ("1.4.2", "1.4.3"))
    for group, version, names in modules:
        for name in names.split():
            base = f"libraries/{group}/{name}/{version}/{name}-{version}"
            for ext in (".jar", ".jar.sha1", ".pom", ".pom.sha1"):
                if (seed / (base + ext)).is_file():
                    copy(seed / (base + ext), root / (base + ext))
    if shared:
        copy(seed / "cache/mapping.json", root / "cache/mapping.json")
        for key in ASSETS:
            relative = f"assets/{key[:2]}/{key}"
            if (seed / relative).is_file():
                copy(seed / relative, root / relative)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    (root / "hosts").write_text("127.0.0.1 localhost\n::1 localhost\n")
    (root / "server.properties").write_text(f"""server-ip=127.0.0.1
server-port={port}
online-mode=false
enforce-secure-profile=false
enable-rcon=false
enable-query=false
allow-nether=false
level-type=minecraft:flat
generator-settings={{"biome":"minecraft:plains","layers":[{{"block":"minecraft:bedrock","height":1}}]}}
generate-structures=false
view-distance=3
simulation-distance=3
max-players=1
""")
    (root / "bukkit.yml").write_text("settings:\n  allow-end: false\n")
    (root / "plugins/bStats").mkdir(parents=True)
    (root / "plugins/bStats/config.yml").write_text("enabled: false\n")
    return port


def launch(root, shared, port):
    command = [JAVA / "java", "-Xms384M", "-Xmx1536M", "-XX:ActiveProcessorCount=3",
               "-Dfile.encoding=UTF-8", "-Djava.awt.headless=true", f"-Djava.io.tmpdir={root}",
               f"-Duser.home={root}", f"-Djdk.net.hosts.file={root / 'hosts'}",
               "-Dhttp.proxyHost=127.0.0.1", "-Dhttp.proxyPort=1",
               "-Dhttps.proxyHost=127.0.0.1", "-Dhttps.proxyPort=1",
               f"-Dprobe.port={port}", f"-Dprobe.shared={str(shared).lower()}", "-jar", PAPER, "--nogui"]
    with subprocess.Popen(command, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                          stderr=subprocess.STDOUT, env=dict(os.environ, HOME=str(root), TMPDIR=str(root))) as proc:
        deadline = time.monotonic() + 180
        try:
            while proc.poll() is None and not (root / "checks.json").exists() and time.monotonic() < deadline:
                time.sleep(0.5)
        finally:
            if proc.poll() is None:
                try:
                    proc.stdin.write(b"stop\n")
                    proc.stdin.flush()
                except BrokenPipeError:
                    pass
                try:
                    proc.wait(timeout=85)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    raise
        return proc.returncode


def run(args, root, probe, mode):
    shared = mode == "shared"
    report = {"mode": mode, "passed": False}
    try:
        report["failedStep"] = "准备 Paper 运行环境"
        port = prepare_server(args.seed, root, shared)
        plugins = root / "plugins"
        copy(probe, plugins / probe.name)
        report["failedStep"] = "复制待测插件"
        if shared:
            copy(args.provider, plugins / "TabooLibProvider-6.4.4.jar")
        for suffix in ("", "-ioc"):
            variant = mode + suffix
            name = "Greeting" + variant.title().replace("-", "") + "-1.0.0.jar"
            copy(args.input / variant / "build/libs" / name, plugins / name)
        report["sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted(plugins.glob("*.jar")) if p.name != probe.name}
        report["failedStep"] = "启动与关服"
        report["exitCode"] = launch(root, shared, port)
        report["failedStep"] = "收集插件检查与关服回执"
        report["checks"] = json.loads((root / "checks.json").read_text(encoding="utf-8"))
        report["disabled"] = json.loads((root / "disabled.json").read_text())["disabled"]
        report["passed"] = report["exitCode"] == 0 and report["checks"]["passed"] and report["disabled"]
        del report["failedStep"]
    except Exception as exc:
        report["error"] = type(exc).__name__
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, required=True, help="已同意 EULA 并备齐依赖的 Paper 1.20.1-196 目录")
    parser.add_argument("--provider", type=Path, help="Bukkit 版 TabooLibProvider-6.4.4.jar")
    parser.add_argument("--input", type=Path, default=ROOT, help="包含四个模板构建目录的父目录")
    parser.add_argument("--mode", choices=MODES, help="仅检查指定场景，默认分别检查两个场景")
    parser.add_argument("--compile-only", action="store_true", help="只编译检查插件，不启动服务端")
    args = parser.parse_args()
    args.seed = args.seed.resolve()
    modes = (args.mode,) if args.mode else MODES
    if not args.compile_only:
        if "shared" in modes and not args.provider:
            parser.error("共享场景需指定 --provider")
        if "eula=true" not in (args.seed / "eula.txt").read_text().splitlines():
            parser.error("源服务端必须已同意 EULA")
    os.umask(0o077)
    work = ROOT / ".tmp/e2e" / str(time.time_ns())
    work.mkdir(parents=True)
    probe = compile_probe(args.seed, work)
    if args.compile_only:
        print("检查插件编译完成", probe.relative_to(ROOT))
        return 0
    results = []
    for mode in modes:
        with tempfile.TemporaryDirectory(dir=work, prefix=mode + "-") as directory:
            print("开始验收", mode, flush=True)
            results.append(run(args, Path(directory), probe, mode))
            print(mode, "通过" if results[-1]["passed"] else "失败", flush=True)
    summary = work / "results.json"
    summary.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("验收报告", summary.relative_to(ROOT))
    return int(not all(result["passed"] for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
