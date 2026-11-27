from fastapi import HTTPException
from sqlalchemy import select, update

from core.records import get, insert, need, scan
from domain.brick_stacks_model import brick_stacks
from domain.calibration import apply_calibration, fit_calibration
from domain.measures_model import measure_calibrations, measures
from domain.rack_candidates_model import rack_candidates


def register_measure(conn, user, data):
    return insert(conn, measures, code=data.code, label=data.label, status='in_service',
                  slope=1.0, intercept=0.0, calibration_seq=0)


def flag_measure(conn, user, data):
    """复核员标出偏尺：停用该尺读数，并把引用该尺的未签候选全部作废。"""
    ruler = get(conn, measures, data.measure, lock=True)
    need(ruler['status'] == 'in_service', '该尺已停用，等待校正恢复')
    conn.execute(update(measures).where(measures.c.code == data.measure).values(status='suspended'))
    stack_codes = [row['code'] for row in conn.execute(
        select(brick_stacks.c.code).where(brick_stacks.c.measure == data.measure)).mappings()]
    if stack_codes:
        conn.execute(update(rack_candidates).where(
            rack_candidates.c.voided.is_(False),
            rack_candidates.c.member.in_(stack_codes) | rack_candidates.c.pair.in_(stack_codes)
        ).values(voided=True))
    return get(conn, measures, data.measure)


def calibrate_measure(conn, user, data):
    """拟合校正关系并恢复量具；该尺名下未合垛读数全部换算后才恢复试配。

    整笔事务内完成：拟合失败抛错回滚，任何已读数都不改动；同编号重复提交
    直接返回既有校正单，不再次换算砖垛（重试不重复改数）。
    """
    ruler = get(conn, measures, data.measure, lock=True)
    prior = conn.execute(select(measure_calibrations).where(
        measure_calibrations.c.code == data.code)).mappings().first()
    if prior is not None:
        need(prior['measure'] == data.measure, '校正编号已用于其他量具')
        return dict(prior)

    payload = [item.model_dump() for item in data.samples]
    try:
        fit = fit_calibration(payload)  # 失败抛错 -> 事务回滚，不落任何数据
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc))
    seq = ruler['calibration_seq'] + 1

    pending = [dict(row) for row in conn.execute(select(brick_stacks).where(
        brick_stacks.c.measure == data.measure, brick_stacks.c.merged.is_(False)
    ).with_for_update()).mappings()]
    try:
        for stack in pending:
            corrected = apply_calibration(stack['raw_length'], fit['slope'], fit['intercept'])
            conn.execute(update(brick_stacks).where(brick_stacks.c.code == stack['code']).values(
                length=corrected, calibration_seq=seq))
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc))

    conn.execute(update(measures).where(measures.c.code == data.measure).values(
        status='in_service', slope=fit['slope'], intercept=fit['intercept'], calibration_seq=seq))
    record = insert(conn, measure_calibrations, code=data.code, measure=data.measure,
                    samples=payload, slope=fit['slope'], intercept=fit['intercept'], seq=seq)
    return record


def list_calibrations(conn):
    return [dict(row) for row in conn.execute(
        select(measure_calibrations).order_by(measure_calibrations.c.measure,
                                              measure_calibrations.c.seq)).mappings()]
