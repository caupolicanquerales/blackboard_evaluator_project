#!/usr/bin/env python3
"""Re-pin a generated Spring Boot pom to the PLANNED major when start.spring.io retired it.

2026-11 state: the public Initializr serves only Boot 4.x, so a "Spring Boot 3" plan cannot
be generated 1:1. Maven Central still publishes every Boot 3.5.x release, and the drift
between what the generator emits and what a Boot 3 plan needs is SMALL, FIXED and KNOWN:
  1. <parent><version>            -> newest release of the pinned major (live Central lookup)
  2. spring-boot-starter-<x>-test -> the single spring-boot-starter-test (the per-starter
                                     test slices exist only in the 4.x catalog)
  3. --require entries            -> test-scope artifacts the plan names but the generator
                                     catalog no longer offers (e.g. io.projectreactor:reactor-test,
                                     versions BOM-managed, none written)
  4. --companion NAME=group:artifact:major -> a companion library the plan names whose version
                                     property the generator left on a NEWER framework line; re-set
                                     to the newest release of that library's own BOM on the given
                                     major, resolved live from Maven Central (the parent re-pin
                                     alone leaves it there and the tree dies at runtime, not at
                                     test-compile). Coordinates and major are caller-supplied: the
                                     script names no library and no version.
   5. --add group:artifact[:scope]  -> a build coordinate the plan owes, appended WITHOUT a version
                                     (the parent/BOM owns versions; an unmanaged coordinate fails
                                     the whole-pom verification below and reverts itself).
                                     Repeatable, idempotent (an artifact already present is
                                     skipped). This is the lawful route for a build-manifest
                                     augmentation duty: the existing manifest is the TARGET, never
                                     a reason to stop. Coordinates and scope are caller-supplied
                                     plan data: the script names no library.
Everything else (starters, drivers, flyway modules) carries the same coordinates across both
majors and is left untouched. After the rewrite the WHOLE pom is verified with
`mvnw -q -DskipTests test-compile`; ANY failure restores the original bytes, so the board can
never inherit an unproven tree. This scripted transformation is the one sanctioned manifest
edit in the container stage - deterministic, minimal, reversible, machine-verified.

Usage:
  python3 repin-parent.py --project-root <dir> --major 3 [--require test,reactor-test] \
      [--companion NAME=groupId:artifactId:major] \
      [--surefire-timeout 300]
                          [--timeout 600]
Output: one JSON line {status, from, to, changed[], verified, reason?}.
Exit 0 = repinned and verified (or already conforming); 1 = nothing written / verification failed.
Standard library only.
"""
import argparse
import json
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

CENTRAL_BASE = "https://repo1.maven.org/maven2"
BOOT_PARENT = ("org.springframework.boot", "spring-boot-starter-parent")
RELEASE_RE = re.compile(r"^\d+\.\d+\.\d+$")
TEST_SLICE_RE = re.compile(
    r"\s*<dependency>\s*<groupId>org\.springframework\.boot</groupId>\s*"
    r"<artifactId>spring-boot-starter-[\w-]+-test</artifactId>.*?</dependency>", re.S)
STARTER_TEST = ("\n\t\t<dependency>\n\t\t\t<groupId>org.springframework.boot</groupId>\n"
                "\t\t\t<artifactId>spring-boot-starter-test</artifactId>\n"
                "\t\t\t<scope>test</scope>\n\t\t</dependency>")
REQUIRED_ARTIFACTS = {  # plan-side name -> (groupId, artifactId) written without version (BOM-managed)
    "test": ("org.springframework.boot", "spring-boot-starter-test"),
    "reactor-test": ("io.projectreactor", "reactor-test"),
    # The security test aggregate: named by the architect-tier security table's Build
    # coordinates, absent from the Initializr catalog - the SAME class of artifact this
    # table exists for (2026-11-18 live: its absence made the container halt a build-manifest
    # duty mid-flight and a false [done] followed).
    "spring-security-test": ("org.springframework.security", "spring-security-test"),
}

