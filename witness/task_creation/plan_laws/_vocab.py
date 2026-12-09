"""plan_laws._vocab: module-level constants, verbatim (regexes, path templates,
vocabulary tables). Constants have no sibling dependencies, so this is the leaf."""
import json
import re
from pathlib import Path
import settings
import ddd
import tasks
import telemetry
import test_gate
from plan_board import BUILD_MANIFEST_EXPORT, SCAFFOLD_EXPORT, load_index
from plan_wiring import OBSERVABILITY_SURFACES, _claim_norm, _closest_spelling, _config_canon, _config_entry_shape, _route_key, _route_prose, _signature_param_text, _unit_family, _z_has_table, _z_tables, enforcers_text

# Reserved package/path segments: a segment that is reserved IN THE PLANNED
# LANGUAGE is an impossible artifact (the weaver can never render the package line,
# the frozen test can never compile) - refused at emit, at zero sessions. The word
# sets are per-stack DATA (stack profile: reserved_name_segments); no strategy or an
# unknown language -> the law skips, restricted to unconditional reserved words.

SECURITY_REF_RE = re.compile(r"\b(?:TB|P|DC|AZ|SI|SD|R|AS)-\d{2}\b")

SECURITY_TOKEN_SECTIONS = ("trust_boundaries", "principals", "data_classification",
                           "authorization_matrix", "invariants")

SECURITY_TRACE_FIELDS = ("intent",)

CROSS_OWNER_RE = re.compile(r"cross[- ]owner|other tenant|another tenant|foreign (?:tenant|owner)"
                            r"|owned by (?:a |another |someone else)|someone else", re.I)

