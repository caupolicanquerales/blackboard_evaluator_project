package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.records.OperationSpec;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

/** Stage 5: an edited file is rewritten by range - untouched text stays byte-identical, no whole-file fallback. */
class RangeRenderingTest {

    private static final String ODD_FORMAT = """
        // header
        package com.x;

        import   java.util.List;

        /** Odd   formatting on purpose. */
        public   class Odd<T>   {
        \tprivate   int   tabbed  = 1 ;   // trailing
            @Deprecated
            public int keep( int a ,int b ){return a+b;}


            // lonely comment
            void  other ( ) { }
        }
        """;

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload payload(String export, String kind, List<String> members,
            List<String> imports, String extendsType, List<String> permits, OperationSpec... operations) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, members, imports, null,
            null, null, extendsType, null, permits, null, List.of(operations));
    }

    @Test
    void r7_untouchedTextStaysByteIdentical_whenMembersAreAddedAndPatched() throws IOException {
        Path file = given("Odd", ODD_FORMAT);

        WeaveResult result = JavaASTWeaver.weave(file, payload("com.x.Odd", "class",
            List.of("public int added() { return 1; } // mine", "void other() { System.out.println(); }"),
            List.of("java.util.Map"), null, null));

        String source = Files.readString(file);
        assertThat(result.warnings()).isEmpty();
        assertThat(source).contains(ODD_FORMAT.substring(ODD_FORMAT.indexOf("/** Odd"), ODD_FORMAT.indexOf("    void  other")));
        assertThat(source).contains("import   java.util.List;\nimport java.util.Map;")
            .contains("public int added() { return 1; } // mine")
            .contains("void  other ( ) { System.out.println(); }".replace("void  other ( ) ", "void  other ( ) "));
        assertThat(new SyntaxGate().problems(source)).isEmpty();
    }

    @Test
    void r7_aSignatureChange_rewritesOnlyThatMember() throws IOException {
        Path file = given("Odd", ODD_FORMAT);

        JavaASTWeaver.weave(file, payload("com.x.Odd", "class", List.of("public long keep(int a, int b) { return a; }"),
            null, null, null));

        String source = Files.readString(file);
        assertThat(source).contains("public long keep(int a, int b) { return a; }")
            .contains("\tprivate   int   tabbed  = 1 ;   // trailing").contains("// lonely comment")
            .contains("void  other ( ) { }").contains("/** Odd   formatting on purpose. */");
    }

    @Test
    void r7_sealedAndPermits_noLongerFallBackToPrettyPrintingTheWholeFile() throws IOException {
        Path file = given("Shape", "// keep\npublic interface Shape {\n    // member comment\n    int   area( );\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, payload("Shape", "interface", List.of("int sides();"), null,
            null, List.of("Circle", "Square")));

        String source = Files.readString(file);
        assertThat(result.warnings()).noneMatch(w -> w.contains("fell back"));
        assertThat(source).contains("public sealed interface Shape permits Circle, Square {")
            .contains("// keep").contains("    // member comment\n    int   area( );").contains("int sides();");
    }

    @Test
    void r7_aChangedHeaderReplacesOnlyTheHeader() throws IOException {
        Path file = given("Odd", ODD_FORMAT);

        JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "com.x.Odd", null, "java", null, null, "class",
            List.of("int z;"), null, null, null, null, "Base", List.of("Runnable"), null));

        String source = Files.readString(file);
        assertThat(source).contains("public class Odd<T> extends Base implements Runnable {")
            .contains("// header").contains("/** Odd   formatting on purpose. */").contains("int z;")
            .contains("\tprivate   int   tabbed  = 1 ;   // trailing");
    }

    @Test
    void r7_removeAndRename_editOnlyTheirRanges() throws IOException {
        Path file = given("Odd", ODD_FORMAT);

        JavaASTWeaver.weave(file, payload("com.x.Odd", "class", null, null, null, null,
            new OperationSpec("REMOVE", null, "void other()", null),
            new OperationSpec("RENAME", null, "int keep(int a, int b)", "sum")));

        String source = Files.readString(file);
        // N12: a RENAME rewrites only the identifier's range — the member's odd layout survives
        assertThat(source).doesNotContain("other").doesNotContain("keep")
            .contains("public int sum( int a ,int b ){return a+b;}")
            .contains("\tprivate   int   tabbed  = 1 ;   // trailing");
        assertThat(source).as("a member's leading comment goes with the member").doesNotContain("lonely comment");
    }

    @Test
    void r7_nestedTypeMembersAreEditedInPlace() throws IOException {
        Path file = given("Host", "public class Host {\n    static class Inner {\n        int   a = 1;\n    }\n"
            + "    int   b = 2;\n}\n");

        JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "Host.Inner", null, "java", null, null,
            "class", List.of("int c;"), null, null, null, null, null, null, null));

        assertThat(Files.readString(file)).contains("        int   a = 1;\n").contains("int c;")
            .contains("    int   b = 2;\n");
    }

    @Test
    void r7_crlfFilesKeepTheirEndings() throws IOException {
        Path file = given("Crlf", "public class Crlf {\r\n    int   a;\r\n}\r\n");

        JavaASTWeaver.weave(file, payload("Crlf", "class", List.of("int b;"), null, null, null));

        String source = Files.readString(file);
        assertThat(source).contains("int   a;\r\n").contains("int b;").doesNotContain("\n\n\n");
        assertThat(source.replace("\r\n", "")).doesNotContain("\n");
    }

    @Test
    void r7_enumConstantChanges_editOnlyTheConstantRegion() throws IOException {
        Path file = given("Color", "public enum Color {\n    RED, GREEN;\n    // note\n    int   x;\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, payload("Color", "enum", List.of("BLUE"), null, null, null));

        String source = Files.readString(file);
        assertThat(source).contains("RED").contains("GREEN").contains("BLUE")
            .contains("    // note\n    int   x;");   // N12: the member section stays byte-identical
        assertThat(new SyntaxGate().problems(source)).isEmpty();
        assertThat(result.warnings()).noneMatch(w -> w.contains("could not be placed by range"));
    }

    // --- R20: large-file budget ---

    @Test
    @Timeout(30)
    void r20_aThousandMethodFile_weavesWithinTheBudget() throws IOException {
        StringBuilder source = new StringBuilder("public class Big {\n");
        for (int i = 0; i < 1_200; i++) {
            source.append("    public int m").append(i).append("(int a) { return a + ").append(i).append("; }\n");
        }
        Path file = given("Big", source.append("}\n").toString());
        CoderChangesPayload change = payload("Big", "class",
            List.of("int extra() { return 1; }", "public int m7(int a) { return 0; }"), null, null, null);

        long started = System.nanoTime();
        WeaveResult first = JavaASTWeaver.weave(file, change);
        long firstMillis = (System.nanoTime() - started) / 1_000_000;
        started = System.nanoTime();
        WeaveResult second = JavaASTWeaver.weave(file, change);
        long secondMillis = (System.nanoTime() - started) / 1_000_000;

        assertThat(first.warnings()).isEmpty();
        assertThat(second.status()).isEqualTo("no_op");
        assertThat(firstMillis).as("first weave ms").isLessThan(6_000);
        assertThat(secondMillis).as("re-weave ms").isLessThan(6_000);
        assertThat(Files.readString(file)).contains("public int m8(int a) { return a + 8; }\n")
            .contains("m7(int a) { return 0; }");
    }

    // --- R16 ---

    @Test
    void r16_aDirectoryAsTarget_isRejectedEarlyAsAPayloadProblem() throws IOException {
        Path directory = Files.createDirectory(dir.resolve("Dir.java"));

        org.assertj.core.api.Assertions.assertThatThrownBy(() -> JavaASTWeaver.weave(directory,
            payload("Dir", "class", List.of("int a;"), null, null, null)))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID);
                assertThat(ex.getMessage()).contains("is a directory");
            });
    }
}
