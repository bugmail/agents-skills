export const meta = {
  name: 'implementation-harness',
  description: '작업 묶음을 구현 → 리뷰·검증 → 지적 확인 → 수정으로 돌리고, 끝에 전체 판정과 전체 리뷰를 한다',
  phases: [{ title: 'Implement' }, { title: 'Review' }, { title: 'Verify' }, { title: 'Fix' }, { title: 'Finish' }],
}

// ===========================================================================
// 프로젝트마다 바꾸는 곳은 PROJECT 와 PACKAGES 뿐이다
// ===========================================================================
const PROJECT = {
  repository: 'D:/path/to/repository',
  // 모든 안내문의 머리에 들어간다. 목표, 기준 문서, 금지 사항, 실행 규칙과 그 이유를 짧게 쓴다.
  context: '## 프로젝트\n- 목표·기준 문서·지켜야 할 규칙을 여기에 쓴다.',
  // 합격은 이 명령의 종료 코드로 정한다. 묶음마다 산출물 폴더를 다르게 준다(동시에 빌드해도 부딪히지 않게).
  verifyCommand: (pkg, role) => `powershell -NoProfile -File harness/verify.ps1 -Target ${pkg.id} -ArtifactsPath .artifacts/${pkg.id}-${role}`,
  // 전체 판정. 묶음 판정이나 사람이 손으로 돌리는 판정과 다른 전용 폴더에 쓴다(다른 결과로 덮이지 않게).
  fullVerifyCommand: 'powershell -NoProfile -File harness/verify.ps1 -ArtifactsPath .artifacts/stage-gate',
  // 무엇이 바뀌었는지 보는 명령. 실행 전에 주 세션이 snapshot start 를 찍고, 묶음 기준선은 구현 에이전트가 시작할 때 찍는다.
  changesCommand: (action, name) => `node harness/changes.mjs ${action} ${name}`,
  // 리뷰·수정 에이전트가 고치면 안 되는 곳(판정 스크립트, 하네스, 승인된 설계).
  protectedPaths: ['harness/'],
  completionCriteria: ['전체 판정 명령의 종료 코드가 0 이다'],
  fullReviewLenses: {
    design: '설계 일치: 승인된 설계·계약과 코드가 다른 곳',
    integration: '묶음 사이 일관성: 같은 개념을 다르게 만든 곳, 서로 어긋난 가정, 남의 폴더를 고친 곳',
    correctness: '묶음 경계를 넘는 흐름: 잃는 데이터, 두 번 처리, 교착, 조용히 묻히는 실패',
    tests: '시험 품질: 동작을 망가뜨려도 통과하는 시험, 실제 시간·순서에 기대는 시험',
  },
}

// 이 PC 에 환경이 없어 못 돌릴 수 있는 조건만 앞에 「(선택)」을 붙인다. 그 조건의 미검증은 막지 않고 결과에 남긴다.
// needs 에는 정말 그 결과가 있어야 시작할 수 있는 묶음만 쓴다. 사슬이 길수록 느려진다.
const PACKAGES = [
  { id: 'A', goal: '공용 계약', tasks: ['…'], paths: ['src/contracts/'], needs: [], acceptance: ['…'], lenses: ['correctness'] },
  { id: 'B', goal: '기능 하나', tasks: ['…'], paths: ['src/b/'], needs: ['A'], acceptance: ['…'], lenses: ['correctness', 'concurrency'] },
  { id: 'C', goal: '기능 둘', tasks: ['…'], paths: ['src/c/'], needs: ['A'], acceptance: ['…'], lenses: ['correctness', 'security'] },
]

const LENSES = {
  correctness: '정확성: 완료 조건을 못 지키거나 틀린 결과가 나오는 입력, 반쯤 바뀐 채 남는 오류 경로, 동작을 확인하지 못하는 시험',
  concurrency: '동시성: 잃는 갱신, 이중 처리, 교착, 중복·순서 바뀜에 기대는 곳, 중간에 죽었을 때 남는 상태',
  security: '보안: 인증 없이 닿는 경로, 남의 식별자를 받는 곳, 크기 제한 없는 입력, 로그에 남는 비밀',
  usability: '계약의 쓰임새: 쓰는 쪽에서 우회해야 하는 것, 특정 구현에만 맞는 계약',
}

