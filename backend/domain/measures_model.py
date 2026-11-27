from sqlalchemy import CheckConstraint, Column, Float, ForeignKey, Integer, JSON, String, Table

from core.db import metadata


# 堆场量砖长所用的量具尺。停用（status=suspended）后该尺读数不能再进入试配，
# 校正成功后恢复 in_service，并累计校正序号，未合垛读数全部换算后才放行试配。
measures = Table('measures', metadata,
    Column('code', String(64), primary_key=True),
    Column('label', String(160), nullable=False),
    Column('status', String(32), nullable=False),
    Column('slope', Float, nullable=False),
    Column('intercept', Float, nullable=False),
    Column('calibration_seq', Integer, nullable=False),
    CheckConstraint("status in ('in_service','suspended')"),
    CheckConstraint('slope > 0'),
    CheckConstraint('calibration_seq >= 0'),
)


# 每次校正保留标准砖实测/标准长度样本与拟合结果；失败不写表，重试不重复改数。
measure_calibrations = Table('measure_calibrations', metadata,
    Column('code', String(64), primary_key=True),
    Column('measure', String(64), ForeignKey('measures.code'), nullable=False),
    Column('samples', JSON, nullable=False),
    Column('slope', Float, nullable=False),
    Column('intercept', Float, nullable=False),
    Column('seq', Integer, nullable=False),
    CheckConstraint('slope > 0'),
    CheckConstraint('seq >= 1'),
)
