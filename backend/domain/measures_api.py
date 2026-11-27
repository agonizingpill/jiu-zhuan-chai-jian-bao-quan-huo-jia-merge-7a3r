from fastapi import APIRouter, Depends

from core.auth import actor, allow
from core.audit import record
from core.db import transaction
from core.records import scan
from domain import measures_service as service
from domain.measures_model import measures
from domain.measures_schemas import CalibrateMeasure, FlagMeasure, RegisterMeasure

router = APIRouter()

@router.get('/measures')
def list_measures(user=Depends(actor)):
    with transaction() as conn:
        return scan(conn, measures)


@router.get('/measure_calibrations')
def list_measure_calibrations(user=Depends(actor)):
    with transaction() as conn:
        return service.list_calibrations(conn)


@router.post('/measures/register')
def register_measure(data: RegisterMeasure, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.register_measure(conn, user, data)
        record(conn, user, 'measures.register_measure')
        return output


@router.post('/measures/flag-bias')
def flag_measure(data: FlagMeasure, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.flag_measure(conn, user, data)
        record(conn, user, 'measures.flag_measure')
        return output


@router.post('/measures/calibrate')
def calibrate_measure(data: CalibrateMeasure, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.calibrate_measure(conn, user, data)
        record(conn, user, 'measures.calibrate_measure')
        return output
