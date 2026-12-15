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

/** JLS fixups over every type of the owner, always-on classpath-free javac checks, import clashes. */
class JlsFixupsAndChecksTest {

    @TempDir
    Path dir;

    private Path weave(String export, String kind, String... declarations) throws IOException {
        Path file = dir.resolve(export.substring(export.lastIndexOf('.') + 1) + ".java");
        JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind,
            null, null, null, null, null, null, null, null, List.of(declarations)));
        return file;
    }

    // --- fixups ---

    @Test
    void p6_interfaceMethodWithBody_becomesDefaultUnlessStaticOrPrivate() throws IOException {
        Path file = weave("Api", "interface", "int a() { return 0; }", "static int b() { return 1; }",
            "private int c() { return 2; }", "abstract int d() { return 3; }", "int e();");

        String source = Files.readString(file);
        assertThat(source).contains("default int a()").contains("static int b()").contains("private int c()")
            .contains("default int d()").contains("int e();").doesNotContain("default int e");
        assertThat(source).doesNotContain("abstract");
    }

    @Test
    void p7_nestedEnumConstructor_losesPublic_andNestedRecordKeepsItsAccess() throws IOException {
        Path file = weave("Host", "class", "enum Color { RED; public Color() { } }",
            "private record Pair(int a) { Pair { } }");

        String source = Files.readString(file);
        assertThat(source).doesNotContain("public Color()").contains("Color()");
        assertThat(source).contains("private Pair {");
    }

    @Test
    void abstractMethodWithBody_losesAbstract() throws IOException {
        Path file = weave("Base", "class", "public abstract int f() { return 1; }");

        assertThat(Files.readString(file)).doesNotContain("abstract");
    }

    @Test
    void blankFinalFieldAssignedInAMethod_losesFinal() throws IOException {
        Path file = weave("Box", "class", "private final int v;", "public void set(int x) { this.v = x; }",
            "private final int w;", "public Box(int w) { this.w = w; }");

        String source = Files.readString(file);
        assertThat(source).contains("private int v;").contains("private final int w;");
    }

    // --- always-on structural checks ---

    @Test
    void p10_bodilessMethodInConcreteClass_isAHardErrorWithoutClasspath() {
        Path file = dir.resolve("Broken.java");

        assertThatThrownBy(() -> weave("Broken", "class", "public void f();"))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED);
                assertThat(ex.diagnostics()).anyMatch(line -> line.startsWith("structural: "));
            });
        assertThat(file).doesNotExist();
    }

    @Test
    void p10_unresolvedExternalSymbols_areOnlyWarnings() throws IOException {
        Path file = dir.resolve("Uses.java");

        WeaveResult result = JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "Uses", null, "java",
            null, null, "class", null, null, null, null, null, null, null, null,
            List.of("private com.other.Missing dep;")));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.warnings()).anyMatch(w -> w.startsWith("unresolved (no classpath)"));
    }

    @Test
    void p10_gate_classifiesPublicTypeVsFileNameAndDuplicates() {
        SyntaxGate gate = new SyntaxGate();

        assertThat(GateReport.render(gate.analyze("public class Other { }", "Wanted.java", null)
            .of(GateReport.Category.STRUCTURAL))).anyMatch(line -> line.contains("should be declared in a file named"));
        assertThat(gate.analyze("public class D { int a; int a; void f(java.util.List<String> l) { }"
            + " void f(java.util.List<Integer> l) { } }", "D.java", null).of(GateReport.Category.STRUCTURAL))
            .hasSize(2);
        GateReport unresolved = gate.analyze("public class U { Missing m; }", "U.java", null);
        assertThat(unresolved.of(GateReport.Category.STRUCTURAL)).isEmpty();
        assertThat(unresolved.of(GateReport.Category.UNRESOLVED)).hasSize(1);
    }

    // --- imports ---

    @Test
    void p11_sameSimpleNameImports_conflict() throws IOException {
        Path file = Files.writeString(dir.resolve("Imp.java"), "import java.util.List;\npublic class Imp { }\n");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "Imp", "m", "java",
            null, null, "class", List.of("int a;"), List.of("java.awt.List"), "", null, null, null, null, null)))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID);
                assertThat(ex.getMessage()).contains("java.awt.List").contains("java.util.List");
            });
    }

    @Test
    void p11_importClashingWithADeclaredType_isRejected() {
        Path file = dir.resolve("List.java");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, new CoderChangesPayload("t", "x.java", "com.x.List", "m",
            "java", null, null, "class", List.of("int a;"), List.of("java.util.List"), "", null, null, null, null,
            null))).isInstanceOf(PayloadException.class).hasMessageContaining("clashes with the type");
        assertThat(file).doesNotExist();
    }

    @Test
    void p11_sameImportTwice_isStillIdempotent() throws IOException {
        Path file = weave("Dup", "class", "int a;");
        CoderChangesPayload payload = new CoderChangesPayload("t", "x.java", "Dup", "m", "java", null, null, "class",
            List.of("int a;"), List.of("java.util.List", "java.util.List"), "", null, null, null, null, null);

        assertThat(JavaASTWeaver.weave(file, payload).status()).isEqualTo("applied");
        assertThat(JavaASTWeaver.weave(file, payload).status()).isEqualTo("no_op");
    }
}
