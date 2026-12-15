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

    @Test
    void untypedRuntimeFailures_areInternalErrorsNotPayloadFaults() {
        for (Throwable bug : new Throwable[] {new NullPointerException(), new IllegalStateException("javaparser bug"),
                new IllegalArgumentException("library"), new StackOverflowError()}) {
            var result = AstWeaverJavaApplication.failureOf(bug);

            assertThat(result.errorCode()).as(bug.toString()).isEqualTo("INTERNAL_ERROR");
            assertThat(result.category()).isEqualTo("internal");
            assertThat(result.exitCode()).isEqualTo(1);
        }
        assertThat(AstWeaverJavaApplication.failureOf(
            new com.capo.ast_weaver_java.services.weave.PayloadException("bad")).errorCode())
            .isEqualTo("PAYLOAD_INVALID");
    }

    @Test
    void stackOverflowInsideAWeave_stillEmitsStructuredJson() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        String deep = "(".repeat(60_000) + "1" + ")".repeat(60_000);
        Path payload = json("deep.json", "{\"targetFile\":\"Foo.java\",\"export\":\"Foo\",\"method\":\"run\","
            + "\"signature\":\"int run()\",\"returns\":\"int\",\"body\":\"return " + deep + ";\"}");

        int code = run("--root", root.toString(), "--changes-json", payload.toString());

        assertThat(out).startsWith("{").endsWith("}").contains("\"status\":\"error\"");
        assertThat(code).isNotZero();
    }

    @Test
    void noOpExitZeroFlag_turnsExitCodeTwoIntoZero() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path payload = json("p.json", "{\"targetFile\":\"Foo.java\",\"export\":\"Foo\",\"method\":\"run\","
            + "\"signature\":\"void run()\",\"returns\":\"void\",\"body\":\"return;\"}");
        run("--root", root.toString(), "--changes-json", payload.toString());

        assertThat(run("--root", root.toString(), "--changes-json", payload.toString())).isEqualTo(2);
        assertThat(run("--root", root.toString(), "--changes-json", payload.toString(), "--no-op-exit-zero"))
            .isZero();
        assertThat(out).contains("\"status\":\"no_op\"");
    }

    @Test
    void policyFlags_areValidated() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path ok = json("ok.json", "{}");

        assertThat(run("--root", root.toString(), "--changes-json", ok.toString(), "--default-visibility", "x"))
            .isEqualTo(1);
        assertThat(run("--root", root.toString(), "--changes-json", ok.toString(), "--source-root-pattern", "("))
            .isEqualTo(1);
    }

    @Test
    void gateUnavailable_isReportedAsAnEnvironmentFailure() {
        var result = AstWeaverJavaApplication.failureOf(
            new com.capo.ast_weaver_java.services.weave.GateUnavailableException("no jdk", null));

        assertThat(result.category()).isEqualTo("environment");
        assertThat(result.errorCode()).isEqualTo("GATE_FAILED");
    }

    @Test
    void appliedFixupsAreInTheJsonResult() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path payload = json("p.json", "{\"targetFile\":\"Api.java\",\"export\":\"Api\",\"kind\":\"interface\","
            + "\"declarations\":[\"int a() { return 0; }\"]}");

        assertThat(run("--root", root.toString(), "--changes-json", payload.toString())).isZero();
        assertThat(out).contains("\"appliedFixups\":[\"[JLS 9.4.3] Api.a(): added 'default'");
    }

    // --- Stage 4: environment flags ---

    @Test
    void r10_corpusIsOptIn_nothingIsWrittenIntoTheProjectByDefault() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path bad = json("bad.json", "{not json");

        assertThat(run("--root", root.toString(), "--changes-json", bad.toString())).isEqualTo(3);

        try (var files = Files.list(root)) {
            assertThat(files.toList()).isEmpty();
        }
    }

    @Test
    void r10_corpusDirCollectsPayloadFailures_andIsCapped() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path corpus = dir.resolve("corpus");
        Path bad = json("bad.json", "{not json");

        for (int i = 0; i < 5; i++) {
            run("--root", root.toString(), "--changes-json", bad.toString(), "--corpus-dir", corpus.toString(),
                "--corpus-max-files", "3");
        }

        try (var files = Files.list(corpus)) {
            assertThat(files.toList()).hasSize(3);
        }
        try (var files = Files.list(root)) {
            assertThat(files.toList()).isEmpty();
        }
    }

    @Test
    void r10_nonPayloadFailuresAreNotCollected() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path corpus = dir.resolve("corpus");

        run("--root", root.toString(), "--changes-json", dir.resolve("missing.json").toString(), "--corpus-dir",
            corpus.toString());

        assertThat(corpus).doesNotExist();
    }

    @Test
    void r13_releaseAndClasspathFileFlags() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path ok = json("ok.json", "{}");
        Path classpathFile = Files.writeString(dir.resolve("cp.txt"), "/a/b.jar" + java.io.File.pathSeparator + "/c/d.jar\n");

        assertThat(run("--root", root.toString(), "--changes-json", ok.toString(), "--release", "abc")).isEqualTo(1);
        assertThat(out).contains("--release");
        assertThat(run("--root", root.toString(), "--changes-json", ok.toString(), "--classpath",
            "@" + dir.resolve("nope.txt"))).isEqualTo(1);
        assertThat(out).contains("Classpath file not found");
        assertThat(run("--root", root.toString(), "--changes-json", ok.toString(), "--corpus-max-files", "0"))
            .isEqualTo(1);

        Path payload = json("p.json", "{\"targetFile\":\"Cp.java\",\"export\":\"Cp\",\"members\":["
            + "\"private com.nowhere.Dep d;\"]}");
        assertThat(run("--root", root.toString(), "--changes-json", payload.toString(), "--classpath",
            "@" + classpathFile, "--semantic-mode", "fail")).isEqualTo(5);
        assertThat(out).contains("semantic: line").contains("[doesnt.exist]");
    }

    @Test
    void r13_releaseFlagReachesTheGate() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path payload = json("p.json", "{\"targetFile\":\"Rel.java\",\"export\":\"Rel\",\"members\":["
            + "\"private int v = switch (1) { default -> 2; };\"]}");

        assertThat(run("--root", root.toString(), "--changes-json", payload.toString(), "--release", "11"))
            .isEqualTo(5);
        assertThat(run("--root", root.toString(), "--changes-json", payload.toString(), "--release", "21")).isZero();
    }

    @Test
    void r13_multiModuleBuild_usesTheNearestModuleOutput() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Path moduleClasses = Files.createDirectories(root.resolve("mod-a/target/classes/com/x"));
        Files.createDirectories(root.resolve("target/classes"));
        Files.writeString(moduleClasses.resolve("Marker.class"), "x");
        Path payload = json("p.json", "{\"targetFile\":\"mod-a/src/main/java/com/x/Mod.java\",\"export\":\"com.x.Mod\","
            + "\"members\":[\"private Missing m;\"]}");

        assertThat(run("--root", root.toString(), "--changes-json", payload.toString())).isZero();
        assertThat(out).contains("\"warnings\":[\"semantic: line");
    }

    @Test
    void r16_errorResultsNameTheTargetFileOnceItIsKnown() throws IOException {
        Path root = Files.createDirectory(dir.resolve("root"));
        Files.createDirectory(root.resolve("Dir.java"));
        Path payload = json("p.json", "{\"targetFile\":\"Dir.java\",\"export\":\"Dir\",\"members\":[\"int a;\"]}");

        assertThat(run("--root", root.toString(), "--changes-json", payload.toString())).isEqualTo(3);

        assertThat(out).contains("\"targetFile\":\"" + root.toRealPath().resolve("Dir.java") + "\"")
            .contains("is a directory");
    }

    @Test
    void r17_usageNamesTheBuiltJar() {
        run();

        assertThat(out).contains("ast_weaver_java-<version>.jar").doesNotContain("code-weaver.jar");
    }
}
