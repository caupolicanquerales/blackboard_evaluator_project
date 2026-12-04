# --- 2. Runner grammar: every toolchain phrasing -> one normalized field -----

def demands_of(output):
    return runner.parse(output)[5]


def mocks_of(output):
    return runner.parse(output)[8]


# Mockito sealed/final mock gap -> normalized `mock_impossible` simple type name.
# The engine attributes such a red to whoever CLOSED the type, never to the mocking
# unit whose frozen test it cannot edit (2026-11-16: sealed event interface died 7 of
# a consumer's tests and its own unit was charged for a foreign file).
_m_sealed = mocks_of(
    "org.mockito.exceptions.base.MockitoException: \n"
    "Mockito cannot mock this class: interface com.x.TelemetryIngestionEvent.\n"
    "Sealed interfaces or abstract classes can't be mocked.\n")
check("R-mock: 'Mockito cannot mock this class: interface X' normalizes to [X]",
      _m_sealed == ["TelemetryIngestionEvent"], str(_m_sealed))

# javac: symbol/method + location/class pair, with and without the [ERROR] prefix
# (Maven's logger wraps some detail lines and not others - one incident each way).
BOX = root / "Consumer.java"
BOX.write_text("class Consumer {\n    void use(Channel c) { c.compute(new Object()); }\n}\n")
JAVAC = (f"[ERROR] {BOX}:[2,30] cannot find symbol\n"
         f"  symbol:   method compute(java.lang.Object)\n"
         f"  location: class com.x.Channel<java.lang.Integer>\n")
dem = demands_of(JAVAC)
check("G1 javac method demand normalized (owner = receiver class, generics stripped)",
      dem and dem[0]["owner"] == "Channel" and dem[0]["kind"] == "method"
      and dem[0]["member"].startswith("compute("), str(dem))
check("G2 demand carries the quoted failing call as context",
      dem and "c.compute" in str(dem[0].get("context", "")), str(dem))
check("G3 prefixed detail lines parse like bare ones",
      len(demands_of("[ERROR] x/Foo.java:[1,1] cannot find symbol\n"
                     "[ERROR]   symbol:   method compute(java.lang.Object)\n"
                     "[ERROR]   location: class com.x.Channel\n")) == 1)

dem_var = demands_of("[ERROR] x/Foo.java:[5,9] cannot find symbol\n"
                     "  symbol:   method publish(com.x.Event)\n"
                     "  location: variable streamPublications of type com.x.Channel<com.x.Event>\n")
check("G4 'location: variable v of type T' names T as owner",
      dem_var and dem_var[0]["owner"] == "Channel", str(dem_var))

dem_nested = demands_of("x/Y.java:[4,1] cannot find symbol\n"
                        "  symbol:   class Row\n"
                        "  location: class com.x.Box\n")
check("G5 nested class demand kind preserved",
      dem_nested and dem_nested[0]["kind"] == "class" and dem_nested[0]["member"] == "Row", str(dem_nested))

check("G6 class demands carry the located owner; nested-vs-top-level is the ENGINE's call",
      demands_of("x/Z.java:[2,1] cannot find symbol\n"
                 "  symbol:   class Ghost\n"
                 "  location: class com.x.Ghost\n")
      == [{"member": "Ghost", "owner": "Ghost", "kind": "class"}])

check("G7 no symbol/location pair -> no demand (conversion defects attribute elsewhere)",
      demands_of("[ERROR] x/A.java:[9,3] error: incompatible types: com.x.A cannot be converted to com.x.B\n") == [])

d8 = demands_of("x/W.java:[2,1] cannot find symbol\n"
                "  symbol:   method compute(java.lang.Object)\n"
                "[ERROR] x/W.java:[9,1] cannot find symbol\n"
                "  symbol:   method other()\n"
                "  location: class com.x.Later\n")
check("G8 no cross-block pairing (window stops at the next error header)",
      not any("compute" in str(d["member"]) for d in d8), str(d8))

check("G9 tsc property demand normalized",
      demands_of("src/Order.ts(7,3): error TS2339: Property 'total' does not exist on type 'Order'.")
      == [{"member": "total", "owner": "Order", "kind": "property"}])
check("G10 python attribute demand normalized",
      demands_of("AttributeError: 'Cart' object has no attribute 'addItems'")
      == [{"member": "addItems", "owner": "Cart", "kind": "attribute"}])
check("G11 go field/method demand normalized",
      demands_of("./a.go:5:4: x.addItems undefined (type cart.Cart has no field or method addItems)")
      == [{"member": "addItems", "owner": "Cart", "kind": "method"}])
check("G12 duplicate blocks dedupe by (member, owner, kind)",
      len(demands_of(JAVAC + JAVAC)) == 1, str(demands_of(JAVAC + JAVAC)))