// ===========================================================================
// 여기부터는 공통이다
// ===========================================================================
// 잘못 준 인자를 무시하면 끝난 묶음을 다시 구현해 덮어쓴다. 모르는 것은 멈춘다.
const options = typeof args === 'string' ? JSON.parse(args) : args || {}
const KNOWN = ['model', 'fullReviewModel', 'donePackages', 'priorFullReview', 'codexReviews', 'maxFixRounds', 'maxFinalFixRounds', 'effortByRole', 'allowSerial']
const unknownOptions = Object.keys(options).filter(key => !KNOWN.includes(key))
if (Array.isArray(options) || unknownOptions.length) throw new Error(`모르는 인자: ${unknownOptions.join(', ')}. 쓸 수 있는 인자: ${KNOWN.join(', ')}`)
const MODEL = options.model || 'opus'
const FULL_REVIEW_MODEL = options.fullReviewModel || 'fable'
const DONE = options.donePackages || []
const PRIOR = options.priorFullReview || null
// 첫 리뷰의 절반과 수정 뒤 확인을 Codex 가 맡는다. Codex 가 없는 PC 에서는 codexReviews: false 를 준다.
const USE_CODEX = options.codexReviews !== false
const FIX_LIMIT = Number.isInteger(options.maxFixRounds) ? options.maxFixRounds : 1
const FINAL_FIX_LIMIT = Number.isInteger(options.maxFinalFixRounds) ? options.maxFinalFixRounds : 2
const EFFORT = { implement: 'medium', fix: 'medium', review: 'medium', triage: 'medium', verify: 'medium', gate: 'low', relay: 'low', fullreview: 'high', ...(options.effortByRole || {}) }
if (Object.keys(EFFORT).length !== 8) throw new Error('effortByRole 에 모르는 역할이 있다. 쓸 수 있는 역할: implement, fix, review, triage, verify, gate, relay, fullreview')