# 4.x-only coordinates -> Boot-3 equivalents, PROVEN live against start.spring.io (2026-11)
# with a green `test-compile`. None = no 3.x equivalent; the feature is carried by an
# artifact the generated pom already keeps (h2console: autoconfig + com.h2database:h2).
# Boot 4 grouped the OAuth2 starters under the `security-` namespace; Boot 3 spells them
# without it (the per-starter `-test` slices are collapsed by rule 2 before this table runs).
CATALOG_MAP_4_TO_3 = {
    "spring-boot-starter-flyway": ("org.flywaydb", "flyway-core"),
    "spring-boot-h2console": None,
    "spring-boot-starter-security-oauth2-resource-server":
        ("org.springframework.boot", "spring-boot-starter-oauth2-resource-server"),
    "spring-boot-starter-security-oauth2-client":
        ("org.springframework.boot", "spring-boot-starter-oauth2-client"),
}


def _major(version: str) -> int:
    try:
        return int(str(version).split(".")[0])
    except ValueError:
        return -1


def _central_versions(group: str, artifact: str) -> list:
    """Every version Maven Central lists for coordinates (groupId, artifactId)."""
    url = f"{CENTRAL_BASE}/{group.replace('.', '/')}/{artifact}/maven-metadata.xml"
    with urllib.request.urlopen(url, timeout=30) as response:
        root = ET.fromstring(response.read())
    return [v.text.strip() for v in root.findall(".//versions/version") if v.text]


def _newest_on_line(versions: list, major: str) -> str:
    """The highest plain `x.y.z` release on `<major>.x` - never a pre-release/suffix."""
    on_line = [v for v in versions if RELEASE_RE.match(v) and v.startswith(f"{major}.")]
    if not on_line:
        raise ValueError(f"Maven Central lists no release {major}.x for the requested coordinates")
    return max(on_line, key=lambda t: tuple(int(p) for p in t.split(".")))


def newest_release(major: str) -> str:
    return _newest_on_line(_central_versions(*BOOT_PARENT), major)


def newest_companion(group: str, artifact: str, major: str) -> str:
    """The newest release of a companion library (its own BOM coordinates) on a framework-
    compatible line. Generic: the caller supplies the coordinates and the major it needs;
    the script names no library and no number - it only asks Central for the newest match."""
    return _newest_on_line(_central_versions(group, artifact), major)


# Sections that may hold a <dependency> or <dependencies> without putting it on the classpath.
_NOT_PROJECT_DEPS = re.compile(r"<!--.*?-->|<dependencyManagement>.*?</dependencyManagement>|"
                               r"<build>.*?</build>|<profiles>.*?</profiles>|"
                               r"<reporting>.*?</reporting>", re.S)


def _project_view(text: str) -> str:
    """The pom with those sections blanked; same length, so match offsets stay valid."""
    return _NOT_PROJECT_DEPS.sub(lambda m: " " * len(m.group(0)), text)


def _has(text: str, artifact: str) -> bool:
    return re.search(rf"<artifactId>\s*{re.escape(artifact)}\s*</artifactId>",
                     _project_view(text)) is not None


def _set_property(text: str, name: str, value: str) -> tuple:
    """Rewrite a `<name>value</name>` pom property in place; (text, changed?).
    The element name is escaped (property keys may carry dots);
    the script never assumes any particular key - the caller names it."""
    pat = re.compile(r"(<" + re.escape(name) + r">\s*)([^<]+?)(\s*</" + re.escape(name) + r">)")
    hit = pat.search(text)
    if not hit:
        return text, False
    return text[:hit.start(2)] + value + text[hit.end(2):], True


def _dependency_block(group: str, artifact: str, scope: str) -> str:
    """One version-less dependency block (the build definition owns versions)."""
    block = ("\n\t\t<dependency>\n\t\t\t<groupId>" + group + "</groupId>\n"
             "\t\t\t<artifactId>" + artifact + "</artifactId>\n")
    if scope and scope != "compile":
        block += "\t\t\t<scope>" + scope + "</scope>\n"
    return block + "\t\t</dependency>"


