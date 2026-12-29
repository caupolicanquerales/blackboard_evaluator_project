# --- M. scaffold-tooling AGNOSTIC invariant: EVERY mcp-server-alternatives scaffold skill must
#         ship a sanctioned build-manifest delivery tool. A build-manifest duty (a stage-0 record
#         whose export is the build-manifest marker) adds the plan's owed coordinates to the
#         DELIVERED build file; the role law forbids hand-editing a manifest, so the skill's own
#         machine-verified, self-reverting coordinate-append tool is the only lawful delivery
#         surface. Spring Boot has repin-parent.py; FastAPI append-requirements.py; NestJS
#         append-package.py. A stack that lacks one deadlocks its build-manifest duties in a LIVE
#         run (the agent honestly refuses, the gate parks the domain) - which is exactly what this
#         guard catches at gauntlet time, cheaply. Detection is by CLI surface (--project-root +
#         --add), not by a hardcoded name list, so it stays agnostic to how many stacks exist.
alt = REPO / ".opencode" / "skills" / "mcp-server-alternatives"
_skills = sorted(p for p in alt.iterdir() if p.is_dir() and not p.name.startswith("_"))
check("M0 mcp-server-alternatives has scaffold skills to guard", bool(_skills), str(alt))
for skill in _skills:
    scripts = list(skill.glob("*.py"))
    sources = {s: s.read_text(encoding="utf-8", errors="ignore") for s in scripts}
    tools = [s for s, txt in sources.items()
             if "--project-root" in txt and "--add" in txt]
    check(f"M1 {skill.name}: ships a sanctioned coordinate-append manifest tool",
          bool(tools), f"scripts={[s.name for s in scripts]}")
    md = skill / "SKILL.md"
    md_txt = md.read_text(encoding="utf-8", errors="ignore") if md.is_file() else ""
    check(f"M2 {skill.name}: SKILL.md advertises the tool (the agent discovers it there)",
          any(t.name in md_txt for t in tools),
          f"tools={[t.name for t in tools]}")
    for t in tools:
        run = subprocess.run([sys.executable, str(t), "--help"],
                             capture_output=True, text=True, timeout=60)
        ok = run.returncode == 0 and "--add" in run.stdout and "--project-root" in run.stdout
        check(f"M3 {skill.name}/{t.name}: runs and exposes the --add / --project-root surface",
              ok, (run.stderr or run.stdout).strip()[:120])
        # a machine-verified tool must be able to REVERT (it restores original bytes on failure)
        txt = sources[t]
        check(f"M4 {skill.name}/{t.name}: carries a revert path (original bytes / unlink on fail)",
              any(w in txt for w in ("original", "revert", "restore")), "")
