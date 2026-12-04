# --- K5: the text writer accepts MULTI-document YAML (seed-002 rerun T2-001) ---
# safe_load refused the profiled config the plan and the frozen test require;
# the write gate must validate the exact surface Spring/SnakeYAML parse: loadAll.
text_exec = REPO / ".opencode/skills/code-weaver-dispatcher/builders/_text_write_exec.py"
wroot = base / "wroot"; wroot.mkdir(parents=True, exist_ok=True)
def weave(body):
    p = wroot / "changes.json"
    p.write_text(json.dumps({"body": body, "targetFile": "src/main/resources/application.yml"}),
                 encoding="utf-8")
    r = subprocess.run([sys.executable, str(text_exec), str(p), str(wroot)],
                       capture_output=True, text=True)
    return r.returncode, r.stdout
ok_multi, out_multi = weave("spring.application.name: x\n---\nspring:\n  config:\n"
                            "    activate:\n      on-profile: test\n  flyway:\n"
                            "    enabled: false\n")
check("K5 multi-document YAML payload WEAVES (profiled config was 'not parseable', "
      "making a correct plan unweavable, T2-001)", out_multi.find('"status": "ok"') >= 0
      and ok_multi == 0, out_multi.strip()[:200])
ok_broken, out_broken = weave("a: [1, 2\n")
check("K6 broken YAML is still refused", ok_broken == 1 and "not parseable" in out_broken,
      out_broken.strip()[:120])
