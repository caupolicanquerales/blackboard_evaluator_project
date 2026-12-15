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
 * Stage 4 of the fresh review (N10, N11, N12): honest preflight and patch accounting, and
 * node-local rendering that keeps formatting churn off renames and enum constant edits.
 */
class AccountingAndCleanupTest {

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload members(String export, String kind, String... texts) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind,
            List.of(texts), null, null, null, null, null, null, null, null, null);
    }

    private static CoderChangesPayload declarations(String export, String kind, String... texts) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, null, null, null,
            null, null, null, null, null, List.of(texts), null);
    }

    private static CoderChangesPayload ops(String export, String kind, OperationSpec... specs) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, null, null, null,
            null, null, null, null, null, null, List.of(specs));
    }

    // --- N10: blank-only channels are refused, not a silent no_op ---

    @Test
    void n10_blankOnlyMembers_areRefused() {
        assertThatThrownBy(() -> JavaASTWeaver.weave(dir.resolve("Blank.java"), members("Blank", "class", "   ")))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID);
                assertThat(ex.getMessage()).contains("nothing to splice");
            });
    }

    @Test
    void n10_blankOnlyDeclarations_areRefused() {
        assertThatThrownBy(() -> JavaASTWeaver.weave(dir.resolve("Blank.java"), declarations("Blank", "class", "  ")))
            .isInstanceOf(WeaveException.class)
            .hasMessageContaining("nothing to splice");
    }

    @Test
    void n10_aBlankEntryAlongsideARealOne_isStillAccepted() throws IOException {
        Path file = dir.resolve("Mixed.java");

        WeaveResult result = JavaASTWeaver.weave(file, members("Mixed", "class", "   ", "int x;"));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).contains("int x;");
    }

    // --- N11: a bodiless PATCH that drops parameter names says so ---

    @Test
    void n11_bodilessPatchDroppingParameterNames_warns() throws IOException {
        Path file = given("Abs", "public interface Abs {\n    void run(int a);\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, declarations("Abs", "interface", "void run(int b);"));

        assertThat(result.warnings()).anyMatch(warning -> warning.contains("parameter names"));
        assertThat(Files.readString(file)).contains("void run(int a);");   // the existing names survive
    }

    @Test
    void n11_aBodilessPatchWithMatchingNames_isQuiet() throws IOException {
        Path file = given("Abs", "public interface Abs {\n    void run(int a);\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, declarations("Abs", "interface", "void run(int a);"));

        assertThat(result.warnings()).noneMatch(warning -> warning.contains("parameter names"));
    }

    // --- N12: renames and enum constant edits keep the surrounding formatting ---

    @Test
    void n12_renameKeepsTheMembersOneLineLayout() throws IOException {
        Path file = given("R", "public class R {\n    int old() { return 1; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("R", "class",
            new OperationSpec("RENAME", null, "int old()", "renamed")));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).contains("int renamed() { return 1; }");   // not re-printed multi-line
        assertThat(result.warnings()).noneMatch(warning -> warning.contains("fell back"));
    }

    @Test
    void n12_removingAnEnumConstant_keepsTheMemberSectionAndAvoidsTheFallback() throws IOException {
        Path file = given("E", "public enum E {\n    RED, GREEN, BLUE;\n    int   x;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("E", "enum",
            new OperationSpec("REMOVE", null, "GREEN", null)));

        assertThat(result.status()).isEqualTo("applied");
        String source = Files.readString(file);
        assertThat(source).contains("RED").contains("BLUE").doesNotContain("GREEN")
            .contains("int   x;");   // member section byte-identical
        assertThat(new SyntaxGate().problems(source)).isEmpty();
        assertThat(result.warnings()).noneMatch(warning -> warning.contains("fell back"));
    }

    // --- N14: repeated weaves on one thread leak no state ---

    @Test
    void n14_repeatedWeavesOnOneThread_areClean() throws IOException {
        Path file = dir.resolve("Repeat.java");
        CoderChangesPayload payload = members("Repeat", "class", "int x;");

        assertThat(JavaASTWeaver.weave(file, payload).status()).isEqualTo("applied");
        assertThat(JavaASTWeaver.weave(file, payload).status()).isEqualTo("no_op");
        assertThat(JavaASTWeaver.weave(file, payload).status()).isEqualTo("no_op");
    }
}
