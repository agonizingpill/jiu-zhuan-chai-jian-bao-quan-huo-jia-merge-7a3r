from domain.demolitions_api import router as demolitions
from domain.brick_stacks_api import router as brick_stacks
from domain.measures_api import router as measures
from domain.rack_candidates_api import router as rack_candidates
from domain.rack_merges_api import router as rack_merges

routers = (demolitions, brick_stacks, measures, rack_candidates, rack_merges,)
