package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import javax.tools.JavaCompiler;
import javax.tools.ToolProvider;
import java.io.IOException;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Proxy;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;

import static org.assertj.core.api.Assertions.assertThat;

/** Stage 3: one javac run per weave, classified once by code; applied JLS fixups are reported. */
class GateConsolidationTest {

    @TempDir
    Path dir;

    private static CoderChangesPayload declarations(String export, String kind, String... texts) {
        return new CoderChangesPayload("t", "x.java", export, null, "java", null, null, kind, null, null, null,
            null, null, null, null, null, List.of(texts));
    }

    private static JavaCompiler counting(AtomicInteger tasks) {
        JavaCompiler real = ToolProvider.getSystemJavaCompiler();
        return (JavaCompiler) Proxy.newProxyInstance(GateConsolidationTest.class.getClassLoader(),
            new Class<?>[] {JavaCompiler.class}, (proxy, method, args) -> {
                if (method.getName().equals("getTask")) {
                    tasks.incrementAndGet();
                }
                try {
                    return method.invoke(real, args);
                } catch (InvocationTargetException ex) {
                    throw ex.getCause();
                }
            });
    }

    // --- R11 ---

    @Test
    void r11_aCleanWeaveRunsJavacOnce_withAndWithoutClasspath() throws IOException {
        for (WeaveOptions options : new WeaveOptions[] {WeaveOptions.NONE,
                new WeaveOptions(System.getProperty("java.class.path"), false)}) {
            AtomicInteger tasks = new AtomicInteger();
            WeaveContext ctx = WeaveContext.create(options, new SyntaxGate(() -> counting(tasks)));
            var cu = ctx.parser().compilationUnit("public class A { int a; }");

            SourceFiles.writeValidated(ctx, Files.createDirectories(dir.resolve("run" + options.hashCode())).resolve("A.java"), cu, true);

            assertThat(tasks).as(options.semanticGateEnabled() ? "with classpath" : "without classpath").hasValue(1);
        }
    }

    @Test
    void r11_comparingWithTheOriginalCostsOneMoreRunOnlyWhenThereIsSomethingToCompare() throws IOException {
        AtomicInteger tasks = new AtomicInteger();
        WeaveContext ctx = WeaveContext.create(WeaveOptions.NONE, new SyntaxGate(() -> counting(tasks)));
        Path file = Files.writeString(dir.resolve("Old.java"), "public class Old { int a; int a; }");
        var cu = SourceFiles.loadExisting(ctx, file);

        SourceFiles.writeValidated(ctx, file, cu, false);

        assertThat(tasks).hasValue(2);
        assertThat(ctx.warnings()).anyMatch(w -> w.startsWith("pre-existing structural error"));
    }

    // --- R9 / G4 ---

    @Test
    void r9_unresolvedSymbols_areOneConciseLineWithTheirCode() throws IOException {
        WeaveResult result = JavaASTWeaver.weave(dir.resolve("Dep.java"),
            declarations("Dep", "class", "private SiblingService s;"));

        assertThat(result.warnings()).singleElement().satisfies(warning -> {
            assertThat(warning).matches("unresolved \\(no classpath\\): line \\d+ \\[cant\\.resolve[^\\]]*\\]: .*")
                .contains("cannot find symbol (symbol: class SiblingService");
            assertThat(warning).doesNotContain("\n");
        });
    }

    @Test
    void r9_nonResolutionErrors_arenotLabelledUnresolved() throws IOException {
        WeaveResult result = JavaASTWeaver.weave(dir.resolve("Color.java"),
            declarations("Color", "enum", "RED", "BLUE(3)"));

        assertThat(result.warnings()).anyMatch(w -> w.startsWith("unverified (no classpath): line")
            && w.contains("constructor Color in enum Color cannot be applied"));
        assertThat(result.warnings()).noneMatch(w -> w.startsWith("unresolved") && w.contains("constructor"));
    }

    @Test
    void g4_classificationIsByCompilerCode() {
        assertThat(SyntaxGate.classify("already.defined")).isEqualTo(GateReport.Category.STRUCTURAL);
        assertThat(SyntaxGate.classify("class.public.should.be.in.file")).isEqualTo(GateReport.Category.STRUCTURAL);
        assertThat(SyntaxGate.classify("cant.resolve.location")).isEqualTo(GateReport.Category.UNRESOLVED);
        assertThat(SyntaxGate.classify("doesnt.exist")).isEqualTo(GateReport.Category.UNRESOLVED);
        assertThat(SyntaxGate.classify("cant.apply.symbol")).isEqualTo(GateReport.Category.SEMANTIC);
        assertThat(SyntaxGate.concise("cannot find symbol\n  symbol:   class X\n  location: class G"))
            .isEqualTo("cannot find symbol (symbol: class X)");
    }