def _append_dependency(text: str, group: str, artifact: str, scope: str) -> str:
    deps = re.search(r"<dependencies>.*?</dependencies>", _project_view(text), re.S)
    if not deps:
        raise ValueError("pom has no project <dependencies> block")
    close = deps.end() - len("</dependencies>")
    return text[:close] + _dependency_block(group, artifact, scope) + "\n\t" + text[close:]


def parse_add_entry(entry: str) -> tuple:
    """`groupId:artifactId[:scope]` -> (group, artifact, scope). Generic: the caller states
    the coordinates; the script validates SHAPE ONLY (names, allowed scopes), never content."""
    parts = [p.strip() for p in str(entry).split(":")]
    if len(parts) not in (2, 3) or not all(parts[:2]) or any(not re.fullmatch(r"[\w.\-]+", p)
                                                             for p in parts):
        raise ValueError(f"bad coordinate {entry!r}; expected groupId:artifactId[:scope]")
    scope = parts[2] if len(parts) == 3 else "compile"
    if scope not in ("compile", "test", "runtime", "provided"):
        raise ValueError(f"bad scope {scope!r} in {entry!r}; expected compile|test|runtime|provided")
    return parts[0], parts[1], scope


def _append_bom_import(text: str, group: str, artifact: str, version: str) -> str:
    """Insert a `dependencyManagement` BOM import (type=pom, scope=import), creating the block if
    the pom lacks one. `version` is a caller-resolved STABLE release (enforced by parse_bom_entry /
    newest_companion - never a milestone/RC/snapshot); the block is inert text, Maven Central is not
    consulted here. Idempotent: a BOM already imported is never duplicated."""
    block = ("\n\t\t\t\t<dependency>\n\t\t\t\t\t<groupId>" + group + "</groupId>\n"
             "\t\t\t\t\t<artifactId>" + artifact + "</artifactId>\n"
             "\t\t\t\t\t<version>" + version + "</version>\n"
             "\t\t\t\t\t<type>pom</type>\n\t\t\t\t\t<scope>import</scope>\n"
             "\t\t\t\t</dependency>")
    dm = re.search(r"<dependencyManagement>\s*<dependencies>(.*?)</dependencies>\s*"
                   r"</dependencyManagement>", text, re.S)
    if dm:
        close = dm.end(1)
        return text[:close] + block + "\n\t\t\t\t" + text[close:]
    full = ("\n\t<dependencyManagement>\n\t\t<dependencies>" + block +
            "\n\t\t\t\t</dependencies>\n\t</dependencyManagement>\n")
    parent = re.search(r"</parent>\n", text)
    if parent:
        return text[:parent.end()] + full + text[parent.end():]
    deps = re.search(r"<dependencies>", text)
    if deps:
        return text[:deps.start()] + full + text[deps.start():]
    raise ValueError("pom has no <parent> or <dependencies> to anchor a BOM import")


def parse_bom_entry(entry: str) -> tuple:
    """`groupId:artifactId:version` -> (group, artifact, version). The version MUST be a plain
    STABLE release (`x.y.z`) or a bare major (`N`, which the caller resolves live to the newest
    stable on that line). A milestone/RC/beta/snapshot - any suffix on the number - is REFUSED:
    the generated pom may only carry official, framework-compatible releases, never a demo
    version (they break against the pinned Boot BOM). Generic: the caller states the coordinates,
    the script validates SHAPE only, naming no library."""
    parts = [p.strip() for p in str(entry).split(":")]
    if len(parts) != 3 or not all(parts) or not all(re.fullmatch(r"[\w.\-]+", p) for p in parts):
        raise ValueError(f"bad BOM {entry!r}; expected groupId:artifactId:x.y.z-or-major")
    version = parts[2]
    if version.isdigit():                       # bare major -> caller resolves the newest stable
        return parts[0], parts[1], version
    if not RELEASE_RE.fullmatch(version):       # an explicit pin must be a plain stable release
        raise ValueError(f"BOM version {version!r} is not a stable release; use x.y.z or a bare "
                         f"major to resolve the newest stable (no -M/-RC/-SNAPSHOT/-beta)")
    return parts[0], parts[1], version


