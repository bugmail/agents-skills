"""워크플로 한 번이 어디에 시간을 썼는지 본다: py -3 -I measure.py <워크플로 transcript 폴더>"""
import collections, json, os, re, statistics, sys
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')
folder = sys.argv[1]
moment = lambda text: datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp()
readRows = lambda path: [json.loads(line) for line in open(path, encoding='utf-8') if line.strip()]
journal = readRows(os.path.join(folder, 'journal.jsonl'))
spans, roles = [], collections.defaultdict(list)
for row in journal:
    path = os.path.join(folder, f"agent-{row.get('agentId')}.jsonl")
    if row['type'] != 'started' or not os.path.exists(path):
        continue
    times = [moment(item['timestamp']) for item in readRows(path) if item.get('timestamp')]
    if times:
        spans.append((min(times), max(times)))
        label = row['label'].split(' ')[-1]
        roles[re.split('[:#]', label)[0] + (' 재확인' if 'recheck' in label else '')].append(max(times) - min(times))
if not spans:
    sys.exit('시간을 잴 에이전트 기록이 없다')
events = sorted([(begin, 1) for begin, _ in spans] + [(end, -1) for _, end in spans])
running = busy = alone = 0
for (at, change), (following, _) in zip(events, events[1:]):
    running += change
    busy += (following - at) if running else 0
    alone += (following - at) if running == 1 else 0
total = sum(end - begin for begin, end in spans)
failed = sum(row['type'] == 'failed' for row in journal)
print(f'에이전트 {len(spans)}개(실패 {failed}), 걸린 시간 {busy / 60:.0f}분, 평균 동시 {total / max(busy, 1):.1f}개, 하나만 돈 시간 {alone / max(busy, 1):.0%}')
for role, seconds in sorted(roles.items(), key=lambda item: -sum(item[1])):
    print(f'  {role}: {len(seconds)}회, 중앙 {statistics.median(seconds) / 60:.0f}분, 가장 긴 {max(seconds) / 60:.0f}분, 합 {sum(seconds) / 60:.0f}분')
if alone / max(busy, 1) > 0.6:
    print('주의: 절반 넘게 에이전트 하나만 돌았다. 다음에는 묶음을 더 나란히 나누거나 한 세션이 직접 한다')
