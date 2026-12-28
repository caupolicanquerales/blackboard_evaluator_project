package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.records.OperationSpec;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Random;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Seeded operations over annotated, throwing members next to a nested type, in LF and CRLF files:
 * the result is javac-clean, keeps its line ending, leaves untouched members verbatim, and
 * re-running an additive or removing operation changes nothing.
 */
class OperationFuzzTest {

    private static final long SEED = 20261228L;
    private static final int CASES = 120;

    @TempDir
    Path dir;

    private static String method(int id) {
        return "    @Deprecated\n    public int m" + id + "() throws java.io.IOException {\n        return " + id
            + ";\n    }\n";
    }

    @Test
    void randomOperations_keepEverythingTheyDoNotTarget() throws IOException {
        Random random = new Random(SEED);
        List<String> failures = new ArrayList<>();

        for (int c = 0; c < CASES; c++) {
            String type = "T" + c;
            int count = 2 + random.nextInt(3);
            int victim = random.nextInt(count);
            String eol = random.nextBoolean() ? "\n" : "\r\n";
            StringBuilder source = new StringBuilder("public class " + type + " {\n");
            for (int i = 0; i < count; i++) {
                source.append(method(i)).append('\n');
            }
            source.append("    static class Nested {\n        int keep;\n    }\n}\n");
            Path file = dir.resolve(type + ".java");
            Files.writeString(file, source.toString().replace("\n", eol));

            String signature = "int m" + victim + "()";
            String body = "public int m" + victim + "() throws java.io.IOException { return -1; }";
            OperationSpec operation = switch (random.nextInt(4)) {
                case 0 -> new OperationSpec("REMOVE", null, signature, null);
                case 1 -> new OperationSpec("RENAME", null, signature, "renamed");
                case 2 -> new OperationSpec("PATCH", body, null, null);
                default -> new OperationSpec("REPLACE", body, null, null);
            };
            String label = "seed=" + SEED + " case=" + c + " " + operation + " eol=" + eol.length();
            CoderChangesPayload payload = new ObjectMapper().convertValue(
                Map.of("targetFile", "x.java", "export", type, "operations", List.of(operation)),
                CoderChangesPayload.class);

            try {
                JavaASTWeaver.weave(file, payload);
                String woven = Files.readString(file);
                String normalized = woven.replace("\r\n", "\n");

                if (!new SyntaxGate().problems(woven).isEmpty()) {
                    failures.add(label + " not javac-clean: " + new SyntaxGate().problems(woven));
                }
                if (eol.length() == 2 && woven.replace("\r\n", "").contains("\n")) {
                    failures.add(label + " mixed line endings");
                }
                for (int i = 0; i < count; i++) {
                    if (i != victim && !normalized.contains(method(i))) {
                        failures.add(label + " altered untouched member m" + i);
                    }
                }
                if (!normalized.contains("    static class Nested {\n        int keep;\n    }\n")) {
                    failures.add(label + " altered the nested type");
                }
                if (!"RENAME".equals(operation.op())) {
                    JavaASTWeaver.weave(file, payload);
                    if (!Files.readString(file).equals(woven)) {
                        failures.add(label + " not idempotent");
                    }
                }
            } catch (RuntimeException ex) {
                failures.add(label + " threw " + ex);
            }
        }

        assertThat(failures).isEmpty();
    }
}
