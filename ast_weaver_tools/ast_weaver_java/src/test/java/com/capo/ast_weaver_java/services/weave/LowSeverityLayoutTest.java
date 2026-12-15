package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

/** D1, D4, D7: enum constant layout, default visibility inside constant bodies, comments between annotations. */
class LowSeverityLayoutTest {

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload members(String export, String kind, String... texts) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, List.of(texts),
            null, null, null, null, null, null, null, null, null);
    }

    // --- D1: a constant appended after a commented entry keeps its comment where it was ---

    @Test
    void d1_appendingAfterAnEntryWithASemicolonAndComment_splicesBeforeTheSemicolon() throws IOException {
        Path file = given("Color", "public enum Color {\n    RED, // about red\n    GREEN; // about green\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, members("Color", "enum", "BLUE"));

        assertThat(result.status()).isEqualTo("applied");
        String source = Files.readString(file);
        assertThat(source).contains("    RED, // about red\n").contains("GREEN, // about green\n    BLUE;");
        assertThat(source.split("about green", -1)).as("the comment appears once").hasSize(2);
        assertThat(source).doesNotContain("BLUE; // about green");
    }

    @Test
    void d1_appendingAfterALastEntryWithAComment_keepsTheCommentOnItsLine() throws IOException {
        Path file = given("Color2", "public enum Color2 {\n    RED, // about red\n    GREEN // about green\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, members("Color2", "enum", "BLUE"));

        assertThat(result.status()).isEqualTo("applied");
        String source = Files.readString(file);
        assertThat(source).contains("GREEN, // about green\n").contains("BLUE");
        assertThat(source.split("about green", -1)).as("the comment appears once").hasSize(2);
        assertThat(source).doesNotContain("BLUE // about green");
    }

    // --- D4: a default-public member created beside a constant body is public inside the body too ---

    @Test
    void d4_defaultVisibilityReachesTheBodyOfACreatedConstant() throws IOException {
        Path file = given("Op", "public enum Op {\n    PLUS;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, members("Op", "enum",
            "abstract int f();", "MINUS { int f() { return 2; } }"));

        assertThat(result.status()).isEqualTo("applied");
        String source = Files.readString(file);
        assertThat(source).containsPattern("(public abstract|abstract public) int f\\(\\);")
            .contains("public int f()");
        assertThat(source).as("no override.weaker.access").doesNotContain(" int f() { return 2; }");
    }

    // --- D7: a comment between an annotation and its declaration stays after the annotation ---

    @Test
    void d7_patchingAnAnnotatedMember_keepsTheCommentAfterTheAnnotation() throws IOException {
        Path file = given("Meta", "public class Meta {\n    @Deprecated // old\n    int a;\n}\n");

        JavaASTWeaver.weave(file, members("Meta", "class", "int a = 2;"));

        String source = Files.readString(file);
        assertThat(source).contains("@Deprecated // old\n    int a = 2;");
        assertThat(source).as("the comment does not move above the annotation")
            .doesNotContain("// old\n    @Deprecated");
    }
}