def transform(text: str, target_version: str, requires: list,
              surefire_timeout: int = 0, companion_versions: dict = None,
              additions: list = None, boms: list = None) -> tuple:
    """Returns (new_text, changed[]) - pure, testable, no I/O."""
    changed = []
    cross_4_to_3 = False
    parent = re.search(r"<parent>.*?</parent>", text, re.S)
    if parent:
        block = parent.group(0)
        current = re.search(r"<version>\s*([^<\s]+)\s*</version>", block)
        if current and current.group(1) != target_version:
            cross_4_to_3 = _major(current.group(1)) == 4 and _major(target_version) == 3
            new_block = block[:current.start(1)] + target_version + block[current.end(1):]
            text = text.replace(block, new_block, 1)
            changed.append(f"parent {current.group(1)} -> {target_version}")
    slices = TEST_SLICE_RE.findall(text)
    if slices:
        first = text.find(slices[0])
        text = text[:first] + STARTER_TEST + text[first + len(slices[0]):]
        for extra in slices[1:]:     # drop the remaining slices (single aggregate replaces all)
            text = text.replace("\n" + extra, "", 1) if ("\n" + extra) in text \
                else text.replace(extra, "", 1)
        changed.append(f"collapsed {len(slices)} starter test-slice(s) into spring-boot-starter-test")
    for name in requires:
        group, artifact = REQUIRED_ARTIFACTS.get(name, (None, name))
        if group is None:
            raise ValueError(f"unknown --require entry {name!r}; only {sorted(REQUIRED_ARTIFACTS)}")
        if not _has(text, artifact):
            text = _append_dependency(text, group, artifact, "test")
            changed.append(f"added test-scope {group}:{artifact}")
    for group, artifact, version in (boms or []):
        if not re.search(rf"<artifactId>\s*{re.escape(artifact)}\s*</artifactId>", text):
            text = _append_bom_import(text, group, artifact, version)
            changed.append(f"bom import {group}:{artifact}:{version}")
    for group, artifact, scope in (additions or []):
        if not _has(text, artifact):
            text = _append_dependency(text, group, artifact, scope)
            changed.append(f"added {scope} {group}:{artifact}")
    if cross_4_to_3:
        for artifact, repl in CATALOG_MAP_4_TO_3.items():
            pattern = re.compile(
                r"\s*<dependency>\s*<groupId>org\.springframework\.boot</groupId>\s*<artifactId>"
                + re.escape(artifact) + r"</artifactId>.*?</dependency>", re.S)
            if not pattern.search(text):
                continue
            if repl is None:
                text = pattern.sub("", text, count=1)
                changed.append(f"dropped 4.x-only {artifact}")
            else:
                group, target_artifact = repl
                text = pattern.sub("\n\t\t<dependency>\n\t\t\t<groupId>" + group + "</groupId>\n"
                                   "\t\t\t<artifactId>" + target_artifact + "</artifactId>\n\t\t</dependency>",
                                   text, count=1)
                changed.append(f"4.x-only {artifact} -> {group}:{target_artifact}")
    if companion_versions:
        # Companion libraries (a BOM the plan names whose release must track the pinned
        # framework major, e.g. the AI layer under a re-pinned Boot). The parent re-pin alone
        # leaves such a property on the generator's newer line: the tree still test-compiles
        # but dies at RUNTIME on an API the pinned framework does not have. Resolved live,
        # property by property, from the caller-supplied coordinates - no library is named here.
        for prop, ver in companion_versions.items():
            text, did = _set_property(text, prop, ver)
            if did:
                changed.append(f"companion {prop} -> {ver}")
    if surefire_timeout and int(surefire_timeout) > 0:
        # The scaffold-intent test-run guardrail (a hung test must fail fast, never
        # freeze the suite). The generator emits no surefire block and hand-editing is
        # forbidden - without THIS scripted addition the requirement had no sanctioned
        # route and stage 0 deadlocked (live 2026-11-16 14:01: the container agent
        # generated a green project, could not add the guardrail, refused to deliver,
        # and the run died fatal on 'pom.xml was not created').
        updated = _add_surefire_timeout(text, int(surefire_timeout))
        if updated != text:
            text = updated
            changed.append(f"surefire forkedProcessTimeoutInSeconds={int(surefire_timeout)}")
    return text, changed


