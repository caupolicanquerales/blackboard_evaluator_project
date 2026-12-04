# --- SC: the one lawful security waiver is discovery TRANSCRIBING the user, not deciding.
_SLICE_BASE = {"schema_version": "1.0", "report_type": "domain-slice",
               "metadata": {"generated_at": "2026-11-18T00:00:00Z",
                            "agent": "domain-boundary-discovery",
                            "source_description": "seed-002_description.md"},
               "subdomain": {"name": "S", "type": "core", "capability": "c", "why_distinct": "w"},
               "ubiquitous_language": [{"term": "Sample", "context": "In", "definition": "d"}],
               "bounded_contexts": [{"name": "In", "responsibility": "r", "in_scope": [],
                                     "out_of_scope": [], "ubiquitous_language": [], "invariants": [],
                                     "source_of_truth": [], "publishes": [], "consumes": [],
                                     "actors": ["rig"], "confidence": "high"}],
               "assumptions": []}


def _sc(directive):
    return ddd_writer.validate_domain_slice(dict(_SLICE_BASE, security_directive=directive))
