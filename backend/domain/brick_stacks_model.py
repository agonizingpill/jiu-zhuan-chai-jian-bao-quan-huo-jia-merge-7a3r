from sqlalchemy import Boolean, CheckConstraint, Column, Float, ForeignKey, Integer, JSON, String, Table

from core.db import metadata


brick_stacks = Table('brick_stacks', metadata,
    Column('code', String(64), primary_key=True),
    Column('origin', String(160), ForeignKey('demolitions.code'), nullable=False),
    # 登记时记录所用尺号；raw_length 是该尺原始读数，length 是按当前校正关系入账的砖长。
    Column('measure', String(64), ForeignKey('measures.code'), nullable=False),
    Column('length', Float, nullable=False),
    Column('raw_length', Float, nullable=False),
    Column('calibration_seq', Integer, nullable=False),
    Column('perforation', Float, nullable=False),
    Column('wet', Float, nullable=False),
    Column('weighed', Boolean, nullable=False),
    Column('pieces', Integer, nullable=False),
    Column('merged', Boolean, nullable=False),
    CheckConstraint('pieces > 0'),
    CheckConstraint('perforation between 0 and 1'),
    CheckConstraint('length > 0'),
    CheckConstraint('raw_length > 0'),
    CheckConstraint('calibration_seq >= 0'),
)
