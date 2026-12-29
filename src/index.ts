import {strToU8, zipSync, type Zippable} from 'fflate'
import {templates} from './templates.generated.js'

export const versions = {
  taboolib: '6.4.4',
  plugin: '3.0.0',
  ioc: '1.3.2',
  iocPlugin: '0.2.2',
  kotlin: '2.3.21',
  coroutines: '1.8.1',
  gradle: '9.9.3',
  jdk: '21',
} as const

export interface Project {
  name: string
  packageName: string
  version: string
  author: string
  command: string
  mode: 'embedded' | 'shared'
  ioc: boolean
}

export const presets = ['embedded', 'embedded-ioc', 'shared', 'shared-ioc'] as const

export function preset(id: typeof presets[number]): Project {
  const mode = id.startsWith('shared') ? 'shared' : 'embedded'
  const ioc = id.endsWith('-ioc')
  const suffix = (mode === 'shared' ? 'Shared' : 'Embedded') + (ioc ? 'Ioc' : '')
  const name = 'Greeting' + suffix
  return {name, packageName: 'dev.example.' + name.toLowerCase(), version: '1.0.0',
    author: 'WCPE', command: 'hello' + suffix.toLowerCase(), mode, ioc}
}

const reserved = new Set(('as break class continue do else false for fun if in interface is null object package return super this throw true try typealias typeof val var when while abstract assert boolean byte case catch char const default double enum extends final finally float goto implements import instanceof int long native new private protected public short static strictfp switch synchronized throws transient void volatile').split(' '))
const device = /^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/i

export function validate(project: Project): Partial<Record<keyof Project, string>> {
  const errors: Partial<Record<keyof Project, string>> = {}
  const {name, version, author, packageName, command, mode, ioc} = project
  if (!/^[A-Za-z][A-Za-z0-9]{0,31}$/.test(name)) {
    errors.name = '以英文字母开头，限 1–32 个英文字母或数字'
  } else if (device.test(name) || /^(bukkit|minecraft|mojang|spigot|paper|taboolib|true|false|yes|no|on|off|null)$/i.test(name)) {
    errors.name = '请避开保留名称'
  }
  const parts = packageName.split('.')
  if (packageName.length > 100 || parts.length < 2 ||
      parts.some(part => !/^[a-z][a-z0-9_]*$/.test(part) || reserved.has(part) || device.test(part))) {
    errors.packageName = '至少两段小写包名，用点分隔，每段以字母开头且不能是关键字'
  } else if (['java', 'javax', 'kotlin', 'taboolib'].includes(parts[0]) ||
             /^(top\.wcpe\.taboolib\.ioc|org\.bukkit)(\.|$)/.test(packageName)) {
    errors.packageName = '请使用自己的包名，避免与框架冲突'
  }
  if (version.length > 40 || !/^\d+\.\d+\.\d+(?:-[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?$/.test(version)) {
    errors.version = '请填写完整版本，如 1.0.0 或 1.0.0-SNAPSHOT'
  }
  if (author !== author.trim() || !/^[\p{L}\p{N}][\p{L}\p{N} ._-]{0,39}$/u.test(author)) {
    errors.author = '以文字或数字开头，可含空格、点、下划线和短横线，最多 40 字'
  }
  if (!/^[a-z][a-z0-9_-]{0,31}$/.test(command)) {
    errors.command = '以小写字母开头，限 32 位，不加斜杠'
  }
  if (mode !== 'shared' && mode !== 'embedded') errors.mode = '请选择框架模式'
  if (typeof ioc !== 'boolean') errors.ioc = '请选择是否使用 IoC'
  return errors
}

export function filesFor(project: Project): Record<string, string | Uint8Array> {
  const errors = Object.values(validate(project))
  if (errors.length) throw new Error(errors.join('。'))
  const shared = project.mode === 'shared'
  const fields: Record<string, string> = {
    ...versions,
    name: project.name, version: project.version, author: project.author,
    packageName: project.packageName, packagePath: project.packageName.replaceAll('.', '/'),
    command: project.command, shared: String(shared), embedded: String(!shared),
    description: (shared ? '共享' : '内嵌') + (project.ioc ? '，带 IoC' : '，无 IoC'),
  }
  const flags: Record<string, boolean> = {ioc: project.ioc, plain: !project.ioc, shared, embedded: !shared}
  function render(text: string) {
    return text
      .replace(/^\{\{#(\w+)\}\}\n([\s\S]*?)^\{\{\/\1\}\}\n/gm,
        (_, key, content) => flags[key] ? content : '')
      .replace(/\{\{(\w+)\}\}/g, (_, key) => {
        if (!Object.hasOwn(fields, key)) throw new Error('模板变量缺失 ' + key)
        return fields[key]
      })
  }
  const files: Record<string, string | Uint8Array> = {}
  for (const [path, source] of Object.entries(templates)) {
    const dest = path.replace('_package_', fields.packagePath).replace(/\.tmpl$/, '')
    if (path.endsWith('.jar')) {
      files[dest] = Uint8Array.from(atob(source), char => char.charCodeAt(0))
    } else {
      files[dest] = path.endsWith('.tmpl') ? render(source) : source
    }
  }
  return files
}

export function createZip(project: Project): Uint8Array {
  const entries: Zippable = {}
  for (const [file, content] of Object.entries(filesFor(project))) {
    const data = typeof content === 'string' ? strToU8(content) : content
    // Unix 解压时保留 Wrapper 执行位。使用本地时间固定 ZIP 的日期字段。
    entries[project.name + '/' + file] = [data, {
      os: 3, attrs: (file === 'gradlew' ? 0o100755 : 0o100644) << 16, mtime: new Date(2000, 0, 1),
    }]
  }
  return zipSync(entries, {level: 6})
}
