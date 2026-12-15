package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Random;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Property layer: randomized member combinations must satisfy, for every generated case,
 *
 *   1. the woven file is javac-clean (no syntax/structural problems),
 *   2. idempotency — re-weaving the same payload is a {@code no_op} (weave(weave(x)) == weave(x)),
 *   3. byte-preservation — an additive weave never alters or drops a line that was already there.
 *
 * Seeded and therefore reproducible; the seed and case count print on failure. This locks in the
 * genericity guarantee the example-based suite demonstrates: no shape slips through the one
 * ladder / one identity / one merge / one renderer.
 */
class PropertyFuzzTest {

    /** Fixed seed so a red is reproducible; bump to explore a wider space. */
    private static final long SEED = 20261215L;
    private static final int CASES = 160;

    @TempDir
    Path dir;

    private static final String[] KINDS = {"class", "enum", "interface", "record"};

    // Self-contained member shapes: no external types, unique names, and kind-legal
    // (records and interfaces cannot declare instance fields) -> always javac-clean.
    private String member(String kind, int id, Random r) {
        String name = "m" + id;
        if ("interface".equals(kind)) {
            return switch (r.nextInt(3)) {
                case 0 -> "default int " + name + "() { return " + id + "; }";
                case 1 -> "int " + name + "();";
                default -> "int C" + id + " = " + id + ";";   // legal: an interface field is a public static final
            };
        }
        if ("record".equals(kind)) {
            return switch (r.nextInt(3)) {                 // records: methods and static fields only
                case 0 -> "public int " + name + "() { return " + id + "; }";
                case 1 -> "static java.lang.String s" + id + " = \"" + id + "\";";
                default -> "public static final int C" + id + " = " + id + ";";
            };
        }
        return switch (r.nextInt(4)) {                     // class and enum: full member set
            case 0 -> "public int " + name + "() { return " + id + "; }";
            case 1 -> "int f" + id + " = " + id + ";";
            case 2 -> "static java.lang.String s" + id + " = \"" + id + "\";";
            default -> "private final java.util.List<java.lang.String> l" + id + " = new java.util.ArrayList<>();";
        };
    }

    /** Build a valid source file of the given kind with `count` random members. */
    private String build(String kind, String type, int count, Random r) {
        StringBuilder sb = new StringBuilder();
        if ("enum".equals(kind)) {
            sb.append("public enum ").append(type).append(" {\n");
            for (int i = 0; i < Math.max(1, count / 2); i++) {
                sb.append("    K").append(i).append(i == Math.max(1, count / 2) - 1 ? ";" : ",").append("\n");
            }
        } else if ("interface".equals(kind)) {
            sb.append("public interface ").append(type).append(" {\n");
        } else if ("record".equals(kind)) {
            sb.append("public record ").append(type).append("(int a) {\n");
        } else {
            sb.append("public class ").append(type).append(" {\n");
        }
        for (int i = 0; i < count; i++) {
            sb.append("    ").append(member(kind, i, r)).append("\n");
        }
        return sb.append("}\n").toString();
    }

    private static CoderChangesPayload members(String export, String kind, String... texts) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, List.of(texts),
            null, null, null, null, null, null, null, null, null);
    }

    @Test
    void randomMemberCombinations_areIdempotentJavacCleanAndPreserveUntouchedLines() throws IOException {
        Random r = new Random(SEED);
        List<String> failures = new ArrayList<>();
        int checked = 0;

        for (int c = 0; c < CASES; c++) {
            String kind = KINDS[r.nextInt(KINDS.length)];
            String type = "T" + c;
            int seedMembers = r.nextInt(4);                 // 0..3 existing members
            int additions = 1 + r.nextInt(3);               // 1..3 members added this weave
            Path file = dir.resolve(type + ".java");
            String original = build(kind, type, seedMembers, r);
            Files.writeString(file, original);

            List<String> added = new ArrayList<>();
            int idBase = 1000;
            for (int a = 0; a < additions; a++) {
                added.add(member(kind, idBase + a, r));
            }

            try {
                WeaveResult first = JavaASTWeaver.weave(file, members(type, kind, added.toArray(String[]::new)));
                String woven = Files.readString(file);

                // 1. javac-clean
                List<String> problems = new SyntaxGate().problems(woven);
                if (!problems.isEmpty()) {
                    failures.add(caseLabel(c, kind, added) + " NOT javac-clean: " + problems);
                }

                // 3. additive weave preserves every original line
                Set<String> kept = new LinkedHashSet<>();
                for (String line : original.split("\n")) {
                    if (!line.isBlank()) {
                        kept.add(line.stripTrailing());
                    }
                }
                Set<String> wovenLines = new LinkedHashSet<>();
                for (String line : woven.split("\n")) {
                    if (!line.isBlank()) {
                        wovenLines.add(line.stripTrailing());
                    }
                }
                for (String line : kept) {
                    if (!wovenLines.contains(line)) {
                        failures.add(caseLabel(c, kind, added) + " LOST/MUTATED original line: '" + line + "'");
                    }
                }

                // 2. idempotency
                WeaveResult second = JavaASTWeaver.weave(file, members(type, kind, added.toArray(String[]::new)));
                if (!"no_op".equals(second.status())) {
                    failures.add(caseLabel(c, kind, added) + " NOT idempotent: 2nd weave was '" + second.status()
                        + "' first='" + first.status() + "'");
                }
                checked++;
            } catch (RuntimeException ex) {
                failures.add(caseLabel(c, kind, added) + " THREW " + ex.getClass().getSimpleName() + ": "
                    + ex.getMessage());
            }
        }

        assertThat(failures)
            .as("seed=" + SEED + " cases=" + checked + "/" + CASES + " — random member combinations must be"
                + " javac-clean, idempotent and preserve untouched lines")
            .isEmpty();
    }

    private static String caseLabel(int c, String kind, List<String> added) {
        return "[seed=" + SEED + " case=" + c + " kind=" + kind + " add=" + added + "]";
    }
}
