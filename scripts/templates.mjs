// 将同一套模板嵌入发布包，页面无需在运行时请求 GitHub。
import {readFile, readdir, writeFile} from 'node:fs/promises'

const files = {}
for (const name of (await readdir('templates', {recursive: true, withFileTypes: true})).filter(e => e.isFile())) {
  const path = (name.parentPath + '/' + name.name).replaceAll('\\', '/').slice('templates/'.length)
  const data = await readFile('templates/' + path)
  // ZIP 中 Windows 启动脚本统一用 CRLF，其余文本用 LF，避免检出设置影响生成结果。
  if (path.endsWith('.jar')) files[path] = data.toString('base64')
  else files[path] = data.toString('utf8').replace(/\r?\n/g, path.endsWith('.bat') ? '\r\n' : '\n')
}
const sorted = Object.fromEntries(Object.keys(files).sort().map(path => [path, files[path]]))
await writeFile('src/templates.generated.ts', 'export const templates: Record<string, string> = ' + JSON.stringify(sorted, null, 2) + '\n')