    @Test
    void g4_syntaxErrorsStopTheRunBeforeAttribution() {
        GateReport report = new SyntaxGate().analyze("public class S { void f( { } Missing m; }", "S.java", null);

        assertThat(report.hasSyntaxErrors()).isTrue();
        assertThat(report.of(GateReport.Category.UNRESOLVED)).isEmpty();
    }

    @Test
    void g4_withAClasspath_unresolvedFindingsAreSemanticErrors() {
        WeaveOptions options = new WeaveOptions(System.getProperty("java.class.path"), false);

        org.assertj.core.api.Assertions.assertThatThrownBy(() -> JavaASTWeaver.weave(dir.resolve("Cp.java"),
            declarations("Cp", "class", "private Missing m;"), options))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.category()).isEqualTo(WeaveException.SEMANTIC);
                assertThat(ex.diagnostics()).singleElement().satisfies(line -> assertThat(line)
                    .matches("semantic: line \\d+ \\[cant\\.resolve[^\\]]*\\]: .*").doesNotContain("\n"));
            });
    }

    // --- R15 / G7 ---

    @Test
    void r15_appliedFixupsAreReportedOneLinePerChange() throws IOException {
        Path file = dir.resolve("Api.java");

        WeaveResult result = JavaASTWeaver.weave(file, declarations("Api", "interface", "int a() { return 0; }",
            "static int b() { return 1; }", "abstract int c() { return 2; }"));

        assertThat(result.appliedFixups()).containsExactly(
            "[JLS 9.4.3] Api.a(): added 'default' (an interface method with a body)",
            "[JLS 9.4.3] Api.c(): removed 'abstract' (the method has a body)",
            "[JLS 9.4.3] Api.c(): added 'default' (an interface method with a body)");
        assertThat(Files.readString(file)).contains("default int a()").contains("default int c()");
    }

    @Test
    void r15_everyRuleReportsItsChange() throws IOException {
        WeaveResult result = JavaASTWeaver.weave(dir.resolve("Host.java"), declarations("Host", "class",
            "enum Color { RED; public Color() { } }", "private final int v;", "public void set(int x) { this.v = x; }",
            "public abstract int f() { return 1; }", "private record Pair(int a) { Pair { } }"));

        assertThat(result.appliedFixups()).anyMatch(f -> f.startsWith("[JLS 8.9.2] Color.Color()"))
            .anyMatch(f -> f.equals("[JLS 8.3.1.2] Host.v: removed 'final' (a method assigns the field)"))
            .anyMatch(f -> f.equals("[JLS 8.4.3.1] Host.f(): removed 'abstract' (the method has a body)"))
            .anyMatch(f -> f.startsWith("[JLS 8.10.4] Pair: canonical constructor access"));
    }

    @Test
    void r15_aWeaveThatNeedsNoFixup_reportsNone_andReweaveIsQuiet() throws IOException {
        Path file = dir.resolve("Plain.java");
        CoderChangesPayload payload = declarations("Plain", "class", "public int n() { return 1; }");

        assertThat(JavaASTWeaver.weave(file, payload).appliedFixups()).isEmpty();

        CoderChangesPayload withFixup = declarations("Api2", "interface", "int a() { return 0; }");
        Path iface = dir.resolve("Api2.java");
        assertThat(JavaASTWeaver.weave(iface, withFixup).appliedFixups()).hasSize(1);
        assertThat(JavaASTWeaver.weave(iface, withFixup).appliedFixups()).isEmpty();
    }

    @Test
    void restatingAnInterfaceSignature_neverDeletesAnExistingDefaultBody() throws IOException {
        Path file = Files.writeString(dir.resolve("Keep.java"),
            "public interface Keep {\n    default int size() { return 1; }\n}\n");

        WeaveResult result = JavaASTWeaver.weave(file, declarations("Keep", "interface", "int size();"));

        assertThat(Files.readString(file)).contains("default int size() { return 1; }");
        assertThat(result.appliedFixups()).isEmpty();
    }
}
