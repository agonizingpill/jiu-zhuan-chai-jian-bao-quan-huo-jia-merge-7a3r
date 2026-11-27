from sqlalchemy import select

from core.records import get, insert, need, update
from domain.brick_stacks_model import brick_stacks
from domain.demolitions_model import demolitions
from domain.rack_candidates_model import rack_candidates
from domain.rack_merges_model import rack_merges, rack_merge_snapshots


def pack_rack(conn, user, data):
    candidate = get(conn, rack_candidates, data.candidate)
    need(not candidate['voided'], '该候选所用尺读数已停用，候选已作废，请重新试配')
    keys = sorted([candidate['member'], candidate['pair']])
    left, right = [get(conn, brick_stacks, key, lock=True) for key in keys]
    source = [get(conn, demolitions, x['origin']) for x in (left, right)]
    need(source[0]['load_grade'] == source[1]['load_grade'] and all(x['allowed'] for x in source),
         '两垛用途不相同或来源未放行')
    need(not left['merged'] and not right['merged'], '一个砖垛已有货架')
    need(all(x['weighed'] and x['wet'] <= 6 for x in (left, right)), '新近返潮的砖垛禁止合架')
    pack = insert(conn, rack_merges, **data.model_dump(), pieces=left['pieces'] + right['pieces'])
    # 签架瞬间固化砖长快照：之后尺再校正，已签货架卡仍可查签架时的砖长。
    for stack in (left, right):
        insert(conn, rack_merge_snapshots,
               code=f"{pack['code']}#{stack['code']}", merge=pack['code'], stack=stack['code'],
               measure=stack['measure'], signed_length=stack['length'], raw_length=stack['raw_length'],
               calibration_seq=stack['calibration_seq'])
    for key in keys:
        update(conn, brick_stacks, key, merged=True)
    return pack


def list_packs_with_signed_lengths(conn):
    packs = [dict(row) for row in conn.execute(
        select(rack_merges).order_by(rack_merges.c.code)).mappings()]
    shots = [dict(row) for row in conn.execute(
        select(rack_merge_snapshots).order_by(rack_merge_snapshots.c.code)).mappings()]
    by_merge = {}
    for shot in shots:
        by_merge.setdefault(shot['merge'], []).append(
            f"{shot['stack']} 入账 {shot['signed_length']:.2f} mm（原始 {shot['raw_length']:.2f}，"
            f"尺 {shot['measure']} 第{shot['calibration_seq']}版校正）")
    for pack in packs:
        pack['signed_lengths'] = by_merge.get(pack['code'], [])
    return packs
