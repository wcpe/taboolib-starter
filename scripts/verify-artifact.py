"""用 Python 3 和 PyYAML 校验已构建的预设工程，例如 shared-ioc .tmp/GreetingSharedIoc。"""

import argparse
import csv
import json
from configparser import ConfigParser
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import yaml


PRESETS = {
    "shared": "GreetingShared",
    "embedded": "GreetingEmbedded",
    "shared-ioc": "GreetingSharedIoc",
    "embedded-ioc": "GreetingEmbeddedIoc",
}
IOC_INDEX = "META-INF/taboolib-ioc/index-v1.txt"


def require(condition, message):
    if not condition:
        raise SystemExit(f"验收失败，{message}")


def properties(jar, name):
    # 框架生成的是单行键值对，补上配置节后按等号解析。
    config = ConfigParser(delimiters=("=",), interpolation=None)
    config.read_string("[metadata]\n" + jar.read(f"META-INF/taboolib/{name}.properties").decode())
    return config["metadata"]


def verify_framework(jar, classes, name, package, shared):
    plugin = yaml.safe_load(jar.read("plugin.yml"))
    main = f"{package}.{name}Plugin" if shared else f"{package}.taboolib.platform.BukkitPlugin"
    require(plugin["name"] == name and plugin["version"] == "1.0.0", "插件名称或版本不符")
    require(plugin["main"] == main and main in classes, "插件入口与打包模式不符")
    require(plugin.get("depend", []) == (["TabooLib"] if shared else []), "Provider 强依赖不符")

    versions = properties(jar, "version")
    require(versions["taboolib"] == "6.4.4", "TabooLib 版本不符")
    require(versions["kotlin"] == "2.3.21" and versions["kotlin-coroutines"] == "1.8.1",
            "Kotlin 或协程版本不符")
    require(versions.getboolean("skip-taboolib-relocate") == shared, "框架重定位设置不符")

    env = properties(jar, "env")
    active, empty = ("module", "bundled-modules") if shared else ("bundled-modules", "module")
    require({"platform-bukkit", "platform-bukkit-impl"} <= set(env[active].split(",")) and not env[empty],
            "Bukkit 模块的加载模式不符")
    framework = f"{package}.taboolib."
    if shared:
        require(not any(c.startswith(framework) for c in classes), "共享版重复打入了框架")
        require("META-INF/taboolib/bundled.properties" not in jar.namelist(), "共享版残留内嵌入口")
    else:
        require(framework + "common.PrimitiveLoader" in classes, "内嵌版缺少引导类")
        require(framework + "common.io.ProjectScannerKt" in classes, "内嵌版缺少扫描器")
        require(properties(jar, "bundled")["common.io.ProjectScannerKt"] == "init", "扫描器入口不符")


def verify_ioc(jar, classes, package, build, enabled):
    report = build / "reports/taboolib-ioc/static-diagnosis.json"
    private = f"{package}.ioc."
    if not enabled:
        require(not any(c.startswith(private) for c in classes), "普通版包含私有 IoC 类")
        require(IOC_INDEX not in jar.namelist() and not report.exists(), "普通版包含 IoC 索引或诊断报告")
        return

    for component in ("bean.BeanContainer", "inject.ObjectInjector", "scan.ComponentVisitor", "annotation.Inject"):
        require(private + component in classes, f"缺少重定位后的 IoC 类 {component}")
    service, command = f"{package}.GreetingService", f"{package}.GreetingCommand"
    records = list(csv.reader(jar.read(IOC_INDEX).decode().splitlines(), delimiter="\t"))
    require(records and records[0] == ["v", "1"], "IoC 索引版本不符")
    require(any(row[:2] == ["c", service] for row in records), "索引未登记问候服务")
    require(any(row[:4] == ["f", command, "service", service] for row in records), "索引缺少命令注入点")

    diagnosis = json.loads(report.read_text(encoding="utf-8"))
    require(diagnosis["errorCount"] == 0, "IoC 静态分析发现错误")
    require(any(bean["ownerClassName"] == service for bean in diagnosis["beanIndex"]), "未识别问候服务")
    require(any(point["ownerClassName"] == command and point["declarationName"] == "service"
                and point["dependencyType"] == service for point in diagnosis["injectionPointIndex"]),
            "静态分析未识别命令注入点")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preset", choices=PRESETS, help="预设标识")
    parser.add_argument("project", type=Path, help="已运行 clean build 的解压工程目录")
    args = parser.parse_args()
    name = PRESETS[args.preset]
    package = f"dev.example.{name.lower()}"
    build = args.project / "build"
    artifact = build / "libs" / f"{name}-1.0.0.jar"
    with ZipFile(artifact) as jar:
        classes = {path[:-6].replace("/", ".") for path in jar.namelist() if path.endswith(".class")}
        require(not any(c.startswith(("taboolib.", "top.wcpe.taboolib.ioc.")) for c in classes),
                "成品中残留未重定位的框架或 IoC 类")
        for business in ("Entry", "GreetingCommand", "GreetingService"):
            require(f"{package}.{business}" in classes, f"缺少业务类 {business}")
        verify_framework(jar, classes, name, package, args.preset.startswith("shared"))
        verify_ioc(jar, classes, package, build, args.preset.endswith("-ioc"))

    suite = ElementTree.parse(build / f"test-results/test/TEST-{package}.GreetingServiceTest.xml").getroot()
    require(suite.findall("testcase") and all(int(suite.attrib[key]) == 0 for key in ("errors", "failures", "skipped")),
            "问候服务测试缺失、失败或被跳过")
    print(f"{artifact.name} 成品结构和测试报告通过验收")


if __name__ == "__main__":
    main()
