package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.AstWeaverJavaApplication;
import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Phase 1 (file integrity, CLI safety) and Phase 2 (agent-loop contract, validation). */
class SourceFilesIntegrityTest {

    @TempDir
    Path dir;

    private String lastOut = "";

    private static CoderChangesPayload payload(String target, String export, String body) {
        return new CoderChangesPayload("t", target, export, "run", "java",
            "run()", "void", "class", List.of(), List.of(), body, null, null, null, null, null);
    }

    // --- Phase 1 ---

    @Test
    void crlfAndUtf8AreKeptAndNoTempFilesRemain() throws IOException {
        Path file = dir.resolve("Foo.java");
        Files.writeString(file, "public class Foo {\r\n    // ñ comment\r\n}\r\n", StandardCharsets.UTF_8);

        JavaASTWeaver.weave(file, payload("Foo.java", "Foo", "return;"));

        String written = Files.readString(file, StandardCharsets.UTF_8);
        assertThat(written).contains("ñ comment").contains("run()");
        assertThat(written.replace("\r\n", "")).doesNotContain("\n");
        try (Stream<Path> files = Files.list(dir)) {
            assertThat(files.map(p -> p.getFileName().toString())).containsExactly("Foo.java");
        }
    }

    @Test
    void unparsableTargetIsTypedAndNamesFileAndFirstProblem() throws IOException {
        Path file = dir.resolve("Foo.java");
        Files.writeString(file, "public class Foo { void x( { }");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, payload("Foo.java", "Foo", "return;")))
            .isInstanceOfSatisfying(WeaveException.class,
                ex -> assertThat(ex.code()).isEqualTo(ErrorCode.TARGET_UNPARSEABLE))
            .hasMessageContaining(file.toString())
            .hasMessageContaining("first:");
    }

    // --- Phase 2 ---

    @Test
    void secondIdenticalWeaveIsReportedAsNoOp() throws IOException {
        Path file = dir.resolve("Foo.java");

        WeaveResult first = JavaASTWeaver.weave(file, payload("Foo.java", "Foo", "return;"));
        WeaveResult second = JavaASTWeaver.weave(file, payload("Foo.java", "Foo", "return;"));

        assertThat(first.status()).isEqualTo("applied");
        assertThat(first.exitCode()).isZero();
        assertThat(second.status()).isEqualTo("no_op");
        assertThat(second.changed()).isFalse();
        assertThat(second.exitCode()).isEqualTo(2);
    }

    @Test
    void invalidPayloadFieldsAreRejectedTogetherBeforeAnyIo() {
        Path file = dir.resolve("Bar.java");
        CoderChangesPayload bad = new CoderChangesPayload("t", "Bar.txt", "Foo", "run", "python",
            "run()", "void", "class", null, null, "return;", null, null, null, null, null);

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, bad))
            .isInstanceOfSatisfying(WeaveException.class,
                ex -> assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID))
            .hasMessageContaining("language must be 'java'")
            .hasMessageContaining("targetFile must be a .java file")
            .hasMessageContaining("must live in 'Foo.java'");
        assertThat(file).doesNotExist();
    }

    @Test
    void publicTypeCannotBeAddedToAnotherTypesFile() throws IOException {
        Path file = dir.resolve("Other.java");
        Files.writeString(file, "public class Other { }");

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, payload("Other.java", "Foo", "return;")))
            .isInstanceOf(WeaveException.class)
            .hasMessageContaining("must live in 'Foo.java'");
        assertThat(Files.readString(file)).isEqualTo("public class Other { }");
    }

    @Test
    void absentRecordOwnerFailsInsteadOfWritingOnlyImports() throws IOException {
        Path file = dir.resolve("Other.java");
        Files.writeString(file, "class Other { }");
        CoderChangesPayload record = new CoderChangesPayload("t", "Other.java", "Other.Rec", "Rec", "java",
            "Rec(int a)", "void", "record", List.of("int a"), List.of("java.util.List"), "", null, null, null, null, null);

        assertThatThrownBy(() -> JavaASTWeaver.weave(file, record))
            .isInstanceOfSatisfying(WeaveException.class,
                ex -> assertThat(ex.code()).isEqualTo(ErrorCode.PAYLOAD_INVALID))
            .hasMessageContaining("Record 'Rec' is not declared");
        assertThat(Files.readString(file)).isEqualTo("class Other { }");
    }

    @Test
    void contextsAreIsolated() {
        WeaveContext first = WeaveContext.create();
        first.markReshaped();
        first.record("members", true);

        WeaveContext second = WeaveContext.create();

        assertThat(second.reshaped()).isFalse();
        assertThat(second.changedStages()).isEmpty();
        assertThat(second.parser()).isNotSameAs(first.parser());
    }

    @Test
    void cliPrintsOneJsonResultWithDistinctExitCodes() throws Exception {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path outside = Files.createDirectory(dir.resolve("outside"));
        Files.createSymbolicLink(root.resolve("link"), outside);
        Path ok = write("ok.json", "{\"targetFile\":\"Foo.java\",\"export\":\"Foo\","
            + "\"method\":\"run\",\"signature\":\"run()\",\"returns\":\"void\",\"body\":\"return;\"}");
        Path escape = write("escape.json", "{\"targetFile\":\"link/Foo.java\",\"export\":\"Foo\","
            + "\"method\":\"run\",\"signature\":\"run()\",\"body\":\"return;\"}");
        Path badLang = write("lang.json", "{\"targetFile\":\"Foo.java\",\"export\":\"Foo\","
            + "\"method\":\"run\",\"language\":\"go\",\"body\":\"return;\"}");
        Path noBody = write("nobody.json", "{\"targetFile\":\"Foo.java\"}");

        assertThat(run()).isEqualTo(1);
        assertThat(run("--bogus", "x")).isEqualTo(1);
        assertThat(run("--root")).isEqualTo(1);
        assertThat(run("--root", dir.resolve("missing").toString(), "--changes-json", ok.toString())).isEqualTo(1);
        assertThat(run("--root", root.toString(), "--changes-json", escape.toString())).isEqualTo(3);
        assertThat(run("--root", root.toString(), "--changes-json", badLang.toString())).isEqualTo(3);
        assertThat(run("--root", root.toString(), "--changes-json", noBody.toString())).isEqualTo(3);
        assertThat(outside.resolve("Foo.java")).doesNotExist();

        assertThat(run("--root", root.toString(), "--changes-json", ok.toString())).isZero();
        assertThat(lastOut).contains("\"status\":\"applied\"").contains("\"changed\":true");
        assertThat(run("--root", root.toString(), "--changes-json", ok.toString())).isEqualTo(2);
        assertThat(lastOut).contains("\"status\":\"no_op\"");
        assertThat(new ObjectMapper().readTree(lastOut).isObject()).isTrue();

        Files.writeString(root.resolve("Foo.java"), "public class Foo { void x( { }");
        assertThat(run("--root", root.toString(), "--changes-json", ok.toString())).isEqualTo(4);
        assertThat(lastOut).contains("\"errorCode\":\"TARGET_UNPARSEABLE\"").contains("\"category\":\"target\"");
    }

    private int run(String... args) {
        ByteArrayOutputStream captured = new ByteArrayOutputStream();
        int code = AstWeaverJavaApplication.execute(args, new PrintStream(captured, true, StandardCharsets.UTF_8),
            new PrintStream(new ByteArrayOutputStream()));
        lastOut = captured.toString(StandardCharsets.UTF_8).trim();
        return code;
    }

    private Path write(String name, String json) throws IOException {
        return Files.writeString(dir.resolve(name), json);
    }
}
