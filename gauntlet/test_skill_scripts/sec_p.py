# --- P. scaffold tooling: the repin script's surefire guardrail. A stage-0 intent
#    may demand a test-run timeout guardrail: the generator has no option for it and
#    hand-editing the pom is forbidden, so the one sanctioned pom editor carries the
#    capability.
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
check("P4b the require table carries spring-security-test as a BOM-managed test-scope entry",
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
# --- P6. Boot-4 -> Boot-3 starter RENAME during the sanctioned re-pin: a starter renamed
#         in Boot 4 has no Boot-3 BOM version, so verification would fail and revert the
#         pom. The coordinate map is data; the script names no other library.
_POM_BOOT4 = ('<project><parent><groupId>org.springframework.boot</groupId>'
              '<artifactId>spring-boot-starter-parent</artifactId><version>4.2.1</version></parent>'
              '<dependencies>'
              '<dependency><groupId>org.springframework.boot</groupId>'
              '<artifactId>spring-boot-starter-security-oauth2-resource-server</artifactId></dependency>'
              '<dependency><groupId>org.springframework.boot</groupId>'
              '<artifactId>spring-boot-starter-flyway</artifactId></dependency>'
              '</dependencies></project>')
_out43, _ch43 = repin.transform(_POM_BOOT4, "3.5.16", [])
_ET.fromstring(_out43)
check("P6 a Boot-4 starter the catalog renamed maps to its Boot-3 coordinate on the 4->3 re-pin "
      "(else the pom is reverted): the renamed artifact is present, the Boot-4 spelling is gone, the "
      "existing flyway row still applies, and the change is reported",
      "<artifactId>spring-boot-starter-oauth2-resource-server</artifactId>" in _out43
      and "spring-boot-starter-security-oauth2-resource-server" not in _out43
      and "flyway-core" in _out43
      and any("oauth2-resource-server" in c for c in _ch43))
# and a same-major pin (4 -> 4) leaves the coordinates untouched: the map is a downgrade step only
_out44, _ch44 = repin.transform(_POM_BOOT4, "4.2.1", [])
check("P6b the 4->3 rename is applied ONLY across the major boundary (same-major re-pin is pure)",
      "spring-boot-starter-security-oauth2-resource-server" in _out44 and _ch44 == [])
# --- P7. BOM import for a non-Boot-managed library (one with its own BOM, not in the Boot
#         parent, cannot be added version-less). The editor imports a dependencyManagement BOM,
#         idempotent, and REFUSES any pre-release - the pom carries only official stable releases.
_pom7 = ('<project><parent><groupId>org.springframework.boot</groupId><artifactId>'
         'spring-boot-starter-parent</artifactId><version>4.2.1</version></parent>'
         '<dependencies><dependency><groupId>org.springframework.boot</groupId>'
         '<artifactId>spring-boot-starter-webflux</artifactId></dependency></dependencies></project>')
_out7, _ch7 = repin.transform(_pom7, "3.5.16", [],
                              boms=[("org.springframework.ai", "spring-ai-bom", "1.0.1")],
                              additions=[("org.springframework.ai",
                                          "spring-ai-starter-model-openai", "compile")])
_ET.fromstring(_out7)
check("P7 --bom imports a dependencyManagement BOM (stable) so a version-less starter is managed; "
      "idempotent",
      "<dependencyManagement>" in _out7 and "<scope>import</scope>" in _out7
      and "<type>pom</type>" in _out7 and "spring-ai-bom" in _out7
      and "<version>" not in _out7.split("spring-ai-starter-model-openai")[0].split("<dependency>")[-1]
      and any("bom import" in c for c in _ch7)
      and repin.transform(_out7, "3.5.16", [],
                          boms=[("org.springframework.ai", "spring-ai-bom", "1.0.1")])[1] == [])
check("P7b a pre-release BOM pin is REFUSED (no milestone/RC/beta/snapshot ever reaches the pom)",
      all(_raises(repin.parse_bom_entry, bad) for bad in
          ("g:a:1.0.0-M1", "g:a:1.0.0-RC1", "g:a:2.0.0-SNAPSHOT", "g:a:1.0.0-beta")))
_bom_first, _ = repin.transform(
    "<project><parent><version>3.5.16</version></parent>\n<dependencies></dependencies></project>",
    "3.5.16", [], boms=[("org.example", "lib-bom", "1.0.0")],
    additions=[("org.example", "lib-bom", "compile"), ("org.example", "lib-a", "compile")])
_effective = _ET.fromstring(_bom_first).findall("dependencies/dependency/artifactId")
check("P7c a coordinate added after a BOM import lands in the project <dependencies>, never "
      "in dependencyManagement (where it would silently stay off the classpath)",
      [e.text for e in _effective] == ["lib-bom", "lib-a"])


sys.path.insert(0, str(REPO / "witness"))
import ddd  # noqa: E402
import settings as engine_settings  # noqa: E402
ddd_writer = load_module(REPO / ".opencode/skills/read-write-file-ddd/writer-file/scripts/writer_file.py", "ddd_writer")
# --- P8. the AI architect table is machine-parseable: `_digest_build_coordinates` reads
#         pipe rows, so a prose "Build coordinates" section would yield [] and the library
#         would never reach the build-manifest. The table format is the contract.
_ai_rows = ddd._digest_build_coordinates(
    ".opencode/skills/tech-stack-architect/spring-ai-architect/SKILL.md")
check("P8 spring-ai build coordinates are a parseable pipe-table (BOM + starter reach the manifest)",
      any("spring-ai-bom" in "".join(r) for r in _ai_rows)
      and any("spring-ai-starter-model" in "".join(r) for r in _ai_rows)
      and len(_ai_rows) >= 2)

