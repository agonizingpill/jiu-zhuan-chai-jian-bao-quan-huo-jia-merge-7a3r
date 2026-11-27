from fastapi import HTTPException

from core.records import get, insert, need, update
from domain.brick_stacks_model import brick_stacks
from domain.calibration import apply_calibration
from domain.demolitions_model import demolitions
from domain.measures_model import measures


def survey_stack(conn, user, data):
    src = get(conn, demolitions, data.origin)
    need(src['allowed'], '来源地不在保全范围')
    need(100 <= data.length <= 500 and 0 <= data.perforation <= 1 and 0 <= data.wet <= 70
         and 1 <= data.pieces <= 250, '砖垛实测输入不合法')
    # 锁住量具行，与校正并发串行化；停用尺不能登记新读数。
    ruler = get(conn, measures, data.measure, lock=True)
    need(ruler['status'] == 'in_service', '该尺已被标出偏尺，校正恢复前停用读数')
    try:
        corrected = apply_calibration(data.length, ruler['slope'], ruler['intercept'])
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc))
    need(100 <= corrected <= 500, '校正后砖长超出可登记范围')
    return insert(conn, brick_stacks, code=data.code, origin=data.origin, measure=data.measure,
                  length=corrected, raw_length=data.length, calibration_seq=ruler['calibration_seq'],
                  perforation=data.perforation, wet=data.wet, pieces=data.pieces,
                  weighed=False, merged=False)


def confirm_moisture(conn, user, data):
    row = get(conn, brick_stacks, data.stack, lock=True)
    need(not row['merged'] and 0 <= data.wet <= 70, '该砖垛已归档或实测越界')
    return update(conn, brick_stacks, data.stack, wet=data.wet, weighed=True)
