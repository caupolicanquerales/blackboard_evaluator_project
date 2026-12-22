"""test_plan_gates/test_pp_pin_provider.py: a pin names a product AND its provider -
the provider must provide the product.

Parallel drafts restate a shared product name; when the identity join moves one copy,
references in the same files can keep the OLD name while the id keeps pointing at the
RENAMED unit. The drain reads both halves: the tester compiles the pin's TYPE, the
schedule orders on the pin's task_id - a disagreement freezes them on two different
contracts (the pair-defect root, at the reference tier). The batch holds every byte,
so it judges the join where one edit answers it.

  - a pin whose type the pointed producer does not deliver is refused, naming both
    spellings; restating the type closes the line;
  - a pin addressed by a supertype the producer DECLARES passes (port-shaped
    dependency is the normal adapter contract - the law must not refuse it);
  - a stage-2 unit declaring `implements S` while the deliverer of S spells a table
    disjoint from its own is refused (it could never compile as that supertype);
    sharing one member name is enough to pass - the law refuses only the provable
    contradiction.
"""
import json

from ._shared import emit, gtask, settings


def _hints(package, methods, **extra):
    base = {"package": package, "implements": [], "dependencies": [],
            "methods": methods, "meters": [], "routes": [], "config": []}
    base.update(extra)
    return base


def _pair():
    """producer Alpha (one member) + consumer pinning it."""
    producer = gtask("T2-881", "Alpha", 2,
                     hints=_hints("com.pp", [{"signature": "void run()", "returns": "void"}]))
    return producer


def _clean_queue():
    for f in settings.QUEUE_DIR.glob("T*-88[123]-*.json"):
        f.unlink(missing_ok=True)


def test_pp_pin_type_must_be_the_producers_product(engine_world):
    _clean_queue()
    consumer = gtask("T2-882", "Beta", 2, deps=("T2-881",),
                     hints=_hints("com.pp", [{"signature": "void go()", "returns": "void"}],
                                  dependencies=[{"task_id": "T2-881", "type": "Ghost"}]))
    reason = str(emit([_pair(), consumer]) or "")
    assert "pins 'Ghost' at T2-881" in reason, reason[:220]
    fixed = json.loads(json.dumps(consumer))
    fixed["ast_hints"]["dependencies"][0]["type"] = "Alpha"
    _clean_queue()
    reason2 = str(emit([_pair(), fixed]) or "")
    assert "pins 'Ghost'" not in reason2, reason2[:220]
    assert not any("T2-882" in l and "Ghost" in l for l in reason2.splitlines()), reason2[:220]
    # a type SOMEWHERE in the plan does deliver must name its producer id; a type
    # nothing delivers must say so (external vs unscheduled - the honest two answers)
    elsewhere = gtask("T2-883", "Ghost", 2,
                      hints=_hints("com.pp", [{"signature": "void haunt()", "returns": "void"}]))
    _clean_queue()
    reason3 = str(emit([_pair(), consumer, elsewhere]) or "")
    assert "delivered by T2-883" in reason3, reason3[:240]
    _clean_queue()
    assert "NO unit of this plan delivers" in str(
        emit([_pair(), consumer]) or ""), "the undelivered-type disclosure vanished"


def test_pp_a_port_pin_through_the_adapter_declaring_it_passes(engine_world):
    port = gtask("T2-883", "Port883", 2,
                 hints=_hints("com.pp", [{"signature": "void call()", "returns": "void"}]))
    adapter = gtask("T2-884", "Adapter884", 2, deps=("T2-883",),
                    hints=_hints("com.pp", [{"signature": "void call()", "returns": "void"}],
                                 implements=["Port883"]))
    consumer = gtask("T2-885", "Client885", 2, deps=("T2-884",),
                     hints=_hints("com.pp", [{"signature": "void use()", "returns": "void"}],
                                  dependencies=[{"task_id": "T2-884", "type": "Port883"}]))
    reason = str(emit([port, adapter, consumer]) or "")
    assert not any("T2-885" in l and "pins 'Port883'" in l for l in reason.splitlines()), (
        "a consumer legitimately addressing the adapter through the port the adapter "
        f"declares was refused - over-refusal: {reason[:220]}")


def test_pp_disjoint_implements_surface_is_refused(engine_world):
    port = gtask("T2-886", "Port886", 2,
                 hints=_hints("com.pp", [{"signature": "Flux<X> stream(Y y)", "returns": "Flux"}]))
    claimer = gtask("T2-887", "Claimer887", 2, deps=("T2-886",),
                    hints=_hints("com.pp",
                                 [{"signature": "Mono<String> complete(Y y)", "returns": "Mono"}],
                                 implements=["Port886"]))
    reason = str(emit([port, claimer]) or "")
    assert "declares it implements 'Port886'" in reason and "no shared member" in reason, (
        f"an implementer whose table is disjoint from the supertype passed: {reason[:220]}")
    aligned = json.loads(json.dumps(claimer))
    aligned["ast_hints"]["methods"] = [{"signature": "Flux<X> stream(Y y)", "returns": "Flux"}]
    reason2 = str(emit([port, aligned]) or "")
    assert "declares it implements 'Port886'" not in reason2, reason2[:220]
