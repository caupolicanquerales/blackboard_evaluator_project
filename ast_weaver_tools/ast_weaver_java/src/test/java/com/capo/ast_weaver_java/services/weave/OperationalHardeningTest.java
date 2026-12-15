package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Stage 5: I/O polish, edge cases, policy and preflight. */
class OperationalHardeningTest {

    @TempDir
    Path dir;

    private static CoderChangesPayload members(String export, String... members) {
        return new CoderChangesPayload("t", "x.java", export, "m", "java", null, null, "class", List.of(members),
            null, "", null, null, null, null, null);
    }

    // --- P13 ---

    @Test
    void p13_eolsAreDecidedPerLine_existingTextBlockLinesKeepTheirEnding() {
        String previous = "class A {\r\n  String t = \"\"\"\n    a\n    b\n    \"\"\";\r\n}\r\n";
        String rendered = "class A {\n  String t = \"\"\"\n    a\n    b\n    \"\"\";\n  int added;\n}\n";

        String restored = FileStyle.restore(rendered, previous);

        assertThat(restored).isEqualTo("class A {\r\n  String t = \"\"\"\n    a\n    b\n    \"\"\";\r\n"
            + "  int added;\r\n}\r\n");
    }

    @Test
    void p13_nonUtf8Target_isReportedExplicitly() throws IOException {
        Path file = dir.resolve("Latin.java");
        Files.write(file, "public class Latin { String s = \"caf\u00e9\"; }".getBytes(StandardCharsets.ISO_8859_1));

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, members("Latin", "int a;")))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.TARGET_UNPARSEABLE);
                assertThat(ex.getMessage()).contains("not valid UTF-8").contains("Latin.java");
            });
    }

    // --- P15 ---

    @Test
    void p15_lockFileIsRemovedAfterTheWeave() throws IOException {
        Path file = dir.resolve("Locked.java");
        Path locks = dir.resolve("locks");
        Environment env = Environment.DEFAULT.withLockDirectory(locks);
        long[] duringCycle = new long[1];

        SourceFiles.withLock(file, env, 5_000, () -> {
            try (Stream<Path> inside = Files.list(locks)) {
                duringCycle[0] = inside.count();
            }
        });

        assertThat(duringCycle[0]).isEqualTo(1);
        try (Stream<Path> after = Files.list(locks)) {
            assertThat(after.toList()).isEmpty();
        }
    }

    // --- P16 ---

    @Test
    void p16_lowerCaseTypeNames_areResolvedFromTheTargetFile() {
        Path file = dir.resolve("src/main/java/com/x/invoice.java");

        assertThat(PayloadNames.typePath("com.x.invoice", file, WeavePolicy.DEFAULT)).containsExactly("invoice");
        assertThat(PayloadNames.packageOf("com.x.invoice", file, WeavePolicy.DEFAULT)).isEqualTo("com.x");
        assertThat(PayloadNames.typePath("com.x.Outer.inner", dir.resolve("src/main/java/com/x/Outer.java"),
            WeavePolicy.DEFAULT)).containsExactly("Outer", "inner");
        assertThat(PayloadNames.typePath("com.x.Box")).containsExactly("Box");
    }

    // --- P18 / P19 ---

    @Test
    void p18_diagnosticLinesAreKeptWhole() {
        String longLine = "x".repeat(400);

        assertThat(ParseErrors.summary(longLine + "\n\nsecond\nthird\nfourth")).isEqualTo(longLine + " / second / third");
    }

    @Test
    void p19_noJdk_isAnEnvironmentFailure() {
        var gate = new SyntaxGate(() -> null);

        assertThatThrownBy(() -> gate.problems("class A {}")).isInstanceOfSatisfying(GateUnavailableException.class,
            ex -> {
                assertThat(ex.category()).isEqualTo(WeaveException.ENVIRONMENT);
                assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED);
            });
    }

    // --- G5 ---

    @Test
    void g5_policyKeepsPackagePrivateWhenAsked() throws IOException {
        Path file = dir.resolve("Pol.java");
        WeaveOptions keep = new WeaveOptions(null, false, new WeavePolicy(false, null));

        JavaASTWeaver.weave(file, members("Pol", "int size() { return 0; }"), keep);

        assertThat(Files.readString(file)).contains("int size()").doesNotContain("public int size()");
    }

    @Test
    void g5_customSourceRoot_decidesThePackageOfANewFile() {
        WeavePolicy policy = new WeavePolicy(true, "(?:^|/)app/");

        assertThat(PayloadNames.packageOf("Widget", dir.resolve("app/com/y/Widget.java"), policy)).isEqualTo("com.y");
        assertThat(PayloadNames.packageOf("Widget", dir.resolve("src/main/java/com/y/Widget.java"), policy))
            .isEmpty();
    }

    // --- G7 ---

    @Test
    void g7_preflightReportsEveryProblemTogetherBeforeAnyIo() {
        CoderChangesPayload payload = new CoderChangesPayload("t", "x.txt", "Foo", " ", "kotlin", null, null,
            "widget", null, null, "x", null, null, null, null, null);

        assertThatThrownBy(() -> Preflight.check(payload, dir.resolve("Foo.txt"), WeavePolicy.DEFAULT))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID);
                assertThat(ex.getMessage()).contains("language must be 'java'").contains("targetFile must be a .java file")
                    .contains("Unsupported payload kind");
            });
    }
}
