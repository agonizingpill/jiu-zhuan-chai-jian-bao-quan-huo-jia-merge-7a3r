from sqlalchemy import select

from core.queueing import submit, result
from core.records import get, insert, need, scan
from domain.brick_stacks_model import brick_stacks
from domain.demolitions_model import demolitions
from domain.measures_model import measures
from domain.rack_candidates_model import rack_candidates


def _trial_ready(conn, stack):
    """试配放行条件：量具在用，且砖垛读数已换算到该尺最新校正关系。"""
    ruler = get(conn, measures, stack['measure'])
    return ruler['status'] == 'in_service' and stack['calibration_seq'] == ruler['calibration_seq']


def suggest_pair(conn, user, data):
    target = get(conn, brick_stacks, data.stack)
    # 尺停用或读数未换算到最新校正关系时先拦下，避免用偏尺旧读数试配。
    need(_trial_ready(conn, target), '该砖垛所用尺停用或读数尚未完成校正换算，暂不能试配')
    standard = get(conn, demolitions, target['origin'])['load_grade']
    sources = {r['code'] for r in scan(conn, demolitions) if r['load_grade'] == standard and r['allowed']}
    pool = [r for r in scan(conn, brick_stacks) if r['origin'] in sources and r['code'] != target['code']
            and r['weighed'] and not r['merged']]
    need(target['weighed'] and not target['merged'] and len(pool) >= 6, '至少需要六个相同用途的复测垛')
    stale = [r['code'] for r in pool if not _trial_ready(conn, r)]
    need(not stale, '同用途砖垛仍有用偏尺或待校正换算的读数，全部用上校正值后才能恢复试配')
    return submit(user, {'target': target, 'samples': pool})


def record_candidate(conn, user, data):
    run = result(user, data.token)
    stats = run['result']
    member = run['input']['target']['code']
    # 计算完成后再次核验，防止排队期间量具被标出偏尺或完成校正换算。
    for code in (member, stats['pair']):
        stack = get(conn, brick_stacks, code)
        need(_trial_ready(conn, stack), f'砖垛 {code} 的尺读数已停用或待校正，候选不能入账')
    # 计算载荷可能生成于校正前：长度与校正版次已变化时旧结果不可入账，需重新试配。
    for queued in (run['input']['target'], *run['input']['samples']):
        current = get(conn, brick_stacks, queued['code'])
        need(current['length'] == queued['length']
             and current['calibration_seq'] == queued['calibration_seq'],
             '试配期间该尺完成了校正换算，旧计算结果失效，请重新试配')
    return insert(conn, rack_candidates, code=data.code, member=member,
                  pair=stats['pair'], cluster_size=stats['size'], token=data.token, voided=False)
