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
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Stage 2: one operation pipeline for every channel, comments kept, no silent overrides. */
class OperationPipelineTest {

    @TempDir
    Path dir;

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload ops(String export, OperationSpec... specs) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, "class", null, null, null,
            null, null, null, null, null, null, List.of(specs));
    }

    private static CoderChangesPayload members(String export, String... members) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, "class", List.of(members),
            null, null, null, null, null, null, null);
    }

    // --- R5 ---

    @Test
    void r5_membersOnlyPayload_isAccepted_evenFromJsonWithoutMethodOrBody() throws IOException {
        Path file = dir.resolve("Json.java");
        CoderChangesPayload payload = new ObjectMapper().readValue(
            "{\"targetFile\":\"Json.java\",\"export\":\"Json\",\"members\":[\"int x;\"]}", CoderChangesPayload.class);

        JavaASTWeaver.weave(file, payload);

        assertThat(Files.readString(file)).contains("int x;");
    }

    @Test
    void r5_nothingToSplice_isNamedPrecisely() {
        CoderChangesPayload payload = new CoderChangesPayload("t", "x.java", "Empty", null, "java", null, null,
            "class", null, null, null, null, null, null, null, null);

        assertThatThrownBy(() -> Preflight.check(payload, dir.resolve("Empty.java"), WeavePolicy.DEFAULT))
            .isInstanceOf(WeaveException.class).hasMessageContaining("members[], declarations[], operations[]");
    }

    @Test
    void r5_legacyMethodWithoutBody_keepsItsOwnMessage() {
        CoderChangesPayload payload = new CoderChangesPayload("t", "x.java", "Empty", "run", "java", "run()", null,
            "class", null, null, "", null, null, null, null, null);

        assertThatThrownBy(() -> Preflight.check(payload, dir.resolve("Empty.java"), WeavePolicy.DEFAULT))
            .hasMessageContaining("payload body is empty");
    }

    // --- operations ---

    @Test
    void operations_addLeavesExistingAlone_patchMerges_replaceSwaps() throws IOException {
        Path file = given("Ops", "public class Ops {\n    public static int a() { return 1; }\n"
            + "    public static int b() { return 1; }\n    public static int c() { return 1; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Ops",
            new OperationSpec("ADD", "int a() { return 2; }", null, null),
            new OperationSpec("PATCH", "int b() { return 2; }", null, null),
            new OperationSpec("REPLACE", "public int c() { return 2; }", null, null),
            new OperationSpec("ADD", "int d() { return 4; }", null, null)));

        String source = Files.readString(file);
        assertThat(source).contains("public static int a() { return 1; }").contains("public static int b()")
            .doesNotContain("static int c").contains("public int d()");
        assertThat(result.changedMembers()).containsExactly("unchanged a()", "replaced b()", "replaced c()",
            "added d()");
    }

    @Test
    void operations_removeDeletesTheTwin_andReportsAbsentTargets() throws IOException {
        Path file = given("Rm", "public class Rm {\n    int a;\n    int b, c;\n    void gone(int x) { }\n"
            + "    void gone(String s) { }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Rm",
            new OperationSpec("REMOVE", null, "void gone(int x)", null),
            new OperationSpec("REMOVE", null, "int b", null),
            new OperationSpec("REMOVE", null, "int missing", null)));

        String source = Files.readString(file);
        assertThat(source).doesNotContain("gone(int").contains("gone(String s)").contains("int c").doesNotContain(" b,")
            .contains("int a;");
        assertThat(result.warnings()).anyMatch(w -> w.contains("REMOVE target not found"));
    }

    @Test
    void operations_renameChangesTheNameAndWarnsAboutReferences() throws IOException {
        Path file = given("Rn", "public class Rn {\n    private int count;\n    public int total() { return 1; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, ops("Rn",
            new OperationSpec("RENAME", null, "int total()", "sum"),
            new OperationSpec("RENAME", null, "int count", "size")));

        String source = Files.readString(file);
        assertThat(source).contains("int sum()").contains("int size;").doesNotContain("total").doesNotContain("count");
        assertThat(result.changedMembers()).containsExactly("renamed total() -> sum()", "renamed field count -> field size");
        assertThat(result.warnings()).anyMatch(w -> w.contains("does not update references"));
    }

    @Test
    void operations_renameOntoAnExistingMember_isRejected() throws IOException {
        Path file = given("Clash", "public class Clash {\n    int a() { return 1; }\n    int b() { return 2; }\n}\n");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file,
            ops("Clash", new OperationSpec("RENAME", null, "int a()", "b"))))
            .isInstanceOf(PayloadException.class).hasMessageContaining("collides");
        assertThat(Files.readString(file)).contains("int a()");
    }

    @Test
    void operations_malformedSpecs_areReportedTogether() {
        assertThatThrownBy(() -> Preflight.check(ops("Bad",
            new OperationSpec("DROP", null, null, null), new OperationSpec("RENAME", null, "int a", "1x"),
            new OperationSpec("ADD", " ", null, null)), dir.resolve("Bad.java"), WeavePolicy.DEFAULT))
            .hasMessageContaining("operations[0].op").hasMessageContaining("operations[1] (RENAME) needs 'to'")
            .hasMessageContaining("operations[2] (ADD) needs 'text'");
    }

    @Test
    void operations_removeThenAdd_swapsAMemberInOneRound() throws IOException {
        Path file = given("Swap", "public class Swap {\n    public String v() { return \"a\"; }\n}\n");

        JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "Swap", null, "java", null, null, "class",
            List.of("public String w() { return \"w\"; }"), null, null, null, null, null, null, null, null,
            List.of(new OperationSpec("REMOVE", null, "String v()", null))));

        assertThat(Files.readString(file)).doesNotContain("v()").contains("w()");
    }

    // --- R14 warning ---

    @Test
    void r14_replacingASuperclass_warns_butFirstDeclarationDoesNot() throws IOException {
        Path file = given("Sup", "public class Sup extends Base { }");

        WeaveResult result = JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "Sup", null, "java", null,
            null, "class", List.of("int q;"), null, null, null, null, "Other", null, null));
        WeaveResult fresh = JavaASTWeaver.weave(dir.resolve("Fresh.java"), new CoderChangesPayload("t", "x.java",
            "Fresh", null, "java", null, null, "class", List.of("int q;"), null, null, null, null, "Other", null, null));

        assertThat(Files.readString(file)).contains("extends Other");
        assertThat(result.warnings()).anyMatch(w -> w.contains("superclass of 'Sup' REPLACED")
            && w.contains("'Base' -> 'Other'"));
        assertThat(fresh.warnings()).noneMatch(w -> w.contains("REPLACED"));
    }

    // --- R6 ---

    @Test
    void r6_legacyBodyComments_surviveInAnExistingFile() throws IOException {
        Path file = given("Cmt", "// header\npublic class Cmt {\n    // keep me\n    int a;\n}\n");

        JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "Cmt", "run", "java", "int run()", "int",
            "class", null, null, "// first\nint x = 1; // trailing\nreturn x; /* end */", null, null, null, null,
            null));

        String source = Files.readString(file);
        assertThat(source).contains("// header").contains("// keep me").contains("// first")
            .contains("int x = 1; // trailing").contains("return x; /* end */");
        assertThat(source).contains("\n    public int run() {");
        assertThat(new SyntaxGate().problems(source)).isEmpty();
    }

    @Test
    void r6_legacyBodyComments_surviveInANewFile() throws IOException {
        Path file = dir.resolve("CmtNew.java");

        JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "CmtNew", "run", "java", "int run()", "int",
            "class", null, null, "// first\nreturn 1; // trailing", null, null, null, null, null));

        assertThat(Files.readString(file)).contains("// first").contains("// trailing");
    }

    @Test
    void r6_memberAndDeclarationComments_surviveInAnExistingFile() throws IOException {
        Path file = given("CmtM", "public class CmtM {\n    int a;\n}\n");

        JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "CmtM", null, "java", null, null, "class",
            List.of("/** doc */\npublic int one() {\n    // why\n    return 1;\n}"), null, null, null, null, null, null,
            null, List.of("public int two() {\n    return 2; // because\n}")));

        String source = Files.readString(file);
        assertThat(source).contains("/** doc */").contains("// why").contains("return 2; // because");
    }

    @Test
    void r6_replacedBodyKeepsThePayloadComments() throws IOException {
        Path file = given("CmtR", "public class CmtR {\n    public int n() {\n        return 1;\n    }\n}\n");

        JavaASTWeaver.weave(file, members("CmtR", "public int n() {\n    // now\n    return 2; // two\n}"));

        assertThat(Files.readString(file)).contains("// now").contains("return 2; // two").doesNotContain("return 1");
    }

    // --- R8 ---

    @Test
    void r8_returnsContradictingAFullSignature_isRejected() {
        CoderChangesPayload payload = new CoderChangesPayload("t", "x.java", "Ret", "run", "java", "public void run()",
            "int", "class", null, null, "return;", null, null, null, null, null);

        assertThatThrownBy(() -> Preflight.check(payload, dir.resolve("Ret.java"), WeavePolicy.DEFAULT))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID);
                assertThat(ex.getMessage()).contains("returns 'int' contradicts the return type 'void'");
            });
    }

    @Test
    void r8_agreeingReturns_andBareSignatures_areAccepted() {
        for (String[] pair : new String[][] {{"public int run()", "int"}, {"List<String> run()", "java.util.List<String>"},
                {"run()", "int"}}) {
            CoderChangesPayload payload = new CoderChangesPayload("t", "x.java", "Ok", "run", "java", pair[0], pair[1],
                "class", null, null, "return null;", null, null, null, null, null);

            assertThat(Preflight.check(payload, dir.resolve("Ok.java"), WeavePolicy.DEFAULT)).isNotNull();
        }
    }
}
