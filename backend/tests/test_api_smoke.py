"""HTTP 层冒烟测试：路由、角色权限与偏尺停用/校正恢复的完整请求链路。

`python tests/test_api_smoke.py`，用 TestClient + 临时 SQLite + 内存假 Redis。
"""
import json
import os
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
_tmp.close()
os.environ.update(DATABASE_URL=f"sqlite:///{_tmp.name}",
                  REDIS_URL='redis://localhost:6379/0', JWT_SECRET='test-secret',
                  SEED_DEMO='true')

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from core import queueing
from domain.learning import calculate


class FakePipe:
    def __init__(self, broker):
        self.broker = broker

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def set(self, key, value, ex=None):
        self.broker.data[key] = value

    def rpush(self, key, value):
        self.broker.queue.append(value)

    def execute(self):
        return None

    def lrem(self, key, count, value):
        return None


class FakeBroker:
    def __init__(self):
        self.data = {}
        self.queue = []

    def pipeline(self):
        return FakePipe(self)

    def set(self, key, value, ex=None):
        self.data[key] = value

    def get(self, key):
        return self.data.get(key)

    def ping(self):
        return True

    def blmove(self, *args, **kwargs):
        return None

    def lrange(self, key, start, end):
        return []


queueing.broker = FakeBroker()

from core.app import app  # noqa: E402

client = TestClient(app)
passed = []


def check(name, condition, detail=''):
    assert condition, f'{name} 失败 {detail}'
    passed.append(name)


def login(role):
    resp = client.post('/auth/login', json={'email': f'{role}@demo.test', 'password': 'DemoC0de!2026'})
    check('login-' + role, resp.status_code == 200, resp.text)
    return {'Authorization': 'Bearer ' + resp.json()['token']}


def drain_compute():
    """模拟 worker：把排队任务用 BIRCH 算完写回。"""
    while queueing.broker.queue:
        item = json.loads(queueing.broker.queue.pop(0))
        status = {'owner': item['owner'], 'input': item['input'],
                  'status': 'ready', 'result': calculate(item['input'])}
        queueing.broker.set(f"compute:{item['token']}", json.dumps(status))


