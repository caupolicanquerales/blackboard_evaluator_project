package com.capo.ast_weaver_java;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.assertj.core.api.Assertions.assertThat;

/** The command line as an agent loop sees it: exit codes, one JSON object on stdout, diagnostics on stderr. */
class CliEndToEndTest {

    @TempDir
    Path dir;

    private String out = "";
    private String err = "";

    private int run(String... args) {
        ByteArrayOutputStream stdout = new ByteArrayOutputStream();
        ByteArrayOutputStream stderr = new ByteArrayOutputStream();
        int code = AstWeaverJavaApplication.execute(args, new PrintStream(stdout, true, StandardCharsets.UTF_8),
            new PrintStream(stderr, true, StandardCharsets.UTF_8));
        out = stdout.toString(StandardCharsets.UTF_8).trim();
        err = stderr.toString(StandardCharsets.UTF_8);
        return code;
    }

    private Path json(String name, String content) throws IOException {
        return Files.writeString(dir.resolve(name), content);
    }

    @Test
    void invalidJsonIsAPayloadErrorWithAReadableMessage() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));

        assertThat(run("--root", root.toString(), "--changes-json", json("bad.json", "{not json").toString()))
            .isEqualTo(3);
        assertThat(out).contains("\"errorCode\":\"PAYLOAD_INVALID\"");
        assertThat(err).startsWith("ERROR: ").doesNotContain("ERROR: null");
    }

    @Test
    void missingRequiredFieldNamesTheField() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));

        assertThat(run("--root", root.toString(), "--changes-json", json("p.json", "{\"targetFile\":\"A.java\"}")
            .toString())).isEqualTo(3);
        assertThat(out).contains("export is required");
    }

    @Test
    void usageMistakesAreRejectedUpFront() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path ok = json("ok.json", "{}");

        assertThat(run()).isEqualTo(1);
        assertThat(run("--bogus")).isEqualTo(1);
        assertThat(run("--root", root.toString(), "--changes-json")).isEqualTo(1);
        assertThat(run("--root", root.toString(), "--changes-json", ok.toString(), "--semantic-mode", "maybe"))
            .isEqualTo(1);
        assertThat(run("--root", dir.resolve("nope").toString(), "--changes-json", ok.toString())).isEqualTo(1);
        assertThat(out).contains("\"errorCode\":\"USAGE_ERROR\"");
    }

    @Test
    void dotDotAndSymlinkEscapesAreBlockedAndNothingIsWritten() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path outside = Files.createDirectory(dir.resolve("outside"));
        Files.createSymbolicLink(root.resolve("link"), outside);
        Files.createSymbolicLink(root.resolve("fileLink.java"), outside.resolve("Real.java"));
        String body = "\"export\":\"Foo\",\"method\":\"run\",\"signature\":\"run()\",\"body\":\"return;\"}";

        for (String target : new String[] {"../outside/Foo.java", "link/Foo.java", "link/deep/Foo.java"}) {
            assertThat(run("--root", root.toString(), "--changes-json",
                json("t.json", "{\"targetFile\":\"" + target + "\"," + body).toString()))
                .as(target).isEqualTo(3);
            assertThat(out).contains("escapes project root");
        }
        assertThat(run("--root", root.toString(), "--changes-json",
            json("t.json", "{\"targetFile\":\"fileLink.java\"," + body).toString())).isEqualTo(3);
        try (var files = Files.list(outside)) {
            assertThat(files.toList()).isEmpty();
        }
    }

    @Test
    void successThenNoOpThenVerboseStackTrace() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path payload = json("p.json", "{\"targetFile\":\"src/main/java/com/x/Foo.java\",\"export\":\"Foo\","
            + "\"method\":\"run\",\"signature\":\"run()\",\"returns\":\"void\",\"body\":\"return;\"}");

        assertThat(run("--root", root.toString(), "--changes-json", payload.toString())).isZero();
        assertThat(out).startsWith("{").endsWith("}").contains("\"status\":\"applied\"");
        assertThat(Files.readString(root.resolve("src/main/java/com/x/Foo.java"))).contains("package com.x;");
        assertThat(run("--root", root.toString(), "--changes-json", payload.toString())).isEqualTo(2);
        assertThat(out).contains("\"status\":\"no_op\"");

        Path bad = json("bad.json", "{not json");
        run("--root", root.toString(), "--changes-json", bad.toString());
        assertThat(err).doesNotContain("\tat ");
        run("--root", root.toString(), "--changes-json", bad.toString(), "--verbose");
        assertThat(err).contains("\tat ");
    }
}
