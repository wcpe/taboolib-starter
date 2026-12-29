package local.greetings;

import com.google.gson.Gson;
import org.bukkit.Bukkit;
import org.bukkit.command.CommandSender;
import org.bukkit.command.PluginCommand;
import org.bukkit.plugin.Plugin;
import org.bukkit.plugin.java.JavaPlugin;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.lang.reflect.Field;
import java.lang.reflect.Proxy;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.*;

/** 等待两个插件进入 ACTIVE，在主线程检查各自的真实入口、容器与已注册的命令。 */
public final class GreetingProbe extends JavaPlugin {
    private final Set<Object> seen = Collections.newSetFromMap(new IdentityHashMap<>());
    private String step = "启动";

    @Override public void onEnable() {
        Bukkit.getScheduler().runTaskLater(this, this::verify, 20L);
    }

    @Override public void onDisable() {
        write("disabled", Map.of("disabled", true));
    }

    private void write(String name, Object data) {
        try {
            Path tmp = Files.writeString(Path.of(name + ".tmp"), new Gson().toJson(data));
            Files.move(tmp, Path.of(name + ".json"), StandardCopyOption.ATOMIC_MOVE);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    private void require(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private void verify() {
        Map<String, Object> report = new LinkedHashMap<>();
        try {
            step = "检查主线程、服务端版本与回环地址";
            require(Bukkit.isPrimaryThread() && Bukkit.getVersion().equals("git-Paper-196 (MC: 1.20.1)"));
            require(Bukkit.getIp().equals("127.0.0.1") && Bukkit.getPort() == Integer.getInteger("probe.port"));
            report.put("paper", Bukkit.getVersion());
            step = "检查提供者";
            boolean shared = Boolean.getBoolean("probe.shared");
            Plugin provider = Bukkit.getPluginManager().getPlugin("TabooLib");
            if (shared) {
                require(provider != null && provider.isEnabled());
                require(provider.getPluginMeta().getVersion().equals("6.4.4"));
                require(provider.getClass().getName().equals("taboolib.platform.BukkitPlugin"));
            } else {
                require(provider == null);
            }
            report.put("provider", shared ? "6.4.4" : "absent");
            String type = shared ? "Shared" : "Embedded";
            for (String suffix : List.of(type, type + "Ioc")) {
                report.put("checking", "Greeting" + suffix);
                report.put("Greeting" + suffix, check(suffix, provider));
            }
            report.remove("checking");
            report.put("passed", true);
        } catch (Throwable failure) {
            // 报告保留失败阶段和异常类型，不收集异常正文、文件路径或服务日志。
            report.put("failedStep", step);
            report.put("error", failure.getClass().getSimpleName());
            report.put("passed", false);
        }
        write("checks", report);
    }

    private Map<String, Object> check(String suffix, Plugin provider) throws Exception {
        String name = "Greeting" + suffix;
        String pkg = "dev.example." + name.toLowerCase(Locale.ROOT);
        String label = "hello" + suffix.toLowerCase(Locale.ROOT);
        boolean shared = provider != null;
        step = "检查插件、前置与框架类归属";
        Plugin plugin = Bukkit.getPluginManager().getPlugin(name);
        require(plugin != null && plugin.isEnabled());
        require(plugin.getPluginMeta().getPluginDependencies().contains("TabooLib") == shared);
        require(!plugin.getPluginMeta().getPluginSoftDependencies().contains("TabooLib"));
        ClassLoader loader = plugin.getClass().getClassLoader();
        Class<?> framework = shared ? plugin.getClass().getSuperclass() : plugin.getClass();
        require(seen.add(loader));
        if (shared) {
            require(framework == provider.getClass() && framework.getClassLoader() != loader);
        } else {
            require(framework.getName().equals(pkg + ".taboolib.platform.BukkitPlugin"));
            require(JavaPlugin.getProvidingPlugin(framework) == plugin);
        }

        step = "检查上下文、生命周期和入口单例";
        Field field = framework.getDeclaredField("pluginContext");
        field.setAccessible(true);
        Object context = field.get(plugin);
        Class<?> ctx = context.getClass();
        require(seen.add(context) && ctx.getMethod("getOwner").invoke(context) == plugin);
        require(ctx.getMethod("getPluginClassLoader").invoke(context) == loader);
        require(ctx.getField("currentLifeCycle").get(context).toString().equals("ACTIVE"));
        require(!ctx.getField("stopped").getBoolean(context));
        Class<?> entry = loader.loadClass(pkg + ".Entry");
        require(entry.getClassLoader() == loader && entry.getField("INSTANCE").get(null) == ctx.getField("plugin").get(context));
        step = "检查 Kotlin 与协程可见性";
        loader.loadClass("kotlin2321.Lazy");
        loader.loadClass("kotlin2321x.coroutines181.Dispatchers");

        step = "检查命令注册、归属和执行回执";
        PluginCommand command = Bukkit.getPluginCommand(label);
        require(command != null && command.isRegistered() && command.getPlugin() == plugin);
        List<String> messages = new ArrayList<>();
        require(command.execute(sender(suffix, messages), label, new String[0]));
        require(messages.equals(List.of("你好，" + suffix + "！")));

        step = "检查命令持有的服务和空白名称处理";
        Class<?> handler = loader.loadClass(pkg + ".GreetingCommand");
        Class<?> serviceType = loader.loadClass(pkg + ".GreetingService");
        require(handler.getClassLoader() == loader && serviceType.getClassLoader() == loader);
        Object instance = handler.getField("INSTANCE").get(null);
        Field serviceField = handler.getDeclaredField("service");
        serviceField.setAccessible(true);
        Object service = serviceField.get(instance);
        require(serviceType.isInstance(service) && seen.add(service));
        require("你好，朋友！".equals(serviceType.getMethod("greet", String.class).invoke(service, "  ")));
        boolean ioc = suffix.endsWith("Ioc");
        if (ioc) {
            step = "检查容器初始化与实际注入的服务实例";
            Class<?> type = loader.loadClass(pkg + ".ioc.bean.BeanContainer");
            Object container = type.getField("INSTANCE").get(null);
            require(type.getClassLoader() == loader && seen.add(container));
            require(Boolean.TRUE.equals(type.getMethod("getInitialized").invoke(container)));
            Object bean = type.getMethod("getBean", Class.class, String.class).invoke(container, serviceType, null);
            require(bean == service && handler.getMethod("getService").invoke(instance) == bean);
        }
        return Map.of("stage", "ACTIVE", "frameworkOwner", JavaPlugin.getProvidingPlugin(framework).getName(),
                "command", label, "commandOwner", command.getPlugin().getName(), "messages", messages,
                "kotlinAndCoroutinesVisible", true, "service", ioc ? "injectedSameBean" : "direct", "passed", true);
    }

    /** 使用 Bukkit 命令发送者接收回执，无需连接真实玩家。 */
    private CommandSender sender(String name, List<String> messages) {
        return (CommandSender) Proxy.newProxyInstance(CommandSender.class.getClassLoader(),
                new Class<?>[]{CommandSender.class}, (proxy, method, args) -> switch (method.getName()) {
                    case "getName", "toString" -> name;
                    case "isOp", "hasPermission", "isPermissionSet" -> true;
                    case "getServer" -> Bukkit.getServer();
                    case "hashCode" -> System.identityHashCode(proxy);
                    case "equals" -> proxy == args[0];
                    case "sendMessage" -> {
                        Object text = args[args.length - 1];
                        if (text instanceof String[] lines) messages.addAll(List.of(lines));
                        else messages.add(String.valueOf(text));
                        yield null;
                    }
                    default -> throw new UnsupportedOperationException();
                });
    }
}
