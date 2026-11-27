"""量具尺停用/校正/试配恢复全流程测试。

不依赖 pytest，直接 `python tests/test_measure_flow.py` 运行；
用临时 SQLite 库和内存假队列，校验 service 层业务规则。
"""
import os
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
_tmp.close()
os.environ.setdefault('DATABASE_URL', f"sqlite:///{_tmp.name}")
os.environ.setdefault('REDIS_URL', 'redis://localhost:6379/0')
os.environ.setdefault('JWT_SECRET', 'test-secret')

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import HTTPException

from core.db import metadata, engine, transaction
from core.records import get, scan
from domain import rack_candidates_service as rc_service
from domain.brick_stacks_model import brick_stacks
from domain.demo import FIXTURES
from domain.learning import calculate
from domain.measures_model import measure_calibrations, measures
from domain.measures_service import calibrate_measure, flag_measure, register_measure
from domain.brick_stacks_service import survey_stack
from domain.rack_candidates_service import record_candidate, suggest_pair
from domain.rack_merges_model import rack_merge_snapshots
from domain.rack_merges_service import list_packs_with_signed_lengths, pack_rack
from domain.measures_schemas import CalibrateMeasure, CalibrationSample, FlagMeasure, RegisterMeasure
from domain.brick_stacks_schemas import SurveyStack
from domain.rack_candidates_schemas import RecordCandidate, SuggestPair
from domain.rack_merges_schemas import PackRack

OPERATOR = {'sub': 'operator@demo.test', 'role': 'operator'}
REVIEWER = {'sub': 'reviewer@demo.test', 'role': 'reviewer'}


def seed():
    metadata.create_all(engine)
    with transaction() as conn:
        for table, rows in FIXTURES:
            for row in rows:
                conn.execute(table.insert().values(**row))


# ---- 假队列：同步执行 BIRCH 计算，绕过 Redis ----
def fake_submit(user, payload):
    token = 'tok-' + payload['target']['code']
    fake_submit.store[token] = {'status': 'ready', 'result': calculate(payload), 'input': payload}
    return {'token': token, 'status': 'queued'}


def fake_result(user, token):
    return fake_submit.store[token]


fake_submit.store = {}
rc_service.submit = fake_submit
rc_service.result = fake_result


def expect_conflict(fn, needle):
    try:
        fn()
    except HTTPException as exc:
        assert exc.status_code == 409 and needle in exc.detail, (exc.status_code, exc.detail)
        return
    raise AssertionError(f'应拒绝操作，期望提示包含 {needle!r}')


def sample(measured, standard):
    return CalibrationSample(measured=measured, standard=standard)


