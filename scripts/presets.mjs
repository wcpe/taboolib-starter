import {writeFile} from 'node:fs/promises'
import {createZip, preset, presets} from '../dist/index.js'

for (const id of presets) {
  const options = preset(id)
  await writeFile('dist/' + id + '.zip', createZip(options))
  console.log('已生成', id, options.name)
}
