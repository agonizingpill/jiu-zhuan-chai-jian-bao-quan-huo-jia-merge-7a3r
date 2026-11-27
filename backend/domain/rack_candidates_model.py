from sqlalchemy import Boolean, CheckConstraint, Column, Float, ForeignKey, Integer, JSON, String, Table

from core.db import metadata


# voided=TRUE 表示其读数来源尺被标出偏尺，候选作废，不能再据此签发货架卡。
rack_candidates = Table('rack_candidates', metadata,
    Column('code', String(64), primary_key=True),
    Column('member', String(160), ForeignKey('brick_stacks.code'), nullable=False),
    Column('pair', String(160), ForeignKey('brick_stacks.code'), nullable=False),
    Column('cluster_size', Integer, nullable=False),
    Column('token', String(64), nullable=False, unique=True),
    Column('voided', Boolean, nullable=False, default=False),
)
