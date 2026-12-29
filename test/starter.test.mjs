import assert from 'node:assert/strict'
import {test} from 'node:test'
import {unzipSync, strFromU8} from 'fflate'
import {createZip, filesFor, preset, presets, validate} from '../dist/index.js'

for (const id of presets) {
  test(id + ' 可独立解压并包含生成的主程序、命令、服务和单测', () => {
    const config = preset(id)
    const files = filesFor(config)
    const bytes = createZip(config)
    assert.deepEqual(bytes, createZip(config))
    const archive = unzipSync(bytes)
    const dir = config.name + '/'
    const packagePath = config.packageName.replaceAll('.', '/')
    const src = 'src/main/kotlin/' + packagePath + '/'
    for (const path of ['gradlew', 'gradlew.bat', 'gradle/wrapper/gradle-wrapper.jar', 'settings.gradle.kts',
      'build.gradle.kts', 'gradle.properties', src+'Entry.kt', src+'GreetingCommand.kt', src+'GreetingService.kt',
      'src/test/kotlin/' + packagePath + '/GreetingServiceTest.kt']) {
      assert.ok(archive[dir + path]?.byteLength > 0, path)
    }
    assert.equal(Object.keys(archive).length, Object.keys(files).length)
    for (const [file, value] of Object.entries(files)) {
      assert.deepEqual(typeof value === 'string' ? strFromU8(archive[dir + file]) : archive[dir + file], value)
    }
  })
}
test('自定义包名与目录一致，中文作者可用', () => {
  const config = {...preset('shared-ioc'), name: 'SkyGarden', packageName: 'dev.example.garden',
    author: '示例开发组', version: '1.2.3-SNAPSHOT', command: 'garden'}
  assert.deepEqual(validate(config), {})
  const zip = unzipSync(createZip(config))
  assert.ok(zip['SkyGarden/src/main/kotlin/dev/example/garden/Entry.kt'])
  assert.equal(Object.keys(zip).every(p => p.startsWith('SkyGarden/')), true)
})
test('非法字段不能生成工程', () => {
  const invalid = {
    name: ['../other', 'My"Plugin', 'con', 'TabooLib', 'true', ''],
    packageName: ['com..abc', 'com.1test', 'java.test', 'kotlin.text', 'com.class', 'example.x/../../etc', 'top.wcpe.taboolib.ioc'],
    version: ['latest', '1.0', '1.2.3\nprop=value', '1.2.3/other'],
    author: ['A$token', 'a"b', ' ', 'x\ny', 'x\\y'],
    command: ['/go', 'UPPER', 'a b', '../a'],
    mode: ['fallback', ''], ioc: ['false', 1],
  }
  for (const [field, values] of Object.entries(invalid)) {
    for (const value of values) {
      const config = {...preset('shared'), [field]: value}
      assert.ok(validate(config)[field], field)
      assert.throws(() => createZip(config))
    }
  }
})
