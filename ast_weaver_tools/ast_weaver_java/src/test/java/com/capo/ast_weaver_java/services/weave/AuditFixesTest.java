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
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class AuditFixesTest {

    @TempDir
    Path root;

    private WeaveResult weave(String export, Map<String, Object> fields) throws IOException {
        Map<String, Object> payload = new java.util.HashMap<>(fields);
        String target = "src/main/java/" + export + ".java";
        payload.put("targetFile", target);
        payload.put("export", export);
        return JavaASTWeaver.weave(root.resolve(target),
            new ObjectMapper().convertValue(payload, CoderChangesPayload.class));
    }

    private Path write(String name, String source) throws IOException {
        Path file = root.resolve("src/main/java/" + name + ".java");
        Files.createDirectories(file.getParent());
        return Files.writeString(file, source);
    }

    @Test
    void statedAnnotationArgumentsUpdateAndRepeatablesAccumulate() throws IOException {
        Path file = write("A", "class A {\n    @Deprecated(since = \"1\")\n    void f() {}\n}\n");

        weave("A", Map.of("members", java.util.List.of("@java.lang.Deprecated(since = \"2\") void f() {}")));
        String updated = Files.readString(file);
        assertTrue(updated.contains("since = \"2\"") && !updated.contains("since = \"1\""), updated);

        WeaveResult again = weave("A", Map.of("members", java.util.List.of("@Deprecated void f() {}")));
        assertEquals("no_op", again.status(), Files.readString(file));
    }

    @Test
    void restatingAnEnumConstantKeepsWhatItOmits() throws IOException {
        Path file = write("E", "enum E {\n    /** first */\n    @Deprecated\n    A(1);\n\n    E(int v) {}\n}\n");

        weave("E", Map.of("members", java.util.List.of("A(2)")));

        String woven = Files.readString(file);
        assertTrue(woven.contains("first") && woven.contains("@Deprecated") && woven.contains("A(2)"), woven);
    }

    @Test
    void aCommentNamingARemovedMemberIsNotADanglingReference() throws IOException {
        write("C", "class C {\n    int old;\n\n    Missing f() { return null; }\n}\n");

        WeaveResult result = weave("C", Map.of(
            "operations", java.util.List.of(new OperationSpec("REMOVE", null, "int old", null)),
            "members", java.util.List.of("Other g() { return null; } // replaces old")));

        assertEquals("applied", result.status(), String.valueOf(result.diagnostics()));
        assertFalse(result.wholeFileReprint());
    }

    @Test
    void aBraceInACommentBeforeTheBodyDoesNotForceAReprint() throws IOException {
        Path file = write("D", "class D /* { */ {\n    int a;\n}\n");

        WeaveResult result = weave("D", Map.of("members", java.util.List.of("int b;")));

        assertFalse(result.wholeFileReprint(), String.valueOf(result.warnings()));
        assertTrue(Files.readString(file).startsWith("class D /* { */ {"));
    }

    @Test
    void anUnlistedDiagnosticBlocksAndAContextDependentOneOnlyWarns() {
        assertEquals(GateReport.Category.STRUCTURAL, SyntaxGate.classify("not.yet.known.to.this.gate"));
        assertEquals(GateReport.Category.SEMANTIC, SyntaxGate.classify("cant.apply.symbol"));
    }

    @Test
    void aFindingKeepsItsIdentityWhenOnlyTheDetailProseChanges() {
        var before = new GateReport.Finding(GateReport.Category.SEMANTIC, "c", 1,
            "bad call (symbol: method f(); reason: one)");
        var after = new GateReport.Finding(GateReport.Category.SEMANTIC, "c", 9,
            "bad call (symbol: method f(); reason: two)");
        var other = new GateReport.Finding(GateReport.Category.SEMANTIC, "c", 1,
            "bad call (symbol: method g(); reason: one)");

        assertEquals(before.identity(), after.identity());
        assertFalse(before.identity().equals(other.identity()));
    }

    @Test
    void theTypeReprintFallbackLeavesOtherTypesByteForByte() {
        String source = "class A {\n  int   a;\n}\n\nclass B {\n  int   b;\n}\n";
        var original = com.github.javaparser.StaticJavaParser.parse(source);
        var woven = original.clone();
        woven.getType(0).addField("int", "c");

        String rendered = TypeReprinter.render(source, original, woven).orElseThrow();

        assertTrue(rendered.contains("int c;") && rendered.endsWith("class B {\n  int   b;\n}\n"), rendered);
    }

    @Test
    void differentlyQualifiedAnnotationsOfOneSimpleNameAreBothKept() throws IOException {
        Path file = write("Q", "class Q {\n    @java.lang.Deprecated\n    void f() {}\n}\n");

        weave("Q", Map.of("members", java.util.List.of("@other.Deprecated void f() {}")));

        String woven = Files.readString(file);
        assertTrue(woven.contains("@java.lang.Deprecated") && woven.contains("@other.Deprecated"), woven);
    }

    @Test
    void appendedRecordComponentsAreSplicedIntoTheHeaderAsItIsLaidOut() throws IOException {
        Path file = write("P", "record P(int   a,\n         int b) {\n}\n");

        WeaveResult result = weave("P", Map.of("operations",
            java.util.List.of(new OperationSpec("PATCH", "record P(int a, int b, int c) {}", null, null))));

        assertFalse(result.wholeFileReprint(), String.valueOf(result.warnings()));
        assertEquals("record P(int   a,\n         int b,\n         int c) {\n}\n", Files.readString(file));
    }

    @Test
    void lineProtectionSeesCarriageReturnsAndUnicodeEscapesAsJavacDoes() {
        String textBlock = "class A { String s = \"\"\"\n x\n \"\"\"; }";

        assertEquals(TextBlocks.protectedLines(textBlock), TextBlocks.protectedLines(textBlock.replace('\n', '\r')));
        assertEquals(TextBlocks.protectedLines(textBlock),
            TextBlocks.protectedLines(textBlock.replace("\"\"\"", "\\u0022\"\"")));
    }

    @Test
    void aClauseTheOwnerCannotDeclareIsReported() throws IOException {
        write("R", "record R(int a) {\n}\n");

        WeaveResult result = weave("R", Map.of("extends", "Base", "members", java.util.List.of("int b() { return a; }")));

        assertTrue(result.warnings().stream().anyMatch(w -> w.startsWith("ignored extends")),
            String.valueOf(result.warnings()));
    }
}