// ---- 시작 전 점검: 느리거나 부딪힐 계획은 에이전트를 띄우기 전에 멈춘다 ----
const byId = Object.fromEntries(PACKAGES.map(pkg => [pkg.id, pkg]))
function planProblems() {
  const problems = []
  if (PROJECT.repository.includes('path/to')) problems.push('PROJECT.repository 를 채우지 않았다')
  if (!PROJECT.completionCriteria.length || !Object.keys(PROJECT.fullReviewLenses).length) problems.push('PROJECT 의 completionCriteria 나 fullReviewLenses 가 비었다')
  if (!PACKAGES.length) problems.push('묶음이 없다')
  if (Object.keys(byId).length !== PACKAGES.length) problems.push('묶음 id 가 겹친다')
  for (const pkg of PACKAGES) {
    if (!/^[A-Za-z0-9]+$/.test(pkg.id)) problems.push(`${pkg.id}: id 는 영문자와 숫자만 쓴다`)
    for (const key of ['goal', 'tasks', 'paths', 'acceptance', 'lenses']) if (!pkg[key] || !pkg[key].length) problems.push(`${pkg.id}: ${key} 가 비었다`)
    if ([...(pkg.tasks || []), ...(pkg.acceptance || [])].includes('…')) problems.push(`${pkg.id}: 견본의 「…」 를 채우지 않았다`)
    for (const path of pkg.paths || []) if (/^([A-Za-z]:|[\\/])|[*?]|(^|[\\/])\.\.?([\\/]|$)/.test(path)) problems.push(`${pkg.id}: paths 는 저장소 기준 상대 경로로 쓴다(절대 경로·「.」·「..」·와일드카드 없이): ${path}`)
    if (!Array.isArray(pkg.needs)) problems.push(`${pkg.id}: needs 가 목록이 아니다`)
    else for (const need of pkg.needs) if (!byId[need]) problems.push(`${pkg.id}: 없는 묶음 ${need} 를 기다린다`)
    for (const lens of pkg.lenses || []) if (!LENSES[lens]) problems.push(`${pkg.id}: 모르는 관점 ${lens}`)
  }
  for (const id of DONE) if (!byId[id]) problems.push(`donePackages: 없는 묶음 ${id}`)
    else for (const need of byId[id].needs) if (!DONE.includes(need)) problems.push(`donePackages: ${id} 앞의 ${need} 가 빠졌다`)
  if (PRIOR && !(Array.isArray(PRIOR.findings) && Array.isArray(PRIOR.files) && PRIOR.findings.length + PRIOR.files.length)) problems.push('priorFullReview 에는 findings 와 files 목록이 있어야 하고 둘 다 비면 안 된다')
  if (PRIOR && PACKAGES.some(pkg => !DONE.includes(pkg.id))) problems.push('priorFullReview 는 모든 묶음이 donePackages 에 있을 때만 준다. 새로 구현하는 묶음은 전체 리뷰를 처음부터 받아야 한다')
  return problems
}
// 그 묶음이 기다리는 모든 앞 묶음. 순환이면 오류를 낸다.
function ancestorsOf(id, trail = []) {
  if (trail.includes(id)) throw new Error(`묶음이 서로를 기다린다: ${[...trail, id].join(' → ')}`)
  return new Set(byId[id].needs.flatMap(need => [need, ...ancestorsOf(need, [...trail, id])]))
}
const problemsAtStart = planProblems()
if (problemsAtStart.length) throw new Error(`계획을 고쳐야 한다: ${problemsAtStart.join('; ')}`)
const ancestors = Object.fromEntries(PACKAGES.map(pkg => [pkg.id, ancestorsOf(pkg.id)]))
const normalized = path => path.replace(/\\/g, '/').replace(/^\.\//, '').replace(/\/*$/, '/').toLowerCase()
for (const [index, left] of PACKAGES.entries()) for (const right of PACKAGES.slice(index + 1)) {
  if (ancestors[left.id].has(right.id) || ancestors[right.id].has(left.id)) continue
  const shared = left.paths.filter(path => right.paths.some(other => normalized(path).startsWith(normalized(other)) || normalized(other).startsWith(normalized(path))))
  if (shared.length) throw new Error(`동시에 도는 ${left.id} 와 ${right.id} 가 같은 곳을 고친다: ${shared.join(', ')}`)
}
const remaining = PACKAGES.filter(pkg => !DONE.includes(pkg.id))
const chainLength = id => 1 + Math.max(0, ...byId[id].needs.filter(need => !DONE.includes(need)).map(chainLength))
const longestChain = Math.max(0, ...remaining.map(pkg => chainLength(pkg.id)))
if (!DONE.length && remaining.length / longestChain < 1.5 && options.allowSerial !== true) {
  throw new Error(`묶음 ${remaining.length}개가 ${longestChain}단계로 이어져 거의 차례로 돈다. 한 세션이 직접 하는 편이 빠르다. 묶음을 다시 나누거나, 그래도 돌리려면 allowSerial: true 를 준다`)
}

// ---- 에이전트 호출 ----
const text = (...parts) => parts.flat(Infinity).filter(part => part !== null && part !== undefined).join('\n')
const bullets = items => items.map(item => `- ${item}`)
const unique = items => [...new Set(items.filter(Boolean))]
// 막힘은 어느 칸에 적혀 있어도 막는다.
const findingsOf = item => item.findings.concat((item.laterFindings || []).filter(finding => finding.severity === '막힘'))
const laterOf = item => (item.laterFindings || []).filter(finding => finding.severity !== '막힘')
const isBlocking = finding => finding.severity === '막힘' || finding.severity === '중요'
const describe = (finding, index) => `${index + 1}. [${finding.severity}] ${finding.file}${finding.line ? ':' + finding.line : ''} — ${finding.title}\n   ${finding.detail || ''}`
// 이름표에는 실행마다 달라지는 값(전체 순번 등)을 넣지 않는다. 이어 돌리기가 이름표와 안내문이 같은지로 캐시를 찾는다.
async function call(role, label, prompt, schema, usable = () => true, model = MODEL) {
  const phase = { implement: 'Implement', fix: 'Fix', review: 'Review', triage: 'Review', relay: 'Review', verify: 'Verify' }[role] || 'Finish'
  for (const suffix of ['', ':retry']) {
    // 예산 초과 같은 예외도 「결과 없음」으로 다룬다. 던지게 두면 그때까지의 결과를 모두 잃는다.
    const result = await agent(prompt, { label: label + suffix, phase, schema, model, effort: EFFORT[role], agentType: 'general-purpose' }).catch(error => { log(`${label}${suffix}: ${error.message}`); return null })
    if (result && usable(result)) return result
    // 쓰기 에이전트는 반쯤 고친 채 죽었을 수 있어 자동으로 다시 돌리지 않는다.
    // Codex 중계가 실패하면 다시 돌리지 않고 바로 Claude 가 같은 리뷰를 한다.
    if (role === 'implement' || role === 'fix' || role === 'relay') return null
  }
  return null
}

// ---- 결과 형식 ----
const strings = { type: 'array', items: { type: 'string' } }
const FINDINGS = { type: 'array', items: { type: 'object', properties: { severity: { type: 'string', enum: ['막힘', '중요', '보통', '사소'] }, file: { type: 'string' }, line: { type: 'number' }, title: { type: 'string' }, detail: { type: 'string', description: '틀린 결과가 나오는 구체적인 입력이나 상황' } }, required: ['severity', 'file', 'title', 'detail'] } }
const WORK_SCHEMA = { type: 'object', properties: { summary: { type: 'string' }, files: strings, unresolved: { ...strings, description: '고치지 못한 지적, 못 한 것, 설계와 다르게 한 것, 확인하지 못한 것' }, harnessProblems: { ...strings, description: '안내문·도구·권한·환경 때문에 막히거나 시간을 버린 것' } }, required: ['summary', 'files', 'unresolved'] }
const REVIEW_SCHEMA = { type: 'object', properties: { findings: FINDINGS, laterFindings: { ...FINDINGS, description: '수정 뒤 확인에서만: 이번 수정과 상관없는 결함' }, filesRead: { type: 'number' }, codexExitCode: { type: 'number' } }, required: ['findings', 'filesRead'] }
const TRIAGE_SCHEMA = { type: 'object', properties: { verdicts: { type: 'array', items: { type: 'object', properties: { number: { type: 'number' }, refuted: { type: 'boolean' }, severity: { type: 'string', enum: ['막힘', '중요', '보통', '사소'] }, evidence: { type: 'string', description: '파일:줄과 이유' } }, required: ['number', 'refuted', 'severity', 'evidence'] } } }, required: ['verdicts'] }
const VERDICT_SCHEMA = { type: 'object', properties: { exitCode: { type: 'number' }, failedChecks: strings, testsRun: { type: 'number' }, criteria: { type: 'array', items: { type: 'object', properties: { number: { type: 'number' }, result: { type: 'string', enum: ['통과', '실패', '미검증'] }, evidence: { type: 'string' } }, required: ['number', 'result', 'evidence'] } }, outOfScopeFiles: { ...strings, description: '맡은 폴더 밖에서 이 작업이 바꾼 파일. 없으면 빈 배열' }, outputTail: { type: 'string' } }, required: ['exitCode', 'failedChecks', 'testsRun', 'criteria', 'outOfScopeFiles'] }

// ---- 안내문 ----
const SEVERITY = '- 심각도: 막힘(완료 조건을 못 지키거나 데이터가 깨진다), 중요(특정 상황에서 틀린 결과가 난다, 설계 위반, 동작을 확인 못 하는 시험), 보통(유지보수), 사소(이름·형식).'
const brief = pkg => text(`## 작업 묶음 ${pkg.id} — ${pkg.goal}`, bullets(pkg.tasks), '- 고쳐도 되는 곳: ' + pkg.paths.join(', '), '- 고치면 안 되는 곳: ' + PROJECT.protectedPaths.join(', '), '- 다른 묶음이 동시에 자기 폴더를 고치고 있다. 그 때문에 생긴 빌드 실패는 고치지 말고 잠시 뒤 다시 돌려 본다.', '### 완료 조건', pkg.acceptance.map((item, index) => `${index + 1}. ${item}`))
const head = role => text(role, `저장소: ${PROJECT.repository} (모든 명령은 여기서 실행한다). 다른 에이전트를 띄우지 않는다.`, '', PROJECT.context, '')
const READ_ONLY = '파일은 고치지 않는다.'

const implementPrompt = pkg => text(head('너는 구현 에이전트다. 작업 묶음 하나를 구현하고 시험을 쓴다.'), brief(pkg), '', '## 일하는 법',
  `- 파일을 고치기 전에 기준선을 찍는다: ${PROJECT.changesCommand('snapshot', pkg.id)}`,
  '- 완료 조건마다 그것을 확인하는 시험을 둔다. 판정을 통과시키려고 시험을 지우거나 약하게 만들지 않는다.',
  '- 아래 판정 명령의 종료 코드가 0 이 되면 끝낸다. 따로 자기 검토를 되풀이하지 않는다. 리뷰와 검증은 다른 에이전트가 한다.', '```', PROJECT.verifyCommand(pkg, 'work'), '```',
  '- 다른 묶음의 계약이 모자라면 고치지 말고 unresolved 에 적는다. 시간을 버리게 한 환경 문제는 harnessProblems 에 적는다.')

const reviewPrompt = (pkg, files, lens) => text(head(`너는 코드 리뷰 에이전트다. ${READ_ONLY} 빌드와 시험은 검증 에이전트가 따로 돌린다.`), brief(pkg), '', '## 바뀐 파일', bullets(files), '', `## 관점 — ${LENSES[lens]}`, SEVERITY,
  '- 지적마다 파일:줄과 틀린 결과가 나오는 구체적인 상황을 적는다. 문제가 없으면 비운다.')

const recheckPrompt = (title, findings, files) => text(head(`너는 수정 확인 에이전트다. ${READ_ONLY}`), title, '', '## 고친 파일', bullets(files), '', '## 앞서 나온 막힘·중요 지적', findings.length ? findings.map(describe) : '- 없음(판정이나 완료 조건 때문에 고쳤다)', '',
  '## 할 일', '1. 지적마다 지금 코드에서 풀렸는지 본다. 안 풀렸으면 findings 에 다시 적는다.', '2. 이번 수정이 새로 만든 막힘·중요 결함을 findings 에 적는다.',
  '3. 수정과 상관없는 새 결함은 막힘이면 findings 에, 그 밖은 laterFindings 에 적는다. 처음부터 다시 리뷰하지 않는다.', SEVERITY)

const triagePrompt = (pkg, findings) => text(head(`너는 지적 확인 에이전트다. 리뷰 지적이 사실인지 지금 코드로 확인한다. ${READ_ONLY}`), brief(pkg), '', '## 확인할 지적', findings.map(describe), '', '## 할 일',
  '- 지적마다 코드와 호출 경로를 읽고 반박해 본다. 틀렸음을 파일:줄로 보일 수 있을 때만 refuted 를 true 로 한다. 확실하지 않거나, 드물거나, 고치기 어렵다는 것은 반박이 아니다.',
  '- 맞는 지적이면 심각도를 다시 매기고, 낮출 때도 근거에 파일:줄을 적는다. 새 지적은 더하지 않는다.', SEVERITY, `- ${findings.length}개 모두를 번호와 함께 판정한다.`)

const verifyPrompt = pkg => text(head(`너는 검증 에이전트다. 구현자의 말은 주어지지 않는다. ${READ_ONLY}`), brief(pkg), '', '## 할 일', '1. 판정 명령을 직접 돌리고 종료 코드·실패한 검사·돌아간 시험 수를 그대로 옮긴다.', '```', PROJECT.verifyCommand(pkg, 'verify'), '```',
  `2. 완료 조건 ${pkg.acceptance.length}개를 번호마다 판정한다. 확인하는 시험이 없으면 실패, 환경이 없어 못 돌렸으면 미검증이다.`, `3. ${PROJECT.changesCommand('diff', pkg.id)} 의 출력에서 이 묶음이 맡은 폴더 밖의 파일을 outOfScopeFiles 에 적는다. 명령이 실패하면 「기준선 없음」이라고 적는다. 동시에 돌 수 있는 다른 묶음의 폴더만 뺀다:`,
  bullets(PACKAGES.filter(other => other.id !== pkg.id && !ancestors[pkg.id].has(other.id)).map(other => `${other.id}: ${other.paths.join(', ')}`)))

const fixPrompt = (title, findings, failures, command) => text(head('너는 수정 에이전트다. 아래 문제만 고친다.'), title, '', '## 고칠 지적', findings.length ? findings.map(describe) : '- 없음', '', '## 실패한 판정·조건', failures.length ? bullets(failures) : '- 없음', '', '## 일하는 법',
  '- 원인을 고치고, 고친 줄을 되돌리면 실패하는 시험을 더한다. 범위를 넓혀 다시 쓰지 않는다. 시험을 약하게 만들지 않는다.', '- 고치면 안 되는 곳: ' + PROJECT.protectedPaths.join(', '), '- 판정 명령의 종료 코드가 0 이 되면 끝낸다.', '```', command, '```')

const codexPrompt = review => text('너는 Codex CLI 로 리뷰를 돌리고 결과만 옮기는 중계 에이전트다. 스스로 리뷰하거나 지적을 바꾸지 않는다.', `1. 아래 표시 사이의 글을 그대로 <파일>.md 에 쓴다. <파일> 은 ${PROJECT.repository}/.artifacts/codex/<임의 이름> 이고, 폴더가 없으면 만든다.`,
  `2. Bash 로 돌린다(오래 걸리니 백그라운드로 띄우고 끝남 알림을 기다린다): \`timeout 900 codex exec --ignore-user-config -c 'approval_policy="never"' -c 'model_reasoning_effort="medium"' -c 'windows.sandbox="elevated"' -s read-only -C "${PROJECT.repository}" --skip-git-repo-check --ephemeral -o "<파일>.result.md" - < "<파일>.md" > "<파일>.log" 2>&1\``,
  '3. 결과 JSON 을 그대로 돌려준다. codexExitCode 는 종료 코드다. 로그에 blocked by policy 나 approval request failed 가 있으면 종료 코드가 0 이어도 1 로 적는다.', '<<<시작>>>', review, `마지막 답은 이 스키마의 JSON 하나다: ${JSON.stringify(REVIEW_SCHEMA)}`, '<<<끝>>>')

// ---- 묶음 하나 ----
const coversAll = (verdict, count) => Array.from({ length: count }, (_, index) => index + 1).every(number => verdict.criteria.filter(item => item.number === number).length === 1)
// 실패한 판정은 조건을 덜 채웠어도 그대로 받는다. 다시 돌려 통과하면 가끔 실패하는 시험이 숨는다.
const usableVerdict = count => item => item.exitCode !== 0 || item.failedChecks.length > 0 || coversAll(item, count)
const isOptionalGap = (item, criteria) => item.result === '미검증' && criteria[item.number - 1].startsWith('(선택)')
function judge(verdict, criteria) {
  const judged = verdict.criteria.filter(item => criteria[item.number - 1])
  const failures = [verdict.exitCode === 0 ? null : `판정 명령의 종료 코드 ${verdict.exitCode}`, verdict.testsRun > 0 ? null : '시험이 하나도 돌지 않았다', ...verdict.failedChecks.map(item => `실패한 검사: ${item}`),
    coversAll(verdict, criteria.length) ? null : '완료 조건을 다 판정하지 않았다',
    ...judged.filter(item => item.result !== '통과' && !isOptionalGap(item, criteria)).map(item => `완료 조건 ${item.number} ${item.result}: ${criteria[item.number - 1]} — ${item.evidence}`), ...verdict.outOfScopeFiles.map(item => `맡은 폴더 밖 변경: ${item}`)].filter(Boolean)
  return { failures, unverified: judged.filter(item => isOptionalGap(item, criteria)).map(item => `${criteria[item.number - 1]} — ${item.evidence}`) }
}

async function review(label, prompt, codex) {
  if (codex) {
    const result = await call('relay', `${label}@codex`, codexPrompt(prompt), REVIEW_SCHEMA, item => item.codexExitCode === 0 && item.filesRead > 0)
    if (result) return result
  }
  return call('review', label, prompt, REVIEW_SCHEMA, item => item.filesRead > 0)
}

// 거르기만 한다. 판정이 없거나 근거에 파일:줄이 없으면 지적을 그대로 둔다.
async function triage(pkg, round, findings) {
  const blocking = findings.filter(isBlocking)
  if (!blocking.length) return { kept: findings, changes: [] }
  const result = await call('triage', `triage:${pkg.id}#${round}`, triagePrompt(pkg, blocking), TRIAGE_SCHEMA)
  const changes = []
  const kept = findings.flatMap(finding => {
    const verdicts = result ? result.verdicts.filter(item => item.number === blocking.indexOf(finding) + 1) : []
    const verdict = verdicts.length === 1 && /\.\w+:\d+/.test(verdicts[0].evidence) ? verdicts[0] : null
    if (!isBlocking(finding) || !verdict || (!verdict.refuted && verdict.severity === finding.severity)) return [finding]
    changes.push({ ...finding, from: finding.severity, severity: verdict.severity, refuted: verdict.refuted, evidence: verdict.evidence })
    return verdict.refuted ? [] : [{ ...finding, severity: verdict.severity }]
  })
  return { kept, changes }
}

const emptyOutcome = (id, changes) => ({ id, status: '실패', files: [], fixRounds: 0, remaining: [], later: [], triageChanges: [], unresolved: [], unverified: [], harnessProblems: [], ...changes })
async function runPackage(pkg) {
  const outcome = emptyOutcome(pkg.id)
  const record = work => { outcome.files = unique(outcome.files.concat(work.files)); outcome.unresolved.push(...work.unresolved); outcome.harnessProblems.push(...(work.harnessProblems || [])) }
  const work = await call('implement', `implement:${pkg.id}`, implementPrompt(pkg), WORK_SCHEMA)
  if (!work) return { ...outcome, remaining: ['구현 에이전트가 결과를 돌려주지 않았다'] }
  record(work)
  let unreviewed = pkg.lenses
  let unconfirmed = null // 고쳤지만 아직 확인받지 못한 지적
  let fixedFiles = []
  let failures = null // null 이면 판정을 돌려야 한다
  let askedAgain = false
  for (let round = 0; ; round++) {
    const jobs = unreviewed.map(lens => ({ lens, codex: USE_CODEX && (PACKAGES.indexOf(pkg) + pkg.lenses.indexOf(lens)) % 2 === 1, prompt: reviewPrompt(pkg, outcome.files, lens) }))
    if (unconfirmed) jobs.unshift({ lens: 'recheck', codex: USE_CODEX, prompt: recheckPrompt(brief(pkg), unconfirmed, fixedFiles) })
    const results = await parallel([...jobs.map(job => () => review(`review:${pkg.id}:${job.lens}#${round}`, job.prompt, job.codex)),
      ...(failures ? [] : [() => call('verify', `verify:${pkg.id}#${round}`, verifyPrompt(pkg), VERDICT_SCHEMA, usableVerdict(pkg.acceptance.length))])])
    const reviews = results.slice(0, jobs.length)
    const missing = jobs.filter((job, index) => !reviews[index]).map(job => job.lens)
    unreviewed = missing.filter(lens => lens !== 'recheck')
    if (!missing.includes('recheck')) unconfirmed = null
    if (!failures && results[jobs.length]) { const verdict = judge(results[jobs.length], pkg.acceptance); failures = verdict.failures; outcome.unverified = verdict.unverified }
    const { kept, changes } = await triage(pkg, round, reviews.filter(Boolean).flatMap(findingsOf))
    outcome.triageChanges.push(...changes)
    outcome.later.push(...reviews.filter(Boolean).flatMap(laterOf), ...kept.filter(item => !isBlocking(item)))
    const blocking = kept.filter(isBlocking)
    outcome.remaining = [...blocking, ...(failures || ['검증 에이전트가 결과를 돌려주지 않았다']), ...missing.map(lens => `리뷰 결과 없음: ${lens}`), ...(unconfirmed || []).map(item => ({ ...item, title: `확인받지 못함: ${item.title}` }))]
    if (!outcome.remaining.length) { outcome.status = '통과'; break }
    if (!blocking.length && !(failures && failures.length)) {
      // 고칠 것은 없고 결과만 빠졌다. 수정 횟수를 쓰지 않고 빠진 것만 한 번 더 부른다.
      if (askedAgain) break
      askedAgain = true
      continue
    }
    if (outcome.fixRounds >= FIX_LIMIT) break
    const toFix = [...(unconfirmed || []), ...blocking]
    const fix = await call('fix', `fix:${pkg.id}#${outcome.fixRounds + 1}`, fixPrompt(brief(pkg), toFix, failures || [], PROJECT.verifyCommand(pkg, 'work')), WORK_SCHEMA)
    if (!fix) { outcome.remaining.push('수정 에이전트가 결과를 돌려주지 않았다'); break }
    outcome.fixRounds++
    record(fix)
    fixedFiles = unique(fixedFiles.concat(fix.files))
    unconfirmed = toFix
    failures = null
  }
  log(`${pkg.id}: ${outcome.status} (수정 ${outcome.fixRounds}회, 남은 문제 ${outcome.remaining.length}건, 반박·낮춤 ${outcome.triageChanges.length}건, 나중에 볼 것 ${outcome.later.length}건)`)
  return outcome
}

// ---- 묶음 전체: 물결로 묶지 않고, 기다리는 묶음이 끝나는 대로 시작한다 ----
const running = {}
function start(id) {
  if (!running[id]) running[id] = (async () => {
    if (DONE.includes(id)) return emptyOutcome(id, { status: '앞 실행 통과', files: byId[id].paths })
    const needs = await Promise.all(byId[id].needs.map(start))
    const failed = needs.filter(item => !item.status.includes('통과')).map(item => item.id)
    if (failed.length) return emptyOutcome(id, { status: '건너뜀', remaining: [`앞 묶음이 통과하지 못했다: ${failed.join(', ')}`] })
    return runPackage(byId[id])
  })().catch(error => emptyOutcome(id, { remaining: [`하네스 오류: ${error.message}`] }))
  return running[id]
}
const packages = await Promise.all(PACKAGES.map(pkg => start(pkg.id)))
const harnessProblems = unique(packages.flatMap(item => item.harnessProblems))
if (packages.some(item => !item.status.includes('통과'))) {
  return { status: '중단', reason: '통과하지 못한 묶음이 있다. 고친 뒤 끝난 묶음을 donePackages 로 주고 새로 실행한다', donePackages: packages.filter(item => item.status.includes('통과')).map(item => item.id), packages, harnessProblems }
}

// ---- 마무리: 전체 판정 → 전체 리뷰 → 수정 → 확인. 전체 판정은 코드가 바뀌었을 때만 다시 돌린다 ----
const FINISH = '## 범위\n모든 작업 묶음이 끝난 저장소 전체'
let finalUnverified = []
async function gate(number) {
  const verdict = await call('gate', `gate#${number}`, text(head(`너는 전체 판정 에이전트다. ${READ_ONLY}`), '1. 아래 명령을 돌리고 종료 코드·실패한 검사·돌아간 시험 수·출력 끝부분을 그대로 옮긴다.', '```', PROJECT.fullVerifyCommand, '```', '2. 완료 조건을 번호마다 판정한다.', PROJECT.completionCriteria.map((item, index) => `${index + 1}. ${item}`), `3. ${PROJECT.changesCommand('diff', 'start')} 의 출력에서 고치면 안 되는 곳(${PROJECT.protectedPaths.join(', ')})의 파일만 outOfScopeFiles 에 적는다. 명령이 실패하면 「기준선 없음」이라고 적는다.`), VERDICT_SCHEMA, usableVerdict(PROJECT.completionCriteria.length))
  if (!verdict) return null
  const { failures, unverified } = judge(verdict, PROJECT.completionCriteria)
  finalUnverified = unverified
  return failures
}
const later = packages.flatMap(item => item.later)
let gates = 0
let fixes = 0
let failures = await gate(gates)
let pending = PRIOR
let remainingFindings = []
let fullReviewDone = Boolean(PRIOR)
let reviewed = false
const unresolved = []
while (true) {
  // 판정 에이전트가 두 번 다 죽었으면 고칠 근거가 없다.
  if (!failures) { failures = ['전체 판정 결과 없음']; break }
  if (!failures.length && !reviewed) {
    const jobs = pending ? [['recheck', recheckPrompt(FINISH, pending.findings, pending.files)]]
      : Object.entries(PROJECT.fullReviewLenses).map(([lens, what]) => [lens, text(head(`너는 전체 리뷰 에이전트다. 묶음 리뷰가 놓친 것을 찾는다. ${READ_ONLY}`), FINISH, '## 바뀐 파일', bullets(unique(packages.flatMap(item => item.files))), `## 관점 — ${what}`, SEVERITY, '- 지적마다 파일:줄과 틀린 결과가 나오는 구체적인 상황을 적는다. 문제가 없으면 비운다.')])
    const reviews = await parallel(jobs.map(([lens, prompt]) => () => call('fullreview', `fullreview:${lens}#${fixes}`, prompt, REVIEW_SCHEMA, item => item.filesRead > 0, FULL_REVIEW_MODEL)))
    later.push(...reviews.filter(Boolean).flatMap(item => [...laterOf(item), ...item.findings.filter(finding => !isBlocking(finding))]))
    remainingFindings = reviews.filter(Boolean).flatMap(item => findingsOf(item).filter(isBlocking))
    const missing = jobs.filter((job, index) => !reviews[index]).map(([lens]) => lens)
    if (missing.length) { failures = [`전체 리뷰 결과 없음: ${missing.join(', ')}`]; break }
    fullReviewDone = true
    reviewed = true
  }
  if ((!failures.length && !remainingFindings.length) || fixes >= FINAL_FIX_LIMIT) break
  fixes++
  const fix = await call('fix', `fix:final#${fixes}`, fixPrompt(FINISH, reviewed || !pending ? remainingFindings : pending.findings, failures, PROJECT.fullVerifyCommand), WORK_SCHEMA)
  if (!fix) { failures = ['마무리 수정 에이전트가 결과를 돌려주지 않았다']; break }
  if (fullReviewDone) pending = { findings: reviewed ? remainingFindings : pending ? pending.findings : [], files: unique((pending ? pending.files : []).concat(fix.files)) }
  harnessProblems.push(...(fix.harnessProblems || []))
  unresolved.push(...fix.unresolved)
  // 전체 리뷰를 아직 안 했으면 pending 이 비어 있어 네 관점이 처음부터 본다.
  reviewed = false
  failures = await gate(++gates)
}
const status = !failures.length && !remainingFindings.length && reviewed ? '통과' : '통과하지 못함'
log(`마무리: ${status} (수정 ${fixes}회, 전체 판정 ${gates + 1}회, 나중에 볼 것 ${later.length}건)`)
return {
  status, failures, remainingFindings, later, unresolved, unverified: finalUnverified, packages, harnessProblems,
  // 통과하지 못했으면 고친 뒤 이 값에 고친 파일을 더해 priorFullReview 로 준다. 네 관점을 다시 돌리지 않는다.
  priorFullReview: status === '통과' || !fullReviewDone ? null : { findings: reviewed || !pending ? remainingFindings : pending.findings, files: pending ? pending.files : [] },
}
