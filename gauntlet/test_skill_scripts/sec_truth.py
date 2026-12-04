# --- the engine's TRUTH gates, driven on PUBLIC verdicts, never on function text.
#     (The redesign retires inspect.getsource from this suite: what matters is that
#     a verbatim quote waives, a paraphrase refuses, an unverifiable source refuses
#     - observable through ddd._waiver_note / ddd.ai_required / validate_security_spec.)
import shutil as _truth_shutil
_truth_settings = engine_settings  # settings is imported later in this file; same module
_TRUTH_ROOT = base / "truth"; _TRUTH_ROOT.mkdir(parents=True, exist_ok=True)
_TRUTH_SAVED = (_truth_settings.ROOT, _truth_settings.DOMAIN_DIR)
_truth_settings.ROOT = _TRUTH_ROOT
_truth_settings.DOMAIN_DIR = _TRUTH_ROOT / "domain"
_truth_settings.DOMAIN_DIR.mkdir(parents=True, exist_ok=True)
(_TRUTH_ROOT / "seed-002_description.md").write_text(
    "The nightly job reaps stale rows every hour.\n", encoding="utf-8")


def _truth(kind, directive, slug, keep_source=True):
    # one slice on a scratch domain dir, one public engine verdict back
    slice_doc = dict(_SLICE_BASE, metadata=dict(_SLICE_BASE["metadata"]))
    if not keep_source:
        slice_doc["metadata"].pop("source_description", None)
    if directive is not None:
        slice_doc[kind] = directive
    (_truth_settings.DOMAIN_DIR / f"domain-boundary-{slug}.json").write_text(
        json.dumps(slice_doc), encoding="utf-8")
    return (ddd._waiver_note(slug) if kind == "security_directive"
            else ddd.ai_required(slug))


check("SC1 the writer refuses a waiver it cannot verify: a one-word quote, a source other than the "
      "description, a non-boolean decision - each shape was written to the board as an unusable field "
      "in earlier designs, and the engine would have had to guess at it later",
      "at least 20 characters" in str(_sc({"required": False, "quote": "no auth",
                                           "source": "description"}))
      and "only the business description can waive" in str(
          _sc({"required": False, "quote": "this internal tool needs no authentication whatsoever",
               "source": "assumption"}))
      and "must be a boolean" in str(_sc({"required": "no",
                                          "quote": "this internal tool needs no authentication",
                                          "source": "description"})))
check("SC2 an absent directive is legal and means REQUIRED; a well-shaped waiver is accepted at the "
      "writer and verified against the file by the engine (the shape gate and the truth gate are "
      "different parties on purpose)",
      ddd_writer.validate_domain_slice(dict(_SLICE_BASE)) is None
      and ddd_writer.validate_domain_slice(dict(
          _SLICE_BASE, security_directive={"required": False, "source": "description",
                                           "quote": "No authentication or authorization is required."}
      )) is None
      # ...and the ENGINE's truth gate on the same shapes, judged on the returned verdict:
      # a VERBATIM quote waives; a paraphrase refuses naming the file; required=True is no
      # waiver; an unrecorded source is unverifiable and therefore no waiver either.
      and _truth("security_directive", {"required": False, "source": "description",
                                        "quote": "The nightly job reaps stale rows every hour."},
                 "wv-ok")[0] is True
      and _truth("security_directive", {"required": False, "source": "description",
                                        "quote": "The job deletes old rows nightly."}, "wv-par")[1]
      .startswith("wv-par") and "not a sentence of" in _truth(
          "security_directive", {"required": False, "source": "description",
                                 "quote": "The job deletes old rows nightly."}, "wv-par")[1]
      and _truth("security_directive", {"required": True, "source": "description",
                                        "quote": "The nightly job reaps stale rows every hour."},
                 "wv-req")[0] is False
      and "source_description" in _truth("security_directive",
                                         {"required": False, "source": "description",
                                          "quote": "The nightly job reaps stale rows every hour."},
                                         "wv-nosrc", keep_source=False)[1])

def _ac(directive):
    return ddd_writer.validate_domain_slice(dict(_SLICE_BASE, ai_directive=directive))


check("SC5 the AI trigger is the waiver's mirror and gets the same shape law at the writer: "
      "required must be TRUE (the opt-out IS the absent default - recording false buys "
      "nothing and could launder a missing quote), the quote must be a real sentence, the "
      "source must be the description; every refusal names the channel that fixes it",
      "must be true" in str(_ac({"required": False, "quote": "the service answers questions",
                                 "source": "description"}))
      and "at least 20 characters" in str(_ac({"required": True, "quote": "it has ai",
                                               "source": "description"}))
      and "only the business description can request" in str(
          _ac({"required": True, "quote": "the service answers operator questions with text",
               "source": "assumption"})))
_truth_settings.ROOT, _truth_settings.DOMAIN_DIR = _TRUTH_SAVED
_truth_shutil.rmtree(_TRUTH_ROOT, ignore_errors=True)
