// 계획만 검사한다. check에 적힌 명령은 실행하지 않는다.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

function schedule(plan) {
  assert(Array.isArray(plan) && plan.length, '작업 묶음이 없다')
  const ids = new Set()
  const paths = []
  for (const { id, needs, paths: owned, goal, check } of plan) {
    assert(typeof id === 'string' && /^[\w-]+$/.test(id) && !ids.has(id), '잘못되거나 중복된 id')
    ids.add(id)
    assert(Array.isArray(needs) && Array.isArray(owned) && owned.length, id + '의 needs 또는 paths 확인')
    assert([goal, check].every(value => typeof value === 'string' && value.trim()), id + '의 목표와 검증 명령 필요')
    for (const path of owned) {
      assert(typeof path === 'string' && !/[:\\]/.test(path) &&
        path.split('/').every(part => part.trim() && part !== '.' && part !== '..'), id + '의 상대 경로 확인')
      const prefix = path.toLowerCase() + '/'
      assert(!paths.some(other => other.startsWith(prefix) || prefix.startsWith(other)), '담당 경로 중복 ' + path)
      paths.push(prefix)
    }
  }
  const done = new Set()
  const groups = []
  while (done.size < plan.length) {
    const ready = plan.filter(item => !done.has(item.id) && item.needs.every(id => done.has(id)))
    assert(ready.length, '순환 의존 또는 미등록 선행 작업')
    groups.push(ready.map(item => item.id))
    for (const item of ready) done.add(item.id)
  }
  return groups
}

const [option, file] = process.argv.slice(2)
if (option === '--plan' && file) {
  console.log(JSON.stringify(schedule(JSON.parse(readFileSync(file, 'utf8').replace(/^\uFEFF/, '')))))
} else if (option === undefined) {
  const example = JSON.parse(readFileSync(new URL('./plan.json', import.meta.url), 'utf8'))
  assert.deepEqual(schedule(example), [['parser', 'help'], ['cli']])
  for (const invalid of [{ id: 'help' }, { needs: ['cli'] }, { needs: ['unknown'] },
    { paths: ['DOCS/sub'] }, { paths: ['../outside'] }, { check: '' }]) {
    assert.throws(() => schedule([{ ...example[0], ...invalid }, ...example.slice(1)]))
  }
  console.log('DRYRUN: PASS (7)')
} else {
  console.error('node dryrun.mjs [--plan <plan.json>]')
  process.exitCode = 1
}
