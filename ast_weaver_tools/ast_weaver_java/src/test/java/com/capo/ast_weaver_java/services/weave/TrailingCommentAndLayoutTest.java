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

/**
 * D5, D6, D2, D3: same-line comments travel with their member, text blocks keep their literal
 * whitespace (no whole-file fallback), and a flush legacy body is indented one level.
 */
class TrailingCommentAndLayoutTest {

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload members(String export, String... texts) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, "class", List.of(texts),
            null, null, null, null, null, null, null, null, null);
    }

    private static CoderChangesPayload operations(String export, OperationSpec... specs) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, "class", null, null, null,
            null, null, null, null, null, null, List.of(specs));
    }

    private static CoderChangesPayload legacy(String export, String method, String signature, String body) {
        return new CoderChangesPayload("t", "x.java", export, method, "java", signature, null, "class", null, null,
            body, null, null, null, null, null, null, null);
    }

    // --- D5: adding a member does not move another member's trailing comment ---

    @Test
    void d5_addingAfterATrailingComment_keepsTheCommentOnItsMember() throws IOException {
        Path file = given("Add", "public class Add {\n    int a; // about a\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, members("Add", "int c;"));

        assertThat(result.status()).isEqualTo("applied");
        String source = Files.readString(file);
        assertThat(source).contains("int a; // about a").contains("int c;");
        assertThat(source).as("the comment must not follow the new member").doesNotContain("int c; // about a");
    }

    @Test
    void d5_patchingAMemberWithATrailingComment_keepsTheComment() throws IOException {
        Path file = given("Patch", "public class Patch {\n    int a; // about a\n}\n");

        JavaASTWeaver.weave(file, members("Patch", "int a = 2;"));

        assertThat(Files.readString(file)).contains("int a = 2; // about a");
    }

    // --- D6: removing a member takes its own trailing comment with it ---

    @Test
    void d6_removingAMember_takesItsTrailingCommentWithIt() throws IOException {
        Path file = given("Rm", "public class Rm {\n    int a; // about a\n    int b; // about b\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file,
            operations("Rm", new OperationSpec("REMOVE", null, "int b", null)));

        assertThat(result.status()).isEqualTo("applied");
        String source = Files.readString(file);
        assertThat(source).contains("int a; // about a").doesNotContain("int b").doesNotContain("about b");
    }

    // --- D2: a text block in a payload keeps its raw whitespace; no whole-file fallback ---

    @Test
    void d2_textBlockPayload_isPlacedByRange_withItsLiteralIntact() throws IOException {
        Path file = given("Text", "public class Text {\n    int x;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, members("Text",
            "String TEXT = \"\"\"\n    line one\n    \"\"\";"));

        String source = Files.readString(file);
        assertThat(source).contains("    String TEXT = \"\"\"\n    line one\n    \"\"\";");
        assertThat(result.warnings()).noneMatch(warning -> warning.contains("fell back")
            || warning.contains("could not be placed by range"));
    }

    // --- D3: a flush legacy body is indented one level under its signature ---

    @Test
    void d3_flushLegacyBody_isIndentedOneLevelDeeper() throws IOException {
        Path file = given("Calc", "public class Calc {\n    int x;\n}\n");

        JavaASTWeaver.weave(file, legacy("Calc", "sum", "int sum()", "return 1 + 2;"));

        String source = Files.readString(file);
        assertThat(source).contains("public int sum() {\n        return 1 + 2;\n    }");
    }

    @Test
    void d3_legacyBodyAlreadyIndented_isNotShiftedAgain() throws IOException {
        Path file = given("Calc2", "public class Calc2 {\n}\n");

        JavaASTWeaver.weave(file, legacy("Calc2", "one", "int one()", "    return 1;"));

        assertThat(Files.readString(file)).contains("public int one() {\n        return 1;\n    }")
            .doesNotContain("            return 1;");
    }

    @Test
    void d2d3_flushLegacyBodyWithATextBlock_shiftsCodeOnly() throws IOException {
        Path file = given("Len", "public class Len {\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, legacy("Len", "len", "int len()",
            "String s = \"\"\"\nhello\n\"\"\";\nreturn s.length();"));

        String source = Files.readString(file);
        assertThat(source).contains("\nhello\n\"\"\";").contains("        return s.length();");
        assertThat(result.warnings()).noneMatch(warning -> warning.contains("fell back"));
    }
}