def _add_surefire_timeout(text: str, timeout: int) -> str:
    if "<forkedProcessTimeoutInSeconds>" in text:
        return text
    plugin = ("<plugin>\n"
              "\t\t\t\t<groupId>org.apache.maven.plugins</groupId>\n"
              "\t\t\t\t<artifactId>maven-surefire-plugin</artifactId>\n"
              "\t\t\t\t<configuration>\n"
              f"\t\t\t\t\t<forkedProcessTimeoutInSeconds>{timeout}</forkedProcessTimeoutInSeconds>\n"
              "\t\t\t\t</configuration>\n"
              "\t\t\t</plugin>")
    plugins = re.search(r"([ \t]*)<plugins>(.*?)</plugins>", text, re.S)
    if plugins:
        indent = plugins.group(1)
        return text[:plugins.end(2)] + "\n" + indent + plugin + text[plugins.end(2):]
    build = re.search(r"([ \t]*)<build>(.*?)</build>", text, re.S)
    if build:
        block = "\n\t\t<plugins>\n\t\t\t" + plugin + "\n\t\t</plugins>"
        return text[:build.end(2)] + block + text[build.end(2):]
    wrapper = ("\n\t<build>\n\t\t<plugins>\n\t\t\t" + plugin
               + "\n\t\t</plugins>\n\t</build>\n")
    return text.replace("</project>", wrapper + "</project>", 1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project-root", required=True)
    ap.add_argument("--major", required=True, help="planned framework pin: a major (3) resolves"
                                                  " to its newest release, x.y.z is exact")
    ap.add_argument("--require", default="", help="comma list of test artifacts the plan names"
                                                  " but the generator catalog may lack"
                                                  " (test, reactor-test, spring-security-test)")
    ap.add_argument("--companion", action="append", default=[],
                    help="re-pin a companion library's version property to the newest release"
                         " of its own BOM on a framework-compatible line: "
                         "NAME=groupId:artifactId:major (resolved live from Maven Central, the"
                         " same way --major resolves the parent). Use when the generator emitted"
                         " a companion version for a NEWER framework major than the plan pins -"
                         " the parent re-pin alone leaves it there and the tree dies at runtime."
                         " Repeatable. The script names no library: the caller states the"
                         " coordinates and the compatible major it needs.")
    ap.add_argument("--add", action="append", default=[],
                    help="append a build coordinate the plan owes to the existing pom:"
                         " groupId:artifactId[:scope] (scope default compile; no version is"
                         " written - the parent/BOM owns it, and an unmanaged coordinate fails"
                         " verification and reverts). Repeatable, idempotent. Use for a"
                         " build-manifest augmentation duty: the task's build_coordinates rows"
                         " are the caller; the script names no library.")
    ap.add_argument("--bom", action="append", default=[],
                    help="import a dependencyManagement BOM the plan owes (a library the Boot"
                         " parent/BOM does not manage - e.g. the AI layer): groupId:artifactId:"
                         "version, where version is a bare major (resolved live to the newest"
                         " STABLE release on that line) or a plain x.y.z. A milestone/RC/beta/"
                         "snapshot version is REFUSED - the pom carries only official, compatible"
                         " releases. Repeatable, idempotent; creates <dependencyManagement> if"
                         " absent. The caller states the coordinates; the script names no library.")
    ap.add_argument("--surefire-timeout", type=int, default=0,
                    help="seconds for maven-surefire forkedProcessTimeoutInSeconds (the"
                         " scaffold-intent test-run guardrail); 0 = leave the pom untouched")
    ap.add_argument("--timeout", type=int, default=600)
    args = ap.parse_args()

    root = Path(args.project_root).expanduser().resolve()
    pom = root / "pom.xml"
    out = {"status": "error", "from": "", "to": "", "changed": [], "verified": False}
    if not pom.is_file():
        out["reason"] = f"no pom.xml under {root}"
        print(json.dumps(out))
        return 1
    original = pom.read_text(encoding="utf-8")
    try:
        # a full x.y.z pin is exact; a bare major means the newest release on that line
        target = args.major if RELEASE_RE.match(args.major) else newest_release(args.major)
    except (OSError, ValueError, ET.ParseError) as exc:
        out["reason"] = f"central metadata lookup failed: {exc}"
        print(json.dumps(out))
        return 1
    parent = re.search(r"<parent>.*?</parent>", original, re.S)
    current = re.search(r"<version>\s*([^<\s]+)\s*</version>", parent.group(0)) if parent else None
    out["from"] = current.group(1) if current else ""
    out["to"] = target
    requires = [r.strip() for r in args.require.split(",") if r.strip()]
    additions = []
    try:
        additions = [parse_add_entry(entry) for entry in args.add]
    except ValueError as exc:
        out["reason"] = str(exc)
        print(json.dumps(out))
        return 1
    companion_versions = {}
    for entry in args.companion:
        name, sep, rest = entry.partition("=")
        coords = rest.split(":")
        if not sep or len(coords) != 3 or not name.strip():
            out["reason"] = f"bad --companion {entry!r}; expected NAME=groupId:artifactId:major"
            print(json.dumps(out))
            return 1
        group, artifact, cmajor = (c.strip() for c in coords)
        try:
            companion_versions[name.strip()] = newest_companion(group, artifact, cmajor)
        except (OSError, ValueError, ET.ParseError) as exc:
            out["reason"] = f"companion {name.strip()} central lookup failed: {exc}"
            print(json.dumps(out))
            return 1
    boms = []
    for entry in args.bom:
        try:
            group, artifact, version = parse_bom_entry(entry)     # refuses a pre-release pin
        except ValueError as exc:
            out["reason"] = str(exc)
            print(json.dumps(out))
            return 1
        if version.isdigit():                                     # bare major -> newest STABLE
            try:
                version = newest_companion(group, artifact, version)
            except (OSError, ValueError, ET.ParseError) as exc:
                out["reason"] = f"bom {artifact} central lookup failed: {exc}"
                print(json.dumps(out))
                return 1
        boms.append((group, artifact, version))
    try:
        new_text, changed = transform(original, target, requires,
                                      surefire_timeout=args.surefire_timeout,
                                      companion_versions=companion_versions,
                                      additions=additions, boms=boms)
    except ValueError as exc:
        out["reason"] = str(exc)
        print(json.dumps(out))
        return 1
    out["changed"] = changed
    if not changed:
        out["status"], out["verified"] = "ok", True      # already conforming
        print(json.dumps(out))
        return 0
    pom.write_text(new_text, encoding="utf-8")

    wrapper = root / "mvnw"
    runner = None
    if wrapper.is_file() and any(root.glob(".mvn/wrapper/maven-wrapper.properties")):
        wrapper.chmod(wrapper.stat().st_mode | 0o755)
        runner = [str(wrapper)]
    else:
        import shutil as _shutil
        system_mvn = _shutil.which("mvn")
        if system_mvn:
            runner = [system_mvn]
    if runner is None:
        pom.write_text(original, encoding="utf-8")
        out["reason"] = ("verification could not run: no usable mvnw (missing .mvn/wrapper/) "
                         "and no system mvn on PATH; pom reverted")
        print(json.dumps(out))
        return 1
    try:
        built = subprocess.run(runner + ["-q", "-DskipTests", "test-compile"],
                               cwd=str(root), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, timeout=args.timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        pom.write_text(original, encoding="utf-8")
        out["reason"] = f"verification could not run: {exc}; pom reverted"
        print(json.dumps(out))
        return 1
    if built.returncode != 0:
        pom.write_text(original, encoding="utf-8")
        noise = ("Help 1", "re-run Maven", "Re-run Maven", "stack trace", "debug logging",
                 "possible solutions", "articles:")
        lines = [line.strip()[:180] for line in (built.stdout or "").splitlines()
                 if "ERROR" in line and not any(n in line for n in noise) and len(line.strip()) > 25]
        out["reason"] = (f"repin verification failed (pom reverted to {out['from']}): "
                         + " | ".join(lines[:4])[:400])
        print(json.dumps(out))
        return 1
    out["status"], out["verified"] = "ok", True
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