def main():
    seed()

    # 1. 登记第二把尺
    with transaction() as conn:
        register_measure(conn, REVIEWER, RegisterMeasure(code='RULER-2', label='备用尺'))

    # 2. 用 RULER-1 登记新砖垛（尺未校正，读数即入账值），并完成湿度复检
    with transaction() as conn:
        out = survey_stack(conn, OPERATOR, SurveyStack(
            code='BR-T1', origin='DEMO-K', measure='RULER-1',
            length=200.0, perforation=0.2, wet=3.0, pieces=10))
        assert out['length'] == 200.0 and out['raw_length'] == 200.0 and out['calibration_seq'] == 0
        conn.execute(brick_stacks.update().where(brick_stacks.c.code == 'BR-T1')
                     .values(weighed=True, wet=3.2))

    # 3. 复核员标出偏尺：尺停用，旧读数的未签候选 COMP-1 作废
    with transaction() as conn:
        flag_measure(conn, REVIEWER, FlagMeasure(measure='RULER-1'))
        assert get(conn, measures, 'RULER-1')['status'] == 'suspended'
    with transaction() as conn:
        assert get(conn, rc_service.rack_candidates, 'COMP-1')['voided'] is True

    # 4. 停用尺不能再登记读数，试配也被拦住
    with transaction() as conn:
        expect_conflict(
            lambda: survey_stack(conn, OPERATOR, SurveyStack(
                code='BR-T2', origin='DEMO-K', measure='RULER-1',
                length=200.0, perforation=0.2, wet=3.0, pieces=10)),
            '停用')
    with transaction() as conn:
        expect_conflict(lambda: suggest_pair(conn, OPERATOR, SuggestPair(stack='BR-T1')), '试配')

    # 5. 作废候选不能签架
    with transaction() as conn:
        expect_conflict(lambda: pack_rack(conn, REVIEWER, PackRack(
            code='PACK-X', candidate='COMP-1', rack='K-99', operator_note='x')), '作废')

    # 6. 校正失败：样本不足三种标准长度 -> 整体回滚，不写校正单、不改砖垛
    bad = CalibrateMeasure(code='CAL-FAIL', measure='RULER-1',
                           samples=[sample(100, 100), sample(110, 110), sample(120, 110)])
    with transaction() as conn:
        try:
            calibrate_measure(conn, REVIEWER, bad)
        except (ValueError, HTTPException) as exc:
            assert '3 种' in str(exc)
        else:
            raise AssertionError('校正应失败')
    with transaction() as conn:
        assert scan(conn, measure_calibrations) == []
        assert get(conn, brick_stacks, 'BR-T1')['length'] == 200.0
        assert get(conn, measures, 'RULER-1')['status'] == 'suspended'

    # 7. 校正成功：三种标准砖，拟合 y = 1.02x - 1
    fit_rows = [sample(100, 101.0), sample(200, 203.0), sample(300, 305.0)]
    with transaction() as conn:
        cal = calibrate_measure(conn, REVIEWER,
                                CalibrateMeasure(code='CAL-1', measure='RULER-1', samples=fit_rows))
        assert abs(cal['slope'] - 1.02) < 1e-9 and abs(cal['intercept'] + 1.0) < 1e-9
        ruler = get(conn, measures, 'RULER-1')
        assert ruler['status'] == 'in_service' and ruler['calibration_seq'] == 1
        t1 = get(conn, brick_stacks, 'BR-T1')
        assert abs(t1['length'] - 203.0) < 1e-9 and t1['calibration_seq'] == 1

    # 未合垛全部换算后试配恢复
    with transaction() as conn:
        pending = [r for r in scan(conn, brick_stacks) if not r['merged'] and r['measure'] == 'RULER-1']
        assert pending and all(r['calibration_seq'] == 1 for r in pending)
        job = suggest_pair(conn, OPERATOR, SuggestPair(stack='BR-T1'))
        cand = record_candidate(conn, OPERATOR, RecordCandidate(code='COMP-T1', token=job['token']))
        assert cand['voided'] is False

    # 8. 重试不重复改数：同校正编号再提交，直接返回原单，砖长与序号不变
    with transaction() as conn:
        before = get(conn, brick_stacks, 'BR-T1')
        again = calibrate_measure(conn, REVIEWER,
                                  CalibrateMeasure(code='CAL-1', measure='RULER-1', samples=fit_rows))
        after = get(conn, brick_stacks, 'BR-T1')
        assert again['seq'] == 1 and before['length'] == after['length']
        assert len(scan(conn, measure_calibrations)) == 1

    # 9. 恢复后新垛按校正值入账（原始读数 200 -> 入账 203），并完成湿度复检
    with transaction() as conn:
        new_stack = survey_stack(conn, OPERATOR, SurveyStack(
            code='BR-T2', origin='DEMO-K', measure='RULER-1',
            length=200.0, perforation=0.2, wet=3.0, pieces=8))
        assert abs(new_stack['length'] - 203.0) < 1e-9
        assert new_stack['raw_length'] == 200.0 and new_stack['calibration_seq'] == 1
        conn.execute(brick_stacks.update().where(brick_stacks.c.code == 'BR-T2')
                     .values(weighed=True, wet=3.3))

    # 10. 签架并固化快照；之后再次校正，快照保持签架时砖长
    pair = cand['pair']
    with transaction() as conn:
        pack_rack(conn, REVIEWER, PackRack(
            code='PACK-T', candidate='COMP-T1', rack='K-200', operator_note='校正后签架'))
        signed_before = {r['stack']: r['signed_length']
                         for r in scan(conn, rack_merge_snapshots) if r['merge'] == 'PACK-T'}
    with transaction() as conn:
        flag_measure(conn, REVIEWER, FlagMeasure(measure='RULER-1'))
        calibrate_measure(conn, REVIEWER, CalibrateMeasure(
            code='CAL-2', measure='RULER-1',
            samples=[sample(100, 102), sample(200, 206), sample(300, 310)]))  # y=1.04x-2
        ruler2 = get(conn, measures, 'RULER-1')
        assert ruler2['calibration_seq'] == 2
        signed_after = {r['stack']: r['signed_length']
                        for r in scan(conn, rack_merge_snapshots) if r['merge'] == 'PACK-T'}
        assert signed_before == signed_after, '签架快照被后续校正改动'
        # 已合垛砖垛本身不再被换算
        merged_row = get(conn, brick_stacks, 'BR-T1')
        assert merged_row['merged'] is True and merged_row['calibration_seq'] == 1

    # 货架卡台账可查签架时砖长（含原始读数与校正版次）
    with transaction() as conn:
        packs = list_packs_with_signed_lengths(conn)
        pack_t = next(p for p in packs if p['code'] == 'PACK-T')
        assert any('BR-T1' in line and '203.00' in line for line in pack_t['signed_lengths'])

    # 11. 排队期间量具被停用：record_candidate 二次核验拒绝入账
    with transaction() as conn:
        target = get(conn, brick_stacks, 'BR-T2')
        job2 = fake_submit(OPERATOR, {'target': target,
                                      'samples': [r for r in scan(conn, brick_stacks)
                                                  if r['code'] != 'BR-T2' and not r['merged']][:7]})
        flag_measure(conn, REVIEWER, FlagMeasure(measure='RULER-1'))
        expect_conflict(
            lambda: record_candidate(conn, OPERATOR, RecordCandidate(code='COMP-T2', token=job2['token'])),
            '候选不能入账')

    # 12. 排队期间完成校正：尺恢复在用，但旧计算载荷的长度/版次已过期，拒绝入账需重新试配
    with transaction() as conn:
        calibrate_measure(conn, REVIEWER, CalibrateMeasure(
            code='CAL-3', measure='RULER-1',
            samples=[sample(100, 103), sample(200, 209), sample(300, 315)]))  # y=1.06x-3
        expect_conflict(
            lambda: record_candidate(conn, OPERATOR, RecordCandidate(code='COMP-T2', token=job2['token'])),
            '旧计算结果失效')
        # 重新试配后可正常入账
        job3 = suggest_pair(conn, OPERATOR, SuggestPair(stack='BR-T2'))
        cand3 = record_candidate(conn, OPERATOR, RecordCandidate(code='COMP-T3', token=job3['token']))
        assert cand3['voided'] is False and cand3['pair']

    print('全部量具尺业务流程断言通过')


if __name__ == '__main__':
    main()
