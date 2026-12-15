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

/** The four low findings of the latest review: D5 block-comment spans, D6 idempotent RENAME, D7 indent style, D8 enum ';'. */
class LowReviewFixesTest {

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

    private static CoderChangesPayload legacy(String export, String method, String signature, String body) {
        return new CoderChangesPayload("t", "x.java", export, method, "java", signature, null, "class", null, null,
            body, null, null, null, null, null, null, null);
    }

    // --- D5: a same-line block comment belongs to its member; an insert lands after it ---

    @Test
    void d5_insertAfterAMemberWithABlockComment_keepsTheCommentOnItsMember() throws IOException {
        Path file = given("Blk", "public class Blk {\n    int a; /* about a */\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, members("Blk", "class", "int c;"));

        assertThat(result.status()).isEqualTo("applied");
        String source = Files.readString(file);
        assertThat(source).contains("int a; /* about a */\n");
        assertThat(source.indexOf("about a")).isLessThan(source.indexOf("int c;"));
    }

    // --- D6: a RENAME whose result is already in place is a no-op ---

    @Test
    void d6_renameAlreadyDone_isANoOp() throws IOException {
        Path file = given("Ren", "public class Ren {\n    int size() { return 1; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            operations("Ren", "class", new OperationSpec("RENAME", null, "int count()", "size")));

        assertThat(result.status()).isEqualTo("no_op");
        assertThat(result.changedMembers()).anyMatch(outcome -> outcome.startsWith("unchanged (already renamed"));
    }

    @Test
    void d6_renameOfAnAbsentNameWithoutTheNewOne_stillFails() throws IOException {
        Path file = given("Ren2", "public class Ren2 {\n    int size() { return 1; }\n}\n");

        org.assertj.core.api.Assertions.assertThatThrownBy(() -> JavaASTWeaver.weave(file,
            operations("Ren2", "class", new OperationSpec("RENAME", null, "int count()", "total"))))
            .isInstanceOf(PayloadException.class).hasMessageContaining("RENAME target not found");
    }

    // --- D7: a legacy body follows the file's own indent unit ---

    @Test
    void d7_tabIndentedFile_getsTabIndentedLegacyBody() throws IOException {
        Path file = given("Tab", "public class Tab {\n\tint x;\n}\n");

        JavaASTWeaver.weave(file, legacy("Tab", "run", "int run()", "return 1;"));

        assertThat(Files.readString(file)).contains("\t\treturn 1;\n\t}");
    }

    @Test
    void d7_twoSpaceFile_getsTwoSpaceLegacyBody() throws IOException {
        Path file = given("Two", "public class Two {\n  int x;\n}\n");

        JavaASTWeaver.weave(file, legacy("Two", "run", "int run()", "return 2;"));

        assertThat(Files.readString(file)).contains("\n    return 2;\n").doesNotContain("        return");
    }

    // --- D8: an enum without a ';' gets it, and its first member, by range ---

    @Test
    void d8_enumWithoutSemicolon_gainsTheSemicolonAndMemberByRange() throws IOException {
        Path file = given("C6", "public enum C6 {\n    A, B\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, members("C6", "enum", "int f() { return 1; }"));

        assertThat(result.status()).isEqualTo("applied");
        String source = Files.readString(file);
        assertThat(source).contains("A, B;").contains("int f() { return 1; }");
        assertThat(result.warnings()).noneMatch(warning -> warning.contains("fell back"));
    }
}