def main():
    operator = login('operator')
    reviewer = login('reviewer')
    viewer = login('viewer')

    with client as _:
        # 只读访客不能登记量具
        resp = client.post('/measures/register', headers=viewer,
                           json={'code': 'RULER-9', 'label': 'x'})
        check('viewer-denied', resp.status_code == 403, resp.text)

        # 作业员登记第二把尺
        resp = client.post('/measures/register', headers=operator,
                           json={'code': 'RULER-2', 'label': '堆场二号尺'})
        check('register-measure', resp.status_code == 200, resp.text)

        # 作业员无权标偏尺
        resp = client.post('/measures/flag-bias', headers=operator, json={'measure': 'RULER-1'})
        check('flag-role-denied', resp.status_code == 403, resp.text)

        # 复核员标偏尺：RULER-1 停用，种子候选 COMP-1 作废
        resp = client.post('/measures/flag-bias', headers=reviewer, json={'measure': 'RULER-1'})
        check('flag-bias', resp.status_code == 200 and resp.json()['status'] == 'suspended', resp.text)
        candidates = {r['code']: r for r in client.get('/rack_candidates', headers=reviewer).json()}
        check('seed-candidate-voided', candidates['COMP-1']['voided'] is True)

        # 停用尺登记砖垛被拒
        resp = client.post('/brick_stacks/survey-stack', headers=operator, json={
            'code': 'BR-API', 'origin': 'DEMO-K', 'measure': 'RULER-1',
            'length': 200, 'perforation': 0.2, 'wet': 3, 'pieces': 10})
        check('suspended-ruler-blocks-survey', resp.status_code == 409 and '停用' in resp.json()['detail'])

        # 校正样本不足三种标准长度 -> 409（服务内 ValueError 经事务回滚）
        resp = client.post('/measures/calibrate', headers=reviewer, json={
            'code': 'CAL-BAD', 'measure': 'RULER-1',
            'samples': [{'measured': 100, 'standard': 100},
                        {'measured': 110, 'standard': 110},
                        {'measured': 120, 'standard': 110}]})
        check('calibration-rejected', resp.status_code == 409, resp.text)
        # 回滚后尺仍停用、无校正单
        rulers = {r['code']: r for r in client.get('/measures', headers=reviewer).json()}
        check('rollback-keeps-suspended', rulers['RULER-1']['status'] == 'suspended')
        check('no-calibration-row', client.get('/measure_calibrations', headers=reviewer).json() == [])

        # 成功校正 y=1.02x-1，尺恢复且未合垛全部换算
        resp = client.post('/measures/calibrate', headers=reviewer, json={
            'code': 'CAL-1', 'measure': 'RULER-1',
            'samples': [{'measured': 100, 'standard': 101},
                        {'measured': 200, 'standard': 203},
                        {'measured': 300, 'standard': 305}]})
        check('calibration-ok', resp.status_code == 200, resp.text)
        rulers = {r['code']: r for r in client.get('/measures', headers=reviewer).json()}
        check('ruler-restored', rulers['RULER-1']['status'] == 'in_service'
              and rulers['RULER-1']['calibration_seq'] == 1)

        # 同编号重试：幂等，不新增校正单
        resp = client.post('/measures/calibrate', headers=reviewer, json={
            'code': 'CAL-1', 'measure': 'RULER-1',
            'samples': [{'measured': 100, 'standard': 101},
                        {'measured': 200, 'standard': 203},
                        {'measured': 300, 'standard': 305}]})
        check('calibration-idempotent', resp.status_code == 200 and resp.json()['seq'] == 1)
        check('one-calibration-only',
              len(client.get('/measure_calibrations', headers=reviewer).json()) == 1)

        # 新垛按校正值入账：原始 200 -> 入账 203
        resp = client.post('/brick_stacks/survey-stack', headers=operator, json={
            'code': 'BR-API', 'origin': 'DEMO-K', 'measure': 'RULER-1',
            'length': 200, 'perforation': 0.2, 'wet': 3, 'pieces': 10})
        body = resp.json()
        check('new-stack-corrected', resp.status_code == 200
              and abs(body['length'] - 203) < 1e-9 and body['raw_length'] == 200, resp.text)
        client.post('/brick_stacks/confirm-moisture', headers=reviewer,
                    json={'stack': 'BR-API', 'wet': 3.1})

        # 恢复试配：suggest -> 模拟 worker -> record
        resp = client.post('/rack_candidates/suggest-pair', headers=operator, json={'stack': 'BR-API'})
        check('suggest-restored', resp.status_code == 200 and resp.json()['status'] == 'queued', resp.text)
        token = resp.json()['token']
        drain_compute()
        compute = client.get('/compute/' + token, headers=operator).json()
        check('compute-ready', compute['status'] == 'ready')
        resp = client.post('/rack_candidates/record-candidate', headers=operator,
                           json={'code': 'COMP-API', 'token': token})
        check('record-candidate', resp.status_code == 200 and resp.json()['voided'] is False, resp.text)

        # 作废候选不能签架，新候选可以签架并产生签架砖长快照
        resp = client.post('/rack_merges/pack-rack', headers=reviewer, json={
            'code': 'PACK-BAD', 'candidate': 'COMP-1', 'rack': 'K-900', 'operator_note': 'x'})
        check('voided-candidate-blocks-pack', resp.status_code == 409, resp.text)
        resp = client.post('/rack_merges/pack-rack', headers=reviewer, json={
            'code': 'PACK-API', 'candidate': 'COMP-API', 'rack': 'K-201', 'operator_note': '校正后入架'})
        check('pack-ok', resp.status_code == 200, resp.text)
        packs = {p['code']: p for p in client.get('/rack_merges', headers=viewer).json()}
        check('signed-lengths-on-card', any('BR-API' in line and '203.00' in line
                                            for line in packs['PACK-API']['signed_lengths']))
        shots = client.get('/rack_merge_snapshots', headers=viewer).json()
        check('snapshot-table', any(s['merge'] == 'PACK-API' for s in shots))

    print(f'HTTP 冒烟 {len(passed)} 项全部通过：')
    for name in passed:
        print(' -', name)


if __name__ == '__main__':
    main()
