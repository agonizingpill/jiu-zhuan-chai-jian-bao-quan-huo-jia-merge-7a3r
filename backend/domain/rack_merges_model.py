from sqlalchemy import Boolean, CheckConstraint, Column, Float, ForeignKey, Integer, JSON, String, Table

from core.db import metadata


rack_merges = Table('rack_merges', metadata,
    Column('code', String(64), primary_key=True),
    Column('candidate', String(160), ForeignKey('rack_candidates.code'), nullable=False, unique=True),
    Column('rack', String(160), nullable=False, unique=True),
    Column('pieces', Integer, nullable=False),
    Column('operator_note', String(160), nullable=False),
)


# 签架瞬间固化两垛当时的入账砖长与原始读数；之后尺再校正也不改这里，
# 已签货架卡始终能查到签架时的砖长。code 取 货架卡号#砖垛号。
rack_merge_snapshots = Table('rack_merge_snapshots', metadata,
    Column('code', String(160), primary_key=True),
    Column('merge', String(64), ForeignKey('rack_merges.code'), nullable=False),
    Column('stack', String(160), ForeignKey('brick_stacks.code'), nullable=False),
    Column('measure', String(64), ForeignKey('measures.code'), nullable=False),
    Column('signed_length', Float, nullable=False),
    Column('raw_length', Float, nullable=False),
    Column('calibration_seq', Integer, nullable=False),
    CheckConstraint('signed_length > 0'),
    CheckConstraint('raw_length > 0'),
    CheckConstraint('calibration_seq >= 0'),
)