# statuses: decisive tree-wide failures must classify so the engine can share them
full = runner.parse("[ERROR] x/A.java:[1,1] cannot find symbol\n"
                    "  symbol:   class Ghost\n"
                    "  location: class com.x.A\n")
check("G13 missing class -> compile_error + missing_symbols",
      runner.classify(1, full[0], full[1], full[3], full[4], "") == "compile_error"
      and "Ghost" in full[1], str(full[1]))
check("G14 non-compile exit without evidence classifies decisively",
      runner.classify(1, False, [], [], {}, "surefire-boot error") == "error")

# problem_kinds: the cascade-vs-structural and supertype-conflict classifications the
# engine needs, normalized from every toolchain's phrasing HERE.
SUP = root / "Adapter.java"
SUP.write_text("package com.x;\npublic class Adapter implements NotificationGateway {\n"
               "    public void send(String s) { }\n}\n")
probs = runner.parse(f"[ERROR] {SUP}:[2,1] method does not override or implement a method "
                     "from a supertype\n", root=str(root))[6]
check("G15 supertype problem classified with the file's declared supertypes",
      probs and probs[0]["kind"] == "supertype" and "NotificationGateway" in probs[0].get("supertypes", []),
      str(probs))
probs_missing = runner.parse("[ERROR] a/b/Caller.java:[4,9] cannot find symbol\n"
                             "  symbol:   class Ghost\n  location: class com.x.Caller\n",
                             root=str(root))[6]
check("G16 missing-symbol problem classified (cascade family) by position",
      probs_missing and probs_missing[0]["kind"] == "missing-symbol"
      and probs_missing[0]["file"] == "Caller.java", str(probs_missing))
probs_tsc = runner.parse("src/Order.ts(7,3): error TS2420: Class 'Order' incorrectly "
                         "implements interface 'Line'.\n", root=str(root))[6]
check("G17 tsc implements phrasing normalizes to the same kind",
      probs_tsc and probs_tsc[0]["kind"] == "supertype", str(probs_tsc))
check("G18 a missing enum CONSTANT on a foreign type normalizes to a variable demand, and a "
      "nested type keeps its OUTER segment as the owner (the blanket `variable` exclusion hid "
      "the gap from attribution 2026-11-18 live: LATE/TELEMETRY_VALIDATED charged nobody and "
      "75 units deferred on one another), while the same variable line located in the FAILING "
      "FILE'S OWN type stays a file-internal defect, not a demand on another surface",
      {"member": "LATE", "owner": "ValidationStatus", "kind": "variable"} in demands_of(
          "[ERROR] x/IngestPacketUseCase.java:[71,99] cannot find symbol\n"
          "  symbol:   variable LATE\n"
          "  location: class com.x.ValidationStatus\n")
      and not demands_of("[ERROR] x/ValidationStatus.java:[9,12] cannot find symbol\n"
                         "  symbol:   variable LATE\n"
                         "  location: class com.x.ValidationStatus\n")
      and {"member": "TELEMETRY_VALIDATED", "owner": "TelemetryEvent.Type",
           "kind": "variable"} in demands_of(
          "[ERROR] x/IngestPacketUseCase.java:[84,99] cannot find symbol\n"
          "  symbol:   variable TELEMETRY_VALIDATED\n"
          "  location: class com.x.TelemetryEvent.Type\n"))

# bean_demands: Spring context-boot phrasing normalizes HERE (the engine never reads it)
beans = runner.parse(
    "[ERROR] Tests run: 3, Failures: 0, Errors: 3 -- in x.R2dbcEventLogRepositoryTest\n"
    "java.lang.IllegalStateException: Failed to load ApplicationContext\n"
    "Caused by: org.springframework.beans.factory.UnsatisfiedDependencyException: "
    "Error creating bean with name 'ingressController': Unsatisfied dependency expressed "
    "through constructor parameter 0: No qualifying bean of type "
    "'com.pulsestream.telemetry.ingestion.domain.SampleValidator' available: expected at "
    "least 1 bean which qualifies as autowire candidate. Dependency annotations: {}\n")[7]
check("G18b context-boot bean demand normalized to simple name in bean_demands",
      beans == ["SampleValidator"], str(beans))

# surefire CONSOLE summary style (`Class.method:line » Kind message`) must produce
# NAMED failures: the live T2-003 pair-defect arrived as errors=3 with an EMPTY
# message and coders iterated blind.
console = runner.parse(
    "[ERROR] Tests run: 3, Failures: 0, Errors: 3, Skipped: 0\n"
    "[ERROR]   SampleValidatorTest.validate_sameInputTwice_isDeterministic:18 "
    "\u00bb IllegalArgument validationStatus must not be null\n")
named = [f for f in console[3] if f["test"]]
check("G19 console summary failure lines are named with their message",
      named and "validate_sameInputTwice" in named[0]["test"]
      and "validationStatus must not be null" in named[0]["message"], str(console[3]))
