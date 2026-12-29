# Paper 同服验收

使用 JDK 21 和 Python 3.10 以上版本。先独立构建下载并解压的四个模板，再在本仓库根目录执行命令。将示例路径替换为本机路径，脚本从 `JAVA_HOME` 或 `PATH` 获取 JDK。

```bash
python3 e2e/run.py \
  --seed ./paper-seed \
  --provider ./TabooLibProvider-6.4.4.jar \
  --input ./unpacked
```

- `--seed` 指向已同意 EULA、已运行过 Bukkit Provider 6.4.4 的 Paper 1.20.1 构建 196 目录。保留 `paper-1.20.1-196.jar`、`eula.txt`、`versions/`、`libraries/`、`cache/` 与 `assets/` 中的运行依赖和映射缓存。
- `--provider` 指向 Bukkit 版 Provider。只运行 `--mode embedded` 时可省略。用 `--mode shared` 单独检查共享场景。
- `--input` 默认为仓库根目录。四个子目录 `embedded`、`embedded-ioc`、`shared`、`shared-ioc` 各自的 `build/libs/` 下应有对应的 `GreetingEmbedded-1.0.0.jar`、`GreetingEmbeddedIoc-1.0.0.jar`、`GreetingShared-1.0.0.jar`、`GreetingSharedIoc-1.0.0.jar`。脚本直接检验这些文件，不会重新构建模板。

默认先将两个内嵌包放在同一台无 Provider 的服务端，再用另一台带 Provider 的服务端验证两个共享包。每次使用独立临时目录、新世界和回环地址随机端口。脚本只复制所需文件，源服的插件目录、用户数据、世界与配置均不参与验收。

检查插件在主线程核对入口、生命周期与类加载归属，通过代理发送者执行真实 Bukkit 命令并检查回复。带 IoC 的模板还需证明命令使用的是容器返回的服务实例。脚本发送 `stop`，核对关闭回执与退出码后清理临时服务端。查看 `.tmp/e2e/<运行编号>/results.json` 中的断言结果和输入 JAR 摘要。任一场景失败时脚本以非零状态退出。

仅检查 Java 插件编译时，运行 `python3 e2e/run.py --seed ./paper-seed --compile-only`。
