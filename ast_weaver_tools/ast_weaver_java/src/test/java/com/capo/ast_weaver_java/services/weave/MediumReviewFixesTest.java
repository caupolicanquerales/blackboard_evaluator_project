package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.records.OperationSpec;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** The four medium findings of the latest review: D1 non-resolution dangling errors, D2 override visibility, D3 indent, D4 CRLF literals. */
class MediumReviewFixesTest {

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload members(String export, String kind, String... texts) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, List.of(texts),
            null, null, null, null, null, null, null, null, null);
    }

    private static CoderChangesPayload operations(String export, String kind, OperationSpec... specs) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, null, null, null,
            null, null, null, null, null, null, List.of(specs));
    }

    // --- D1: an attribution error (not only cant.resolve) on a removed name fails the write ---

    @Test
    void d1_overloadMismatchAfterRemove_failsWithGateFailed() throws IOException {
        String source = "public class Ov {\n    int old(int a) { return a; }\n    String old(String s) { return s; }\n"
            + "    int use() { return old(1); }\n}\n";
        Path file = given("Ov", source);

        assertThatThrownBy(() -> JavaASTWeaver.weave(file,
            operations("Ov", "class", new OperationSpec("REMOVE", null, "int old(int a)", null))))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED);
                assertThat(ex.diagnostics()).anyMatch(line -> line.startsWith("dangling: line 3 [prob.found.req]"));
            });
        assertThat(Files.readString(file)).isEqualTo(source);
    }

    @Test
    void d1_methodReferenceToARemovedMethod_failsWithGateFailed() throws IOException {
        String source = "public class Mr {\n    int old() { return 1; }\n"
            + "    java.util.function.Supplier<Integer> s() { return this::old; }\n}\n";
        Path file = given("Mr", source);

        assertThatThrownBy(() -> JavaASTWeaver.weave(file,
            operations("Mr", "class", new OperationSpec("REMOVE", null, "int old()", null))))
            .isInstanceOfSatisfying(WeaveException.class, ex -> assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED));
        assertThat(Files.readString(file)).isEqualTo(source);
    }

    // --- D2: a created public method is not overridden with weaker access by a constant body ---

    @Test
    void d2_createdAbstractMethod_widensTheExistingConstantBodyOverride_andReweaveIsStable() throws IOException {
        Path file = given("Op", "public enum Op {\n    PLUS { int f() { return 1; } };\n}\n");
        CoderChangesPayload payload = members("Op", "enum", "abstract int f();");

        WeaveResult first = JavaASTWeaver.weave(file, payload);

        assertThat(first.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).containsPattern("public int f\\(\\) \\{\\s+return 1;");
        assertThat(JavaASTWeaver.weave(file, payload).status()).isEqualTo("no_op");
    }

    @Test
    void d2_aWeakerOverrideTheWeaveIntroduces_failsWithGateFailed_evenWithoutClasspath() throws IOException {
        Path file = given("Base", "public class Base {\n    public int f() { return 0; }\n}\n");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file,
            members("Base", "class", "class Child extends Base { int f() { return 1; } }")))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED);
                assertThat(ex.diagnostics()).anyMatch(line -> line.contains("override.weaker.access")
                    || line.contains("attempting to assign weaker access"));
            });
    }

    // --- D3: a patched member with a trailing comment is indented once ---

    @Test
    void d3_patchingAMemberWithATrailingComment_indentsTheLineOnce() throws IOException {
        Path file = given("Pad", "public class Pad {\n    int a; // about a\n}\n");

        JavaASTWeaver.weave(file, members("Pad", "class", "int a = 2;"));

        String source = Files.readString(file);
        assertThat(source).contains("\n    int a = 2; // about a\n").doesNotContain("        int a");
    }

    // --- D4: CRLF restoration leaves text-block content alone; a re-weave is a no-op ---

    @Test
    void d4_crlfFileWithATextBlock_isStableAcrossWeaves() throws IOException {
        Path file = dir.resolve("Crlf.java");
        Files.writeString(file, "public class Crlf {\r\n    int x;\r\n}\r\n");
        CoderChangesPayload payload = members("Crlf", "class", "String TEXT = \"\"\"\n    line one\n    \"\"\";");

        WeaveResult first = JavaASTWeaver.weave(file, payload);
        WeaveResult second = JavaASTWeaver.weave(file, payload);

        assertThat(first.warnings()).noneMatch(warning -> warning.contains("fell back"));
        assertThat(second.warnings()).noneMatch(warning -> warning.contains("fell back"));
        assertThat(second.status()).isEqualTo("no_op");
        assertThat(Files.readString(file)).contains("String TEXT = \"\"\"").contains("    line one\n    \"\"\";");
    }
}
