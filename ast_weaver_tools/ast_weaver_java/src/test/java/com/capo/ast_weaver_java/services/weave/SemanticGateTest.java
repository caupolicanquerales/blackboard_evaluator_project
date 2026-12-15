package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.AstWeaverJavaApplication;
import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.PrintStream;
import java.lang.reflect.Proxy;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.stream.Stream;

import javax.tools.JavaCompiler;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** The optional classpath semantic gate and the fail-closed behavior of the syntax gate. */
class SemanticGateTest {

    private static final WeaveOptions SEMANTIC = new WeaveOptions(System.getProperty("java.class.path"), false);

    @TempDir
    Path dir;

    private static CoderChangesPayload payload(String export, String returns, List<String> members, String body,
            List<String> implementsTypes) {
        return new CoderChangesPayload("t", "x.java", export, "work", "java", "work()", returns, "class", members,
            List.of(), body, List.of(), List.of(), "", implementsTypes, List.of());
    }

    private void assertRejected(CoderChangesPayload payload, String expectedMessage) {
        Path file = dir.resolve(PayloadNames.simpleTypeName(payload.export()) + ".java");
        assertThatThrownBy(() -> JavaASTWeaver.weave(file, payload, SEMANTIC))
            .isInstanceOfSatisfying(WeaveException.class, ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED);
                assertThat(ex.diagnostics()).isNotEmpty().allMatch(line -> line.startsWith("semantic: ") || line.startsWith("structural: "));
            })
            .hasMessageContaining(expectedMessage);
        assertThat(file).doesNotExist();
    }

    @Test
    void undefinedSymbolIsCaughtBeforeAnythingIsWritten() {
        assertRejected(payload("Undef", "int", List.of(), "return missingThing;", List.of()), "cannot find symbol");
    }

    @Test
    void wrongReturnTypeIsCaught() {
        assertRejected(payload("WrongType", "int", List.of(), "return \"text\";", List.of()), "incompatible types");
    }

    @Test
    void finalFieldReassignmentIsCaught() {
        assertRejected(payload("Finals", "void", List.of("private final int v = 1;"), "this.v = 2;", List.of()),
            "final variable");
    }

    @Test
    void unimplementedAbstractMethodIsCaught() {
        assertRejected(payload("Job", "void", List.of(), "return;", List.of("Runnable")),
            "does not override abstract method");
    }

    @Test
    void validSourcePassesAndGateIsOffByDefault() throws IOException {
        Path checked = dir.resolve("Good.java");
        assertThat(JavaASTWeaver.weave(checked, payload("Good", "int", List.of(), "return 1;", List.of()), SEMANTIC)
            .status()).isEqualTo("applied");

        Path unchecked = dir.resolve("Undef.java");
        assertThat(JavaASTWeaver.weave(unchecked, payload("Undef", "int", List.of(), "return missingThing;",
            List.of())).status()).isEqualTo("applied");
    }

    @Test
    void warnModeWritesAndReportsFindingsAsWarnings() throws IOException {
        Path file = dir.resolve("Undef.java");

        WeaveResult result = JavaASTWeaver.weave(file, payload("Undef", "int", List.of(), "return missingThing;",
            List.of()), new WeaveOptions(SEMANTIC.classpath(), true));

        assertThat(result.status()).isEqualTo("applied");
        assertThat(result.warnings()).anyMatch(warning -> warning.startsWith("semantic: ")
            && warning.contains("cannot find symbol"));
        assertThat(file).exists();
    }

    @Test
    void cliReportsSemanticFindingsAsGateFailedWithDiagnostics() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path json = Files.writeString(dir.resolve("p.json"), "{\"targetFile\":\"Undef.java\",\"export\":\"Undef\","
            + "\"method\":\"work\",\"signature\":\"work()\",\"returns\":\"int\",\"body\":\"return missingThing;\"}");
        ByteArrayOutputStream out = new ByteArrayOutputStream();

        int code = AstWeaverJavaApplication.execute(new String[] {"--root", root.toString(), "--changes-json",
            json.toString(), "--classpath", SEMANTIC.classpath()}, new PrintStream(out, true, StandardCharsets.UTF_8),
            new PrintStream(new ByteArrayOutputStream()));

        assertThat(code).isEqualTo(5);
        assertThat(out.toString(StandardCharsets.UTF_8)).contains("\"errorCode\":\"GATE_FAILED\"")
            .contains("semantic: line").contains("cannot find symbol").contains("\"category\":\"semantic\"");
        assertThat(root.resolve("Undef.java")).doesNotExist();
    }

    // --- fail-closed syntax gate ---

    @Test
    void missingCompilerFailsClosed() {
        assertThatThrownBy(() -> new SyntaxGate(() -> null).problems("class A {}"))
            .isInstanceOfSatisfying(GateUnavailableException.class,
                ex -> {
                assertThat(ex.code()).isEqualTo(ErrorCode.GATE_FAILED);
                assertThat(ex.category()).isEqualTo(WeaveException.ENVIRONMENT);
            })
            .hasMessageContaining("no system Java compiler");
    }

    @Test
    void brokenCompilerFailsClosedAndNothingIsWritten() throws IOException {
        JavaCompiler broken = (JavaCompiler) Proxy.newProxyInstance(getClass().getClassLoader(),
            new Class<?>[] {JavaCompiler.class}, (proxy, method, args) -> {
                throw new IllegalStateException("boom");
            });
        WeaveContext ctx = WeaveContext.create(WeaveOptions.NONE, new SyntaxGate(() -> broken));
        Path file = dir.resolve("A.java");
        var cu = ctx.parser().compilationUnit("public class A { }");

        assertThatThrownBy(() -> SourceFiles.writeValidated(ctx, file, cu, true))
            .isInstanceOf(GateUnavailableException.class).hasMessageContaining("failed internally");
        assertThat(file).doesNotExist();
        try (Stream<Path> files = Files.list(dir)) {
            assertThat(files.toList()).isEmpty();
        }
    }
}
