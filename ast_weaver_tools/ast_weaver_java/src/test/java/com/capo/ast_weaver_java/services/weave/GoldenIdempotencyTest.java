package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;

/** Golden matrix: weave(weave(x)) == weave(x) for every Java kind, CRLF files and commented files. */
class GoldenIdempotencyTest {

    @TempDir
    Path dir;

    private record Case(String export, String kind, String method, String signature, String returns,
            List<String> members, List<String> imports, String body, String extendsType,
            List<String> implementsTypes, List<String> permits) {

        CoderChangesPayload payload() {
            return new CoderChangesPayload("t", "ignored.java", export, method, "java", signature, returns, kind,
                members, imports, body, List.of(), List.of(), extendsType, implementsTypes, permits);
        }

        String fileName() {
            return PayloadNames.typePath(export).get(0) + ".java";
        }

        @Override
        public String toString() {
            return kind + ":" + export;
        }
    }

    static Stream<Case> kinds() {
        return Stream.of(
            new Case("com.x.Account", "class", "balance", "balance()", "int",
                List.of("private int total;"), List.of("java.util.List"), "return total;", "", List.of("Runnable"),
                List.of()),
            new Case("com.x.Store", "interface", "save", "save(String id)", "void",
                List.of(), List.of(), "", "", List.of(), List.of()),
            new Case("com.x.Color", "enum", "label", "label()", "String",
                List.of("RED", "GREEN"), List.of(), "return name();", "", List.of(), List.of()),
            new Case("com.x.Point", "record", "Point", "Point(int x, int y)", "void",
                List.of("int x", "int y"), List.of(),
                "if (x < 0) { throw new IllegalArgumentException(\"x\"); }", "", List.of(), List.of()),
            new Case("com.x.BoomException", "exception", "BoomException", "BoomException(String m)", "void",
                List.of(), List.of(), "super(m);", "IllegalStateException", List.of(), List.of()),
            new Case("com.x.Marker", "annotation", "value", "value()", "String",
                List.of("String value();"), List.of(), "", "", List.of(), List.of()),
            new Case("com.x.Box<T>", "class", "get", "get()", "T",
                List.of(), List.of(), "return null;", "", List.of(), List.of()),
            new Case("com.x.Shape", "interface", "area", "area()", "double",
                List.of(), List.of(), "", "", List.of(), List.of("Circle", "Square")),
            new Case("com.x.Outer.Inner", "class", "run", "run()", "void",
                List.of(), List.of(), "return;", "", List.of(), List.of()));
    }

    @ParameterizedTest
    @MethodSource("kinds")
    void secondWeaveIsANoOpWithIdenticalBytes(Case spec) throws IOException {
        Path file = dir.resolve(spec.fileName());

        WeaveResult first = JavaASTWeaver.weave(file, spec.payload());
        String afterFirst = Files.readString(file);
        WeaveResult second = JavaASTWeaver.weave(file, spec.payload());

        assertThat(first.status()).isEqualTo("applied");
        assertThat(second.status()).as("second weave of %s", spec).isEqualTo("no_op");
        assertThat(Files.readString(file)).isEqualTo(afterFirst);
        assertThat(new SyntaxGate().problems(afterFirst)).isEmpty();
    }

    @ParameterizedTest
    @MethodSource("kinds")
    void crlfFileReweavesAsNoOpAndKeepsItsLineEndings(Case spec) throws IOException {
        Path file = dir.resolve(spec.fileName());
        JavaASTWeaver.weave(file, spec.payload());
        String crlf = Files.readString(file).replace("\n", "\r\n");
        Files.writeString(file, crlf, StandardCharsets.UTF_8);

        WeaveResult again = JavaASTWeaver.weave(file, spec.payload());

        assertThat(again.status()).as("CRLF re-weave of %s", spec).isEqualTo("no_op");
        assertThat(Files.readString(file)).isEqualTo(crlf);
    }

    @Test
    void commentedCrlfLegacyFileKeepsEveryCommentAcrossWeaves() throws IOException {
        Path file = dir.resolve("Legacy.java");
        Files.writeString(file, "package p;\r\n\r\n/** Legacy doc. */\r\npublic class Legacy {\r\n"
            + "    // note\r\n    private int a; /* tail */\r\n}\r\n", StandardCharsets.UTF_8);
        CoderChangesPayload payload = new CoderChangesPayload("t", "Legacy.java", "p.Legacy", "run", "java",
            "run()", "void", "class", List.of(), List.of(), "return;", List.of(), List.of(), "", List.of(),
            List.of());

        JavaASTWeaver.weave(file, payload);
        String once = Files.readString(file);
        WeaveResult again = JavaASTWeaver.weave(file, payload);

        assertThat(once).contains("/** Legacy doc. */").contains("// note").contains("/* tail */")
            .contains("public void run()");
        assertThat(once.replace("\r\n", "")).doesNotContain("\n");
        assertThat(again.status()).isEqualTo("no_op");
        assertThat(Files.readString(file)).isEqualTo(once);
    }

    @Test
    void randomizedMethodSetsConvergeAndNeverDuplicate() throws IOException {
        Random random = new Random(42);
        String[] returns = {"int", "String", "java.util.List<String>", "java.util.Map<String, Integer>", "void"};
        for (int round = 0; round < 25; round++) {
            Path file = dir.resolve("Fuzz" + round + ".java");
            List<CoderChangesPayload> payloads = new ArrayList<>();
            int methods = 1 + random.nextInt(4);
            for (int m = 0; m < methods; m++) {
                String type = returns[random.nextInt(returns.length)];
                String params = random.nextBoolean() ? "" : "int a" + m + ", String b" + m;
                String body = "void".equals(type) ? "return;" : "return null;".replace("null",
                    "int".equals(type) ? "0" : "null");
                payloads.add(new CoderChangesPayload("t", "x.java", "Fuzz" + round, "m" + m, "java",
                    "m" + m + "(" + params + ")", type, "class", List.of(), List.of(), body, List.of(), List.of(),
                    "", List.of(), List.of()));
            }
            for (CoderChangesPayload payload : payloads) {
                JavaASTWeaver.weave(file, payload);
            }
            String settled = Files.readString(file);
            for (CoderChangesPayload payload : payloads) {
                assertThat(JavaASTWeaver.weave(file, payload).status()).isEqualTo("no_op");
            }
            assertThat(Files.readString(file)).isEqualTo(settled);
            for (int m = 0; m < methods; m++) {
                assertThat(settled.split(" m" + m + "\\(", -1)).as("method m%d in round %d", m, round).hasSize(2);
            }
            assertThat(new SyntaxGate().problems(settled)).isEmpty();
        }
    }
}
