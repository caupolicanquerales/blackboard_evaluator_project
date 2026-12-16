# --- P. scaffold tooling: the repin script's surefire guardrail (live 2026-11-16
#    14:01: the stage-0 intent demanded a test-run timeout guardrail, NO sanctioned
#    tool could add it - the generator has no option, hand-editing the pom is
#    forbidden - so the container agent correctly refused to deliver an incomplete
#    scaffold and the whole run died fatal on 'pom.xml was not created'. The one
#    sanctioned pom editor now carries the capability.)
import xml.etree.ElementTree as _ET
repin = load_module(REPO / ".opencode" / "skills" / "mcp-server-alternatives" /
                    "mcp-server-springboot" / "repin-parent.py", "repin_parent")
POM_WITH_PLUGINS = ('<project>\n\t<build>\n\t\t<plugins>\n\t\t\t<plugin>'
                    '<artifactId>spring-boot-maven-plugin</artifactId></plugin>\n'
                    '\t\t</plugins>\n\t</build>\n</project>')
out_p, ch_p = repin.transform(POM_WITH_PLUGINS, "3.5.16", [], surefire_timeout=300)
_ET.fromstring(out_p)
check("P1 the sanctioned scaffold script adds forkedProcessTimeoutInSeconds when the "
      "plan names a test-run guardrail (agents never hand-edit the pom)",
      ch_p == ["surefire forkedProcessTimeoutInSeconds=300"]
      and "<forkedProcessTimeoutInSeconds>300</forkedProcessTimeoutInSeconds>" in out_p
      and "spring-boot-maven-plugin" in out_p)
out_p2, ch_p2 = repin.transform(out_p, "3.5.16", [], surefire_timeout=300)
check("P2 idempotent: the guardrail is never duplicated on a re-run",
      ch_p2 == [] and out_p2 == out_p)
POM_NO_BUILD = '<project><modelVersion>4.0.0</modelVersion></project>'
out_p3, ch_p3 = repin.transform(POM_NO_BUILD, "3.5.16", [], surefire_timeout=120)
_ET.fromstring(out_p3)
check("P3 a pom without any <build> receives the full block (valid XML both ways)",
      ch_p3 and "<build><plugins>" in out_p3.replace("\n\t", "").replace("\t", "")
      or "<build>" in out_p3)
out_p4, ch_p4 = repin.transform(POM_WITH_PLUGINS, "3.5.16", [])
check("P4 timeout=0 keeps a plain re-pin pure (no unrequested pom edits)", ch_p4 == [])
_POM_WITH_DEPS = ('<project><dependencies><dependency><groupId>org.springframework.boot</groupId>'
                  '<artifactId>spring-boot-starter-webflux</artifactId></dependency>'
                  '</dependencies></project>')
out_p5, ch_p5 = repin.transform(_POM_WITH_DEPS, "3.5.16", ["spring-security-test"])
_ET.fromstring(out_p5)
_sec_decl = out_p5.split("<artifactId>spring-security-test</artifactId>")[0].split("<dependency>")[-1]
_sec_after = out_p5.split("<artifactId>spring-security-test</artifactId>")[1][:90]
check("P4b the require table carries spring-security-test as a BOM-managed test-scope entry "
      "(2026-11-18 live: the architect-tier table ordered --require for it while the script "
      "knew only test and reactor-test; the container halted honestly, and the engine's "
      "existence guard marked that halt as done)",
      "org.springframework.security" in _sec_decl and "<version>" not in _sec_decl
      and "<scope>test</scope>" in _sec_after and any("spring-security-test" in c for c in ch_p5))
# --- P5. build-manifest AUGMENTATION via --add: the engine queues a stage-0 manifest duty
#         whose owed coordinates are not scaffold-generation work, so the role law's
#         existing-manifest stop and a generate-only skill leave the duty with no delivery
#         surface - honest refusals, then a park. The sanctioned pom editor carries a
#         generic coordinate-append: caller rows in, BOM-managed block out.
def _raises(fn, arg):
    try:
        fn(arg)
        return False
    except ValueError:
        return True
_adds = [repin.parse_add_entry("org.example:lib-a"),
         repin.parse_add_entry("org.example:lib-b:test")]
_out_a, _ch_a = repin.transform(_POM_WITH_DEPS, "3.5.16", [], additions=_adds)
_ET.fromstring(_out_a)
_a_block = _out_a.split("<artifactId>lib-a</artifactId>")[1][:120]
_b_after = _out_a.split("<artifactId>lib-b</artifactId>")[1][:90]
check("P5 --add appends caller-supplied coordinates version-less (compile carries no scope tag, "
      "test scope is written), naming no library in the script",
      _ch_a == ["added compile org.example:lib-a", "added test org.example:lib-b"]
      and "<version>" not in _a_block and "<scope>" not in _a_block.split("</dependency>")[0]
      and "<scope>test</scope>" in _b_after)
_out_a2, _ch_a2 = repin.transform(_out_a, "3.5.16", [], additions=_adds)
check("P5b --add is idempotent: an owed artifact already present is never duplicated",
      _ch_a2 == [] and _out_a2 == _out_a)
check("P5c coordinate SHAPE is validated generically (malformed entries refused, names never)",
      all(_raises(repin.parse_add_entry, bad) for bad in
          ("only-one-part", "a:b:weird", "a::test", "a:b:c:d")))


sys.path.insert(0, str(REPO / "witness"))
import ddd  # noqa: E402
import settings as engine_settings  # noqa: E402
ddd_writer = load_module(REPO / ".opencode/skills/read-write-file-ddd/writer-file/scripts/writer_file.py", "ddd_writer")
