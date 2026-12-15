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

/**
 * D8: a REMOVE or RENAME that leaves a reference to the symbol in the same file is a dangling
 * reference, a locally decidable break. It fails with GATE_FAILED (exit 5) and the file is untouched.
 */
class DanglingReferenceTest {

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload ops(String export, String kind, OperationSpec... specs) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, null, null, null,
            null, null, null, null, null, null, List.of(specs));
    }

    private static void assertDangling(Path file, String source, CoderChangesPayload payload, String symbol)
            throws IOException {
        assertThatThrownBy(() -> JavaASTWeaver.weave(file, payload))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED);
                assertThat(ex.code().exitCode()).isEqualTo(5);
                assertThat(ex.diagnostics()).anyMatch(line -> line.startsWith("dangling: line")
                    && line.contains(symbol));
            });
        assertThat(Files.readString(file)).as("a refused weave writes nothing").isEqualTo(source);
    }

    @Test
    void d8_removeAMethodStillCalledInTheFile_fails() throws IOException {
        String source = "public class Calls {\n    int old() { return 1; }\n    int use() { return old(); }\n}\n";
        Path file = given("Calls", source);

        assertDangling(file, source, ops("Calls", "class", new OperationSpec("REMOVE", null, "int old()", null)),
            "method old()");
    }

    @Test
    void d8_renameAFieldStillReadInTheFile_fails() throws IOException {
        String source = "public class Total {\n    int count;\n    int total() { return count; }\n}\n";
        Path file = given("Total", source);

        assertDangling(file, source,
            ops("Total", "class", new OperationSpec("RENAME", null, "int count", "size")), "variable count");
    }

    @Test
    void d8_removeAFieldStillReadInTheFile_fails() throws IOException {
        String source = "public class Field {\n    private int used;\n    int read() { return used; }\n}\n";
        Path file = given("Field", source);

        assertDangling(file, source,
            ops("Field", "class", new OperationSpec("REMOVE", null, "int used", null)), "variable used");
    }

    @Test
    void d8_removeANestedTypeStillUsedInTheFile_fails() throws IOException {
        String source = "public class Holder {\n    public static class Inner {}\n    Inner make() { return new Inner(); }\n}\n";
        Path file = given("Holder", source);

        assertDangling(file, source,
            ops("Holder", "class", new OperationSpec("REMOVE", null, "public static class Inner {}", null)),
            "class Inner");
    }

    @Test
    void d8_removeARecordComponentUsedInTheBody_fails() throws IOException {
        String source = "public record Pair(int a, int b) {\n    int sum() { return a + b; }\n}\n";
        Path file = given("Pair", source);

        assertDangling(file, source,
            ops("Pair", "record", new OperationSpec("REMOVE", null, "int b", null)), "variable b");
    }

    @Test
    void d8_removingAnUnreferencedMember_appliesAndWarnsAboutReferences() throws IOException {
        Path file = given("Free", "public class Free {\n    int old() { return 1; }\n    int keep() { return 2; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            ops("Free", "class", new OperationSpec("REMOVE", null, "int old()", null)));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).doesNotContain("old()").contains("keep()");
        assertThat(result.warnings()).anyMatch(warning ->
            warning.equals("REMOVE does not update references to 'old()' elsewhere in the project"));
    }

    @Test
    void d8_anUnresolvedNameTheOriginalNeverDeclared_stillOnlyWarns() throws IOException {
        Path file = given("Dep", "public class Dep {\n    int a;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Dep", "class",
            new OperationSpec("PATCH", "private SiblingService s;", null, null)));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.warnings()).anyMatch(warning -> warning.startsWith("unresolved (no classpath)"));
    }
}
