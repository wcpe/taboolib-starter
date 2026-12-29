# TabooLib Starter

为 Bukkit / Paper 生成可独立构建的 Kotlin 插件工程。一个模板同时用于浏览器下载和命令行打包，支持共享或内嵌 TabooLib、开启或关闭 IoC。

[下载最新正式版](https://github.com/wcpe/taboolib-starter/releases/latest) · [构建记录](https://github.com/wcpe/taboolib-starter/actions/workflows/ci.yml)

## 选择预设

| 压缩包 | 框架部署 | 服务创建 | 示例命令 |
| --- | --- | --- | --- |
| `embedded.zip` | 内嵌 | 直接创建 | `/helloembedded` |
| `embedded-ioc.zip` | 内嵌 | IoC 注入 | `/helloembeddedioc` |
| `shared.zip` | 共享 | 直接创建 | `/helloshared` |
| `shared-ioc.zip` | 共享 | IoC 注入 | `/hellosharedioc` |

如果服务器上没有统一的前置插件，选内嵌。若多个插件共用同一个框架，选共享，并安装 [Provider 6.4.4](https://github.com/wcpe/taboolib/releases/download/v6.4.4/TabooLibProvider-6.4.4.jar)。每个启用 IoC 的插件都会保留自己的私有容器。内嵌版首次启动时仍可能联网下载 Kotlin、协程等运行库。

解压一份工程，在含有 `gradlew` 的目录使用 JDK 21 运行 `./gradlew clean build`。Windows 使用 `gradlew.bat clean build`。将 `build/libs/` 下的插件 JAR 放到服务端的 `plugins/` 目录，完整重启后运行表中的命令。

## 本地生成四种工程

准备 Node.js 22 和 pnpm 10.32.1，然后执行以下命令。

```bash
pnpm install --frozen-lockfile
pnpm test
pnpm build
```

`dist/` 下会生成四个源码 ZIP。每个项目含 Gradle Wrapper、服务、命令、JUnit 测试和中文使用说明。CI 通过独立矩阵解压构建四个工程，并检查产物结构及测试报告。

## 自定义工程

构建生成器后，在仓库根目录执行以下示例。下载器只接受合法的项目字段，生成过程中不请求远程模板或上传配置。

```bash
node --input-type=module <<'JS'
import {writeFile} from 'node:fs/promises'
import {createZip, preset} from './dist/index.js'

const plugin = {
  ...preset('shared-ioc'),
  name: 'SkyGarden',
  packageName: 'dev.example.garden',
  author: '示例开发组',
  version: '1.0.0',
  command: 'garden',
}
await writeFile(plugin.name + '.zip', createZip(plugin))
JS
```

## 版本和维护

- [生成器](src/index.ts) 定义可用的预设、输入校验和 WCPE 版本。当前使用 TabooLib 6.4.4、Gradle 插件 3.0.0、IoC 1.3.2、IoC Gradle 插件 0.2.2。Kotlin 2.3.21 和协程 1.8.1 与 Provider 对齐。
- [模板](templates/) 中的 `.tmpl` 文件使用命名占位符和不嵌套的条件块。保留原始 Gradle Wrapper 启动文件和 [Apache 2.0 许可](templates/gradle/wrapper/LICENSE.txt)。
- 文档站入口为 `/starter/`。执行 `pnpm pack` 可为站点打包生成器。站点使用版本化的本地包和锁文件，无需 npm 发布凭据。
- 产物检查命令和矩阵见 [CI 工作流](.github/workflows/ci.yml)。[Paper 验收](e2e/README.md) 会在两台临时测试服上分别运行内嵌与共享插件，验证命令行为和服务实例。不要把真实服务端目录、用户数据或凭据放入仓库。

## 发布和文档站同步

1. 更新 `package.json` 的版本并将改动合入 `main`。确认四个模板均通过 CI，再在已验证的提交上推送与版本一致的 `vX.Y.Z` 正式标签。版本由维护者明确指定。
2. 标签工作流校验提交和版本，重新运行生成器测试与四个模板的构建。成功后将四份源码 ZIP 和 `wcpe-taboolib-starter-X.Y.Z.tgz` 一起上传到 GitHub Release。
3. [Starter Sync](https://github.com/wcpe/taboolib/actions/workflows/starter-sync.yml) 每天凌晨 04:37（北京时间，UTC 20:37）检查最新正式版。检测到新版本会创建依赖更新草稿 PR，也可在 `wcpe/taboolib` 的 `main` 分支上手动运行检查。同步只依赖公开的发布包，无需给此仓库授予文档站写权限。
4. 维护者审阅并合并依赖更新 PR 后，文档站才会通过 Docs Sync 部署。发布 Starter 本身不会直接覆盖线上站点。

定时检查无需额外凭据。若维护者需要即时通知，可在文档站同步工作流合入后，给 Starter 配置仅限 `wcpe/taboolib` 的 `TABOOLIB_DISPATCH_TOKEN`，用于触发该仓库的 Actions 工作流。该令牌需要 Actions 写权限，请勿使用个人全权限令牌。即时通知只要求目标仓库重新检查公开正式版，不携带压缩包或版本参数。
