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
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * Stage 3 of the fresh review (N6, N7, N9, N15): one baseline-diff fairness rule across imports,
 * structural and semantic findings; locally-decidable resolution errors fail; SYNTAX is classified
 * by compiler phase, not arrival position.
 */
class GateFairnessTest {

    @TempDir
    Path dir;

    private static final String CLASSPATH = System.getProperty("java.class.path");

    private Path given(String name, String source) throws IOException {
        return Files.writeString(dir.resolve(name + ".java"), source);
    }

    private static CoderChangesPayload members(String export, List<String> imports, String... members) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, "class",
            List.of(members), imports, null, null, null, null, null, null, null, null);
    }

    private static CoderChangesPayload declarations(String export, String... texts) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, "class", null, null, null,
            null, null, null, null, null, List.of(texts), null);
    }

    // --- N6: import clashes are diffed against the file's own imports ---

    @Test
    void n6_preExistingImportClash_doesNotBlockAnUnrelatedWeave() throws IOException {
        Path file = given("Clash", "import java.util.List;\nimport java.awt.List;\npublic class Clash {\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, members("Clash", null, "int z;"));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).contains("int z;");
        assertThat(result.warnings()).anyMatch(warning ->
            warning.startsWith("pre-existing import clash (not introduced by this weave)"));
    }

    @Test
    void n6_aClashTheWeaveIntroduces_isStillRefused() throws IOException {
        Path file = given("Clash", "import java.util.List;\npublic class Clash {\n}\n");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, members("Clash", List.of("java.awt.List"), "int z;")))
            .isInstanceOf(PayloadException.class)
            .hasMessageContaining("conflicts with import 'java.util.List'");
        assertThat(Files.readString(file)).doesNotContain("java.awt.List");
    }

    // --- N7: a provably local resolution error fails even without a classpath ---

    @Test
    void n7_outOfScopeTypeParameter_isAStructuralFailure_withoutClasspath() throws IOException {
        Path file = dir.resolve("Scope.java");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, declarations("Scope",
            "<T> T a() { return null; }", "T b() { return null; }")))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED);
                assertThat(ex.diagnostics()).anyMatch(line -> line.startsWith("structural:")
                    && line.contains("cannot find symbol") && line.contains("class T"));
            });
        assertThat(Files.exists(file)).isFalse();   // nothing unvalidated is written
    }

    @Test
    void n7_inScopeTypeParameter_isClean() throws IOException {
        Path file = dir.resolve("Ok.java");

        WeaveResult result = JavaASTWeaver.weave(file, declarations("Ok", "<T> T identity(T in) { return in; }"));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.warnings()).isEmpty();
    }

    @Test
    void n7_aNeverDeclaredExternalType_staysAWarning_tddSafe() throws IOException {
        Path file = dir.resolve("Dep.java");

        WeaveResult result = JavaASTWeaver.weave(file, members("Dep", null, "private Q s;"));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.warnings()).anyMatch(warning -> warning.startsWith("unresolved (no classpath)"));
    }

    // --- N9: semantic findings are diffed against the original (same classpath) ---

    @Test
    void n9_preExistingSemanticError_doesNotBlockAnUnrelatedWeave() throws IOException {
        Path file = given("Host", "public class Host {\n    enum E { RED(3); }\n}\n");
        WeaveOptions options = new WeaveOptions(CLASSPATH, false);

        WeaveResult result = JavaASTWeaver.weave(file, members("Host", null, "int z;"), options);

        assertThat(result.status()).isEqualTo("applied");
        assertThat(Files.readString(file)).contains("int z;");
        assertThat(result.warnings()).anyMatch(warning ->
            warning.startsWith("pre-existing semantic finding (not introduced by this weave)"));
    }

    @Test
    void n9_aSemanticErrorTheWeaveIntroduces_stillFails() throws IOException {
        Path file = given("Host", "public class Host {\n}\n");
        WeaveOptions options = new WeaveOptions(CLASSPATH, false);

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, declarations("Host", "enum E { RED(3); }"), options))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.category()).isEqualTo(WeaveException.SEMANTIC);
                assertThat(ex.diagnostics()).anyMatch(line -> line.startsWith("semantic:"));
            });
        assertThat(Files.readString(file)).doesNotContain("enum E");
    }

    // --- N15: SYNTAX is decided by compiler phase, not arrival position ---

    @Test
    void n15_parseErrorsAreSyntaxAndStopAttribution() {
        GateReport report = new SyntaxGate().analyze("public class S { void f( { } Missing m; }", "S.java", null);

        assertThat(report.hasSyntaxErrors()).isTrue();
        assertThat(report.findings()).allMatch(finding -> finding.category() == GateReport.Category.SYNTAX);
        assertThat(report.of(GateReport.Category.UNRESOLVED)).isEmpty();
        assertThat(report.of(GateReport.Category.SEMANTIC)).isEmpty();
    }

    @Test
    void n15_aCleanParseWithOnlyAttributionIssues_hasNoSyntax() {
        GateReport report = new SyntaxGate().analyze("public class S { Missing m; }", "S.java", null);

        assertThat(report.hasSyntaxErrors()).isFalse();
        assertThat(report.of(GateReport.Category.SYNTAX)).isEmpty();
        assertThat(report.of(GateReport.Category.UNRESOLVED)).isNotEmpty();
    }
}
