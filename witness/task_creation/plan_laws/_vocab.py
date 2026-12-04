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

# Reserved package/path segments (live 2026-11-16 10:15: the architect planned the driver
# layer as `...intake.interface` - a Java reserved word. The weaver can never render the
# package line, the frozen test can never compile, and every unit in the family bounced
# to quarantine while the coder, correctly, could not change a pinned package. A plan
# segment that is reserved IN THE PLANNED LANGUAGE is an impossible artifact: die at
# emit, at zero sessions. The vocabulary is per-language DATA (stack-neutral engine),
# restricted to unconditional reserved words; contextual ones (Java record/var/yield,
# Python match) stay legal. No strategy or an unknown language -> skip (legacy-safe).
LANGUAGE_RESERVED_SEGMENTS = {
    "java": {"abstract", "assert", "boolean", "break", "byte", "case", "catch", "char",
             "class", "const", "continue", "default", "do", "double", "else", "enum",
             "extends", "final", "finally", "float", "for", "goto", "if", "implements",
             "import", "instanceof", "int", "interface", "long", "native", "new",
             "package", "private", "protected", "public", "return", "short", "static",
             "strictfp", "super", "switch", "synchronized", "this", "throw", "throws",
             "transient", "try", "void", "volatile", "while"},
    "typescript": {"break", "case", "catch", "class", "const", "continue", "debugger",
                   "default", "delete", "do", "else", "enum", "export", "extends",
                   "false", "finally", "for", "function", "if", "import", "in",
                   "instanceof", "interface", "let", "new", "null", "package", "private",
                   "protected", "public", "return", "super", "switch", "this", "throw",
                   "true", "try", "typeof", "var", "void", "while", "with"},
    "javascript": {"break", "case", "catch", "class", "const", "continue", "debugger",
                   "default", "delete", "do", "else", "export", "extends", "false",
                   "finally", "for", "function", "if", "import", "in", "instanceof",
                   "interface", "let", "new", "null", "package", "private", "protected",
                   "public", "return", "super", "switch", "this", "throw", "true", "try",
                   "typeof", "var", "void", "while", "with"},
    "python": {"False", "None", "True", "and", "as", "assert", "async", "await", "break",
               "class", "continue", "def", "del", "elif", "else", "except", "finally",
               "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal",
               "not", "or", "pass", "raise", "return", "try", "while", "with"},
    "go": {"break", "case", "chan", "const", "continue", "default", "defer", "else",
           "fallthrough", "for", "func", "go", "goto", "if", "import", "interface",
           "map", "package", "range", "return", "select", "struct", "switch", "type",
           "var"},
}

SECURITY_REF_RE = re.compile(r"\b(?:TB|P|DC|AZ|SI|SD|R|AS)-\d{2}\b")

SECURITY_TOKEN_SECTIONS = ("trust_boundaries", "principals", "data_classification",
                           "authorization_matrix", "invariants")

SECURITY_TRACE_FIELDS = ("intent",)

CROSS_OWNER_RE = re.compile(r"cross[- ]owner|other tenant|another tenant|foreign (?:tenant|owner)"
                            r"|owned by (?:a |another |someone else)|someone else", re.I)

